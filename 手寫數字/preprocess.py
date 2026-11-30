"""手寫數字照片 → 28×28、黑底白字、除以 255 的模型輸入。

checkpoint 的訓練程式沒有提供，因此這裡採用的前處理是依 MNIST 慣例與
實測結果還原：灰階、自動對比、把「淺色紙／深色筆」轉成「黑底白字」、
依筆畫 bounding box 置中、等比例縮到 20×20 後貼到 28×28，最後除以 255。
不使用 0.1307/0.3081：實測該正規化會讓兩個 checkpoint 的準確率大幅下降。
"""
from __future__ import annotations

import base64
import binascii
import io
import re
from typing import Dict, Optional, Tuple

import numpy as np
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

MAX_IMAGE_BYTES = 8 * 1024 * 1024
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
_DATA_URL_RE = re.compile(r"^data:(image/(?:jpeg|jpg|png|webp));base64,(.+)$", re.IGNORECASE | re.DOTALL)


class PreprocessError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def decode_data_url(data_url: str) -> bytes:
    if not isinstance(data_url, str) or not data_url.strip():
        raise PreprocessError("empty_image", "請先選擇一張數字照片。")
    match = _DATA_URL_RE.match(data_url.strip())
    if not match:
        raise PreprocessError("invalid_image", "圖片格式必須是 JPEG、PNG 或 WebP。")
    payload = re.sub(r"\s+", "", match.group(2))
    try:
        raw = base64.b64decode(payload, validate=True)
    except (binascii.Error, ValueError) as exc:
        raise PreprocessError("invalid_image", "圖片資料不是有效的 base64。") from exc
    if not raw:
        raise PreprocessError("empty_image", "圖片是空的。")
    if len(raw) > MAX_IMAGE_BYTES:
        raise PreprocessError("image_too_large", "圖片不可超過 8 MB。")
    return raw


def load_image(raw: bytes) -> Image.Image:
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = (probe.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                raise PreprocessError("invalid_image", "只接受 JPEG、PNG 或 WebP 圖片。")
            probe.verify()
        image = Image.open(io.BytesIO(raw))
        image.load()
    except PreprocessError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise PreprocessError("invalid_image", "無法讀取這張圖片，請換一張再試。") from exc
    image = ImageOps.exif_transpose(image)
    if image.width < 8 or image.height < 8:
        raise PreprocessError("image_too_small", "圖片太小，請重新拍攝。")
    if image.width * image.height > 40_000_000:
        raise PreprocessError("image_too_large", "圖片像素過大，請先縮小再上傳。")
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        image = Image.alpha_composite(background, rgba)
    return image.convert("L")


def _otsu_threshold(values: np.ndarray) -> int:
    hist = np.bincount(values.ravel(), minlength=256).astype(np.float64)
    total = hist.sum()
    if total <= 0:
        return 127
    omega = np.cumsum(hist)
    mu = np.cumsum(hist * np.arange(256))
    mu_total = mu[-1]
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (mu_total * omega - mu) ** 2 / (omega * (total - omega))
    between[~np.isfinite(between)] = -1
    return int(np.argmax(between))


def _border_and_center(gray: np.ndarray) -> Tuple[float, float]:
    h, w = gray.shape
    band = max(1, min(h, w) // 40)
    border = np.concatenate([
        gray[:band, :].ravel(),
        gray[-band:, :].ravel(),
        gray[:, :band].ravel(),
        gray[:, -band:].ravel(),
    ])
    y0, y1 = int(h * 0.25), int(h * 0.75)
    x0, x1 = int(w * 0.25), int(w * 0.75)
    center = gray[y0:y1, x0:x1].ravel()
    return float(np.median(border)), float(np.median(center))


def _flatten_illumination(gray: Image.Image) -> Image.Image:
    """移除紙張陰影／不均勻光線，避免把背景一起當成筆畫。

    在「黑底白字」影像上，用最小值濾波估計暗背景，再用模糊平滑，
    最後以原圖減背景留下亮筆畫。只在大範圍光照不均時才需要，但對
    手機照片（陰影、斜拍）比單純 global autocontrast 穩定很多。
    """
    w, h = gray.size
    smallest = max(9, (min(w, h) // 12) | 1)
    size = min(51, smallest)
    if size % 2 == 0:
        size += 1
    background = gray.filter(ImageFilter.MinFilter(size))
    background = background.filter(ImageFilter.GaussianBlur(max(3, min(w, h) // 45)))
    arr = np.asarray(gray, dtype=np.int16) - np.asarray(background, dtype=np.int16)
    arr = np.clip(arr, 0, 255).astype(np.uint8)
    return ImageOps.autocontrast(Image.fromarray(arr), cutoff=1)


def _to_black_background(gray: Image.Image) -> Tuple[Image.Image, bool, Dict[str, float]]:
    """把一般的「白紙黑字」轉成模型看過的黑底白字。"""
    arr = np.asarray(gray, dtype=np.uint8)
    border, center = _border_and_center(arr)
    whole = float(np.median(arr))
    if border > 127:
        inverted = center < border - 10 or whole > 127
    elif center > border + 35 and whole < 140:
        # 深色背景、淺色筆畫（例如黑板白粉筆）。
        inverted = False
    else:
        inverted = whole > 127
    if inverted:
        gray = ImageOps.invert(gray)
    # 去掉極端亮暗點後拉伸，讓鉛筆／陰影下的筆畫也進入可用灰階。
    gray = ImageOps.autocontrast(gray, cutoff=1)
    gray = _flatten_illumination(gray)
    return gray, inverted, {"border_median": border, "center_median": center, "median": whole}


def _crop_ink(gray: Image.Image) -> Tuple[Image.Image, Dict[str, object]]:
    arr = np.asarray(gray, dtype=np.uint8)
    threshold = _otsu_threshold(arr)
    # 只用來找 bounding box；真正的模型輸入仍保留灰階抗鋸齒。
    mask_threshold = max(18, int(threshold * 0.55))
    mask = arr > mask_threshold
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        raise PreprocessError("no_digit", "框選範圍內看不到清楚的數字筆畫。")
    x0, x1 = int(xs.min()), int(xs.max()) + 1
    y0, y1 = int(ys.min()), int(ys.max()) + 1
    if x1 - x0 < 3 or y1 - y0 < 3:
        raise PreprocessError("no_digit", "數字筆畫太小，請靠近一點或重新框選。")
    # 允許學生把框拉得很緊（單一數字佔滿裁切圖是合理的）；只有在
    # 幾乎整張圖都被當成筆畫時，才比較可能是背景反轉／分割失敗。
    if (x1 - x0) * (y1 - y0) > 0.999 * arr.size and mask.mean() > 0.65:
        raise PreprocessError("digit_too_large", "框選範圍幾乎整張都是筆畫，請重新框選一個數字。")
    # 加 1 px 邊界，避免貼邊裁切。
    x0 = max(0, x0 - 1)
    y0 = max(0, y0 - 1)
    x1 = min(arr.shape[1], x1 + 1)
    y1 = min(arr.shape[0], y1 + 1)
    cropped = gray.crop((x0, y0, x1, y1))
    return cropped, {
        "bbox": [x0, y0, x1, y1],
        "threshold": threshold,
        "mask_threshold": mask_threshold,
        "ink_ratio": round(float(mask.mean()), 6),
    }


def preprocess_image(image: Image.Image) -> Dict[str, object]:
    """回傳模型輸入、預覽圖與可診斷的前處理資訊。"""
    gray, inverted, stats = _to_black_background(image)
    cropped, crop_meta = _crop_ink(gray)
    w, h = cropped.size
    scale = 20.0 / max(w, h)
    new_w = max(1, min(20, int(round(w * scale))))
    new_h = max(1, min(20, int(round(h * scale))))
    resized = cropped.resize((new_w, new_h), Image.Resampling.LANCZOS)
    canvas = Image.new("L", (28, 28), 0)
    canvas.paste(resized, ((28 - new_w) // 2, (28 - new_h) // 2))
    # 推論時再依實際黑底白字的範圍做一次對比，避免整張偏灰。
    canvas = ImageOps.autocontrast(canvas, cutoff=0)
    array = np.asarray(canvas, dtype=np.float32)[None, :, :] / 255.0
    preview = canvas.resize((112, 112), Image.Resampling.NEAREST)
    buf = io.BytesIO()
    preview.save(buf, format="PNG")
    preview_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    return {
        "array": array,
        "preview": preview_url,
        "original_size": [image.width, image.height],
        "crop_size": [w, h],
        "inverted": inverted,
        "preprocessed_size": [28, 28],
        "normalization": "pixel/255",
        "stats": {**stats, **crop_meta},
    }


def preprocess_data_url(data_url: str) -> Dict[str, object]:
    raw = decode_data_url(data_url)
    image = load_image(raw)
    return preprocess_image(image)


def preprocess_bytes(raw: bytes) -> Dict[str, object]:
    if len(raw) > MAX_IMAGE_BYTES:
        raise PreprocessError("image_too_large", "圖片不可超過 8 MB。")
    image = load_image(raw)
    return preprocess_image(image)
