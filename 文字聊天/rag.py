"""統一「本地知識庫優先 → 聯網搜尋」的檢索增強（RAG）流程。

這是整個平台 AI 功能的共同核心，被以下四處共用：
  - 學生端 AI 對話（/api/chat，role=student）
  - 教師端 AI 對話（/api/chat，role=teacher）
  - 教師端 AI 教材生成（/api/material）
  - 教師端 AI 自動出題（/api/generate）

檢索順序（search_knowledge_base）：
  1. knowledge.db 的題庫（questions 表）
  2. knowledge.db 的知識點（knowledge_points 表；
     若該表為空，knowledge.py 會自動退回 knowledge_summary.json / K12）
  3. 以上都沒有 → 聯網搜尋（DuckDuckGo / Tavily，見同資料夾 websearch.py）

ask() 的流程：
  搜尋本地 → 有 → 把內容放進 system prompt，要求「優先依本地知識庫回答、不要編造」
        → 沒有 → 聯網搜尋 → 把結果放進 system prompt
        → 都沒有 → 讓 AI 用自身知識回答，並誠實說明
  回傳時標示 used_knowledge / knowledge_count / used_web_search，方便前端或日誌確認是否用到知識庫。
"""
import config
import db
import i18n
import knowledge
import zh

from . import ai, websearch
from .query import normalize_input


# 本地知識庫的「足夠相關」門檻（0～100）。
# zh.match_score 的回傳：100 全等、90 查詢是子字串、80 內容是查詢子字串、
# 60~100 為 2-gram 重疊、30 以下為單字重疊（視為不相關）。
# 低於此門檻即視為「本地沒找到」，改走聯網搜尋。
RELEVANCE_THRESHOLD = 70


# ------------------------------------------------------------------
# 1) 知識庫搜尋函數
# ------------------------------------------------------------------
def search_knowledge_base(query, limit=5):
    """搜尋本地知識庫（knowledge.db），回傳結構化項目清單。

    順序：題庫（questions）→ 知識點（knowledge_points，含 JSON/K12 退回機制）。
    每筆回傳：{"type": "question"|"knowledge_point", "subject": str, "text": str}
    """
    q = (query or "").strip()
    # 用 query.normalize_input 把輸入框文字正規化（繁→簡、去填充詞、留實詞），
    # 讓整句自然語言也能對映到資料庫的知識點／題目。
    cleaned = normalize_input(q) or q
    if not cleaned:
        return []

    items = []

    # ① knowledge.db 題庫（問答題）—— 用 zh 模糊比對（繁簡＋2-gram），容忍改寫
    scored_q = []
    for p in db.list_questions(limit=10000):
        s = max(
            zh.match_score(cleaned, p.get("question") or ""),
            zh.match_score(cleaned, p.get("tags") or ""),
            zh.match_score(cleaned, p.get("answer") or ""),
        )
        if s >= RELEVANCE_THRESHOLD:   # 只有「足夠相關」才算找到
            scored_q.append((s, p))
    scored_q.sort(key=lambda x: -x[0])
    for _s, p in scored_q[:limit]:
        items.append({
            "type": "question",
            "subject": p.get("subject") or "",
            "text": "【題目】%s\n【答案】%s\n【解析】%s" % (
                p.get("question") or "", p.get("answer") or "", p.get("explanation") or ""),
        })

    # ② knowledge.db 知識點（knowledge_points 表）
    #    knowledge.search() 改用 zh 模糊比對＋2-gram 倒排索引，速度快且含退回機制。
    for p in knowledge.search(cleaned, limit=limit, min_score=RELEVANCE_THRESHOLD):
        lines = ["【知識點】%s" % (p.get("name") or "")]
        if p.get("summary"):
            lines.append("【說明】%s" % p["summary"])
        if p.get("examples"):
            lines.append("【範例】" + "；".join(p["examples"][:3]))
        if p.get("misconceptions"):
            lines.append("【常見迷思】" + "；".join(p["misconceptions"][:3]))
        if p.get("objectives"):
            lines.append("【學習目標】" + "；".join(p["objectives"][:3]))
        # 知識關聯圖（knowledge_edges）：帶進直接相關的知識點，回答更完整、貼近課本脈絡
        for rel in knowledge.related_points(p.get("name") or "", limit=2):
            lines.append("【相關知識點】%s%s" % (rel.get("name") or "",
                                                ("：%s" % rel["summary"]) if rel.get("summary") else ""))
        items.append({
            "type": "knowledge_point",
            "subject": p.get("subject") or "",
            "text": "\n".join(lines),
        })

    return items


def web_search(query, limit=None):
    """聯網搜尋（本地知識庫找不到時使用）。"""
    return websearch.web_search(query, limit=limit or config.WEB_SEARCH_LIMIT)


# ------------------------------------------------------------------
# 2) Prompt 設計：依檢索結果決定強調方式
# ------------------------------------------------------------------
def build_system(system_base, local_text, web_text):
    """依檢索結果組裝 system prompt（三種情況）。"""
    if local_text:
        # 有本地知識：強制優先使用，不得忽略或編造與知識庫衝突的內容
        return (
            system_base + "\n\n"
            "【必須遵守】你必須優先使用以下本地知識庫提供的內容來回答，"
            "不要忽略這些資料，也不要自己編造與知識庫衝突的內容；"
            "若知識庫內容不足以完整回答，才可補充你的自身知識，並明確說明哪些是補充。\n\n"
            + local_text
        )
    if web_text:
        # 只有聯網結果：說明是參考資料
        return (
            system_base + "\n\n"
            "以下是聯網搜尋到的參考資料。可據此回答，並可標明資訊來源。\n\n"
            + web_text
        )
    # 都沒有：用自身知識並誠實說明
    return (
        system_base + "\n\n"
        "本地知識庫與聯網搜尋都沒有找到相關資料。"
        "請依你的自身知識回答，並誠實說明這是你的一般知識、可能不完全準確。"
    )


# ------------------------------------------------------------------
# 3) 統一的 ask 流程
# ------------------------------------------------------------------
def ask(search_query, system_base, user_message=None, loc_text="", history=None,
        temperature=None, model=None, lang="en"):
    """統一問答流程：本地知識庫優先 → 聯網搜尋 → 文字 AI。

    參數：
      search_query  檢索關鍵字（也當使用者訊息，除非另給 user_message）
      system_base   基礎 system prompt（角色／人設）
      user_message  實際送給 AI 的使用者訊息（教材生成／出題等結構化需求用）
      loc_text      本地化設定文字（app.py 的 loc_context 產生）
      history       對話歷史（chat 用，可空）
      temperature / model  覆寫預設值
      lang          回應語言碼（BCP-47，見 i18n.py）；AI 會全程用此語言回答

    回傳 dict：
      {"reply": str, "used_knowledge": bool, "knowledge_count": int, "used_web_search": bool, "sources": [...]}
      發生錯誤時多一個 "error" 欄位。
    """
    q = (search_query or "").strip()

    # 1) 本地知識庫
    local_items = search_knowledge_base(q)
    local_text = "\n\n".join(i["text"] for i in local_items) if local_items else ""
    sources = [{"type": "knowledge_base", "subject": i["subject"], "title": i["text"][:40]}
               for i in local_items]

    # 2) 本地沒有 → 聯網搜尋
    web_items = []
    web_text = ""
    if not local_items and q:
        web_items = web_search(q)
        web_text = "\n\n".join("【%s】%s" % (w["title"], w["snippet"]) for w in web_items) if web_items else ""
        sources = [{"type": "web", "title": w["title"], "url": w.get("url", "")} for w in web_items]

    # 3) 組 prompt
    system = build_system(system_base, local_text, web_text)
    if loc_text:
        system += "\n" + loc_text
    # 回應語言：依前端語言選擇器，強制 AI 全程用該語言回答（含教材/出題的內容）
    if lang and i18n.is_supported(lang):
        system += "\n" + i18n.lang_directive(lang)

    messages = [{"role": "system", "content": system}]
    if history:
        for item in history[-10:]:
            r = item.get("role")
            c = item.get("content")
            if r in ("user", "assistant") and isinstance(c, str) and c:
                messages.append({"role": r, "content": c})
    messages.append({"role": "user", "content": user_message or q})

    # 4) 呼叫文字 AI
    result = {
        "reply": "",
        "used_knowledge": bool(local_items),   # 是否有用到本地知識庫
        "knowledge_count": len(local_items),   # 找到幾筆本地知識
        "used_web_search": bool(web_items),    # 是否有用到聯網搜尋
        "sources": sources,
    }
    try:
        result["reply"] = ai.chat(messages, temperature=temperature, model=model)
    except ai.AIError as exc:
        result["error"] = str(exc)
    return result
