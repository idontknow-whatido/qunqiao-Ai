"""文字聊天的「目前題目」上下文與系統提示。

原本位於 圖像識別/service.py；只有 /api/chat 的拍照題追問會用到，
因此搬到文字聊天套件，讓聊天 prompt 邏輯集中在此。
"""
import db

from 圖像識別 import normalize as snap_normalize

MAX_CONTEXT_CHARS = 4000


def _clip(value, n=MAX_CONTEXT_CHARS):
    return str(value or "").strip()[:n]


def normalize_display(text):
    return snap_normalize.clean_display(text)


def clean_context(ctx):
    """前端送來的上下文只保留必要欄位；有 id 時以資料庫內容為準。"""
    if not isinstance(ctx, dict):
        return None
    text = _clip(ctx.get("text"))
    if not text:
        return None
    out = {
        "text": text,
        "options": [],
        "question_id": None,
        "subject": _clip(ctx.get("subject"), 60),
        "source": ctx.get("source") if ctx.get("source") in ("qbank", "qbank_candidate", "ocr") else "ocr",
        "bank_answer": _clip(ctx.get("bank_answer")),
        "bank_explanation": _clip(ctx.get("bank_explanation")),
        "is_original": bool(ctx.get("is_original")),
    }
    opts = ctx.get("options")
    if isinstance(opts, list):
        for o in opts[:8]:
            if isinstance(o, dict):
                label = _clip(o.get("label"), 4).upper()
                body = _clip(o.get("text"), 1200)
                if label or body:
                    out["options"].append({"label": label, "text": body})
            elif isinstance(o, str):
                out["options"].append({"label": "", "text": _clip(o, 1200)})

    qid = ctx.get("question_id")
    if qid is not None:
        try:
            row = db.get_question(int(qid))
        except Exception:
            row = None
        if row:
            out["question_id"] = int(qid)
            out["text"] = normalize_display(row.get("question") or out["text"])
            out["subject"] = row.get("subject") or out["subject"]
            out["bank_answer"] = row.get("answer") or ""
            out["bank_explanation"] = row.get("explanation") or ""
            out["source"] = "qbank"
            out["is_original"] = True
    return out


def chat_context_block(ctx):
    """給文字 AI 的「目前題目」系統提示。"""
    c = clean_context(ctx)
    if not c:
        return "", None

    lines = ["【學生目前確認的題目】", "題目：" + c["text"]]
    if c["options"]:
        lines.append("選項：" + "；".join(
            "%s. %s" % (o.get("label") or "", o.get("text") or "") for o in c["options"]
        ))
    if c.get("subject"):
        lines.append("科目：" + c["subject"])

    source = c.get("source")
    if source == "qbank" and c.get("question_id"):
        lines.append("來源：本地題庫原題（已完整核對，題庫編號 %s）" % c["question_id"])
        if c.get("bank_answer"):
            lines.append("題庫答案：" + c["bank_answer"])
        if c.get("bank_explanation"):
            lines.append("題庫解析：" + c["bank_explanation"])
        instruction = (
            "請以這道題為主回答。分步講解時，優先採用題庫解析；"
            "若加入你自己的補充，請明確標示「補充」。不要更改題目的數字、正負號、"
            "不等號、指數或選項。學生若問某一步（例如「第二步為甚麼要通分？」），"
            "指的是這道題的步驟，請延續同一道題回答。"
        )
    elif source == "qbank_candidate":
        lines.append("來源：題庫中的相近題（學生自行選定，未確認為原題）")
        if c.get("bank_answer"):
            lines.append("候選題答案：" + c["bank_answer"])
        if c.get("bank_explanation"):
            lines.append("候選題解析：" + c["bank_explanation"])
        instruction = (
            "這是學生從相近題中選定的題目，尚未確認為題庫原題。請以這道題為主講解；"
            "若題目與題庫資料可能有落差，請提醒學生核對。學生追問時沿用同一道題。"
        )
    else:
        lines.append("來源：學生拍照 OCR 後確認的題目；本地題庫未找到原題")
        instruction = (
            "題庫未命中，由 AI 講解。請在回覆開頭清楚說明「題庫未命中，以下由 AI 講解」，"
            "再分步解題。若題目缺少圖形、表格或必要條件，先請學生補充，不要自行假設。"
            "學生追問時沿用同一道題，不要換題。"
        )

    lines.append("指示：" + instruction)
    notice = "qbank_miss" if source == "ocr" else ("qbank_candidate" if source == "qbank_candidate" else "qbank")
    return "\n".join(lines), notice
