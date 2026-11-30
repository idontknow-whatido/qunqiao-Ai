"""文件閱讀的 Flask Blueprint。"""
import os

from flask import Blueprint, jsonify, request, send_file

from 文字聊天 import message_store

from . import service, store

bp = Blueprint("doc_reading", __name__)


def _ok(data=None):
    return jsonify({"ok": True, "data": data})


def _err(message, status=200, code=""):
    payload = {"ok": False, "error": message}
    if code:
        payload["code"] = code
    return jsonify(payload), status


def _conversation():
    return request.args.get("conversation_id") or (request.get_json(silent=True) or {}).get("conversation_id") or ""


def _attach_analysis_message(doc_id, meta, analysis, conversation_id, force=False):
    """把已生成的文件分析結果存成可匯出的訊息，之後不重跑分析。"""
    if not analysis:
        return analysis
    try:
        existing = (meta or {}).get("analysis_message_id")
        if existing and not force:
            analysis["message_id"] = existing
            return analysis
        filename = (meta or {}).get("filename") or ""
        message = message_store.save_message(
            kind="document_analysis",
            content=analysis.get("overview") or "",
            title=(filename or analysis.get("title") or "文件分析"),
            question=filename,
            metadata={"analysis": analysis, "doc": analysis.get("doc") or {}},
            conversation_id=conversation_id,
        )
        analysis["message_id"] = message["id"]
        if doc_id:
            store.update_meta(doc_id, analysis_message_id=message["id"])
    except Exception:
        analysis["message_id"] = ""
    return analysis


@bp.route("/api/doc/status", methods=["GET"])
def api_doc_status():
    return _ok(service.status())


@bp.route("/api/doc/upload", methods=["POST"])
def api_doc_upload():
    upload = request.files.get("file")
    if upload is None:
        return _err("請選擇要匯入的文件。", 400, "missing_file")
    conversation_id = request.form.get("conversation_id") or request.args.get("conversation_id") or ""
    try:
        meta, analysis = service.upload_and_process(upload, conversation_id)
    except store.DocError as exc:
        return _err(exc.message, exc.http_status, exc.code)
    except Exception as exc:
        return _err("文件匯入失敗：%s" % str(exc)[:300], 500, "upload_failed")
    analysis = _attach_analysis_message(meta.get("id"), meta, analysis, conversation_id)
    return _ok({
        "doc": store.public_meta(meta),
        "analysis": analysis,
    })


@bp.route("/api/doc/<doc_id>", methods=["GET"])
def api_doc_get(doc_id):
    try:
        meta, analysis = service.get_document(doc_id, _conversation())
    except store.DocError as exc:
        return _err(exc.message, exc.http_status, exc.code)
    if meta.get("analysis_message_id"):
        analysis["message_id"] = meta["analysis_message_id"]
    return _ok({"doc": store.public_meta(meta), "analysis": analysis})


@bp.route("/api/doc/<doc_id>/mode", methods=["POST"])
def api_doc_mode(doc_id):
    data = request.get_json(silent=True) or {}
    mode = data.get("mode") or ""
    conversation_id = data.get("conversation_id") or ""
    try:
        meta, analysis = service.change_mode(doc_id, mode, conversation_id)
    except store.DocError as exc:
        return _err(exc.message, exc.http_status, exc.code)
    except Exception as exc:
        return _err("切換分析模式失敗：%s" % str(exc)[:300], 500, "mode_failed")
    analysis = _attach_analysis_message(doc_id, meta, analysis, conversation_id, force=True)
    return _ok({"doc": store.public_meta(meta), "analysis": analysis})


@bp.route("/api/doc/<doc_id>/retry", methods=["POST"])
def api_doc_retry(doc_id):
    data = request.get_json(silent=True) or {}
    conversation_id = data.get("conversation_id") or ""
    try:
        meta = store.get_owned(doc_id, conversation_id)
        meta, analysis = service.process(doc_id, mode=meta.get("mode") or None)
    except store.DocError as exc:
        return _err(exc.message, exc.http_status, exc.code)
    except Exception as exc:
        return _err("重新分析失敗：%s" % str(exc)[:300], 500, "retry_failed")
    analysis = _attach_analysis_message(doc_id, meta, analysis, conversation_id, force=True)
    return _ok({"doc": store.public_meta(meta), "analysis": analysis})


@bp.route("/api/doc/<doc_id>/delete", methods=["POST"])
def api_doc_delete(doc_id):
    data = request.get_json(silent=True) or {}
    try:
        meta = store.get_owned(doc_id, data.get("conversation_id") or "")
        result = store.delete_doc(doc_id)
    except store.DocError as exc:
        return _err(exc.message, exc.http_status, exc.code)
    return _ok(result)


@bp.route("/api/doc/<doc_id>/page/<int:page_number>.png", methods=["GET"])
def api_doc_page(doc_id, page_number):
    try:
        path = service.page_png(doc_id, page_number, _conversation())
    except store.DocError as exc:
        return _err(exc.message, exc.http_status, exc.code)
    except Exception as exc:
        return _err("頁面預覽產生失敗：%s" % str(exc)[:200], 500, "page_failed")
    return send_file(path, mimetype="image/png", conditional=True)


@bp.route("/api/doc/<doc_id>/download/<fmt>", methods=["GET"])
def api_doc_download(doc_id, fmt):
    try:
        path, filename = service.download(doc_id, fmt, _conversation())
    except store.DocError as exc:
        return _err(exc.message, exc.http_status, exc.code)
    if not os.path.isfile(path):
        return _err("下載檔不存在。", 404, "download_missing")
    mimetype = {
        "pdf": "application/pdf",
        "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }.get(fmt, "application/octet-stream")
    return send_file(path, as_attachment=True, download_name=filename, mimetype=mimetype, conditional=True)
