"""均穚 AI｜低資源地區普惠 AI 教育平台（Flask）。

頁面：/（首頁）、/student（學生端）、/teacher（教師端）、
      /localization（本地化）、/technology（技術架構）、/about（關於平台）。

AI 學習助手採用「本地知識庫優先 → 聯網搜尋」的檢索增強（RAG）流程，
文字聊天的核心與 /api/chat 路由集中在 文字聊天/。
"""
import io
import json
import os
import re

from docx import Document
from flask import Flask, jsonify, redirect, render_template, request, send_file, send_from_directory, session

import config
import db
import i18n
import kb
import knowledge
import seed_data
import textbook
import 圖像識別.service as snap_service
from 文字聊天 import ai, message_store, rag
from 文字聊天.localization import loc_context
from 文字聊天.routes import bp as text_chat_bp
from 文件閱讀.routes import bp as doc_reading_bp
from 手寫數字.routes import bp as digit_bp
from 手寫數字.service import digit_service

app = Flask(__name__)
_secret_key = (config.SECRET_KEY or "").strip()
if (len(_secret_key) < 32
        or _secret_key.lower().startswith("your_")
        or "changeme" in _secret_key.lower()
        or "change-me" in _secret_key.lower()):
    raise RuntimeError(
        "SECRET_KEY 未設定或仍是範例佔位符。請在 .env 或系統環境變數設定"
        "至少 32 字元的隨機值；範例見 .env.example。"
    )
app.secret_key = config.SECRET_KEY
# 文件上傳需要較大的 body；拍照資料 URL 仍由 圖像識別 自己限制 8MB。
app.config["MAX_CONTENT_LENGTH"] = 64 * 1024 * 1024
# 靜態 JS/CSS 每次都用 ETag／Last-Modified 重新驗證，避免改版後仍載入舊快取。
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
# 文字聊天（AI）路由集中在 文字聊天/routes.py
app.register_blueprint(text_chat_bp)
# 文件閱讀（PDF／Word／PowerPoint／Excel）路由集中在 文件閱讀/routes.py
app.register_blueprint(doc_reading_bp)
# 手寫數字辨識路由；啟動時載入 checkpoint 並核對權重（見下方 warm_up）。
app.register_blueprint(digit_bp)

kb.init_db()

# 建立業務資料庫（六張表），並把舊 problems 的資料搬進新 questions 表。
# 這幾步都是冪等的（重複執行不會壞），所以放在啟動時自動跑，
# 即使有人直接 `python app.py` 而沒先跑 scripts/init_db.py，網站也能正常運作。
db.init_db()
seed_data.seed_if_needed()      # 直接補進 questions（保留 knowledge_point）
db.migrate_from_problems()      # 舊 problems → questions（冪等，含補知識點）
db.ensure_default_users()

# 手寫數字：服務啟動時載入選定 checkpoint；若檔案損壞或缺少，網站仍可啟動，
# /api/digits/predict 會明確回 503 model_unavailable，不會回傳假預測。
digit_service.warm_up()

# 單機演示沒有登入系統，後端以兩筆示範帳號當「目前使用者」：
# 學生端 API 預設寫入 id=1（示範學生），教師端 API 預設寫入 id=2（示範教師）。
DEMO_STUDENT_ID = (db.get_user_by_username("student") or {}).get("id") or 1
DEMO_TEACHER_ID = (db.get_user_by_username("teacher") or {}).get("id") or 2


def resolve_user_id(data, default_role):
    """決定這筆請求屬於哪個使用者。

    順序：請求明傳的 user_id → session 中已登入的使用者（角色相符時）→ 示範帳號。
    未登入的訪客仍可體驗（退回示範帳號），登入後則自動改用本人帳號。
    """
    raw = (data or {}).get("user_id")
    if raw is not None:
        try:
            uid = int(raw)
            if db.get_user(uid):
                return uid
        except (TypeError, ValueError):
            pass
    u = current_user()
    if u and u.get("role") == default_role:
        return u["id"]
    return DEMO_STUDENT_ID if default_role == "student" else DEMO_TEACHER_ID


# ---------------------------------------------------------------- 登入／註冊
def current_user():
    """從 session 取出目前已登入的使用者（沒有則回傳 None）。"""
    uid = session.get("user_id")
    if not uid:
        return None
    return db.get_user(uid)


def current_teacher():
    """目前登入者若是教師才回傳其資料，否則 None。"""
    u = current_user()
    return u if (u and u.get("role") == "teacher") else None


def require_teacher():
    """教師端 API 的守門：未登入教師時回傳 401 JSON，否則回傳 None（放行）。"""
    if not current_teacher():
        return err("You must log in as a teacher to use this feature.", 401)
    return None


def normalize(s):
    """把答案正規化（小寫、去掉空白與標點），供 AI 掛掉時的本機比對 fallback。"""
    return re.sub(r"[\s，。、,.!！?？:：;；（）()【】\[\]\"'「」『』]", "", (s or "").lower())


# ---------------------------------------------------------------- 工具
def ok(data=None):
    return jsonify({"ok": True, "data": data})


def err(message, status=200):
    return jsonify({"ok": False, "error": message}), status


def parse_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError:
        return None


def call_ai(messages, temperature=None, model=None):
    try:
        return ai.chat(messages, temperature=temperature, model=model), None
    except ai.AIError as exc:
        return None, str(exc)


# ---------------------------------------------------------------- RAG
# 「本地知識庫優先 → 聯網搜尋」的檢索增強流程已抽到 文字聊天/rag.py，
# 各 AI 端點統一呼叫 rag.ask()（見 /api/material、/api/generate、文字聊天/routes.py）。


# ---------------------------------------------------------------- 頁面
@app.route("/")
def index():
    return redirect("/student")


@app.route("/student")
def student():
    return render_template("student.html")


@app.route("/teacher")
def teacher():
    # 教師端需要登入：未登入教師一律導到登入頁。
    if not current_teacher():
        return redirect("/login")
    return render_template("teacher.html")


@app.route("/login")
def login_page():
    # 已登入的教師直接回教師端；其他人看到登入頁。
    if current_teacher():
        return redirect("/teacher")
    return render_template("login.html")


@app.route("/teacher/login")
def teacher_login():
    # 相容舊網址，統一導到 /login。
    return redirect("/login")


# ---------------------------------------------------------------- 教師登入／註冊 API
@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    """教師登入：驗證帳號密碼，成功則寫入 session。

    只有 role='teacher' 的帳號能通過；學生端開放使用、不需登入。
    """
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    if not username or not password:
        return err("Please enter both username and password.")
    user = db.verify_user(username, password)
    if not user or user.get("role") != "teacher":
        return err("Incorrect username or password.", 401)
    session["user_id"] = user["id"]
    session["role"] = user.get("role")
    session["display_name"] = user.get("display_name") or user.get("username")
    db.touch_login(user["id"])
    return ok({"role": user.get("role"),
               "display_name": user.get("display_name") or user.get("username")})


@app.route("/api/auth/register", methods=["POST"])
def api_auth_register():
    """註冊教師帳號（成功即自動登入）。

    學生端不需登入，因此註冊一律建立教師帳號，註冊後即可使用教師端。
    """
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    display_name = (data.get("display_name") or "").strip()
    if not username or not password:
        return err("Please enter both username and password.")
    if len(password) < 4:
        return err("Password must be at least 4 characters.")
    if db.get_user_by_username(username):
        return jsonify({"ok": False, "error": "This username is already taken.",
                        "code": "username_taken"}), 409
    uid = db.create_user(username, db.hash_password(password),
                         role="teacher", display_name=display_name or username)
    session["user_id"] = uid
    session["role"] = "teacher"
    session["display_name"] = display_name or username
    db.touch_login(uid)
    return ok({"role": "teacher", "display_name": display_name or username})


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    session.pop("user_id", None)
    session.pop("role", None)
    session.pop("display_name", None)
    return ok({"logged_out": True})


@app.route("/api/auth/status", methods=["GET"])
def api_auth_status():
    u = current_user()
    return ok({"logged_in": bool(u),
               "role": (u or {}).get("role"),
               "display_name": (u or {}).get("display_name") or ""})


# ---------------------------------------------------------------- 知識庫 API
@app.route("/api/search", methods=["POST"])
def api_search():
    data = request.get_json(silent=True) or {}
    query = (data.get("query") or "").strip()
    subject = data.get("subject") or "all"
    difficulty = data.get("difficulty") or "all"
    ptype = data.get("type") or "all"

    results = db.search_questions(query, subject) if query else db.list_questions(subject)
    if difficulty != "all":
        results = [p for p in results if p.get("difficulty") == difficulty]
    if ptype != "all":
        results = [p for p in results if p.get("type") == ptype]
    return ok(results)


@app.route("/api/kb/stats", methods=["GET"])
def api_stats():
    return ok(db.question_stats())


@app.route("/api/kb/add", methods=["POST"])
def api_kb_add():
    g = require_teacher()
    if g:
        return g
    data = request.get_json(silent=True) or {}
    subject = (data.get("subject") or "").strip()
    question = (data.get("question") or "").strip()
    if not subject or not question:
        return err("Subject and question are required.")
    tags = (data.get("tags") or "").strip()
    # 沒填知識點時，取第一個標籤當知識點，讓「弱點知識點」分析有東西可聚合。
    kp = (data.get("knowledge_point") or "").strip() or (tags.split(",")[0].strip() if tags else "")
    pid = db.add_question(
        subject=subject, question=question,
        answer=(data.get("answer") or "").strip(),
        explanation=(data.get("explanation") or "").strip(),
        grade=(data.get("grade") or "").strip(),
        qtype=(data.get("type") or "").strip(),
        difficulty=(data.get("difficulty") or "").strip(),
        knowledge_point=kp,
        tags=tags,
        source="manual",
        created_by=resolve_user_id(data, "teacher"),
    )
    snap_service.on_question_changed(pid)
    return ok({"id": pid})


@app.route("/api/kb/update", methods=["POST"])
def api_kb_update():
    g = require_teacher()
    if g:
        return g
    data = request.get_json(silent=True) or {}
    pid = data.get("id")
    subject = (data.get("subject") or "").strip()
    question = (data.get("question") or "").strip()
    if not pid or not subject or not question:
        return err("Missing required fields.")
    tags = (data.get("tags") or "").strip()
    kp = (data.get("knowledge_point") or "").strip() or (tags.split(",")[0].strip() if tags else "")
    db.update_question(
        pid, subject=subject, question=question,
        answer=(data.get("answer") or "").strip(),
        explanation=(data.get("explanation") or "").strip(),
        grade=(data.get("grade") or "").strip(),
        qtype=(data.get("type") or "").strip(),
        difficulty=(data.get("difficulty") or "").strip(),
        knowledge_point=kp,
        tags=tags,
    )
    snap_service.on_question_changed(pid)
    return ok({"id": pid})


@app.route("/api/kb/delete", methods=["POST"])
def api_kb_delete():
    g = require_teacher()
    if g:
        return g
    data = request.get_json(silent=True) or {}
    pid = data.get("id")
    if not pid:
        return err("Missing question ID.")
    db.delete_question(int(pid))
    snap_service.on_question_changed(int(pid), deleted=True)
    return ok({"id": pid})


# ---------------------------------------------------------------- AI API
@app.route("/api/generate", methods=["POST"])
def api_generate():
    g = require_teacher()
    if g:
        return g
    data = request.get_json(silent=True) or {}
    subject = data.get("subject") or "數學"
    topic = (data.get("topic") or "").strip()
    grade = (data.get("grade") or "").strip()
    ptype = (data.get("type") or "").strip()
    difficulty = (data.get("difficulty") or "").strip()
    count = max(1, min(int(data.get("count") or 1), 5))

    topic_line = ("，主題：「" + topic + "」") if topic else ""
    system_base = "你是一位專業的題庫出題老師，題目清楚、答案正確、解析簡潔。你只輸出 JSON，不要輸出其他文字或程式碼圍欄。"
    user_message = (
        "請出 %d 道「%s」科目的題目%s（年級：%s，題型：%s，難度：%s）。\n"
        "以 JSON 陣列回傳，每題物件包含欄位：question（題目）、answer（答案）、"
        "explanation（解析）、type（題型）、difficulty（難度）。"
        % (count, subject, topic_line, grade or "不限", ptype or "不限", difficulty or "不限")
    )

    # RAG：用「科目＋主題」當檢索關鍵字，讓 AI 優先依本地知識庫出題
    search_query = ("%s %s" % (subject, topic)).strip()
    result = rag.ask(search_query, system_base, user_message=user_message,
                     loc_text=loc_context(data), temperature=0.8, lang=i18n.resolve_lang(data))
    if result.get("error"):
        return err(result["error"])

    parsed = parse_json(result["reply"])
    if isinstance(parsed, dict):
        # 修復 AI 偶發把題目包成 {"problems": [...]} 的情況，直接取出陣列
        parsed = parsed.get("problems") if isinstance(parsed.get("problems"), list) else [parsed]
    if not isinstance(parsed, list):
        parsed = [{"question": result["reply"], "answer": "", "explanation": "", "type": "", "difficulty": ""}]
    return ok({"problems": parsed, "used_knowledge": result["used_knowledge"],
               "knowledge_count": result["knowledge_count"], "used_web_search": result["used_web_search"]})


@app.route("/api/material", methods=["POST"])
def api_material():
    g = require_teacher()
    if g:
        return g
    data = request.get_json(silent=True) or {}
    subject = (data.get("subject") or "").strip()
    grade = (data.get("grade") or "").strip()
    topic = (data.get("topic") or "").strip()
    if not subject or not topic:
        return err("Please provide both a subject and a topic.")

    # 教材生成 prompt：明確系統角色（資深中學教師），並用中學生聽得懂的語言。
    system_base = (
        "你是一位任教多年的中學資深教師，擅長把抽象概念講得淺白、有生活感。"
        "你製作的教材符合中學生程度：先給清楚目標，再循序漸進講解，"
        "搭配貼近生活的範例與足夠的練習題。"
        "你只輸出 JSON，不要輸出其他文字或程式碼圍欄。"
    )
    user_message = (
        "請為「%s」科目製作一份教材。\n"
        "年級：%s\n"
        "教學主題：%s\n"
        "要求：\n"
        "1. 教學目標用「學生學完後能做什麼」來寫，具體可衡量。\n"
        "2. 教學內容由淺入深，先用生活情境或比喻引出概念，再帶入正式定義與公式。\n"
        "3. 至少給 1～2 個完整解法的範例。\n"
        "4. 練習題給 2～3 道，難度循序漸進。\n"
        "以 JSON 回傳，欄位皆為字串（內容可用換行分點，避免 markdown 標題符號）：\n"
        '{"title":"教學主題","objectives":"教學目標","content":"教學內容",'
        '"examples":"範例","exercises":"練習題"}'
        % (subject, grade or "不限", topic)
    )

    # RAG：用「科目＋主題」當檢索關鍵字，讓 AI 優先依本地知識庫生成教材
    search_query = ("%s %s" % (subject, topic)).strip()
    result = rag.ask(search_query, system_base, user_message=user_message,
                     loc_text=loc_context(data), temperature=0.7, lang=i18n.resolve_lang(data))
    if result.get("error"):
        return err(result["error"])

    material = parse_json(result["reply"])
    if not isinstance(material, dict):
        material = {"title": topic, "objectives": "", "content": result["reply"], "examples": "", "exercises": ""}
    else:
        # 修復 AI 偶發的「雙層編碼」：把整份 JSON 塞進 content 字串（其餘欄位空白）。
        # 此時 content 會以「{」開頭，解開後才是真正的教材內容。
        content = material.get("content")
        if isinstance(content, str) and content.strip().startswith("{"):
            nested = parse_json(content)
            if isinstance(nested, dict):
                material = nested
    # 確保五個欄位都是字串，避免前端顯示出非字串內容
    for key in ("title", "objectives", "content", "examples", "exercises"):
        v = material.get(key)
        material[key] = v if isinstance(v, str) else str(v or "")
    return ok({"material": material, "used_knowledge": result["used_knowledge"],
               "knowledge_count": result["knowledge_count"], "used_web_search": result["used_web_search"]})


# 儲存／讀取教師生成的教材（generated_materials 表）。
# 前端按一次「儲存」就 POST 到這裡；GET 則列出教師已存的教材。
@app.route("/api/materials", methods=["GET", "POST"])
def api_materials():
    g = require_teacher()
    if g:
        return g
    if request.method == "GET":
        # 只列出目前登入教師自己的教材（每位教師各自管理自己的教材庫）
        uid = (current_teacher() or {}).get("id")
        items = db.list_materials(user_id=uid, limit=50)
        for m in items:
            try:
                m["material"] = json.loads(m["content"])
            except (ValueError, TypeError):
                m["material"] = {"raw": m["content"]}
        return ok(items)

    data = request.get_json(silent=True) or {}
    subject = (data.get("subject") or "").strip()
    topic = (data.get("topic") or "").strip()
    material = data.get("material") or {}
    if not isinstance(material, dict):
        material = {"raw": (data.get("content") or "")}

    if not material and not topic:
        return err("There is no material content to save.")

    mid = db.save_material(
        user_id=resolve_user_id(data, "teacher"),
        material_type=data.get("material_type") or "lesson_plan",
        subject=subject, grade=(data.get("grade") or "").strip(),
        topic=topic, prompt=(data.get("prompt") or ""),
        content=json.dumps(material, ensure_ascii=False),
        model=config.AI_MODEL,
    )
    return ok({"id": mid})


@app.route("/api/materials/delete", methods=["POST"])
def api_materials_delete():
    """刪除教師自己教材庫裡的一筆教材。"""
    g = require_teacher()
    if g:
        return g
    data = request.get_json(silent=True) or {}
    mid = data.get("id")
    if not mid:
        return err("Missing material ID.")
    db.delete_material(int(mid))
    return ok({"id": mid})


# ---------------------------------------------------------------- Word 匯出
def _docx_filename(name, default):
    """把主題／科目轉成安全的檔名（去掉 Windows 不允許的字元）。"""
    name = (name or "").strip() or default
    return re.sub(r'[\\/:*?"<>|]', "", name)[:40] or default


def build_material_docx(material, subject="", topic=""):
    """把 AI 生成的教材轉成 Word 文件（Document 物件）。"""
    doc = Document()
    title = (material.get("title") or topic or subject or "教學教材").strip()
    doc.add_heading(title, level=0)
    if subject:
        doc.add_paragraph("科目：%s" % subject)

    for key, label in (("objectives", "教學目標"), ("content", "教學內容"),
                       ("examples", "範例"), ("exercises", "練習題")):
        val = (material.get(key) or "").strip()
        if not val:
            continue
        doc.add_heading(label, level=1)
        for line in val.splitlines():
            line = line.strip()
            if line:
                doc.add_paragraph(line)
    return doc


def build_questions_docx(subject, problems):
    """把 AI 生成的題目轉成 Word 文件（Document 物件）。"""
    doc = Document()
    doc.add_heading("%s 練習題" % (subject or "題目"), level=0)

    for i, p in enumerate(problems, 1):
        doc.add_heading("第 %d 題" % i, level=1)
        doc.add_paragraph(p.get("question") or "")
        meta = "／".join(x for x in (p.get("type"), p.get("difficulty"), p.get("grade")) if x)
        if meta:
            doc.add_paragraph(meta)
        if p.get("answer"):
            doc.add_paragraph("答案：%s" % p["answer"])
        if p.get("explanation"):
            doc.add_paragraph("解析：%s" % p["explanation"])
    return doc


@app.route("/api/export/docx", methods=["POST"])
def api_export_docx():
    """把 AI 生成的教材或題目匯出成 Word 檔（.docx）。"""
    g = require_teacher()
    if g:
        return g
    data = request.get_json(silent=True) or {}
    export_type = data.get("type") or "material"
    buf = io.BytesIO()

    if export_type == "questions":
        subject = (data.get("subject") or "").strip()
        doc = build_questions_docx(subject, data.get("problems") or [])
        filename = _docx_filename(subject, "questions") + "-questions.docx"
    else:
        subject = (data.get("subject") or "").strip()
        topic = (data.get("topic") or "").strip()
        doc = build_material_docx(data.get("material") or {}, subject, topic)
        filename = _docx_filename(topic, "material") + ".docx"

    doc.save(buf)
    buf.seek(0)
    return send_file(
        buf,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@app.route("/api/translate", methods=["POST"])
def api_translate():
    data = request.get_json(silent=True) or {}
    text = (data.get("text") or "").strip()
    target = (data.get("target") or "").strip()
    if not text or not target:
        return err("Please provide the source text and a target language.")

    system = "你是一位專業的翻譯，翻譯準確、語氣自然。只回傳翻譯結果，不要加入任何說明。"
    user = "請將下列文字翻譯成「%s」。%s\n\n原文：\n%s" % (target, loc_context(data), text)

    result, error = call_ai([{"role": "system", "content": system}, {"role": "user", "content": user}], temperature=0.3)
    if error:
        return err(error)
    return ok({"translated": result})


def build_answer_judge(q, answer, data):
    """批改題目的 prompt（DeepSeek）。要求回嚴格 JSON，才能把對錯寫進資料庫。

    這是學生端閉環的關鍵：AI 不只給一段文字，而是結構化地回傳
    「對錯 + 正確答案 + 解析 + 錯因分析 + 類似題」，後端再逐一落庫。
    """
    system = (
        "你是「均穚 AI」的批改老師，擅長判斷中學生的作答對錯並給予清楚、鼓勵的回饋。"
        "你只輸出 JSON，不要輸出其他文字或程式碼圍欄。"
    )
    system += "\n" + i18n.lang_directive(i18n.resolve_lang(data))
    system += "JSON 欄位的值（correct_answer、explanation、feedback、error_analysis、similar_questions）也都要用該語言。"
    user = (
        "請批改學生的作答。\n"
        "題目：%s\n"
        "學生答案：%s\n"
        "%s\n"
        "請以 JSON 回傳，欄位如下：\n"
        "{\n"
        '  "is_correct": 0 或 1（1=答對，0=答錯）,\n'
        '  "correct_answer": "正確答案",\n'
        '  "explanation": "簡短解析（說明為什麼）",\n'
        '  "feedback": "給學生的鼓勵短評",\n'
        '  "error_analysis": "錯因分析（答對時給空字串；答錯時指出可能的迷思或計算失誤）",\n'
        '  "similar_questions": [{"question":"類似題","answer":"答案","explanation":"解析"}]\n'
        "}\n"
        "類似題請出 1～2 道，與原題同知識點、難度相當。語氣鼓勵、易懂，不要責備。"
        % (q.get("question") or "", answer, loc_context(data))
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


@app.route("/api/answer", methods=["POST"])
def api_answer():
    data = request.get_json(silent=True) or {}
    qid = data.get("question_id") or data.get("id")
    answer = (data.get("answer") or "").strip()
    if not qid or not answer:
        return err("Please provide a question ID and your answer.")

    q = db.get_question(int(qid))
    if not q:
        return err("Question not found.")

    uid = resolve_user_id(data, "student")

    # 1) 讓 AI 批改（要求回 JSON）
    text, error = call_ai(build_answer_judge(q, answer, data), temperature=0.2)
    if error:
        # AI 掛掉也要能記錄作答：退回本機正規化比對。
        result = {"is_correct": normalize(answer) == normalize(q.get("answer") or ""),
                  "correct_answer": q.get("answer") or "",
                  "explanation": q.get("explanation") or "",
                  "feedback": "", "error_analysis": "", "similar_questions": []}
        ai_used = False
    else:
        result = parse_json(text) or {}
        if not isinstance(result, dict):
            result = {"is_correct": normalize(answer) == normalize(q.get("answer") or ""),
                      "correct_answer": q.get("answer") or "",
                      "explanation": "", "feedback": text,
                      "error_analysis": "", "similar_questions": []}
        ai_used = True

    # 2) is_correct 正規化成 0/1
    raw = result.get("is_correct")
    is_correct = 1 if raw in (True, 1, "1", "true", "True", "yes", "correct", "對", "正確") else 0

    similar = result.get("similar_questions") or []
    if isinstance(similar, dict):
        similar = [similar]
    if not isinstance(similar, list):
        similar = []

    # 3) 寫入資料庫：作答紀錄 + 學習進度（UPSERT 累加）
    db.record_answer(
        user_id=uid, question_id=q["id"], student_answer=answer,
        is_correct=is_correct,
        ai_feedback=(result.get("feedback") or ""),
        error_analysis=(result.get("error_analysis") or ""),
        similar_questions=similar,
        duration_sec=data.get("duration_sec"),
    )
    db.upsert_progress(uid, q.get("subject") or "", q.get("knowledge_point") or "", is_correct)

    return ok({
        "is_correct": bool(is_correct),
        "correct_answer": result.get("correct_answer") or q.get("answer") or "",
        "explanation": result.get("explanation") or "",
        "feedback": result.get("feedback") or "",
        "error_analysis": result.get("error_analysis") or "",
        "similar_questions": similar,
        "ai_used": ai_used,
    })


# ---------------------------------------------------------------- 拍照搜題（圖像識別）
@app.route("/api/snap/status", methods=["GET"])
def api_snap_status():
    """OCR／向量索引狀態，前端用來提示首次下載或服務未設定。"""
    return ok(snap_service.snap_status())


@app.route("/api/snap/upload", methods=["POST"])
def api_snap_upload():
    """確認上傳後才呼叫：驗證、暫時儲存圖片，回傳尺寸與 upload_id。"""
    data = request.get_json(silent=True) or {}
    try:
        result = snap_service.save_upload(data.get("image"))
    except snap_service.SnapError as exc:
        return jsonify({"ok": False, "error": exc.message, "code": exc.code}), exc.http_status
    return ok(result)


@app.route("/api/snap/upload/delete", methods=["POST"])
def api_snap_upload_delete():
    data = request.get_json(silent=True) or {}
    snap_service.delete_upload(data.get("upload_id"))
    return ok({"deleted": True})


@app.route("/api/snap/ocr", methods=["POST"])
def api_snap_ocr():
    """圖片（data URL 或 upload_id）→ PaddleOCR → 可編輯題目文字／切題結果。"""
    data = request.get_json(silent=True) or {}
    try:
        result = snap_service.recognize(data.get("image"), data.get("upload_id"))
    except snap_service.SnapError as exc:
        return jsonify({"ok": False, "error": exc.message, "code": exc.code}), exc.http_status
    return ok(result)


@app.route("/api/snap/solve", methods=["POST"])
def api_snap_solve():
    """原圖（upload_id 或 data URL）→ 華為雲 MaaS 視覺模型 → 答案／步驟。

    這不是 OCR：即使 OCR 沒有文字，圖片仍會直接送視覺模型。
    多題且未指定時，模型回 need_selection，前端再帶 question_index 重送同一張原圖。
    """
    data = request.get_json(silent=True) or {}
    try:
        result = snap_service.solve(
            image=data.get("image"),
            upload_id=data.get("upload_id"),
            question_index=data.get("question_index"),
            question_hint=data.get("question_hint"),
            ocr_text=data.get("ocr_text"),
        )
    except snap_service.SnapError as exc:
        return jsonify({"ok": False, "error": exc.message, "code": exc.code}), exc.http_status
    # 完成的解題回答存成訊息，之後「匯出 Word」只讀這份，不重新呼叫視覺模型。
    if result.get("answer") or result.get("steps") or result.get("raw_text"):
        try:
            content = result.get("answer") or result.get("raw_text") or ""
            if result.get("steps"):
                content += ("\n" if content else "") + "\n".join(str(s) for s in result["steps"])
            question = result.get("question_text") or "拍照解題"
            message = message_store.save_message(
                kind="solve",
                content=content,
                title=str(question)[:120],
                question=str(question),
                metadata={"solve": result, "model": result.get("model") or ""},
                conversation_id=data.get("conversation_id") or "",
            )
            result["message_id"] = message["id"]
        except Exception:
            result["message_id"] = ""
        # 學生端 AI 學習記錄：拍照解題完成後也存一則，供「學習記錄」回顧。
        try:
            uid = resolve_user_id(data, "student")
            if uid and content:
                db.save_ai_record(
                    user_id=uid,
                    session_id=data.get("conversation_id") or session.get("chat_sid") or ("photo-%s" % uid),
                    kind="photo",
                    question=str(question),
                    answer=str(content),
                    source="vision",
                    message_id=result.get("message_id") or "",
                    lang=i18n.resolve_lang(data),
                )
        except Exception:
            pass
    return ok(result)


@app.route("/api/snap/search", methods=["POST"])
def api_snap_search():
    """學生確認後的題目 → 題庫原題／候選題／相似題。"""
    data = request.get_json(silent=True) or {}
    try:
        result = snap_service.search(data.get("question"), data.get("options"))
    except snap_service.SnapError as exc:
        return jsonify({"ok": False, "error": exc.message, "code": exc.code}), exc.http_status
    return ok(result)


# ---------------------------------------------------------------- AI 對話（RAG）
# /api/chat 已搬到 文字聊天/routes.py，並在 app 初始化時註冊 Blueprint。


# ---------------------------------------------------------------- 學生端 AI 學習記錄
@app.route("/api/learning-records", methods=["GET"])
def api_learning_records():
    """目前學生的 AI 學習記錄；列表 + 統計一次回傳。

    只讀取目前 session／示範學生的資料；不會把其他學生的記錄混進來。
    """
    # 不接受任意 user_id 參數，避免讀取其他學生的記錄；
    # 有登入學生 session 時就用本人，否則使用示範學生。
    uid = resolve_user_id({}, "student")
    kind = (request.args.get("kind") or "all").strip()
    if kind not in ("all", "chat", "image", "document", "photo"):
        kind = "all"
    query = (request.args.get("q") or "").strip()[:100]
    try:
        limit = int(request.args.get("limit") or 50)
    except ValueError:
        limit = 50
    try:
        offset = int(request.args.get("offset") or 0)
    except ValueError:
        offset = 0
    limit = max(1, min(limit, 100))
    offset = max(0, offset)
    records = db.list_ai_records(uid, limit=limit, offset=offset, kind=kind, query=query)
    total = db.count_ai_records(uid, kind=kind, query=query)
    return ok({
        "records": records,
        "stats": db.ai_learning_stats(uid),
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(records) < total,
    })


# ---------------------------------------------------------------- 教材學習（開源題庫）
@app.route("/api/textbook/catalog", methods=["GET"])
def api_textbook_catalog():
    return ok(textbook.list_catalog())


@app.route("/api/textbook/outline", methods=["GET"])
def api_textbook_outline():
    subject = request.args.get("subject", "")
    tbook = request.args.get("textbook", "")
    data = textbook.get_outline(subject, tbook)
    if data is None:
        return err("Textbook not found.")
    return ok(data)


@app.route("/api/textbook/quiz", methods=["GET"])
def api_textbook_quiz():
    subject = request.args.get("subject", "")
    tbook = request.args.get("textbook", "")
    try:
        unit = int(request.args.get("unit", "1") or 1)
    except ValueError:
        unit = 1
    data = textbook.get_quiz(subject, tbook, unit)
    if data is None:
        return err("Quiz not found for this unit.")
    return ok(data)


# ---------------------------------------------------------------- 課文與故事
@app.route("/api/textbook/books", methods=["GET"])
def api_textbook_books():
    """年級優先瀏覽用的完整書單。"""
    return ok(textbook.list_books())


@app.route("/api/textbook/passages", methods=["GET"])
def api_textbook_passages():
    """某本書的課文；每篇附上課本原頁，每句附上預錄語音（沒有則留空）。"""
    bid = request.args.get("book", "")
    if not textbook._safe_id(bid):
        return err("Invalid textbook ID.")
    passages = textbook.get_passages(bid)
    for p in passages:
        p["page_url"] = textbook.page_url(bid, p.get("page_hint"))
        p["audio"] = [textbook.audio_url(s) for s in (p.get("sentences") or [])]
    return ok({"book_id": bid, "passages": passages})


@app.route("/api/textbook/stories", methods=["GET"])
def api_textbook_stories():
    """某本書的課外故事；每則附上插圖與逐句語音（未下載素材時為空）。"""
    bid = request.args.get("book", "")
    if not textbook._safe_id(bid):
        return err("Invalid textbook ID.")
    stories = textbook.get_stories(bid)
    for s in stories:
        s["image_url"] = textbook.story_image_url(bid, s.get("id", ""))
        s["audio"] = [textbook.audio_url(t) for t in (s.get("sentences") or [])]
    return ok({"book_id": bid, "stories": stories})


# ---------------------------------------------------------------- 知識點（初中／高中瀏覽）
@app.route("/api/knowledge/bands", methods=["GET"])
def api_knowledge_bands():
    """初中／高中知識點瀏覽：回傳各學段與科目。"""
    return ok(knowledge.list_bands())


@app.route("/api/knowledge/points", methods=["GET"])
def api_knowledge_points():
    """某學段＋科目的知識點（含迷思概念、學習目標）。"""
    band = request.args.get("band", "")
    subject = request.args.get("subject", "")
    if not band or not subject:
        return err("Please specify a band and subject.")
    return ok({"band": band, "subject": subject, "points": knowledge.list_points(band, subject)})


# ---------------------------------------------------------------- 教材靜態素材
@app.route("/media/pages/<book_id>/<path:filename>")
def media_pages(book_id, filename):
    """課本原頁掃描圖（textbook-pages/<book_id>/p<頁碼>.jpg）。"""
    if not textbook._safe_id(book_id):
        return err("路徑不正確。", 404)
    return send_from_directory(os.path.join(config.TEXTBOOK_PAGES_DIR, book_id), filename)


@app.route("/media/story-images/<book_id>/<path:filename>")
def media_story_images(book_id, filename):
    """課外故事插圖（story-images/<book_id>/...）。"""
    if not textbook._safe_id(book_id):
        return err("路徑不正確。", 404)
    return send_from_directory(os.path.join(config.STORY_IMAGES_DIR, book_id), filename)


@app.route("/media/audio/<bucket>/<path:filename>")
def media_audio(bucket, filename):
    """預錄語音（audio/<sha1前2碼>/<sha1>.opus）。"""
    if not re.fullmatch(r"[0-9a-f]{2}", bucket or "") or not re.fullmatch(r"[0-9a-f]{40}\.opus", filename or ""):
        return err("路徑不正確。", 404)
    return send_from_directory(os.path.join(config.AUDIO_DIR, bucket), filename)


if __name__ == "__main__":
    print("均穚 AI 已啟動：http://%s:%d" % (config.HOST, config.PORT))
    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG)
