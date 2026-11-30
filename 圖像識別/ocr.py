"""PaddleOCR 封装（第一階段）。

模型只在第一次請求時載入／下載，之後重用同一個 engine。
影像不會落盤：data URL → bytes → PIL → numpy → PaddleOCR，請求結束即釋放。
"""
import base64
import binascii
import importlib.util
import io
import logging
import re
import threading

import config

from . import parser

log = logging.getLogger(__name__)

_MIME_RE = re.compile(r"^data:image/(jpeg|jpg|png|webp);base64,(.+)$", re.I | re.S)
_ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}

_ENGINE = None
_ENGINE_ERROR = None
_LOCK = threading.Lock()


class OCRUnavailable(RuntimeError):
    """PaddleOCR 未安裝或模型無法載入。"""


class OCRInvalidImage(ValueError):
    """圖片格式、大小或內容不合格。"""


class OCRFailed(RuntimeError):
    """OCR 執行失敗。"""


def installed():
    return bool(importlib.util.find_spec("paddleocr")) and bool(importlib.util.find_spec("paddle"))


def status():
    return {
        "enabled": bool(config.OCR_ENABLED),
        "installed": installed(),
        "ready": _ENGINE is not None,
        "lang": config.OCR_LANG,
        "device": config.OCR_DEVICE,
        "max_image_mb": config.OCR_MAX_IMAGE_MB,
        "error": _ENGINE_ERROR,
    }


def decode_data_url(data_url):
    """data URL → bytes；同時檢查 MIME、base64 與大小。"""
    m = _MIME_RE.match((data_url or "").strip())
    if not m:
        raise OCRInvalidImage("unsupported_image_type")
    try:
        raw = base64.b64decode(m.group(2), validate=True)
    except (binascii.Error, ValueError):
        raise OCRInvalidImage("invalid_base64")
    limit = int(config.OCR_MAX_IMAGE_MB * 1024 * 1024)
    if len(raw) > limit:
        raise OCRInvalidImage("image_too_large")
    if len(raw) < 64:
        raise OCRInvalidImage("image_empty")
    return raw


def _open_image(raw):
    """驗證並轉正（EXIF）後回傳 (PIL Image, format)。"""
    from PIL import Image, ImageOps

    limit = int(config.OCR_MAX_IMAGE_MB * 1024 * 1024)
    if len(raw or b"") > limit:
        raise OCRInvalidImage("image_too_large")
    if len(raw or b"") < 64:
        raise OCRInvalidImage("image_empty")
    try:
        img = Image.open(io.BytesIO(raw))
        img.load()
    except Exception:
        raise OCRInvalidImage("invalid_image")
    fmt = (img.format or "").upper()
    if fmt not in _ALLOWED_FORMATS:
        raise OCRInvalidImage("unsupported_image_type")
    try:
        img = ImageOps.exif_transpose(img)
    except Exception:
        pass
    if img.mode != "RGB":
        img = img.convert("RGB")
    w, h = img.size
    if w < 40 or h < 40:
        raise OCRInvalidImage("image_too_small")
    if w * h > 40_000_000:
        raise OCRInvalidImage("image_too_large")
    return img, fmt


def inspect_bytes(raw):
    """上傳階段用：只驗證與讀取尺寸，不載入 OCR 模型。"""
    img, fmt = _open_image(raw)
    return {
        "format": fmt,
        "width": int(img.width),
        "height": int(img.height),
        "size": len(raw),
    }


def _prepare_image(raw):
    from PIL import Image

    img, _fmt = _open_image(raw)
    w, h = img.size
    max_side = max(640, int(config.OCR_MAX_SIDE))
    if max(w, h) > max_side:
        scale = max_side / float(max(w, h))
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)

    # PaddleOCR / OpenCV 慣用 BGR；PIL 是 RGB
    arr = __import__("numpy").array(img)
    return arr[:, :, ::-1].copy()


def _build_engine():
    global _ENGINE, _ENGINE_ERROR
    if _ENGINE is not None:
        return _ENGINE
    if not config.OCR_ENABLED:
        raise OCRUnavailable("OCR is disabled (OCR_ENABLED=0).")
    if not installed():
        raise OCRUnavailable(
            "PaddleOCR is not installed. Run: pip install -r 圖像識別/requirements-ocr.txt"
        )
    with _LOCK:
        if _ENGINE is not None:
            return _ENGINE
        try:
            from paddleocr import PaddleOCR

            kwargs = {
                "lang": config.OCR_LANG,
                "use_doc_orientation_classify": False,
                "use_doc_unwarping": False,
                "use_textline_orientation": True,
                # Windows + Paddle 3.3 的 oneDNN/PIR 會拋
                # ConvertPirAttribute2RuntimeAttribute；關閉後可正常推論。
                "enable_mkldnn": bool(config.OCR_ENABLE_MKLDNN),
            }
            if config.OCR_DEVICE:
                kwargs["device"] = config.OCR_DEVICE
            try:
                _ENGINE = PaddleOCR(**kwargs)
            except TypeError:
                # PaddleOCR 2.x 參數不同
                _ENGINE = PaddleOCR(lang=config.OCR_LANG, use_angle_cls=True, show_log=False)
            _ENGINE_ERROR = None
        except Exception as exc:  # 模型下載失敗、依賴缺失等
            _ENGINE_ERROR = "%s: %s" % (type(exc).__name__, exc)
            log.exception("PaddleOCR engine init failed")
            raise OCRUnavailable(
                "PaddleOCR 模型載入失敗（首次使用需下載模型）。%s" % _ENGINE_ERROR
            )
    return _ENGINE


def reset_engine():
    """讓下一次請求重新載入模型（供重試按鈕或測試使用）。"""
    global _ENGINE, _ENGINE_ERROR
    with _LOCK:
        _ENGINE = None
        _ENGINE_ERROR = None


def _result_payload(res):
    """把 PaddleOCR 3.x 的 OCRResult 轉成 dict。"""
    if isinstance(res, dict):
        return res.get("res", res)
    for attr in ("json", "to_dict"):
        try:
            val = getattr(res, attr)
            data = val() if callable(val) else val
            if isinstance(data, dict):
                return data.get("res", data)
        except Exception:
            continue
    return None


def _extract_lines(results):
    """兼容 PaddleOCR 3.x（rec_texts/rec_scores/rec_polys）與 2.x 格式。"""
    lines = []
    for res in results or []:
        payload = _result_payload(res)
        if payload:
            texts = payload.get("rec_texts") or payload.get("texts") or []
            scores = payload.get("rec_scores") or payload.get("scores") or []
            boxes = payload.get("rec_polys") or payload.get("dt_polys") or payload.get("boxes") or []
            for i, text in enumerate(texts):
                if not (text or "").strip():
                    continue
                score = None
                try:
                    score = float(scores[i])
                except (IndexError, TypeError, ValueError):
                    pass
                box = None
                try:
                    box = boxes[i].tolist() if hasattr(boxes[i], "tolist") else boxes[i]
                except (IndexError, TypeError):
                    pass
                lines.append({"text": str(text).strip(), "score": score, "box": box})
            continue

        # 2.x: [[ [box, (text, score)], ... ]]
        try:
            entries = res[0] if isinstance(res, list) and res and isinstance(res[0], list) else res
            for entry in entries or []:
                box, rec = entry
                text, score = rec
                if (text or "").strip():
                    lines.append({"text": str(text).strip(), "score": float(score), "box": box})
        except Exception:
            continue
    return lines


def recognize_bytes(raw):
    """圖片 bytes → OCR 結果（含切題）。上傳端點與 data URL 共用。"""
    image = _prepare_image(raw)
    engine = _build_engine()
    try:
        with _LOCK:
            if hasattr(engine, "predict"):
                results = engine.predict(input=image)
            else:
                results = engine.ocr(image, cls=True)
    except Exception as exc:
        log.exception("PaddleOCR inference failed")
        raise OCRFailed("%s: %s" % (type(exc).__name__, exc))

    lines = _extract_lines(results)
    result = parser.build_result(lines)
    result["engine"] = "paddleocr"
    return result


def recognize(data_url):
    """data URL → OCR 結果（含切題）。"""
    return recognize_bytes(decode_data_url(data_url))


def warmup():
    """供安裝腳本／測試預先下載並載入模型。"""
    _build_engine()
    return status()
