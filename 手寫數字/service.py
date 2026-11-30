"""手寫數字辨識服務：載入 checkpoint、驗證、前處理與推論。"""
from __future__ import annotations

import json
import logging
import os
import time
from typing import Dict, Optional

import config

from .model import DigitModel, ModelError
from .preprocess import PreprocessError, preprocess_data_url

log = logging.getLogger(__name__)

DEFAULT_MODEL = "base_mnist.ckpt"


class DigitError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def _read_report() -> Dict[str, object]:
    path = config.DIGIT_REPORT_PATH
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as fp:
            data = json.load(fp)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _resolve_model_path() -> tuple[str, str]:
    """回傳 (路徑, 選擇來源)。環境變數優先，其次實測報告，最後預設。"""
    if config.DIGIT_MODEL_PATH:
        return os.path.abspath(config.DIGIT_MODEL_PATH), "env:DIGIT_MODEL_PATH"
    report = _read_report()
    selected = str(report.get("selected") or "").strip()
    if selected:
        candidate = os.path.join(config.DIGIT_MODEL_DIR, os.path.basename(selected))
        if os.path.isfile(candidate):
            return candidate, "model_report.json"
    return os.path.join(config.DIGIT_MODEL_DIR, DEFAULT_MODEL), "default"


class DigitService:
    def __init__(self) -> None:
        self.model: Optional[DigitModel] = None
        self.error: str = ""
        self.selection_source: str = ""
        self.model_path: str = ""

    def load(self, path: Optional[str] = None) -> Dict[str, object]:
        if path:
            self.model_path = os.path.abspath(path)
            self.selection_source = "explicit"
        else:
            self.model_path, self.selection_source = _resolve_model_path()
        try:
            self.model = DigitModel(self.model_path)
            self.error = ""
            log.info(
                "手寫數字模型已載入：%s（%s）",
                os.path.basename(self.model_path),
                self.selection_source,
            )
        except (ModelError, OSError, ValueError) as exc:
            self.model = None
            self.error = str(exc)
            log.error("手寫數字模型載入失敗：%s", exc)
        return self.status()

    def warm_up(self) -> Dict[str, object]:
        return self.load()

    def status(self) -> Dict[str, object]:
        report = _read_report()
        selected = str(report.get("selected") or "")
        metrics = {}
        models = report.get("models") if isinstance(report.get("models"), dict) else {}
        if selected and isinstance(models.get(selected), dict):
            metrics = models[selected]
        status: Dict[str, object] = {
            "available": self.model is not None,
            "error": self.error,
            "selection": {
                "source": self.selection_source,
                "file": os.path.basename(self.model_path) if self.model_path else "",
                "report_selected": selected,
            },
            "input": {
                "size": [28, 28],
                "channels": 1,
                "normalization": "pixel/255",
                "background": "black",
                "ink": "white",
                "crop": "single digit",
            },
            "class_mapping": {str(i): str(i) for i in range(10)},
            "metrics": metrics,
            "report": {
                "test_set": report.get("test_set", ""),
                "count": report.get("count", 0),
                "generated_at": report.get("generated_at", ""),
            },
        }
        if self.model is not None:
            status["model"] = self.model.status()
        return status

    def predict(self, data_url: str) -> Dict[str, object]:
        if self.model is None:
            raise DigitError(
                "model_unavailable",
                "手寫數字模型尚未成功載入，請聯絡管理員檢查 checkpoint。",
                503,
            )
        if not isinstance(data_url, str) or not data_url.strip():
            raise DigitError("empty_image", "請先選擇一張數字照片。", 400)
        started = time.perf_counter()
        try:
            prepared = preprocess_data_url(data_url)
        except PreprocessError as exc:
            raise DigitError(exc.code, exc.message, 400) from exc
        except Exception as exc:
            log.exception("digit preprocess failed")
            raise DigitError("preprocess_failed", "圖片前處理失敗，請換一張再試。", 400) from exc
        try:
            result = self.model.predict(prepared["array"])
        except ModelError as exc:
            raise DigitError("inference_failed", str(exc), 500) from exc
        except Exception as exc:
            log.exception("digit inference failed")
            raise DigitError("inference_failed", "模型推論失敗：%s" % str(exc)[:200], 500) from exc
        result.update({
            "model": self.model.filename,
            "preview": prepared["preview"],
            "preprocess": {
                "original_size": prepared["original_size"],
                "crop_size": prepared["crop_size"],
                "inverted": prepared["inverted"],
                "normalization": prepared["normalization"],
                "stats": prepared["stats"],
            },
            "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
        })
        return result


digit_service = DigitService()
