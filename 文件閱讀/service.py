"""文件匯入→抽取→分析→標註的協調層。"""
import os

import config
from . import article, classify, detect, extract, labels, paper, slides, spreadsheet, store
from . import annotate_docx, annotate_pdf

_MODES = {"paper", "slides", "article", "spreadsheet"}


def _mode_for(ext, requested, auto_mode):
    requested = (requested or "").strip().lower()
    allowed = {
        "pdf": {"paper", "slides", "article"},
        "docx": {"paper", "article"},
        "pptx": {"slides"},
        "xlsx": {"spreadsheet"},
    }.get(ext, _MODES)
    if requested in allowed:
        return requested
    if ext == "xlsx":
        return "spreadsheet"
    if ext == "pptx":
        return "slides"
    if auto_mode in allowed:
        return auto_mode
    return "paper" if ext == "docx" else "article"


def analyze_file(path, ext, mode=None):
    extracted = extract.extract(path, ext)
    auto_mode = detect.detect_mode(extracted)
    chosen = _mode_for(ext, mode, auto_mode)
    if chosen == "paper":
        analysis = paper.analyze(extracted)
    elif chosen == "slides":
        analysis = slides.analyze(extracted)
    elif chosen == "spreadsheet":
        analysis = spreadsheet.analyze(extracted)
    else:
        analysis = article.analyze(extracted)
    return extracted, analysis, auto_mode, chosen


def process(doc_id, mode=None):
    meta = store.read_meta(doc_id)
    ext = meta["ext"]
    path = store.original_path(doc_id, ext)
    extracted, analysis, auto_mode, chosen = analyze_file(path, ext, mode)
    analysis["mode"] = chosen
    analysis["auto_mode"] = auto_mode
    analysis["title"] = analysis.get("title") or meta.get("filename") or ""
    analysis["doc"] = {
        "doc_id": doc_id,
        "filename": meta.get("filename"),
        "ext": ext,
        "size": meta.get("size"),
        "conversation_id": meta.get("conversation_id") or "",
    }
    if ext == "pdf":
        analysis["pages"] = [
            {"number": p.get("number"), "width": p.get("width"), "height": p.get("height")}
            for p in extracted.get("pages") or []
        ]
        analysis["page_count"] = len(analysis["pages"])
    if ext == "docx":
        analysis["tables"] = extracted.get("tables") or []

    files = dict(meta.get("files") or {})
    for key in ("annotated_pdf", "annotated_docx"):
        files.pop(key, None)
    note = ""
    if chosen == "paper":
        suffix = "_已標註.pdf" if ext == "pdf" else ("_已標註.docx" if ext == "docx" else "")
        if suffix:
            out_name = "annotated." + ext
            out_path = store.output_path(doc_id, out_name)
            try:
                if ext == "pdf":
                    result = annotate_pdf.annotate(path, out_path, analysis)
                    files["annotated_pdf"] = out_name
                elif ext == "docx":
                    result = annotate_docx.annotate(path, out_path, analysis)
                    files["annotated_docx"] = out_name
                else:
                    result = {}
                analysis["annotation_result"] = result
            except Exception as exc:
                note = "彩色標註檔產生失敗：%s" % exc
                analysis.setdefault("warnings", []).append(note)
    elif ext in ("pdf", "docx"):
        # 非論文模式仍保留原檔下載；不假裝有彩色標註。
        files["annotated_pdf" if ext == "pdf" else "annotated_docx"] = ""
        files.pop("annotated_pdf" if ext == "pdf" else "annotated_docx", None)

    analysis["downloads"] = {
        "pdf": bool(files.get("annotated_pdf")),
        "docx": bool(files.get("annotated_docx")),
        "original": bool(files.get("original")),
    }
    store.write_analysis(doc_id, analysis)
    meta.update({
        "status": "ready",
        "mode": chosen,
        "auto_mode": auto_mode,
        "title": analysis.get("title") or "",
        "files": files,
        "error": "",
    })
    store.write_meta(doc_id, meta)
    return meta, analysis


def upload_and_process(file_storage, conversation_id=""):
    doc_id = store.save_upload(file_storage, conversation_id)
    try:
        meta, analysis = process(doc_id)
    except Exception as exc:
        meta = store.read_meta(doc_id)
        meta["status"] = "error"
        meta["error"] = _friendly_error(exc)
        store.write_meta(doc_id, meta)
        return meta, None
    return meta, analysis


def _friendly_error(exc):
    text = str(exc) or exc.__class__.__name__
    if isinstance(exc, store.DocError):
        return exc.message
    if "encrypted" in text.lower() or "密碼" in text:
        return "文件有密碼保護，請先解除密碼再上傳。"
    if "page_count" in text or "頁數" in text:
        return text
    return "文件分析失敗：%s" % text[:300]


def get_document(doc_id, conversation_id=""):
    meta, analysis = store.get_owned(doc_id, conversation_id, with_analysis=True)
    return meta, analysis


def change_mode(doc_id, mode, conversation_id=""):
    mode = (mode or "").strip().lower()
    if mode not in _MODES:
        raise store.DocError("invalid_mode", "不支援的分析模式。", 400)
    meta = store.get_owned(doc_id, conversation_id)
    allowed = {
        "pdf": {"paper", "slides", "article"},
        "docx": {"paper", "article"},
        "pptx": {"slides"},
        "xlsx": {"spreadsheet"},
    }.get(meta.get("ext"), _MODES)
    if mode not in allowed:
        raise store.DocError(
            "mode_not_supported",
            "這個檔案類型不支援「%s」模式。" % mode,
            400,
        )
    meta, analysis = process(doc_id, mode=mode)
    return meta, analysis


def page_png(doc_id, page_number, conversation_id=""):
    meta = store.get_owned(doc_id, conversation_id)
    if meta.get("ext") != "pdf":
        raise store.DocError("not_pdf", "只有 PDF 有頁面預覽。", 400)
    try:
        number = int(page_number)
    except (TypeError, ValueError):
        raise store.DocError("invalid_page", "頁碼不正確。", 400)
    cache = store.output_path(doc_id, "page-%d.png" % number)
    if os.path.isfile(cache):
        return cache
    import pymupdf as fitz
    path = store.original_path(doc_id, "pdf")
    doc = fitz.open(path)
    try:
        if number < 1 or number > doc.page_count:
            raise store.DocError("invalid_page", "沒有這一頁。", 404)
        page = doc[number - 1]
        pix = page.get_pixmap(matrix=fitz.Matrix(1.7, 1.7), alpha=False)
        pix.save(cache)
    finally:
        doc.close()
    return cache


def download(doc_id, fmt, conversation_id=""):
    meta = store.get_owned(doc_id, conversation_id)
    ext = meta.get("ext")
    files = meta.get("files") or {}
    fmt = (fmt or "").lower()
    if fmt == "original":
        path = store.original_path(doc_id, ext)
        return path, meta.get("filename") or ("document." + ext)
    if fmt == "pdf" and ext == "pdf" and files.get("annotated_pdf"):
        path = store.output_path(doc_id, files["annotated_pdf"])
        return path, store.safe_download_name(meta.get("filename"), "_已標註.pdf")
    if fmt == "docx" and ext == "docx" and files.get("annotated_docx"):
        path = store.output_path(doc_id, files["annotated_docx"])
        return path, store.safe_download_name(meta.get("filename"), "_已標註.docx")
    raise store.DocError("download_not_found", "這份文件沒有對應的下載檔。", 404)


def remove(doc_id):
    return store.delete_doc(doc_id)


def status():
    return {
        "model": classify.model_status(),
        "supported": ["pdf", "docx", "pptx", "xlsx"],
        "max_file_mb": config.DOC_MAX_FILE_MB,
        "modes": [{"id": k, "name": v} for k, v in labels.MODE_NAMES.items()],
    }
