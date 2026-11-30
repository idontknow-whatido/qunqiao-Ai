"""第二階段：FlagEmbedding 題庫向量索引與語意檢索。

設計：
  - 需要安裝 FlagEmbedding；未安裝或 EMBEDDING_ENABLED=0 時，所有函式安全地回傳空結果，
    第一階段（關鍵字／嚴格比對）仍照常運作。
  - 向量存在 knowledge.db 的 question_vectors 表（question_id 為主鍵），
    題目新增／修改／刪除時由 app.py 呼叫 index_question / remove_question 同步更新。
  - 相似題只用於「沒有原題」時的延伸練習；是否為原題永遠由 matcher.py 嚴格判定。
"""
import importlib.util
import sqlite3
import threading
import time

import config

from . import normalize

_MODEL = None
_MODEL_ERROR = None
_LOCK = threading.Lock()
_VEC_CACHE = {"at": 0.0, "rows": []}
_VEC_TTL = 30.0


class EmbeddingError(RuntimeError):
    pass


def installed():
    return bool(importlib.util.find_spec("FlagEmbedding"))


def enabled():
    return bool(config.EMBEDDING_ENABLED)


def status():
    return {
        "enabled": enabled(),
        "installed": installed(),
        "ready": _MODEL is not None,
        "model": config.EMBEDDING_MODEL,
        "error": _MODEL_ERROR,
        "indexed": _indexed_count(),
    }


def _conn():
    conn = sqlite3.connect(config.DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def ensure_table():
    conn = _conn()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS question_vectors (
            question_id INTEGER PRIMARY KEY,
            model       TEXT NOT NULL,
            dim         INTEGER NOT NULL,
            vector      BLOB NOT NULL,
            text_hash   TEXT,
            updated_at  TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()


def _indexed_count():
    try:
        ensure_table()
        conn = _conn()
        n = conn.execute(
            "SELECT COUNT(*) FROM question_vectors WHERE model=?", (config.EMBEDDING_MODEL,)
        ).fetchone()[0]
        conn.close()
        return int(n)
    except Exception:
        return 0


def _model():
    global _MODEL, _MODEL_ERROR
    if _MODEL is not None:
        return _MODEL
    if not enabled():
        raise EmbeddingError("EMBEDDING_ENABLED=0")
    if not installed():
        raise EmbeddingError("FlagEmbedding is not installed")
    with _LOCK:
        if _MODEL is not None:
            return _MODEL
        try:
            from FlagEmbedding import FlagModel

            kwargs = {
                "query_instruction_for_retrieval": "為這個題目找出語意相近的題目：",
                "use_fp16": False,
                "normalize_embeddings": True,
                "pooling_method": "cls",
            }
            if config.EMBEDDING_DEVICE:
                kwargs["devices"] = config.EMBEDDING_DEVICE
            _MODEL = FlagModel(config.EMBEDDING_MODEL, **kwargs)
            _MODEL_ERROR = None
        except Exception as exc:
            _MODEL_ERROR = "%s: %s" % (type(exc).__name__, exc)
            raise EmbeddingError(_MODEL_ERROR)
    return _MODEL


def _text_for(row):
    """索引與查詢用同一種文字：LaTeX 轉純文字 + 正規化前的可讀題幹。"""
    display = normalize.clean_display(row.get("question") or "")
    stem, options = normalize.parse_options(display)
    text = stem
    if options:
        text += "\n" + "\n".join("%s. %s" % (o["label"], o["text"]) for o in options)
    return text.strip() or display


def _encode_docs(texts):
    model = _model()
    try:
        vecs = model.encode_corpus(texts, batch_size=config.EMBEDDING_BATCH_SIZE)
    except Exception:
        vecs = model.encode(texts, batch_size=config.EMBEDDING_BATCH_SIZE)
    return vecs


def _encode_query(text):
    model = _model()
    try:
        vec = model.encode_queries([text])
    except Exception:
        vec = model.encode([text])
    return vec[0]


def _to_blob(vec):
    import numpy as np
    arr = np.asarray(vec, dtype="float32")
    return arr.tobytes(), int(arr.shape[0])


def _from_blob(blob, dim):
    import numpy as np
    return np.frombuffer(blob, dtype="float32", count=dim)


def index_question(question_id):
    """題目新增／修改後同步更新向量；未啟用時 no-op。"""
    if not enabled():
        return False
    try:
        import db
        row = db.get_question(int(question_id))
        if not row:
            return False
        ensure_table()
        text = _text_for(row)
        vec, dim = _to_blob(_encode_docs([text])[0])
        conn = _conn()
        conn.execute(
            "INSERT INTO question_vectors (question_id, model, dim, vector, text_hash, updated_at) "
            "VALUES (?,?,?,?,?,?) "
            "ON CONFLICT(question_id) DO UPDATE SET model=excluded.model, dim=excluded.dim, "
            "vector=excluded.vector, text_hash=excluded.text_hash, updated_at=excluded.updated_at",
            (int(question_id), config.EMBEDDING_MODEL, dim, vec,
             str(hash(text)), time.strftime("%Y-%m-%dT%H:%M:%S")),
        )
        conn.commit()
        conn.close()
        _VEC_CACHE["at"] = 0.0
        return True
    except Exception:
        return False


def remove_question(question_id):
    if not enabled():
        return False
    try:
        ensure_table()
        conn = _conn()
        conn.execute("DELETE FROM question_vectors WHERE question_id=?", (int(question_id),))
        conn.commit()
        conn.close()
        _VEC_CACHE["at"] = 0.0
        return True
    except Exception:
        return False


def build_index(question_ids=None, force=False):
    """建立／重建索引。回傳寫入筆數。"""
    if not enabled():
        raise EmbeddingError("EMBEDDING_ENABLED=0")
    import db
    ensure_table()
    rows = db.list_questions(limit=100000)
    if question_ids:
        wanted = {int(q) for q in question_ids}
        rows = [r for r in rows if int(r["id"]) in wanted]
    if not rows:
        return 0

    if force:
        conn = _conn()
        conn.execute("DELETE FROM question_vectors WHERE model=?", (config.EMBEDDING_MODEL,))
        conn.commit()
        conn.close()

    total = 0
    conn = _conn()
    for start in range(0, len(rows), config.EMBEDDING_BATCH_SIZE):
        batch = rows[start:start + config.EMBEDDING_BATCH_SIZE]
        texts = [_text_for(r) for r in batch]
        vecs = _encode_docs(texts)
        for row, vec, text in zip(batch, vecs, texts):
            blob, dim = _to_blob(vec)
            conn.execute(
                "INSERT INTO question_vectors (question_id, model, dim, vector, text_hash, updated_at) "
                "VALUES (?,?,?,?,?,?) "
                "ON CONFLICT(question_id) DO UPDATE SET model=excluded.model, dim=excluded.dim, "
                "vector=excluded.vector, text_hash=excluded.text_hash, updated_at=excluded.updated_at",
                (int(row["id"]), config.EMBEDDING_MODEL, dim, blob,
                 str(hash(text)), time.strftime("%Y-%m-%dT%H:%M:%S")),
            )
            total += 1
        conn.commit()
    conn.close()
    _VEC_CACHE["at"] = 0.0
    return total


def _vectors():
    now = time.time()
    if _VEC_CACHE["rows"] and now - _VEC_CACHE["at"] < _VEC_TTL:
        return _VEC_CACHE["rows"]
    ensure_table()
    conn = _conn()
    rows = conn.execute(
        "SELECT question_id, dim, vector FROM question_vectors WHERE model=?",
        (config.EMBEDDING_MODEL,),
    ).fetchall()
    conn.close()
    out = [(int(r["question_id"]), _from_blob(r["vector"], int(r["dim"]))) for r in rows]
    _VEC_CACHE["rows"] = out
    _VEC_CACHE["at"] = time.time()
    return out


def search(query, limit=None, min_score=None):
    """回傳 [{question_id, score, ...題目資料}]；未啟用／無索引時回傳 []。"""
    if not enabled() or not installed():
        return []
    limit = int(limit or config.EMBEDDING_TOP_K)
    min_score = config.EMBEDDING_MIN_SCORE if min_score is None else float(min_score)
    try:
        import numpy as np
        import db
        qv = _encode_query((query or "").strip())
        rows = _vectors()
        scored = []
        for qid, vec in rows:
            if vec.shape != qv.shape:
                continue
            score = float(np.dot(qv, vec))
            if score >= min_score:
                scored.append((score, qid))
        scored.sort(key=lambda x: -x[0])
        out = []
        for score, qid in scored[:limit]:
            q = db.get_question(qid)
            if not q:
                continue
            out.append({
                "id": qid,
                "score": round(score, 4),
                "subject": q.get("subject") or "",
                "grade": q.get("grade") or "",
                "question": normalize.clean_display(q.get("question") or ""),
                "answer": q.get("answer") or "",
                "explanation": q.get("explanation") or "",
            })
        return out
    except Exception:
        return []
