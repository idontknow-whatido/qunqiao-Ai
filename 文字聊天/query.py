"""輸入框內容的最佳化辨識與資料庫對映（input → knowledge.db）。

把使用者打在輸入框裡的自然語言問題，做三件事後對映到本地資料庫：

  1. 正規化：繁→簡、去標點空白、去「請問／什麼是／怎麼算／可以幫我…」等填充詞。
  2. 拆關鍵詞：把剩下的實詞依長度排序，產生多組「候選查詢」。
  3. 對映：逐一對知識點（knowledge_points）與題目（questions）搜尋，
     依相關分數合併、排序，回傳命中結果。

這樣即使使用者打一整句自然語言（例如「老師，請問圓的面積要怎麼算啊？」），
也能正確對映到資料庫裡的「圓面積」知識點，而不是整句對不上就落空。

用法：
    import query
    r = query.map_to_database("老師，請問圓的面積要怎麼算啊？")
    r["matched"]              # 是否在資料庫找到
    r["query"]                # 正規化後的查詢字串
    r["knowledge_points"]     # 命中的知識點（含 score）
    r["questions"]            # 命中的題目（含 score）
"""
import db
import knowledge
import zh


# 提問常見填充詞／虛詞（正規化時挖掉，留下實詞當關鍵字）。
# 建議日後依實際提問持續擴充這張表。
# 注意：此表用「簡體」比對（normalize_input 會先把輸入轉成簡體）。
FILLERS = [
    "我不明白", "我不懂", "什么是", "为什么", "请帮我", "可以帮我",
    "帮我解释", "解释一下", "怎么算", "怎么求", "怎么", "如何",
    "解释", "说明", "是什么", "帮我", "是哪", "哪一", "多少",
    "是不是", "叫什么", "有哪些", "意思", "什么", "请问", "我想问",
    "老师", "需要", "分别", "请", "吗", "呢", "啊", "可以",
]


def normalize_input(text):
    """把輸入框文字正規化成「實詞字串」。

    順序很重要：先繁→簡 → 再去「多字填充詞」→ 最後才去標點與單字虛詞。
    若把多字填充詞留到最後，單字虛詞（如「么」）會先被 zh.normalize 刪掉，
    「怎么算」「什么是」就被拆碎而清不掉。
    """
    s = (text or "").strip()
    s = zh.to_simplified(s)      # ① 先繁→簡
    for f in FILLERS:
        s = s.replace(f, " ")    # ② 再去多字填充詞
    s = zh.normalize(s)          # ③ 最後去標點＋單字虛詞
    return " ".join(s.split())


def extract_keywords(text, min_len=2):
    """從輸入框文字抽出候選關鍵詞（較長的詞通常更精準，故長詞優先）。"""
    norm = normalize_input(text)
    if not norm:
        return []
    words = [w for w in norm.split() if len(w) >= min_len]
    words.sort(key=len, reverse=True)
    return words or [norm]


def _kp_score(cand, p):
    """某知識點對某正規化查詢的相關分數（名稱＋別名取最高）。"""
    best = zh.match_score_norm(cand, p.get("_norm_name") or "")
    for a in (p.get("_norm_aliases") or []):
        s = zh.match_score_norm(cand, a)
        if s > best:
            best = s
    return best


def map_to_database(text, subject=None, limit=5, min_score=0):
    """把輸入框文字對映到資料庫，回傳依相關度排序的命中結果。

    參數：
      text      輸入框的原始文字
      subject   可選，只找某科目（傳 knowledge_points 的 subject_key，如 "math"）
      limit     知識點／題目各回傳幾筆
      min_score 相關度門檻（0～100），低於門檻視為不相關

    回傳 dict：
      {
        "matched": bool,
        "query":   正規化後的查詢字串,
        "candidates": 用過的候選查詢,
        "knowledge_points": [{知識點, "score": 0~100}],
        "questions":       [{題目, "score": 0~100}],
      }
    """
    raw = (text or "").strip()
    result = {
        "matched": False,
        "query": "",
        "candidates": [],
        "knowledge_points": [],
        "questions": [],
    }
    if not raw:
        return result

    # 產生候選查詢：完整正規化句 → 拆出的關鍵詞（長詞優先）
    candidates = []
    norm = normalize_input(raw)
    if norm:
        candidates.append(norm)
    for kw in extract_keywords(raw):
        if kw not in candidates:
            candidates.append(kw)
    candidates = candidates[:6]   # 限制候選數，避免過慢
    result["query"] = norm
    result["candidates"] = candidates

    # ① 知識點：直接走 knowledge.search（已內建 2-gram 倒排索引，快）
    kp_best = {}
    for cand in candidates:
        for p in knowledge.search(cand, subject=subject, limit=limit, min_score=min_score):
            s = _kp_score(cand, p)
            key = p.get("id") or p.get("name")
            if key not in kp_best or s > kp_best[key]["score"]:
                kp_best[key] = dict(p, score=round(s, 1))

    # ② 題目：先一次載入並預先正規化，再對每組候選查詢計分（避免重複繁簡轉換）
    q_best = {}
    for q in db.list_questions(limit=100000):
        qn = zh.normalize("%s %s %s" % (q.get("question") or "", q.get("tags") or "", q.get("answer") or ""))
        best_s = 0.0
        for cand in candidates:
            s = zh.match_score_norm(cand, qn)
            if s > best_s:
                best_s = s
        if best_s >= min_score:
            key = q.get("id")
            if key not in q_best or best_s > q_best[key]["score"]:
                q_best[key] = dict(q, score=round(best_s, 1))

    result["knowledge_points"] = sorted(kp_best.values(), key=lambda x: -x["score"])[:limit]
    result["questions"] = sorted(q_best.values(), key=lambda x: -x["score"])[:limit]
    result["matched"] = bool(kp_best or q_best)
    return result


def best_knowledge_point(text, subject=None):
    """只回傳「最相關的一個知識點」（沒有則回傳 None）。"""
    kps = map_to_database(text, subject=subject, limit=1, min_score=0)["knowledge_points"]
    return kps[0] if kps else None
