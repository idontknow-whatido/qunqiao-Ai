"""第一階段題庫比對：嚴格原題核對 + 關鍵字／模糊候選。

規格重點：
  - 只有「題幹與選項等關鍵內容一致」才算原題；
  - 數字、正負號、不等號、指數、選項不同 → 一律不算原題；
  - 多筆完全相符或選項無法核對 → 標記 ambiguous（未確認命中）；
  - 其餘 → not_found，但可回傳少量相近候選供學生自行判斷。
"""
import difflib
import threading
import time

import config
import db

from . import normalize

_CACHE = {"at": 0.0, "records": []}
_LOCK = threading.Lock()
_CACHE_TTL = 30.0


def invalidate():
    """題庫新增／修改／刪除後呼叫，讓下一輪搜尋重建索引。"""
    with _LOCK:
        _CACHE["at"] = 0.0
        _CACHE["records"] = []


def _bigrams(s):
    if not s:
        return set()
    if len(s) < 2:
        return {s}
    return {s[i:i + 2] for i in range(len(s) - 1)}


def _record(row):
    display = normalize.clean_display(row.get("question") or "")
    stem, options = normalize.parse_options(display)
    norm_stem = normalize.normalize_question(stem)
    if not norm_stem:
        return None
    opt_sig = normalize.option_signature(options)
    nums, comps = normalize.numeric_signature(
        stem + " " + " ".join(o.get("text") or "" for o in options)
    )
    return {
        "id": row.get("id"),
        "subject": row.get("subject") or "",
        "grade": row.get("grade") or "",
        "type": row.get("type") or "",
        "difficulty": row.get("difficulty") or "",
        "question": row.get("question") or "",
        "display": display,
        "stem": stem,
        "options": options,
        "answer": row.get("answer") or "",
        "explanation": row.get("explanation") or "",
        "knowledge_point": row.get("knowledge_point") or "",
        "tags": row.get("tags") or "",
        "norm_stem": norm_stem,
        "opt_sig": opt_sig,
        "signature": (nums, comps),
        "bg": _bigrams(norm_stem),
    }


def _records():
    now = time.time()
    if _CACHE["records"] and now - _CACHE["at"] < _CACHE_TTL:
        return _CACHE["records"]
    with _LOCK:
        if _CACHE["records"] and time.time() - _CACHE["at"] < _CACHE_TTL:
            return _CACHE["records"]
        rows = db.list_questions(limit=100000)
        records = []
        for row in rows:
            try:
                rec = _record(row)
            except Exception:
                rec = None
            if rec:
                records.append(rec)
        _CACHE["records"] = records
        _CACHE["at"] = time.time()
        return records


def _prepare(text, options=None):
    display = normalize.clean_display(text or "")
    stem, parsed = normalize.parse_options(display)
    if options:
        opts = []
        for o in options:
            if isinstance(o, dict):
                opts.append({"label": o.get("label") or "", "text": o.get("text") or ""})
            else:
                opts.append({"label": "", "text": str(o)})
    else:
        opts = parsed
    norm_stem = normalize.normalize_question(stem)
    opt_sig = normalize.option_signature(opts)
    nums, comps = normalize.numeric_signature(
        stem + " " + " ".join(o.get("text") or "" for o in opts)
    )
    return {
        "display": display,
        "stem": stem,
        "options": opts,
        "norm_stem": norm_stem,
        "opt_sig": opt_sig,
        "signature": (nums, comps),
        "bg": _bigrams(norm_stem),
        "has_options": bool(opts),
    }


def _ratio(a, b):
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _option_similarity(q, rec):
    if not q["options"] and not rec["options"]:
        return 1.0
    if not q["options"] or not rec["options"]:
        return 0.0
    qmap = {o["label"]: normalize.normalize_question(o["text"]) for o in q["options"] if o.get("label")}
    rmap = {o["label"]: normalize.normalize_question(o["text"]) for o in rec["options"] if o.get("label")}
    if not qmap or not rmap:
        return 0.0
    scores = [_ratio(qmap[k], rmap[k]) for k in qmap if k in rmap]
    return sum(scores) / max(len(qmap), len(rmap)) if scores else 0.0


def _public(rec, score=1.0, reason="", same_signature=True):
    return {
        "id": rec["id"],
        "subject": rec["subject"],
        "grade": rec["grade"],
        "type": rec["type"],
        "difficulty": rec["difficulty"],
        "question": rec["display"],
        "stem": rec["stem"],
        "options": rec["options"],
        "answer": rec["answer"],
        "explanation": rec["explanation"],
        "knowledge_point": rec["knowledge_point"],
        "tags": rec["tags"],
        "score": round(float(score), 4),
        "reason": reason,
        "same_numbers": same_signature,
    }


def search(text, options=None, limit=5):
    """回傳 {status, original, candidates, query, warnings}。

    status:
      found     — 唯一且完整核對的原題
      ambiguous — 有完全相同的題幹，但選項無法核對／多筆重複／非常接近
      not_found — 沒有原題；candidates 可能含相近題
    """
    q = _prepare(text, options)
    result = {
        "status": "not_found",
        "original": None,
        "candidates": [],
        "query": {
            "text": q["display"],
            "stem": q["stem"],
            "options": q["options"],
            "normalized": q["norm_stem"],
            "numbers": list(q["signature"][0]),
            "comparators": list(q["signature"][1]),
        },
        "warnings": [],
    }
    if not q["norm_stem"]:
        result["warnings"].append("empty_query")
        return result

    records = _records()
    exact = []
    exact_stem_no_options = []

    for rec in records:
        if rec["norm_stem"] != q["norm_stem"]:
            continue
        if q["has_options"] and rec["options"]:
            if rec["opt_sig"] == q["opt_sig"]:
                exact.append(rec)
            else:
                exact_stem_no_options.append(rec)
        elif not q["has_options"] and not rec["options"]:
            exact.append(rec)
        else:
            # 只有一邊有選項：題幹相同，但選項無法核對，不能算原題
            exact_stem_no_options.append(rec)

    if len(exact) == 1:
        result["status"] = "found"
        result["original"] = _public(exact[0], 1.0, "exact")
        return result

    if len(exact) > 1:
        result["status"] = "ambiguous"
        result["warnings"].append("multiple_exact")
        result["candidates"] = [_public(r, 1.0, "multiple_exact") for r in exact[:limit]]
        return result

    if exact_stem_no_options:
        result["status"] = "ambiguous"
        result["warnings"].append("options_unverified")
        result["candidates"] = [
            _public(r, 0.99, "options_unverified", r["signature"] == q["signature"])
            for r in exact_stem_no_options[:limit]
        ]
        return result

    # 模糊候選：先用 2-gram 重疊快速篩選，再用 SequenceMatcher 精算
    shortlist = []
    for rec in records:
        union = len(q["bg"] | rec["bg"]) or 1
        cover = len(q["bg"] & rec["bg"]) / union
        if cover > 0 or not q["bg"]:
            shortlist.append((cover, rec))
    shortlist.sort(key=lambda x: -x[0])
    scored = []
    for _cover, rec in shortlist[:80]:
        score = _ratio(q["norm_stem"], rec["norm_stem"])
        if q["has_options"] and rec["options"]:
            score = max(score, 0.85 * score + 0.15 * _option_similarity(q, rec))
        if score >= config.QMATCH_FUZZY_MIN:
            scored.append((score, rec))
    scored.sort(key=lambda x: -x[0])

    candidates = []
    for score, rec in scored[:limit]:
        same = rec["signature"] == q["signature"]
        if same:
            reason = "similar"
        elif rec["signature"][0] != q["signature"][0]:
            reason = "numbers_differ"
        else:
            reason = "symbols_differ"
        candidates.append(_public(rec, score, reason, same))
    result["candidates"] = candidates

    if scored and scored[0][0] >= config.QMATCH_AMBIGUOUS_MIN and scored[0][1]["signature"] == q["signature"]:
        result["status"] = "ambiguous"
        result["warnings"].append("near_match")
        result["candidates"][0]["reason"] = "near_match"
    elif candidates:
        result["warnings"].append("candidates_only")

    return result
