"""文件暫存、驗證與對話歸屬。

設計重點：
- 檔案存成 uploads/<doc_id>/original.<ext>，原始檔永不覆寫。
- meta.json 記錄 owner_sid（Flask session）與 conversation_id；
  後續查詢、下載、追問都必須通過這兩個條件的檢查。
- 只接受 PDF、DOCX、PPTX、XLSX；以 magic／ZIP 結構驗證，不信任副檔名。
"""
import json
import os
import re
import shutil
import time
import uuid
import zipfile
from datetime import datetime, timezone

from flask import session

import config

ALLOWED_EXT = {"pdf", "docx", "pptx", "xlsx"}
OOXML_PREFIX = {
    "docx": "word/",
    "pptx": "ppt/",
    "xlsx": "xl/",
}
MAX_ZIP_ENTRIES = 12000
MAX_ZIP_UNCOMPRESSED = 300 * 1024 * 1024


class DocError(RuntimeError):
    """可直接顯示給學生的文件錯誤。"""

    def __init__(self, code, message, http_status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def _root():
    return config.DOC_UPLOAD_DIR


def ensure_session_id():
    """每位瀏覽器一個穩定 id；文件只屬於這個 session。"""
    sid = session.get("doc_sid")
    if not sid:
        sid = uuid.uuid4().hex
        session["doc_sid"] = sid
    return sid


def normalize_conversation_id(value):
    """對話 id 只接受英數、底線與連字號，長度 8～80。"""
    text = str(value or "").strip()
    if not text:
        return ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", text):
        raise DocError("invalid_conversation", "對話識別碼格式不正確，請重新整理頁面再試。", 400)
    return text


def new_doc_id():
    return "doc_" + uuid.uuid4().hex


def doc_dir(doc_id):
    if not re.fullmatch(r"doc_[0-9a-f]{32}", str(doc_id or "")):
        raise DocError("invalid_doc", "文件識別碼不正確。", 400)
    return os.path.join(_root(), doc_id)


def meta_path(doc_id):
    return os.path.join(doc_dir(doc_id), "meta.json")


def analysis_path(doc_id):
    return os.path.join(doc_dir(doc_id), "analysis.json")


def original_path(doc_id, ext=None):
    if ext:
        return os.path.join(doc_dir(doc_id), "original." + ext)
    meta = read_meta(doc_id)
    return os.path.join(doc_dir(doc_id), "original." + meta["ext"])


def output_path(doc_id, suffix):
    return os.path.join(doc_dir(doc_id), suffix)


def safe_download_name(filename, suffix):
    """保留中文原檔名，只去掉 Windows／HTTP 不接受的字元。"""
    base = os.path.splitext(os.path.basename(filename or "document"))[0]
    base = re.sub(r'[\\/:*?"<>|\r\n\t]', "", base).strip()[:80] or "document"
    return base + suffix


def _validate_pdf(path):
    with open(path, "rb") as fh:
        head = fh.read(5)
    if head != b"%PDF-":
        raise DocError("invalid_pdf", "這個檔案不是有效的 PDF。", 400)


def _validate_ooxml(path, ext):
    try:
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            if len(infos) > MAX_ZIP_ENTRIES:
                raise DocError("file_too_complex", "文件內部檔案過多，暫時無法處理。", 400)
            total = sum(max(0, info.file_size) for info in infos)
            if total > MAX_ZIP_UNCOMPRESSED:
                raise DocError("file_too_large", "文件解壓後過大，請先精簡內容。", 400)
            for info in infos:
                if info.flag_bits & 0x1:
                    raise DocError("encrypted_file", "文件有密碼保護，請先解除密碼再上傳。", 400)
                name = info.filename.replace("\\", "/")
                if name.startswith("/") or ".." in name.split("/"):
                    raise DocError("unsafe_file", "文件內部路徑不正確。", 400)
            names = {info.filename.replace("\\", "/") for info in infos}
            if "[Content_Types].xml" not in names:
                raise DocError("invalid_office", "這個檔案不是有效的 Office 文件。", 400)
            prefix = OOXML_PREFIX[ext]
            if not any(name.startswith(prefix) for name in names):
                raise DocError(
                    "wrong_office_type",
                    "副檔名與實際內容不符，請確認是 Word、PowerPoint 或 Excel 檔。",
                    400,
                )
    except zipfile.BadZipFile:
        raise DocError("invalid_office", "這個 Office 檔案已損壞或格式不正確。", 400)


def validate_file(path, ext):
    ext = (ext or "").lower()
    if ext not in ALLOWED_EXT:
        raise DocError("unsupported_type", "目前支援 PDF、DOCX、PPTX、XLSX。", 400)
    size = os.path.getsize(path)
    if size <= 0:
        raise DocError("empty_file", "檔案是空的。", 400)
    if size > config.DOC_MAX_FILE_MB * 1024 * 1024:
        raise DocError(
            "file_too_large",
            "檔案超過 %d MB 上限。" % int(config.DOC_MAX_FILE_MB),
            413,
        )
    if ext == "pdf":
        _validate_pdf(path)
    else:
        _validate_ooxml(path, ext)


def save_upload(file_storage, conversation_id=""):
    """保存上傳檔並回傳 doc_id。呼叫端負責後續分析。"""
    filename = (getattr(file_storage, "filename", "") or "").strip()
    if not filename:
        raise DocError("missing_file", "請選擇要匯入的文件。", 400)
    ext = os.path.splitext(filename)[1].lower().lstrip(".")
    if ext not in ALLOWED_EXT:
        raise DocError("unsupported_type", "目前支援 PDF、DOCX、PPTX、XLSX。", 400)

    os.makedirs(_root(), exist_ok=True)
    cleanup_expired()

    doc_id = new_doc_id()
    folder = doc_dir(doc_id)
    os.makedirs(folder, exist_ok=False)
    temp_path = os.path.join(folder, "upload.tmp")
    final_path = os.path.join(folder, "original." + ext)
    try:
        file_storage.save(temp_path)
        validate_file(temp_path, ext)
        os.replace(temp_path, final_path)
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise

    meta = {
        "id": doc_id,
        "filename": os.path.basename(filename)[:180],
        "ext": ext,
        "size": os.path.getsize(final_path),
        "owner_sid": ensure_session_id(),
        "conversation_id": normalize_conversation_id(conversation_id),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": "processing",
        "mode": "",
        "auto_mode": "",
        "title": "",
        "files": {"original": "original." + ext},
        "error": "",
    }
    write_meta(doc_id, meta)
    return doc_id


def write_meta(doc_id, meta):
    folder = doc_dir(doc_id)
    os.makedirs(folder, exist_ok=True)
    tmp = meta_path(doc_id) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, meta_path(doc_id))


def read_meta(doc_id):
    path = meta_path(doc_id)
    if not os.path.isfile(path):
        raise DocError("doc_not_found", "找不到這份文件，可能已移除或過期。", 404)
    try:
        with open(path, encoding="utf-8") as fh:
            meta = json.load(fh)
    except (OSError, ValueError):
        raise DocError("doc_broken", "文件資料損壞，請重新上傳。", 500)
    if not isinstance(meta, dict):
        raise DocError("doc_broken", "文件資料損壞，請重新上傳。", 500)
    return meta


def write_analysis(doc_id, analysis):
    path = analysis_path(doc_id)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(analysis, fh, ensure_ascii=False)
    os.replace(tmp, path)


def read_analysis(doc_id):
    path = analysis_path(doc_id)
    if not os.path.isfile(path):
        raise DocError("analysis_not_found", "這份文件尚未完成分析。", 404)
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        raise DocError("analysis_broken", "分析結果損壞，請重新分析。", 500)
    return data


def assert_owned(meta, conversation_id=None):
    if meta.get("owner_sid") != ensure_session_id():
        raise DocError("doc_forbidden", "這份文件不屬於目前的學生，請重新上傳。", 403)
    cid = normalize_conversation_id(conversation_id)
    if cid and meta.get("conversation_id") and cid != meta.get("conversation_id"):
        raise DocError("doc_forbidden", "這份文件不屬於目前的對話，請重新上傳。", 403)
    return meta


def get_owned(doc_id, conversation_id=None, with_analysis=False):
    meta = assert_owned(read_meta(doc_id), conversation_id)
    if with_analysis:
        return meta, read_analysis(doc_id)
    return meta


def public_meta(meta):
    """拿掉 owner／內部路徑，只回傳前端需要的欄位。"""
    files = meta.get("files") or {}
    return {
        "doc_id": meta.get("id"),
        "filename": meta.get("filename"),
        "ext": meta.get("ext"),
        "size": meta.get("size"),
        "status": meta.get("status"),
        "mode": meta.get("mode"),
        "auto_mode": meta.get("auto_mode"),
        "title": meta.get("title"),
        "error": meta.get("error") or "",
        "conversation_id": meta.get("conversation_id") or "",
        "downloads": {
            "pdf": bool(files.get("annotated_pdf")),
            "docx": bool(files.get("annotated_docx")),
            "original": bool(files.get("original")),
        },
    }


def update_meta(doc_id, **changes):
    meta = read_meta(doc_id)
    meta.update(changes)
    write_meta(doc_id, meta)
    return meta


def delete_doc(doc_id):
    meta = read_meta(doc_id)
    assert_owned(meta)
    shutil.rmtree(doc_dir(doc_id), ignore_errors=True)
    return {"doc_id": doc_id, "deleted": True}


def cleanup_expired(max_age_hours=None):
    """移除過期文件；只清理這個資料夾內、名稱符合 doc_ 的目錄。"""
    hours = max_age_hours if max_age_hours is not None else config.DOC_SESSION_HOURS
    if hours <= 0:
        return 0
    cutoff = time.time() - hours * 3600
    root = _root()
    if not os.path.isdir(root):
        return 0
    removed = 0
    for name in os.listdir(root):
        if not re.fullmatch(r"doc_[0-9a-f]{32}", name):
            continue
        path = os.path.join(root, name)
        try:
            if os.path.getmtime(path) < cutoff:
                shutil.rmtree(path, ignore_errors=True)
                removed += 1
        except OSError:
            continue
    return removed


def read_stream(path, max_bytes=None):
    with open(path, "rb") as fh:
        data = fh.read() if max_bytes is None else fh.read(max_bytes)
    return data
