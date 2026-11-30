"""拍照搜題的服務層：上傳 → OCR → 切題 → 題庫比對 → 相似題。"""
import glob
import logging
import os
import re
import time
import uuid

import config

from . import embeddings, matcher, ocr, parser, vision

log = logging.getLogger(__name__)

MAX_QUESTION_CHARS = 4000
UPLOAD_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                          "data", "snap-uploads")
UPLOAD_TTL_SEC = 2 * 3600
_UID_RE = re.compile(r"^[0-9a-f]{32}$")
_EXT = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}


class SnapError(RuntimeError):
    def __init__(self, code, message, http_status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def snap_status():
    try:
        _cleanup_uploads()
    except Exception:
        pass
    return {
        "ocr": ocr.status(),
        "vision": vision.status(),
        "embedding": embeddings.status(),
        "limits": {
            "max_image_mb": config.OCR_MAX_IMAGE_MB,
            "max_side": config.OCR_MAX_SIDE,
            "fuzzy_min": config.QMATCH_FUZZY_MIN,
        },
    }


def _ensure_upload_dir():
    os.makedirs(UPLOAD_DIR, exist_ok=True)


def _cleanup_uploads():
    """刪除超過 TTL 的暫存圖片（每次上傳時順便清理）。"""
    _ensure_upload_dir()
    now = time.time()
    for path in glob.glob(os.path.join(UPLOAD_DIR, "*")):
        try:
            if now - os.path.getmtime(path) > UPLOAD_TTL_SEC:
                os.remove(path)
        except OSError:
            pass


def save_upload(data_url):
    """驗證並暫存圖片；回傳 upload_id 與尺寸（不啟動 OCR）。"""
    if not isinstance(data_url, str) or not data_url.strip():
        raise SnapError("empty_image", "Please choose an image.", 400)
    try:
        raw = ocr.decode_data_url(data_url)
        meta = ocr.inspect_bytes(raw)
    except ocr.OCRInvalidImage as exc:
        raise SnapError(str(exc), "Invalid image.", 400)
    except Exception as exc:
        log.exception("image inspection failed")
        raise SnapError("invalid_image", "%s: %s" % (type(exc).__name__, exc), 400)

    _ensure_upload_dir()
    _cleanup_uploads()
    uid = uuid.uuid4().hex
    ext = _EXT.get(meta["format"], "png")
    path = os.path.join(UPLOAD_DIR, "%s.%s" % (uid, ext))
    with open(path, "wb") as fp:
        fp.write(raw)
    return {
        "upload_id": uid,
        "format": meta["format"],
        "width": meta["width"],
        "height": meta["height"],
        "size": meta["size"],
        "filename": "question." + ext,
    }


def _upload_path(upload_id):
    if not isinstance(upload_id, str) or not _UID_RE.match(upload_id):
        raise SnapError("upload_not_found", "Upload not found.", 404)
    matches = glob.glob(os.path.join(UPLOAD_DIR, upload_id + ".*"))
    if not matches:
        raise SnapError("upload_not_found", "Upload not found or expired.", 404)
    return matches[0]


def read_upload(upload_id):
    path = _upload_path(upload_id)
    try:
        with open(path, "rb") as fp:
            return fp.read()
    except OSError:
        raise SnapError("upload_not_found", "Upload not found or expired.", 404)


def delete_upload(upload_id):
    if not isinstance(upload_id, str) or not _UID_RE.match(upload_id):
        return False
    for path in glob.glob(os.path.join(UPLOAD_DIR, upload_id + ".*")):
        try:
            os.remove(path)
        except OSError:
            pass
    return True


def recognize(data_url=None, upload_id=None):
    """圖片（data URL 或已上傳的 upload_id）→ OCR 結果。"""
    if upload_id:
        if not isinstance(upload_id, str):
            raise SnapError("upload_not_found", "Upload not found.", 404)
        raw = read_upload(upload_id)
    elif isinstance(data_url, str) and data_url.strip():
        raw = None
    else:
        raise SnapError("empty_image", "Please choose an image.", 400)
    try:
        result = ocr.recognize_bytes(raw) if raw is not None else ocr.recognize(data_url)
    except ocr.OCRInvalidImage as exc:
        raise SnapError(str(exc), "Invalid image.", 400)
    except ocr.OCRUnavailable as exc:
        raise SnapError("ocr_unavailable", str(exc), 503)
    except ocr.OCRFailed as exc:
        raise SnapError("ocr_failed", str(exc), 500)
    except SnapError:
        raise
    except Exception as exc:
        log.exception("unexpected OCR error")
        raise SnapError("ocr_failed", "%s: %s" % (type(exc).__name__, exc), 500)
    return result


def _sniff_mime(raw):
    """依檔案內容判斷 MIME；上傳端與 data URL 共用，避免只信副檔名。"""
    if raw.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if raw.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(raw) >= 12 and raw[:4] == b"RIFF" and raw[8:12] == b"WEBP":
        return "image/webp"
    return ""


def _solve_image(image=None, upload_id=None):
    """取得要給視覺模型的原圖 bytes 與 MIME（data URL 或先前上傳的 upload_id）。"""
    if upload_id:
        if not isinstance(upload_id, str):
            raise SnapError("upload_not_found", "Upload not found.", 404)
        raw = read_upload(upload_id)
    elif isinstance(image, str) and image.strip():
        try:
            raw = ocr.decode_data_url(image)
        except ocr.OCRInvalidImage as exc:
            raise SnapError(str(exc), "Invalid image.", 400)
    elif image is not None and not isinstance(image, str):
        raise SnapError("invalid_image", "Invalid image.", 400)
    else:
        raise SnapError("empty_image", "Please choose an image.", 400)

    mime = _sniff_mime(raw)
    if not mime:
        raise SnapError("invalid_image", "Invalid image.", 400)
    limit = int(config.OCR_MAX_IMAGE_MB * 1024 * 1024)
    if len(raw) > limit:
        raise SnapError("image_too_large", "Image is too large.", 400)
    return raw, mime


def solve(image=None, upload_id=None, question_index=None, question_hint=None, ocr_text=None):
    """原圖 → 華為雲 MaaS 視覺模型 → 答案與解題步驟。

    即使 OCR 沒有文字，只要圖片有效就照樣送視覺模型；OCR 不參與這個呼叫，
    避免 OCR 未安裝或辨識失敗時連帶讓看圖解題失效。
    """
    if question_index is not None and question_index != "":
        try:
            question_index = int(question_index)
        except (TypeError, ValueError):
            raise SnapError("invalid_question_index", "Invalid question number.", 400)
        if question_index < 1 or question_index > 99:
            raise SnapError("invalid_question_index", "Invalid question number.", 400)
    else:
        question_index = None

    raw, mime = _solve_image(image=image, upload_id=upload_id)
    try:
        return vision.solve(
            raw, mime,
            question_index=question_index,
            question_hint=question_hint,
            ocr_text=ocr_text,
        )
    except vision.VisionNotConfigured as exc:
        raise SnapError(exc.code, exc.message, exc.http_status)
    except vision.VisionError as exc:
        raise SnapError(exc.code, exc.message, exc.http_status)
    except Exception as exc:
        log.exception("unexpected vision solve error")
        raise SnapError("solve_failed", "%s: %s" % (type(exc).__name__, exc), 500)


def search(text, options=None):
    if not isinstance(text, str):
        text = ""
    text = text.strip()
    if options is not None and not isinstance(options, list):
        options = None
    if not text:
        raise SnapError("empty_query", "Please confirm the question text first.")
    if len(text) > MAX_QUESTION_CHARS:
        text = text[:MAX_QUESTION_CHARS]
    try:
        result = matcher.search(text, options=options)
    except Exception as exc:
        log.exception("question bank search failed")
        raise SnapError("search_failed", "%s: %s" % (type(exc).__name__, exc), 500)

    similar = []
    similar_enabled = embeddings.enabled()
    similar_status = embeddings.status()
    if result.get("status") != "found":
        try:
            similar = embeddings.search(text)
        except Exception:
            similar = []
    result["similar"] = similar
    result["similar_enabled"] = bool(similar_enabled)
    result["similar_ready"] = bool(similar_status.get("indexed"))
    result["similar_error"] = similar_status.get("error")
    return result


def context_from_result(result, chosen=None):
    """把搜尋結果轉成聊天上下文（優先題庫原題，其次學生選定的候選題）。"""
    if chosen:
        rec = chosen
        is_original = False
        source = "qbank_candidate"
    elif result.get("original"):
        rec = result["original"]
        is_original = True
        source = "qbank"
    else:
        q = result.get("query") or {}
        return {
            "text": q.get("text") or q.get("stem") or "",
            "options": q.get("options") or [],
            "question_id": None,
            "subject": "",
            "source": "ocr",
            "bank_answer": "",
            "bank_explanation": "",
            "is_original": False,
        }

    options = rec.get("options") or []
    text = rec.get("question") or ""
    if not text and options:
        text = (rec.get("stem") or "") + "\n" + "\n".join(
            "%s. %s" % (o.get("label") or "", o.get("text") or "") for o in options
        )
    return {
        "text": text,
        "options": options,
        "question_id": rec.get("id") if is_original else None,
        "candidate_id": rec.get("id") if not is_original else None,
        "subject": rec.get("subject") or "",
        "source": source,
        "bank_answer": rec.get("answer") or "",
        "bank_explanation": rec.get("explanation") or "",
        "is_original": is_original,
    }


def on_question_changed(question_id, deleted=False):
    """題庫異動時同步第一階段快取與第二階段索引；未啟用時 no-op。"""
    matcher.invalidate()
    try:
        if deleted:
            embeddings.remove_question(question_id)
        else:
            embeddings.index_question(question_id)
    except Exception:
        log.exception("embedding index update failed for question %s", question_id)
