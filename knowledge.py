"""統一知識點索引（課本 + K12）＋知識關聯圖（knowledge_edges）。

資料由 build_knowledge.py 預先彙整，再經 migrate_knowledge.py 寫進 SQLite 的
knowledge_points 表；這裡從資料庫讀取並搜尋，供 AI 檢索使用
（見 seed_data.search_knowledge_points）。

若資料庫尚未搬入知識點，會自動退回讀取 knowledge_summary.json，
保證網站任何時候都能運作。

效能：新資料庫有 6 萬多筆知識點，若每次搜尋都線性掃描會很慢（約 2.6 秒）。
因此載入時先建立「字元 2-gram 倒排索引」，查詢時只對「共享 2-gram」的候選
知識點計算分數，搜尋降到數十毫秒。
"""
import json
import os

import config
import zh

_index = None
_bigram_index = None
_name_index = None
_adjacency = None


def _load_from_db():
    try:
        import db
        return db.load_knowledge_points()
    except Exception:
        return []


def _load_from_json():
    if os.path.isfile(config.KNOWLEDGE_SUMMARY_PATH):
        with open(config.KNOWLEDGE_SUMMARY_PATH, encoding="utf-8") as fp:
            return json.load(fp)
    return []


def _bigrams(s):
    """把字串切成 2-gram；單一字元回傳自身（供 fallback）。"""
    s = s or ""
    if len(s) < 2:
        return [s] if s else []
    return [s[i:i + 2] for i in range(len(s) - 1)]


def _build_indexes():
    """建立 2-gram 倒排索引（供快速候選）與 name → 知識點對照（供關聯圖查詢）。"""
    global _bigram_index, _name_index
    _bigram_index = {}
    _name_index = {}
    for i, p in enumerate(_index):
        seen = set()
        for t in [p.get("_norm_name") or ""] + (p.get("_norm_aliases") or []):
            for b in _bigrams(t):
                if b and b not in seen:
                    seen.add(b)
                    _bigram_index.setdefault(b, []).append(i)
        n = (p.get("name") or "").strip()
        if n:
            _name_index.setdefault(n, p)
    return _bigram_index


def _load():
    global _index
    if _index is not None:
        return _index
    _index = _load_from_db() or _load_from_json()
    # 預先正規化（繁簡轉換＋去虛詞），供 zh.match_score_norm 快速比對，
    # 避免每次搜尋都對 6 萬多筆知識點重複轉換。
    for p in _index:
        p["_norm_name"] = zh.normalize(p.get("name") or "")
        p["_norm_aliases"] = [zh.normalize(a) for a in (p.get("aliases") or [])]
    _build_indexes()
    return _index


def _score_norm(qn, p):
    """依（已正規化的）名稱／別名計算相關分數（0 表示不相關）。

    只用名稱與別名判斷相關度：名稱是知識點的正式識別，比對可靠；
    描述（summary）太長、常含周邊關鍵字，容易造成「看似相關」的誤判，故不納入。
    """
    s = zh.match_score_norm(qn, p.get("_norm_name") or "")
    for a in (p.get("_norm_aliases") or []):
        s = max(s, zh.match_score_norm(qn, a))
    return s


def search(query, subject=None, limit=5, min_score=0):
    """依名稱／別名模糊搜尋知識點，回傳相關度最高的前幾個。

    支援繁簡體（等比數列 ↔ 等比数列）與改寫（圓的面積 ↔ 圓面積）。
    min_score：相關度門檻（0～100），低於門檻的結果視為不相關、不回傳。

    只對「共享 2-gram」的候選知識點計分，避免線性掃描整張表。
    """
    q = (query or "").strip()
    if not q:
        return []
    qn = zh.normalize(q)
    if not qn:
        return []

    _load()
    candidates = set()
    for b in _bigrams(qn):
        candidates.update(_bigram_index.get(b, []))

    scored = []
    for i in candidates:
        p = _index[i]
        if subject and p.get("subject_key") != subject:
            continue
        s = _score_norm(qn, p)
        if s >= min_score:
            scored.append((s, p))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:limit]]


def _load_adjacency():
    """建立知識關聯圖的雙向鄰接表（name → 相鄰 name 集合），只載入一次。"""
    global _adjacency
    if _adjacency is not None:
        return _adjacency
    _adjacency = {}
    try:
        import db
        for e in db.load_knowledge_edges():
            s = (e.get("source_name") or "").strip()
            t = (e.get("target_name") or "").strip()
            if s and t:
                _adjacency.setdefault(s, set()).add(t)
                _adjacency.setdefault(t, set()).add(s)
    except Exception:
        pass
    return _adjacency


def related_points(name, limit=5):
    """回傳與某知識點直接相關的知識點（經 knowledge_edges 圖，依名稱查回整筆資料）。"""
    names = _load_adjacency().get((name or "").strip(), [])
    _load()
    out = []
    for n in names:
        p = _name_index.get(n)
        if p:
            out.append(p)
            if len(out) >= limit:
                break
    return out


def stats():
    points = _load()
    return {
        "total": len(points),
        "textbook": sum(1 for p in points if p.get("source") == "textbook"),
        "k12": sum(1 for p in points if p.get("source") == "k12"),
    }


def list_bands():
    """回傳各學段的科目與知識點數（用於初中／高中知識點瀏覽）。"""
    bands = {}
    for p in _load():
        b = p.get("grade_band") or ""
        s = p.get("subject") or ""
        if not b or not s:
            continue
        bands.setdefault(b, {})
        bands[b][s] = bands[b].get(s, 0) + 1
    out = []
    order = {"小学": 0, "初中": 1, "高中": 2, "大学": 3, "大學": 3}
    for b in sorted(bands, key=lambda x: (order.get(x, 9), x)):
        subjects = [{"subject": s, "count": c} for s, c in sorted(bands[b].items(), key=lambda x: -x[1])]
        out.append({"band": b, "subjects": subjects})
    return out


def list_points(band, subject, limit=300):
    """回傳某學段＋科目的知識點（依名稱排序，附迷思概念與學習目標）。"""
    out = [p for p in _load() if p.get("grade_band") == band and p.get("subject") == subject]
    out.sort(key=lambda p: (p.get("name") or ""))
    return out[:limit]
