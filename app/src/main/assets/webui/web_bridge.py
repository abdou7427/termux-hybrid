#!/data/data/com.termux/files/usr/bin/python3
import sys
import os
import sqlite3
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

DB_PATH = os.path.join(BASE_DIR, "conversations.db")
SESSION_FILE = os.path.join(BASE_DIR, ".current_session")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            start_time TEXT,
            message_count INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conv_id INTEGER,
            role TEXT,
            content TEXT,
            timestamp TEXT
        )
    """)
    conn.commit()
    conn.close()

def create_new_session():
    init_db()
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT INTO conversations (start_time, message_count) VALUES (?, 0)", (now,))
    conv_id = c.lastrowid
    conn.commit()
    conn.close()
    with open(SESSION_FILE, "w") as f:
        f.write(str(conv_id))
    return conv_id

def get_active_session():
    init_db()
    if os.path.exists(SESSION_FILE):
        try:
            with open(SESSION_FILE, "r") as f:
                cid = int(f.read().strip())
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("SELECT id FROM conversations WHERE id = ?", (cid,))
            if c.fetchone():
                conn.close()
                return cid
            conn.close()
        except Exception:
            pass
    return create_new_session()

def save_message(conv_id, role, content):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("INSERT INTO messages (conv_id, role, content, timestamp) VALUES (?, ?, ?, ?)", (conv_id, role, content, now))
    c.execute("UPDATE conversations SET message_count = message_count + 1 WHERE id = ?", (conv_id,))
    conn.commit()
    conn.close()

def run_web_mode(prompt, translate_flag='n', file_path=None):
    try:
        from systems.router import Router
        from core.translator import detect_language, translate_text

        conv_id = get_active_session()
        save_message(conv_id, "user", prompt)

        router = Router()
        print("__STATUS_THINKING__", flush=True)

        response = router.route(prompt, file_path)
        save_message(conv_id, "assistant", response)

        print("__STATUS_GENERATING__", flush=True)
        encoded_resp = response.replace("\r", "").replace("\n", "\\n")
        print(f"__FINAL_RESPONSE__|||{encoded_resp}", flush=True)

        if translate_flag == 'y' and response and detect_language(response) == 'en':
            translated = translate_text(response, 'ar').replace("\n", "\\n")
            print(f"__TRANSLATION__|||{translated}", flush=True)

    except Exception as e:
        print(f"__STREAM_ERROR__|||{e}", flush=True)

def run_translate_mode(text, target_lang='ar'):
    try:
        from core.translator import translate_text
        translated = translate_text(text, target_lang).replace("\n", "\\n")
        print(f"__TRANSLATION__|||{translated}", flush=True)
    except Exception as e:
        print(f"__STREAM_ERROR__|||{e}", flush=True)

if __name__ == "__main__":
    init_db()
    if len(sys.argv) < 2:
        sys.exit(1)

    cmd = sys.argv[1]
    if cmd == "--new-session":
        cid = create_new_session()
        print(f"Session {cid} created.", flush=True)
        sys.exit(0)
    elif cmd == "--start-server":
        try:
            from systems.extractor import extractor
            extractor.start_server()
            print("Server starting...", flush=True)
        except Exception as e:
            print(f"Error: {e}", flush=True)
        sys.exit(0)
    elif cmd == "--stop-server":
        os.system("pkill -f llama-server")
        print("Server stopped.", flush=True)
        sys.exit(0)
    elif cmd == "--translate":
        text_to_translate = sys.argv[2] if len(sys.argv) > 2 else ""
        target_lang = sys.argv[3] if len(sys.argv) > 3 else 'ar'
        run_translate_mode(text_to_translate, target_lang)
        sys.exit(0)

    user_prompt = sys.argv[1]
    do_translate = sys.argv[2] if len(sys.argv) > 2 else 'n'
    attached_file = sys.argv[3] if len(sys.argv) > 3 else None
    run_web_mode(user_prompt, do_translate, attached_file)
