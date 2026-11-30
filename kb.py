"""知識庫（SQLite）。這是「本地資料」存放處，AI 助手會優先在此搜尋。

日後增加資料的三種方式：
  1. 編輯 seed_data.py 的 PROBLEMS 清單（重新啟動自動補入、不重複）；
  2. 教師端「新增題目／加入題庫」表單；
  3. 直接用任何 SQLite 工具編輯 knowledge.db。
"""
import datetime
import re
import sqlite3

import config


def _conn():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = _conn()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS problems (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            subject     TEXT NOT NULL,
            grade       TEXT,
            type        TEXT,
            difficulty  TEXT,
            question    TEXT NOT NULL,
            answer      TEXT,
            explanation TEXT,
            tags        TEXT,
            source      TEXT DEFAULT 'manual',
            created_at  TEXT
        )
        """
    )
    conn.commit()
    conn.close()


def add_problem(subject, question, answer="", explanation="", grade="", ptype="", difficulty="", tags="", source="manual"):
    conn = _conn()
    cur = conn.execute(
        "INSERT INTO problems (subject, grade, type, difficulty, question, answer, explanation, tags, source, created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?)",
        (subject, grade, ptype, difficulty, question, answer, explanation, tags, source,
         datetime.datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    pid = cur.lastrowid
    conn.close()
    return pid


def update_problem(pid, subject, question, answer="", explanation="", grade="", ptype="", difficulty="", tags=""):
    conn = _conn()
    conn.execute(
        "UPDATE problems SET subject=?, grade=?, type=?, difficulty=?, question=?, answer=?, explanation=?, tags=? WHERE id=?",
        (subject, grade, ptype, difficulty, question, answer, explanation, tags, pid),
    )
    conn.commit()
    conn.close()


def delete_problem(pid):
    conn = _conn()
    conn.execute("DELETE FROM problems WHERE id=?", (pid,))
    conn.commit()
    conn.close()


def get_problem(pid):
    conn = _conn()
    row = conn.execute("SELECT * FROM problems WHERE id = ?", (pid,)).fetchone()
    conn.close()
    return dict(row) if row else None


def search_problems(query, subject=None, limit=30):
    """關鍵字搜尋：把查詢以空白拆成多個詞，任一詞命中即回傳（彈性較高）。"""
    query = (query or "").strip()
    if not query:
        return list_problems(subject, limit)

    terms = [t for t in re.split(r"\s+", query) if t] or [query]
    clauses = []
    params = []
    for t in terms:
        like = "%" + t + "%"
        clauses.append("(question LIKE ? OR tags LIKE ? OR answer LIKE ?)")
        params += [like, like, like]

    sql = "SELECT * FROM problems WHERE " + " OR ".join(clauses)
    if subject and subject != "all":
        sql += " AND subject = ?"
        params.append(subject)
    sql += " ORDER BY id DESC LIMIT ?"
    params.append(limit)

    conn = _conn()
    rows = conn.execute(sql, params).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def list_problems(subject=None, limit=200):
    conn = _conn()
    if subject and subject != "all":
        rows = conn.execute("SELECT * FROM problems WHERE subject = ? ORDER BY id DESC LIMIT ?", (subject, limit)).fetchall()
    else:
        rows = conn.execute("SELECT * FROM problems ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def count_problems():
    conn = _conn()
    n = conn.execute("SELECT COUNT(*) AS c FROM problems").fetchone()["c"]
    conn.close()
    return n


def stats():
    conn = _conn()
    rows = conn.execute("SELECT subject, COUNT(*) AS c FROM problems GROUP BY subject ORDER BY c DESC").fetchall()
    conn.close()
    return {"total": count_problems(), "by_subject": [{"subject": r["subject"], "count": r["c"]} for r in rows]}


def has_any():
    return count_problems() > 0
