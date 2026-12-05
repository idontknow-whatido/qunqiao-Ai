"""文字聊天的 HTTP 入口：Flask Blueprint。

把原本在 app.py 的 `/api/chat` 搬到這裡，讓文字聊天的模型客戶端、RAG、
查詢正規化、聯網搜尋、人設、本地化與路由集中在 `文字聊天/`。
"""
from flask import Blueprint, jsonify, request, send_file, session

import config
import db
import i18n
import zh
from 圖像識別 import vision as maas_vision

from . import ai, export_docx, function_calling, message_store, rag
from .context import chat_context_block
from .localization import loc_context
from .persona import RESPONSE_STYLE, STUDENT_PERSONA

bp = Blueprint("text_chat", __name__)


def _ok(data=None):
    return jsonify({"ok": True, "data": data})


def _err(message, status=200):
    return jsonify({"ok": False, "error": message}), status


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def _learning_user_id(data, role):
    """只記錄學生自己的 AI 問答；教師端不寫入學生的學習記錄。"""
    if str(role or "").lower() == "teacher":
        return None
    raw = (data or {}).get("user_id")
    if raw is not None:
        try:
            candidate = db.get_user(int(raw))
            if candidate and candidate.get("role") == "student":
                return candidate["id"]
        except (TypeError, ValueError):
            pass
    uid = session.get("user_id")
    if uid:
        user = db.get_user(uid)
        if user and user.get("role") == "teacher":
            return None
        if user and user.get("role") == "student":
            return user["id"]
    demo = db.get_user_by_username("student")
    return demo["id"] if demo else None


def _record_learning(data, role, kind, question, answer, source, message_id="", lang=""):
    """寫入學生端學習記錄；任何錯誤都不影響 AI 回覆。"""
    uid = _learning_user_id(data, role)
    if not uid:
        return
    try:
        conversation_id = (data or {}).get("conversation_id") or ""
        session_id = conversation_id or session.get("chat_sid") or message_store.ensure_session_id()
        db.save_ai_record(
            user_id=uid,
            session_id=session_id,
            kind=kind,
            question=question or "",
            answer=answer or "",
            source=source or "",
            message_id=message_id or "",
            lang=lang or "",
        )
    except Exception:
        # 記錄失敗（例如舊資料庫尚未建立新表）不應讓學生看不到 AI 回答。
        pass


def _save_answer(kind, content, question, metadata, conversation_id):
    """儲存已生成的回答；失敗不影響聊天回覆。"""
    try:
        message = message_store.save_message(
            kind=kind,
            content=content or "",
            title=(question or "")[:120],
            question=question or "",
            metadata=metadata or {},
            conversation_id=conversation_id or "",
        )
        return message["id"]
    except Exception:
        return ""


@bp.route("/api/export/message/<message_id>", methods=["GET"])
def api_export_message(message_id):
    conversation_id = _text(request.args.get("conversation_id"))
    try:
        message = message_store.get_message(message_id, conversation_id)
    except message_store.MessageError as exc:
        return jsonify({"ok": False, "error": exc.message, "code": exc.code}), exc.http_status
    stream, filename = export_docx.export_message(message)
    return send_file(
        stream,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )


@bp.route("/api/chat", methods=["POST"])
def api_chat():
    data = request.get_json(silent=True) or {}
    message = _text(data.get("message"))
    history = data.get("history") or []
    if not isinstance(history, list):
        history = []
    role = data.get("role") or "student"
    image = _text(data.get("image"))
    lang = i18n.resolve_lang(data)
    doc_id = _text(data.get("doc_id"))
    conversation_id = _text(data.get("conversation_id"))
    doc_selection = data.get("doc_selection")
    search_mode = _text(data.get("search_mode")) or "auto"
    if search_mode not in ("auto", "local", "web"):
        search_mode = "auto"

    if not message and not image:
        return _err("Please enter a message.")

    # ---- 圖片分析：改用視覺模型，不做 RAG 檢索 ----
    if image:
        if role == "teacher":
            system = (
                "你是「均穚 AI」的教學助手。使用者上傳了一張圖片（可能是教材、題目或學生作業）。"
                "請先辨識圖片中文字的語言（粵語、普通話、英文、西班牙語、法語等）：若出現「嘅、咁、喺、哋、唔、係」等粵語用字或繁體廣東話寫法，即判定為粵語。"
                "再依使用者的語言設定回覆；分析圖片內容並提供教學協助，分點清楚、語氣專業。"
                "回覆不要使用「*」星號，也不要用 Markdown 的粗體、斜體或條列符號。"
            ) + RESPONSE_STYLE
        else:
            system = (
                "你是「均穚 AI」的學習助手。使用者上傳了一張圖片（可能是題目、教材或作業）。"
                "請先辨識圖片中文字的語言（粵語、普通話、英文、西班牙語、法語等）：若出現「嘅、咁、喺、哋、唔、係」等粵語用字或繁體廣東話寫法，即判定為粵語。"
                "回覆時依使用者的語言設定：有設定就用該語言；否則用與圖片文字相同的語言（粵語就用粵語白話文）。"
            ) + STUDENT_PERSONA + RESPONSE_STYLE
        system += loc_context(data)
        system += "\n" + i18n.lang_directive(lang)
        if lang == "zh-TW":
            system += "\n請務必使用繁體中文（Traditional Chinese），不要輸出簡體字。"

        messages = [{"role": "system", "content": system}]
        for item in history[-10:]:
            if not isinstance(item, dict):
                continue
            r = item.get("role")
            c = item.get("content")
            if r in ("user", "assistant") and isinstance(c, str) and c:
                messages.append({"role": r, "content": c})
        user_content = [
            {"type": "text", "text": message or "請分析這張圖片。"},
            {"type": "image_url", "image_url": {"url": image}},
        ]
        messages.append({"role": "user", "content": user_content})

        # 看圖追問優先用已設定的 MaaS 視覺模型（與拍照解題同一組金鑰）；
        # 若未設定 MaaS，才退回 AI_VISION_MODEL（若你有另外配置）。
        if maas_vision.configured():
            try:
                text = maas_vision.chat(messages, model=config.MAAS_VISION_MODEL)
            except maas_vision.VisionError as exc:
                return _err(exc.message)
            if lang == "zh-TW":
                text = zh.to_traditional(text)
            mid = _save_answer(
                "image_chat", text, message or "看圖講解",
                {"used": "image", "model": config.MAAS_VISION_MODEL},
                conversation_id,
            )
            _record_learning(data, role, "image", message or "看圖講解", text, "image", mid, lang)
            return _ok({"reply": text, "sources": [], "used": "image", "message_id": mid})
        if config.AI_VISION_MODEL:
            try:
                text = ai.chat(messages, model=config.AI_VISION_MODEL)
            except ai.AIError as exc:
                return _err(str(exc))
            if lang == "zh-TW":
                text = zh.to_traditional(text)
            mid = _save_answer(
                "image_chat", text, message or "看圖講解",
                {"used": "image", "model": config.AI_VISION_MODEL},
                conversation_id,
            )
            _record_learning(data, role, "image", message or "看圖講解", text, "image", mid, lang)
            return _ok({"reply": text, "sources": [], "used": "image", "message_id": mid})
        return _err("尚未設定看圖追問的視覺模型，暫時不能看圖回答。")

    # ---- 文件追問：文件只屬於目前 session／對話 ----
    doc_ctx = None
    if doc_id:
        from 文件閱讀.chat_context import context_for_chat
        from 文件閱讀.store import DocError
        try:
            doc_ctx = context_for_chat(doc_id, message, doc_selection, conversation_id)
        except DocError as exc:
            return jsonify({"ok": False, "error": exc.message, "code": exc.code}), exc.http_status
        except Exception as exc:
            return _err("讀取文件內容失敗：%s" % str(exc)[:240])
        # Excel 的總和／平均／排名由 Python 先算好，不讓模型猜數字。
        if doc_ctx.get("direct_reply"):
            mid = _save_answer(
                "doc_chat", doc_ctx["direct_reply"], message,
                {"doc": {"filename": doc_ctx.get("filename") or "", "doc_id": doc_id},
                 "citations": doc_ctx.get("citations") or [], "used": "document"},
                conversation_id,
            )
            _record_learning(data, role, "document", message, doc_ctx["direct_reply"],
                             "document", mid, lang)
            return _ok({
                "reply": doc_ctx["direct_reply"],
                "sources": [],
                "used": "document",
                "notice": "doc_context",
                "doc_citations": doc_ctx.get("citations") or [],
                "doc_id": doc_id,
                "message_id": mid,
            })

    # ---- 拍照搜題上下文：學生確認過的題目（含追問）----
    qctx = data.get("question_context")
    ctx_block, notice = chat_context_block(qctx)

    # ---- 文字：本地知識庫優先 → 聯網搜尋（統一 rag.ask 流程）----
    if role == "teacher":
        system_base = (
            "你是「均穚 AI」的教學助手，協助教師備課、課程設計、教學方法、教材製作、"
            "題目設計與解決學生學習問題。回答專業、實用、條理清楚。"
        ) + RESPONSE_STYLE
    else:
        system_base = (
            "你是「均穚 AI」的學習助手，服務資源有限地區的學生。"
            + STUDENT_PERSONA + RESPONSE_STYLE
        )

    if ctx_block:
        system_base += "\n\n" + ctx_block

    # ---- 文件問答：直接使用華為文字模型＋文件上下文，不觸發聯網搜尋 ----
    if doc_ctx:
        system = (
            system_base
            + "\n\n" + doc_ctx["context"]
            + "\n\n【文件問答規則】"
            "只根據目前文件與學生選取的原文回答；文件沒寫的內容不要編造。"
            "回答先給結論，再分段說明；引用位置要符合上述頁碼／段落／投影片／儲存格。"
            "如果文件內容不足以回答，就直接說明「文件中沒有提到」，並指出可查看的章節。"
        )
        system += loc_context(data)
        system += "\n" + i18n.lang_directive(lang)
        messages = [{"role": "system", "content": system}]
        for item in history[-10:]:
            if not isinstance(item, dict):
                continue
            r = item.get("role")
            c = item.get("content")
            if r in ("user", "assistant") and isinstance(c, str) and c:
                messages.append({"role": r, "content": c})
        messages.append({"role": "user", "content": message})
        try:
            text = ai.chat(messages, temperature=0.25)
        except ai.AIError as exc:
            return _err(str(exc))
        if lang == "zh-TW":
            text = zh.to_traditional(text)
        mid = _save_answer(
            "doc_chat", text, message,
            {"doc": {"filename": doc_ctx.get("filename") or "", "doc_id": doc_id},
             "citations": doc_ctx.get("citations") or [], "used": "document"},
            conversation_id,
        )
        _record_learning(data, role, "document", message, text, "document", mid, lang)
        return _ok({
            "reply": text,
            "sources": [],
            "used": "document",
            "notice": "doc_context",
            "doc_citations": doc_ctx.get("citations") or [],
            "doc_id": doc_id,
            "message_id": mid,
        })

    # 真正的 function calling：模型自行決定呼叫 search_knowledge_base 或 web_search。
    # qctx 的內容已在 system_base 內；模型會依目前對話決定工具查詢字。
    result = function_calling.answer(
        system_base=system_base,
        user_message=message,
        history=history,
        loc_text=loc_context(data),
        lang=lang,
        search_mode=search_mode,
    )
    if result.get("error"):
        return _err(result["error"])

    used = "knowledge_base" if result.get("used_knowledge") else (
        "web" if result.get("used_web_search") else "none")
    mid = _save_answer(
        "chat", result["reply"], message,
        {"sources": result.get("sources") or [], "used": used,
         "used_knowledge": bool(result.get("used_knowledge")),
         "used_web_search": bool(result.get("used_web_search")),
         "tool_trace": result.get("tool_trace") or [],
         "tool_fallback": result.get("tool_fallback") or ""},
        conversation_id,
    )
    _record_learning(data, role, "chat", message, result["reply"], used, mid, lang)
    return _ok({
        "reply": result["reply"],
        "sources": result.get("sources") or [],
        "used": used,
        "notice": notice,
        "message_id": mid,
        "question_context_used": bool(ctx_block),
        "used_knowledge": bool(result.get("used_knowledge")),
        "knowledge_count": int(result.get("knowledge_count") or 0),
        "used_web_search": bool(result.get("used_web_search")),
        "tool_trace": result.get("tool_trace") or [],
        "tool_fallback": result.get("tool_fallback") or "",
        "search_mode": result.get("search_mode") or search_mode,
    })
