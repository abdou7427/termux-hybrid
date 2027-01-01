import re
import requests

def detect_language(text):
    if not text:
        return "en"
    if re.search(r'[\u0600-\u06FF]', text):
        return "ar"
    if re.search(r'[éèêëàâäîïôöùûüçœæÉÈÊËÀÂÄÎÏÔÖÙÛÜÇ]', text) or re.search(r'\b(le|la|les|des|est|sont|pour|avec|dans|sur)\b', text.lower()):
        return "fr"
    return "en"

def translate_text(text, target_lang='ar'):
    if not text or not text.strip():
        return ""
    
    src_lang = detect_language(text)
    if src_lang == 'ar' and target_lang == 'ar':
        target_lang = 'fr'

    lang_names = {
        "ar": "العربية",
        "fr": "الفرنسية (Français)",
        "en": "الإنجليزية (English)"
    }
    lang_name = lang_names.get(target_lang, "العربية")
    
    try:
        host = "127.0.0.1:8080"
        res = requests.post(
            "http://" + host + "/v1/chat/completions",
            json={
                "messages": [
                    {"role": "system", "content": f"أنت مترجم محترف. ترجم النص التالي بدقة إلى اللغة {lang_name} مع الحفاظ على التنسيق والأكواد البرمجية. أعد النص المترجم فقط بدون أي شرح."},
                    {"role": "user", "content": text}
                ],
                "temperature": 0.2,
                "max_tokens": 2048
            },
            timeout=180
        )
        if res.status_code == 200:
            return res.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"خطأ في الترجمة: {str(e)}"

    return "تعذر الاتصال بالخادم المحلي."
