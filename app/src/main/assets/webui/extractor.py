import os
import subprocess

class Extractor:
    def start_server(self):
        base_dir = os.path.expanduser("~/agent_project")
        model_dir = os.path.join(base_dir, "models")
        cache_dir = os.path.join(base_dir, "cache")
        log_file = os.path.join(base_dir, "server.log")
        os.makedirs(cache_dir, exist_ok=True)

        models = [os.path.join(model_dir, f) for f in os.listdir(model_dir) if f.endswith(".gguf")] if os.path.exists(model_dir) else []
        if not models:
            raise FileNotFoundError("لا يوجد ملف نموذج .gguf في مجلد ~/agent_project/models")

        # اختيار أحدث نموذج تم تحميله أو وضعه في المجلد
        model_path = max(models, key=os.path.getmtime)
        model_size_gb = os.path.getsize(model_path) / (1024 ** 3)
        llama_bin = os.path.expanduser("~/llama.cpp/build/bin/llama-server")

        env = os.environ.copy()
        cmd = [
            llama_bin,
            "-m", model_path,
            "--host", "127.0.0.1",
            "--port", "8080",
            "-c", "4096",
            "-np", "1",
            "-fa", "on",
            "-t", "4",
            "-C", "0xF0",
            "--cpu-strict", "1"
        ]

        # إذا كان النموذج ضخماً (> 8 GB مثل Qwen3.6-35B)، نفعّل تقنية smolmaxxing لبث الخبراء
        if model_size_gb > 8.0:
            env["GGML_MOE_PAGER"] = "1"
            env["GGML_REPACK_CACHE"] = os.path.join(cache_dir, "q36f")
            env["GGML_MOE_POOL"] = "64"
            env["GGML_MOE_BIAS"] = "0.005"
            env["GGML_MOE_PREFETCH_K"] = "4"
            env["GGML_MOE_PREFETCH_AHEAD"] = "1"
            env["GGML_MOE_READERS"] = "4"
            cmd.extend(["--reasoning", "off", "-cram", "0", "-ctk", "q8_0", "-ctv", "q8_0", "-ub", "4", "-b", "64"])

        with open(log_file, "w") as lf:
            subprocess.Popen(cmd, env=env, stdout=lf, stderr=lf)

extractor = Extractor()
