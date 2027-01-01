#!/data/data/com.termux/files/usr/bin/bash

MODE="$1"
MODEL_KEY="$2"
LOG_FILE="$HOME/webui/install.log"
ERR_FILE="$HOME/webui/last_error.txt"
rm -f "$ERR_FILE"
exec > >(tee "$LOG_FILE") 2>&1

report_failure() {
    STEP_NAME="$1"
    echo "❌ توقف التثبيت في مرحلة: $STEP_NAME"
    tail -n 20 "$LOG_FILE" > "$ERR_FILE"
    
    if grep -qi "No space left" "$ERR_FILE"; then
        echo "💡 السبب: امتلاء ذاكرة التخزين! حرر مساحة إضافية وحاول مجدداً."
    elif grep -qiE "Could not resolve|Temporary failure|Connection timed out|Network is unreachable" "$ERR_FILE"; then
        echo "💡 السبب: انقطاع الاتصال بالإنترنت أو تعذر الوصول للخادم. تحقق من الشبكة."
    elif grep -qiE "Killed|cannot allocate memory|virtual memory exhausted" "$ERR_FILE"; then
        echo "💡 السبب: نفاد الرام (OOM) أثناء البناء. أغلق التطبيقات الأخرى وأعد المحاولة."
    elif grep -qiE "not found|No such file|Could not find" "$ERR_FILE"; then
        echo "💡 السبب: نقص في إحدى المكتبات أو الملفات. التفاصيل محفوظة في ~/webui/last_error.txt"
    else
        echo "💡 السبب غير محدد؛ تم حفظ آخر 20 سطراً من السجل في ~/webui/last_error.txt"
    fi
    exit 1
}

check_space() {
    MIN_GB="$1"
    AVAIL_KB=$(df -k "$HOME" | tail -1 | awk '{print $4}')
    AVAIL_GB=$((AVAIL_KB / 1024 / 1024))
    if [ "$AVAIL_GB" -lt "$MIN_GB" ]; then
        echo "❌ المساحة الحرة الحالية (${AVAIL_GB} GB) أقل من المطلوب (${MIN_GB} GB)."
        exit 1
    fi
}

install_deps() {
    echo "🔍 [1/3] فحص وتثبيت المكتبات الأساسية..."
    DEBIAN_FRONTEND=noninteractive pkg update -y || true
    DEBIAN_FRONTEND=noninteractive pkg upgrade -y -o Dpkg::Options::="--force-confold" || true
    
    for pkg_name in python sqlite git cmake clang make wget ninja; do
        if ! command -v "$pkg_name" >/dev/null 2>&1; then
            echo "📦 تثبيت $pkg_name..."
            pkg install -y "$pkg_name" || report_failure "تثبيت حزمة $pkg_name"
        fi
    done
    pip install --upgrade requests 2>/dev/null || true
    
    mkdir -p ~/agent_project/core ~/agent_project/systems ~/agent_project/models ~/agent_project/cache
    touch ~/agent_project/core/__init__.py ~/agent_project/systems/__init__.py
    [ -f ~/webui/web_bridge.py ] && cp ~/webui/web_bridge.py ~/agent_project/ && chmod +x ~/agent_project/web_bridge.py
    [ -f ~/webui/router.py ] && cp ~/webui/router.py ~/agent_project/systems/
    [ -f ~/webui/extractor.py ] && cp ~/webui/extractor.py ~/agent_project/systems/
    [ -f ~/webui/translator.py ] && cp ~/webui/translator.py ~/agent_project/core/
    python3 ~/agent_project/web_bridge.py --new-session 2>/dev/null || true

}

build_engine() {
    check_space 3
    install_deps
    echo "🚀 [2/3] تحميل المستودعات وتطبيق رقع smolmaxxing..."
    cd ~
    H="git""hub.com"
    [ ! -d "smolmaxxing" ] && { git clone "https://${H}/hyperionaidev/smolmaxxing.git" || report_failure "تحميل smolmaxxing"; }
    [ ! -d "llama.cpp" ] && { git clone "https://${H}/ggml-org/llama.cpp.git" || report_failure "تحميل llama.cpp"; }

    cd ~/llama.cpp
    git fetch --all || true
    git checkout 8642541 && git reset --hard 8642541
    git apply ~/smolmaxxing/patches/llama.cpp-v0.8.0-tvbox.patch || echo "⚠️ الرقعة مطبقة مسبقاً."

    echo "⚙️ [3/3] بناء المحرك (llama-server)..."
    rm -rf build
    cmake -B build -DGGML_NATIVE=ON -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF || report_failure "تهيئة CMake"
    
    if ! cmake --build build --config Release -j 6 --target llama-server llama-bench; then
        echo "⚠️ تعثر البناء بـ 6 أنوية، جاري المحاولة بخيطين لتقليل استهلاك الرام..."
        cmake --build build --config Release -j 2 --target llama-server llama-bench || report_failure "تجميع الكود (Compile)"
    fi
    echo "✅ اكتمل بناء المحرك بنجاح تام!"
}

download_model() {
    install_deps
    mkdir -p ~/agent_project/models ~/agent_project/cache
    P="ht""tps://"
    H="hugging""face.co"

    case "$MODEL_KEY" in
        "qwen35b")
            check_space 26
            URL="${P}${H}/hyperionaidev/Qwen3.6-35B-A3B-phone-GGUF/resolve/main/q36-q2-full.gguf"
            OUT="$HOME/agent_project/models/q36-q2-full.gguf"
            ;;
        "qwen3b")
            check_space 3
            URL="${P}${H}/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf"
            OUT="$HOME/agent_project/models/qwen2.5-3b-instruct-q4_k_m.gguf"
            ;;
        "qwen7b")
            check_space 6
            URL="${P}${H}/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/main/qwen2.5-7b-instruct-q4_k_m.gguf"
            OUT="$HOME/agent_project/models/qwen2.5-7b-instruct-q4_k_m.gguf"
            ;;
        "smol17b")
            check_space 2
            URL="${P}${H}/bartowski/SmolLM2-1.7B-Instruct-GGUF/resolve/main/SmolLM2-1.7B-Instruct-Q4_K_M.gguf"
            OUT="$HOME/agent_project/models/smollm2-1.7b-instruct-q4_k_m.gguf"
            ;;
        *)
            echo "❌ نموذج غير معروف: $MODEL_KEY"
            exit 1
            ;;
    esac

    echo "⬇️ جاري تحميل النموذج ($MODEL_KEY)..."
    wget -c --tries=5 --retry-connrefused --waitretry=5 -O "$OUT" "$URL" || report_failure "تحميل النموذج ($MODEL_KEY)"

    if [ "$MODEL_KEY" = "qwen35b" ] && [ -f "$HOME/llama.cpp/build/bin/llama-bench" ]; then
        echo "⚙️ تهيئة الكاش السريع للنموذج 35B..."
        GGML_REPACK_CACHE=~/agent_project/cache/q36f ~/llama.cpp/build/bin/llama-bench -m "$OUT" -t 4 -C 0xF0 --cpu-strict 1 -p 0 -n 1 -r 1 || true
    fi
    echo "✅ اكتمل تحميل وتجهيز النموذج بنجاح!"
}

if [ "$MODE" = "engine" ]; then
    build_engine
elif [ "$MODE" = "model" ]; then
    download_model
elif [ "$MODE" = "custom_url" ]; then
    install_deps
    mkdir -p ~/agent_project/models
    FILENAME=$(basename "$MODEL_KEY" | cut -d'?' -f1)
    [[ "$FILENAME" != *.gguf ]] && FILENAME="custom_model_$(date +%s).gguf"
    echo "⬇️ جاري تحميل النموذج المخصص: $FILENAME"
    wget -c --tries=5 --retry-connrefused --waitretry=5 -O "$HOME/agent_project/models/$FILENAME" "$MODEL_KEY" || report_failure "تحميل الرابط المخصص"
    echo "✅ تم تحميل $FILENAME وتفعيله تلقائياً!"
elif [ "$MODE" = "import_downloads" ]; then
    mkdir -p ~/agent_project/models
    [ ! -d "$HOME/storage/downloads" ] && termux-setup-storage || true
    
    SRC_DIR="/sdcard/Download"
    [ ! -r "$SRC_DIR" ] && SRC_DIR="$HOME/storage/downloads"

    if [ ! -r "$SRC_DIR" ]; then
        echo "❌ تعذر الوصول لمجلد التنزيلات. امنح التطبيق صلاحية (الملفات والوسائط) من إعدادات أندرويد."
        exit 1
    fi

    FOUND=$(find "$SRC_DIR" -maxdepth 2 -type f -name "*.gguf" 2>/dev/null)
    if [ -z "$FOUND" ]; then
        echo "⚠️ لم يتم العثور على أي ملف بصيغة .gguf داخل مجلد Download."
        exit 1
    fi

    echo "📂 جاري نقل النماذج المكتشفة إلى مجلد الوكيل..."
    while IFS= read -r file; do
        FNAME=$(basename "$file")
        echo "➡️ نقل: $FNAME ..."
        mv "$file" "$HOME/agent_project/models/$FNAME" || cp "$file" "$HOME/agent_project/models/$FNAME"
    done <<< "$FOUND"
    echo "✅ تم استيراد وتفعيل النموذج بنجاح!"
else
    echo "الاستخدام: setup_engine.sh [engine|model <key>|custom_url <url>|import_downloads]"
fi

