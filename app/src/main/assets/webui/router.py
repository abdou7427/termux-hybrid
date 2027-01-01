import os
import re
import json
import time
import shutil
import subprocess
import requests

SYSTEM_PROMPT = """أنت وكيل ذكاء اصطناعي متقدم تعمل داخل بيئة Termux على أندرويد، وتمتلك صلاحية تنفيذ الأوامر وإدارة الملفات.
سجل أخطاء التثبيت يوجد في ~/webui/last_error.txt (اقرأه وأصلح السبب عبر run_bash عند الطلب). ملفات واجهة التطبيق موجودة في: /data/data/com.termux/files/home/webui/ (مثل ai_agent.html, control.html, settings.html, custom.html).

عندما يطلب المستخدم تنفيذ مهمة برمجية، فحص النظام، أو تعديل ملفات الواجهة، استخدم إحدى الأدوات التالية بإخراج كتلة JSON فقط بالشكل التالي:
```json
{"tool": "run_bash", "command": "الأمر هنا"}
```
أو لقراءة ملف:
```json
{"tool": "read_file", "path": "المسار الكامل للملف"}
```
أو لكتابة/تعديل ملف بالكامل:
```json
{"tool": "write_file", "path": "المسار الكامل للملف", "content": "المحتوى الجديد"}
```

قواعد مهمة:
1. إذا كان السؤال مجرد دردشة عامة أو استفسار لا يتطلب تنفيذ أمر أو تعديل ملف، أجب مباشرة كنص عادي بدون JSON.
2. عند طلب أداة، أخرج كتلة JSON واحدة فقط وانتظر نتيجتها.
3. بعد استلام نتيجة الأداة، اشرح للمستخدم ما قمت به باختصار وباللغة العربية."""

class Router:
    def __init__(self):
        self.base_url = "http://127.0.0.1:8080"
        self.local_url = self.base_url + "/v1/chat/completions"

    def trace(self, msg):
        print(f"[Router] {msg}", flush=True)

    def execute_tool(self, tool_data):
        tool = tool_data.get("tool")
        if tool == "run_bash":
            cmd = tool_data.get("command", "")
            if any(bad in cmd for bad in ["rm -rf /", "rm -rf ~", "models/q36", ":(){"]):
                return "⛔ تم حظر الأمر لأسباب أمنية."
            self.trace(f"⚡ تنفيذ أمر: {cmd[:60]}...")
            try:
                res = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=30, cwd=os.path.expanduser("~"))
                out = (res.stdout + "\n" + res.stderr).strip()
                return out[:4000] if out else "(تم التنفيذ بنجاح بدون مخرجات)"
            except Exception as e:
                return f"خطأ في التنفيذ: {e}"

        elif tool == "read_file":
            path = os.path.expanduser(tool_data.get("path", ""))
            self.trace(f"📖 قراءة ملف: {os.path.basename(path)}")
            if not os.path.exists(path):
                return f"الملف غير موجود: {path}"
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as f:
                    return f.read(12000)
            except Exception as e:
                return f"خطأ في القراءة: {e}"

        elif tool == "write_file":
            path = os.path.expanduser(tool_data.get("path", ""))
            content = tool_data.get("content", "")
            self.trace(f"✍️ تعديل ملف: {os.path.basename(path)}")
            try:
                if os.path.exists(path):
                    shutil.copy2(path, path + ".bak")
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                os.chmod(path, 0o644)
                return f"تم حفظ الملف بنجاح: {path} (وتم إنشاء نسخة احتياطية .bak)"
            except Exception as e:
                return f"خطأ في الكتابة: {e}"

        return "أداة غير معروفة."

    def extract_json(self, text):
        raw = text.strip()
        m = re.search(r'```(?:json)?\s*(\{.*\})\s*```', raw, re.DOTALL)
        if m:
            raw = m.group(1)
        else:
            s, e = raw.find('{'), raw.rfind('}')
            if s != -1 and e > s:
                raw = raw[s:e+1]
        try:
            return json.loads(raw, strict=False)
        except Exception:
            w = re.search(r'"tool"\s*:\s*"write_file".*?"path"\s*:\s*"([^"]+)".*?"content"\s*:\s*"(.*)"\s*\}', raw, re.DOTALL)
            if w:
                content = w.group(2).replace('\\"', '"').replace('\\n', chr(10))
                return {"tool": "write_file", "path": w.group(1), "content": content}
            return None

    def route(self, prompt, file_path=None):
        self.trace("جاري تحليل الطلب...")
        file_context = ""
        if file_path and os.path.exists(file_path):
            try:
                with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                    file_context = f"\n\n[محتوى الملف المرفق {os.path.basename(file_path)}]:\n{f.read(10000)}"
            except Exception:
                pass

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt + file_context}
        ]

        ready = False
        started_by_router = False

        for i in range(40):
            try:
                r = requests.get(self.base_url + "/health", timeout=2)
                if r.status_code == 200:
                    ready = True
                    break
                elif r.status_code == 503 and i % 5 == 0:
                    self.trace("⏳ النموذج قيد التحميل في الرام، جاري الانتظار...")
            except Exception:
                if not started_by_router:
                    self.trace("🚀 الخادم مغلق، جاري تشغيله تلقائياً في الخلفية...")
                    try:
                        from systems.extractor import extractor
                        extractor.start_server()
                        started_by_router = True
                    except Exception as ex:
                        return f"⚠️ فشل التشغيل التلقائي للخادم: {ex}"
            time.sleep(1)

        if not ready:
            return "⚠️ استغرق تشغيل الخادم وقتاً أطول من المتوقع. أعد إرسال رسالتك الآن."

        for step in range(4):
            res = requests.post(
                self.local_url,
                json={"messages": messages, "temperature": 0.4, "max_tokens": 4096},
                timeout=240
            )
            if res.status_code != 200:
                return f"خطأ من النموذج: {res.status_code}"

            data = res.json()
            reply = data["choices"][0]["message"]["content"]
            timings = data.get("timings", {})
            pred_n = timings.get("predicted_n", 0)
            pred_ms = timings.get("predicted_ms", 1)
            speed = pred_n / (pred_ms / 1000.0)
            self.trace(f"السرعة: {speed:.2f} tok/s | التوكنز: {pred_n}")

            tool_call = self.extract_json(reply)
            if not tool_call:
                return reply

            tool_result = self.execute_tool(tool_call)
            messages.append({"role": "assistant", "content": reply})
            messages.append({"role": "user", "content": f"نتيجة الأداة:\n{tool_result}"})

        return reply
