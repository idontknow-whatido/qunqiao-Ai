"""均穚 AI 平台的資料庫存取層（SQLite）。

跟 kb.py 的分工：
  - kb.py  只管「題庫」這一件事，是 AI 檢索用的舊介面，保留不動。
  - db.py  管整個平台的表（users / questions / student_answers /
           learning_progress / generated_materials / chat_history /
           ai_learning_records），
           是學生端閉環與教師端功能的資料來源。

為什麼用 SQLite：
  整個資料庫就是一個 .db 檔，不用裝資料庫伺服器，比賽現場複製檔案即可搬移。
  SQL 語法與 PostgreSQL 幾乎相同，日後若要換成 PostgreSQL，
  只要把 _conn() 換成 psycopg 的連線即可，其餘函式不用改。

建立資料庫：
  python scripts/init_db.py
"""
import datetime
import hashlib
import json
import os
import re
import secrets
import sqlite3

import config

SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")


# ------------------------------------------------------------------
# 連線
# ------------------------------------------------------------------
def _conn():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row      # 讓查詢結果可以用 row["欄位名"] 取值
    conn.execute("PRAGMA foreign_keys = ON")   # SQLite 預設不檢查外鍵，要手動開
    return conn


def _now():
    return datetime.datetime.now().isoformat(timespec="seconds")


def init_db():
    """執行 schema.sql 建出所有表（IF NOT EXISTS，重複執行不會壞）。"""
    conn = _conn()
    with open(SCHEMA_PATH, encoding="utf-8") as fp:
        conn.executescript(fp.read())
    conn.commit()
    conn.close()


def _columns(conn, table):
    return {r["name"] for r in conn.execute("PRAGMA table_info(%s)" % table).fetchall()}


def _table_exists(conn, table):
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def migrate_from_problems():
    """把舊的 problems 表資料搬進新的 questions 表（只搬一次，不會重複）。

    舊表保留不刪，萬一有問題還能回頭查。
    """
    conn = _conn()
    if not _table_exists(conn, "problems"):
        conn.close()
        return 0
    old_cols = _columns(conn, "problems")
    new_cols = _columns(conn, "questions")
    shared = [c for c in ("subject", "grade", "type", "difficulty", "question",
                          "answer", "explanation", "tags", "source", "created_at")
              if c in old_cols and c in new_cols]
    if "question" not in shared:
        conn.close()
        return 0

    # 用 question 全文比對，已在 questions 裡的不再插入
    existing = {r["question"] for r in conn.execute("SELECT question FROM questions").fetchall()}
    rows = conn.execute("SELECT * FROM problems").fetchall()
    moved = 0
    for r in rows:
        if r["question"] in existing:
            continue
        cols = ",".join(shared)
        marks = ",".join("?" * len(shared))
        conn.execute(
            "INSERT INTO questions (%s) VALUES (%s)" % (cols, marks),
            tuple(r[c] for c in shared),
        )
        existing.add(r["question"])
        moved += 1
    conn.commit()
    conn.close()
    backfill_knowledge_points()
    return moved


def backfill_knowledge_points():
    """把 questions 裡沒有知識點的題目，用第一個標籤補上。

    舊 problems 表沒有 knowledge_point 欄位，若不放回來，
    學習進度與弱點分析會全部落在「未分類」，等於白做。
    """
    conn = _conn()
    rows = conn.execute(
        "SELECT id, tags FROM questions "
        "WHERE (knowledge_point IS NULL OR knowledge_point = '') AND tags IS NOT NULL AND tags != ''"
    ).fetchall()
    n = 0
    for r in rows:
        kp = r["tags"].split(",")[0].strip()
        if kp:
            conn.execute("UPDATE questions SET knowledge_point=? WHERE id=?", (kp, r["id"]))
            n += 1
    conn.commit()
    conn.close()
    return n


# ------------------------------------------------------------------
# 1. users
# ------------------------------------------------------------------
def create_user(username, password_hash, role="student", display_name="",
                grade="", school="", language="繁體中文"):
    conn = _conn()
    cur = conn.execute(
        "INSERT INTO users (username, password_hash, display_name, role, grade, school, language, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (username, password_hash, display_name or username, role, grade, school, language, _now()),
    )
    conn.commit()
    uid = cur.lastrowid
    conn.close()
    return uid


def get_user_by_username(username):
    conn = _conn()
    row = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    conn.close()
    return dict(row) if row else None


def get_user(uid):
    conn = _conn()
    row = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def hash_password(password):
    """把密碼做 PBKDF2-HMAC-SHA256 加鹽雜湊（不回存明碼）。

    存成「pbkdf2$迭代次數$鹽hex$雜湊hex」的自描述格式，
    日後提高迭代次數時，舊密碼仍可被 verify_user 正確驗證。
    """
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", (password or "").encode("utf-8"), salt, 200000)
    return "pbkdf2$200000$%s$%s" % (salt.hex(), dk.hex())


def verify_user(username, password):
    """驗證帳號密碼。回傳 user dict（驗證通過）或 None（失敗）。

    相容兩種雜湊格式：
      - 新格式「pbkdf2$…」（hash_password 產生）
      - 舊示範帳號「sha256(password + username)」（ensure_default_users 早期版本）
    """
    u = get_user_by_username(username)
    if not u:
        return None
    stored = u.get("password_hash") or ""
    pw = password or ""

    if stored.startswith("pbkdf2$"):
        try:
            _, iterations, salt_hex, hash_hex = stored.split("$")
            dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"),
                                     bytes.fromhex(salt_hex), int(iterations))
            if dk.hex() == hash_hex:
                return u
        except Exception:
            return None
        return None

    # 舊格式：sha256(password + username)，僅為相容早期示範帳號。
    if hashlib.sha256((pw + username).encode("utf-8")).hexdigest() == stored:
        return u
    return None


def touch_login(uid):
    conn = _conn()
    conn.execute("UPDATE users SET last_login=? WHERE id=?", (_now(), uid))
    conn.commit()
    conn.close()


def _usable_demo_password(password):
    value = (password or "").strip()
    if not value:
        return False
    if value.lower().startswith("your_") or "changeme" in value.lower():
        return False
    return len(value) >= 4


def _set_user_password(uid, password_hash):
    conn = _conn()
    conn.execute("UPDATE users SET password_hash=? WHERE id=?", (password_hash, uid))
    conn.commit()
    conn.close()


def ensure_default_users():
    """比賽展示用：沒有帳號時自動建一個學生、一個教師。

    密碼由 .env 的 DEMO_STUDENT_PASSWORD／DEMO_TEACHER_PASSWORD 提供，
    程式碼不保留預設密碼；未設定或仍是範例佔位符時不建立對應帳號。
    若舊示範帳號仍是早期未加鹽 SHA-256，且目前設定密碼可驗證，會就地升級為 PBKDF2。
    """
    made = []
    for username, role, name, password in (
        ("student", "student", "示範學生", config.DEMO_STUDENT_PASSWORD),
        ("teacher", "teacher", "示範教師", config.DEMO_TEACHER_PASSWORD),
    ):
        if not _usable_demo_password(password):
            continue
        existing = get_user_by_username(username)
        if existing:
            stored = existing.get("password_hash") or ""
            if not stored.startswith("pbkdf2$") and verify_user(username, password):
                _set_user_password(existing["id"], hash_password(password))
            continue
        create_user(username, hash_password(password), role=role, display_name=name)
        made.append(username)
    return made


# ------------------------------------------------------------------
# 2. questions（題庫 CRUD）
# ------------------------------------------------------------------
def add_question(subject, question, answer="", explanation="", grade="", qtype="",
                 difficulty="", knowledge_point="", tags="", source="manual", created_by=None):
    conn = _conn()
    cur = conn.execute(
        "INSERT INTO questions (subject, grade, type, difficulty, question, answer, explanation, "
        "knowledge_point, tags, source, created_by, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (subject, grade, qtype, difficulty, question, answer, explanation,
         knowledge_point, tags, source, created_by, _now()),
    )
    conn.commit()
    qid = cur.lastrowid
    conn.close()
    return qid


def update_question(qid, subject, question, answer="", explanation="", grade="",
                    qtype="", difficulty="", knowledge_point="", tags=""):
    conn = _conn()
    conn.execute(
        "UPDATE questions SET subject=?, grade=?, type=?, difficulty=?, question=?, answer=?, "
        "explanation=?, knowledge_point=?, tags=? WHERE id=?",
        (subject, grade, qtype, difficulty, question, answer, explanation,
         knowledge_point, tags, qid),
    )
    conn.commit()
    conn.close()


def delete_question(qid):
    conn = _conn()
    conn.execute("DELETE FROM questions WHERE id=?", (qid,))
    conn.commit()
    conn.close()


def get_question(qid):
    conn = _conn()
    row = conn.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def list_questions(subject=None, limit=200):
    conn = _conn()
    if subject and subject != "all":
        rows = conn.execute(
            "SELECT * FROM questions WHERE subject=? ORDER BY id DESC LIMIT ?", (subject, limit)
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM questions ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_questions():
    conn = _conn()
    n = conn.execute("SELECT COUNT(*) AS c FROM questions").fetchone()["c"]
    conn.close()
    return n


def search_questions(query, subject=None, limit=30):
    """關鍵字搜尋（跟 kb.search_problems 一樣的彈性比對，但查的是新表 questions）。

    把查詢以空白拆成多個詞，任一詞命中題目／標籤／答案即回傳。
    """
    query = (query or "").strip()
    if not query:
        return list_questions(subject, limit)

    terms = [t for t in re.split(r"\s+", query) if t] or [query]
    clauses = []
    params = []
    for t in terms:
        like = "%" + t + "%"
        clauses.append("(question LIKE ? OR tags LIKE ? OR answer LIKE ?)")
        params += [like, like, like]

    sql = "SELECT * FROM questions WHERE " + " OR ".join(clauses)
    if subject and subject != "all":
        sql += " AND subject = ?"
        params.append(subject)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    conn = _conn()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def question_stats():
    """題庫統計（給教師端題庫管理頁的統計 chips）。"""
    conn = _conn()
    rows = conn.execute("SELECT subject, COUNT(*) AS c FROM questions GROUP BY subject ORDER BY c DESC").fetchall()
    conn.close()
    return {"total": count_questions(),
            "by_subject": [{"subject": r["subject"], "count": r["c"]} for r in rows]}


# ------------------------------------------------------------------
# 3. student_answers
# ------------------------------------------------------------------
def record_answer(user_id, question_id, student_answer, is_correct,
                  score=None, ai_feedback="", error_analysis=None,
                  similar_questions=None, duration_sec=None):
    """寫入一次作答。similar_questions 傳 list 會自動轉 JSON 字串。"""
    if isinstance(similar_questions, (list, dict)):
        similar_questions = json.dumps(similar_questions, ensure_ascii=False)
    conn = _conn()
    cur = conn.execute(
        "INSERT INTO student_answers (user_id, question_id, student_answer, is_correct, score, "
        "ai_feedback, error_analysis, similar_questions, duration_sec, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (user_id, question_id, student_answer, 1 if is_correct else 0, score,
         ai_feedback, error_analysis, similar_questions, duration_sec, _now()),
    )
    conn.commit()
    aid = cur.lastrowid
    conn.close()
    return aid


# ------------------------------------------------------------------
# 4. learning_progress
# ------------------------------------------------------------------
def upsert_progress(user_id, subject, knowledge_point, is_correct):
    """作答後累加進度。SQLite 3.24+ 支援 ON CONFLICT（UPSERT）。

    這就是「一個學生 × 一個知識點只留一列」的實作方式：
    第一次 INSERT，之後每次 UPDATE 累加，mastery 永遠等於最新正確率。
    """
    kp = (knowledge_point or "").strip() or "未分類"
    conn = _conn()
    conn.execute(
        """
        INSERT INTO learning_progress
            (user_id, subject, knowledge_point, total_attempts, correct_attempts, mastery, last_practiced_at)
        VALUES (?, ?, ?, 1, ?, ?, ?)
        ON CONFLICT(user_id, subject, knowledge_point) DO UPDATE SET
            total_attempts   = total_attempts + 1,
            correct_attempts = correct_attempts + excluded.correct_attempts,
            mastery          = CAST(correct_attempts + excluded.correct_attempts AS REAL)
                               / (total_attempts + 1),
            last_practiced_at = excluded.last_practiced_at
        """,
        (user_id, subject, kp, 1 if is_correct else 0, 1.0 if is_correct else 0.0, _now()),
    )
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# knowledge_points（知識點：課本 + K12 統一索引）
#   資料由 scripts/build_knowledge.py 產出 JSON，再經
#   scripts/migrate_knowledge.py 寫入本表；knowledge.py 讀取時用。
# ------------------------------------------------------------------
def load_knowledge_points():
    """讀取全部知識點，並把 aliases/misconceptions/objectives 從 JSON 字串轉回 list。"""
    conn = _conn()
    rows = conn.execute("SELECT * FROM knowledge_points").fetchall()
    conn.close()
    out = []
    for r in rows:
        d = dict(r)
        for key in ("aliases", "misconceptions", "objectives", "examples"):
            v = d.get(key)
            if isinstance(v, str):
                try:
                    d[key] = json.loads(v) or []
                except ValueError:
                    d[key] = []
            if not isinstance(d[key], list):
                d[key] = []
        out.append(d)
    return out


def load_knowledge_edges(limit=None):
    """讀取知識關聯圖（knowledge_edges）：source → target 的關係。

    新資料庫帶有知識圖譜，可用來把「命中的知識點」向外擴充相關概念，
    讓 AI 的回答更完整、更貼近課本脈絡。
    回傳 [{source_name, target_name, relation, subject}]。
    """
    conn = _conn()
    sql = "SELECT source_name, target_name, relation, subject FROM knowledge_edges"
    if limit:
        sql += " LIMIT ?"
        rows = conn.execute(sql, (limit,)).fetchall()
    else:
        rows = conn.execute(sql).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def bulk_load_knowledge(points):
    """整批寫入知識點（先清空再插入，冪等；來源是 build_knowledge.py 產出的索引）。"""
    conn = _conn()
    conn.execute("DELETE FROM knowledge_points")
    conn.executemany(
        "INSERT INTO knowledge_points (name, subject, subject_key, grade_band, aliases, summary, "
        "misconceptions, objectives, difficulty, kind, book_id, unit, source) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
        [
            (
                p.get("name") or "",
                p.get("subject") or "",
                p.get("subject_key") or "",
                p.get("grade_band") or "",
                json.dumps(p.get("aliases") or [], ensure_ascii=False),
                p.get("summary") or "",
                json.dumps(p.get("misconceptions") or [], ensure_ascii=False),
                json.dumps(p.get("objectives") or [], ensure_ascii=False),
                p.get("difficulty"),
                p.get("kind") or "",
                p.get("book_id") or "",
                str(p["unit"]) if p.get("unit") is not None else None,
                p.get("source") or "",
            )
            for p in points
        ],
    )
    conn.commit()
    n = conn.execute("SELECT COUNT(*) FROM knowledge_points").fetchone()[0]
    conn.close()
    return n


def knowledge_count():
    conn = _conn()
    n = conn.execute("SELECT COUNT(*) FROM knowledge_points").fetchone()[0]
    conn.close()
    return n


# ------------------------------------------------------------------
# 5. generated_materials
# ------------------------------------------------------------------
def save_material(user_id, material_type, subject="", grade="", topic="",
                  prompt="", content="", model="", tokens=None):
    conn = _conn()
    cur = conn.execute(
        "INSERT INTO generated_materials (user_id, material_type, subject, grade, topic, "
        "prompt, content, model, tokens, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (user_id, material_type, subject, grade, topic, prompt, content, model, tokens, _now()),
    )
    conn.commit()
    mid = cur.lastrowid
    conn.close()
    return mid


def list_materials(user_id=None, limit=50):
    conn = _conn()
    if user_id:
        rows = conn.execute(
            "SELECT * FROM generated_materials WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM generated_materials ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_material(mid):
    conn = _conn()
    row = conn.execute("SELECT * FROM generated_materials WHERE id=?", (mid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def delete_material(mid):
    conn = _conn()
    conn.execute("DELETE FROM generated_materials WHERE id=?", (mid,))
    conn.commit()
    conn.close()


# ------------------------------------------------------------------
# 6. chat_history
# ------------------------------------------------------------------
def save_chat(user_id, session_id, role, content, image_path=None, sources=None, lang=""):
    if isinstance(sources, (list, dict)):
        sources = json.dumps(sources, ensure_ascii=False)
    conn = _conn()
    cur = conn.execute(
        "INSERT INTO chat_history (user_id, session_id, role, content, image_path, sources, lang, created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (user_id, session_id, role, content, image_path, sources, lang, _now()),
    )
    conn.commit()
    cid = cur.lastrowid
    conn.close()
    return cid


def get_chat_history(session_id, limit=50):
    conn = _conn()
    rows = conn.execute(
        "SELECT * FROM chat_history WHERE session_id=? ORDER BY id ASC LIMIT ?",
        (session_id, limit),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_sessions(user_id, limit=20):
    """列出這位學生的對話場次（每場取最後一句當標題）。"""
    conn = _conn()
    rows = conn.execute(
        "SELECT session_id, MAX(id) AS last_id FROM chat_history WHERE user_id=? "
        "GROUP BY session_id ORDER BY last_id DESC LIMIT ?",
        (user_id, limit),
    ).fetchall()
    sessions = []
    for r in rows:
        last = conn.execute("SELECT content, created_at FROM chat_history WHERE id=?", (r["last_id"],)).fetchone()
        first = conn.execute(
            "SELECT content FROM chat_history WHERE session_id=? AND role='user' ORDER BY id ASC LIMIT 1",
            (r["session_id"],),
        ).fetchone()
        sessions.append({
            "session_id": r["session_id"],
            "title": (first["content"][:30] if first else "對話"),
            "preview": (last["content"][:60] if last else ""),
            "created_at": last["created_at"] if last else "",
        })
    conn.close()
    return sessions


# ------------------------------------------------------------------
# 7. ai_learning_records：學生端 AI 學習記錄
# ------------------------------------------------------------------
def save_ai_record(user_id, session_id, kind, question, answer,
                   source="", message_id="", lang=""):
    """保存一則學生與 AI 的問答；失敗時由呼叫端忽略，不影響聊天。"""
    if not user_id:
        return None
    question = (question or "").strip()
    answer = (answer or "").strip()
    if not question and not answer:
        return None
    kind = (kind or "chat").strip()[:24] or "chat"
    source = (source or "").strip()[:32]
    session_id = (session_id or "").strip()[:80]
    message_id = (message_id or "").strip()[:80]
    lang = (lang or "").strip()[:24]
    conn = _conn()
    cur = conn.execute(
        "INSERT INTO ai_learning_records "
        "(user_id, session_id, kind, question, answer, source, message_id, lang, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (int(user_id), session_id, kind, question[:4000], answer[:20000],
         source, message_id, lang, _now()),
    )
    conn.commit()
    rid = cur.lastrowid
    conn.close()
    return rid


def list_ai_records(user_id, limit=50, offset=0, kind=None, query=None):
    """列出某位學生的 AI 學習記錄（新到舊）。"""
    if not user_id:
        return []
    clauses = ["user_id=?"]
    params = [int(user_id)]
    if kind and kind != "all":
        clauses.append("kind=?")
        params.append(kind)
    if query:
        like = "%" + query.strip() + "%"
        clauses.append("(question LIKE ? OR answer LIKE ?)")
        params.extend([like, like])
    limit = max(1, min(int(limit or 50), 100))
    offset = max(0, int(offset or 0))
    params.extend([limit, offset])
    conn = _conn()
    rows = conn.execute(
        "SELECT id, user_id, session_id, kind, question, answer, source, "
        "message_id, lang, created_at FROM ai_learning_records "
        "WHERE " + " AND ".join(clauses) + " ORDER BY id DESC LIMIT ? OFFSET ?",
        params,
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_ai_records(user_id, kind=None, query=None):
    if not user_id:
        return 0
    clauses = ["user_id=?"]
    params = [int(user_id)]
    if kind and kind != "all":
        clauses.append("kind=?")
        params.append(kind)
    if query:
        like = "%" + query.strip() + "%"
        clauses.append("(question LIKE ? OR answer LIKE ?)")
        params.extend([like, like])
    conn = _conn()
    row = conn.execute(
        "SELECT COUNT(*) AS c FROM ai_learning_records WHERE " + " AND ".join(clauses),
        params,
    ).fetchone()
    conn.close()
    return int(row["c"] if row else 0)


def ai_learning_stats(user_id):
    """學生 AI 學習的總量、本週、活躍天數、連續天數與來源分佈。"""
    empty = {
        "total": 0, "today": 0, "week": 0, "active_days": 0,
        "streak": 0, "last_at": "", "by_kind": [], "by_source": [],
        "recent_days": [],
    }
    if not user_id:
        return empty
    conn = _conn()
    today = datetime.date.today()
    today_s = today.isoformat()
    week_start = (today - datetime.timedelta(days=6)).isoformat()
    row = conn.execute(
        "SELECT COUNT(*) AS total, "
        "COALESCE(SUM(CASE WHEN date(created_at)=? THEN 1 ELSE 0 END),0) AS today, "
        "COALESCE(SUM(CASE WHEN date(created_at)>=? THEN 1 ELSE 0 END),0) AS week, "
        "COUNT(DISTINCT date(created_at)) AS active_days, "
        "MIN(created_at) AS first_at, MAX(created_at) AS last_at "
        "FROM ai_learning_records WHERE user_id=?",
        (today_s, week_start, int(user_id)),
    ).fetchone()
    by_kind = [
        {"kind": r["kind"], "count": r["c"]}
        for r in conn.execute(
            "SELECT kind, COUNT(*) AS c FROM ai_learning_records "
            "WHERE user_id=? GROUP BY kind ORDER BY c DESC",
            (int(user_id),),
        ).fetchall()
    ]
    by_source = [
        {"source": r["source"] or "unknown", "count": r["c"]}
        for r in conn.execute(
            "SELECT source, COUNT(*) AS c FROM ai_learning_records "
            "WHERE user_id=? GROUP BY source ORDER BY c DESC",
            (int(user_id),),
        ).fetchall()
    ]
    dates = {
        r["d"] for r in conn.execute(
            "SELECT DISTINCT date(created_at) AS d FROM ai_learning_records "
            "WHERE user_id=? AND date(created_at) IS NOT NULL",
            (int(user_id),),
        ).fetchall()
    }
    daily = {
        r["d"]: r["c"] for r in conn.execute(
            "SELECT date(created_at) AS d, COUNT(*) AS c FROM ai_learning_records "
            "WHERE user_id=? AND date(created_at)>=? GROUP BY date(created_at)",
            (int(user_id), week_start),
        ).fetchall()
    }
    conn.close()

    # 連續學習天數：從今天（或昨天）往前數連續有記錄的日期。
    streak = 0
    cursor = today if today_s in dates else (today - datetime.timedelta(days=1))
    while cursor.isoformat() in dates:
        streak += 1
        cursor -= datetime.timedelta(days=1)

    recent_days = []
    for offset in range(6, -1, -1):
        day = (today - datetime.timedelta(days=offset)).isoformat()
        recent_days.append({"date": day, "count": int(daily.get(day, 0))})

    return {
        "total": int(row["total"] or 0),
        "today": int(row["today"] or 0),
        "week": int(row["week"] or 0),
        "active_days": int(row["active_days"] or 0),
        "streak": streak,
        "last_at": row["last_at"] or "",
        "by_kind": by_kind,
        "by_source": by_source,
        "recent_days": recent_days,
    }


def delete_ai_record(record_id, user_id=None):
    """刪除一則記錄（主要供測試清理；API 可日後加上）。"""
    conn = _conn()
    if user_id is None:
        conn.execute("DELETE FROM ai_learning_records WHERE id=?", (int(record_id),))
    else:
        conn.execute(
            "DELETE FROM ai_learning_records WHERE id=? AND user_id=?",
            (int(record_id), int(user_id)),
        )
    conn.commit()
    conn.close()


def stats():
    """給首頁／評審看的整體統計。"""
    conn = _conn()
    def one(sql):
        return conn.execute(sql).fetchone()[0]
    out = {
        "users": one("SELECT COUNT(*) FROM users"),
        "students": one("SELECT COUNT(*) FROM users WHERE role='student'"),
        "questions": one("SELECT COUNT(*) FROM questions"),
        "answers": one("SELECT COUNT(*) FROM student_answers"),
        "correct": one("SELECT COALESCE(SUM(is_correct),0) FROM student_answers"),
        "materials": one("SELECT COUNT(*) FROM generated_materials"),
        "chats": one("SELECT COUNT(*) FROM chat_history"),
    }
    conn.close()
    out["accuracy"] = round(out["correct"] / out["answers"], 4) if out["answers"] else 0.0
    return out


def has_any():
    return count_questions() > 0
