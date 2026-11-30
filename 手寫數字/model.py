"""以 NumPy 執行 checkpoint 的 CNN 推論。

網路結構由 checkpoint 的 tensor 名稱與形狀還原（訓練程式未隨專案提供）：

    28×28 灰階 → Conv3×3(1→32, padding=1, 無 bias) → BatchNorm(32) → ReLU
    → MaxPool2 → Conv3×3(32→64, padding=1, 無 bias) → BatchNorm(64) → ReLU
    → MaxPool2 → Flatten(3136) → Linear(128) → ReLU → Linear(10)

BatchNorm 使用 checkpoint 內的 moving_mean／moving_variance／gamma／beta，
固定 inference 模式（eps=1e-5）；不使用 dropout。輸出索引 0–9 直接對應數字。
"""
from __future__ import annotations

import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from .checkpoint import CheckpointError, load_checkpoint, sha256_file

# 名稱 → 形狀。卷積沒有 bias，這是 checkpoint 的實際內容，不能自行補一個
# 會被載入的 bias 參數；推論時以 0 處理即可。
EXPECTED_SHAPES: Dict[str, Tuple[int, ...]] = {
    "features.0.weight": (32, 1, 3, 3),
    "features.1.moving_mean": (32,),
    "features.1.moving_variance": (32,),
    "features.1.gamma": (32,),
    "features.1.beta": (32,),
    "features.4.weight": (64, 32, 3, 3),
    "features.5.moving_mean": (64,),
    "features.5.moving_variance": (64,),
    "features.5.gamma": (64,),
    "features.5.beta": (64,),
    "classifier.0.weight": (128, 3136),
    "classifier.0.bias": (128,),
    "classifier.3.weight": (10, 128),
    "classifier.3.bias": (10,),
}

BN_EPS = 1e-5
CLASS_LABELS = tuple(str(i) for i in range(10))


class ModelError(RuntimeError):
    """checkpoint 內容與推論網路不相容。"""


def _conv_bn_relu(x: np.ndarray, weights: Dict[str, np.ndarray], conv_name: str,
                  bn_name: str) -> np.ndarray:
    """3×3、padding=1、無 bias 卷積 + inference BatchNorm + ReLU。"""
    w = weights[conv_name + ".weight"]
    xp = np.pad(x, ((0, 0), (0, 0), (1, 1), (1, 1)), mode="constant")
    windows = np.lib.stride_tricks.sliding_window_view(xp, (3, 3), axis=(2, 3))
    # windows: N,C,H,W,3,3；w: O,C,3,3 → N,O,H,W
    out = np.einsum("nchwij,ocij->nohw", windows, w, optimize=True)
    bias = weights.get(conv_name + ".bias")
    if bias is not None:
        out = out + bias[None, :, None, None]
    mean = weights[bn_name + ".moving_mean"][None, :, None, None]
    variance = weights[bn_name + ".moving_variance"][None, :, None, None]
    gamma = weights[bn_name + ".gamma"][None, :, None, None]
    beta = weights[bn_name + ".beta"][None, :, None, None]
    out = (out - mean) / np.sqrt(variance + BN_EPS) * gamma + beta
    return np.maximum(out, 0, out=out)


def _max_pool2(x: np.ndarray) -> np.ndarray:
    n, c, h, w = x.shape
    if h % 2 or w % 2:
        raise ModelError("MaxPool 輸入必須是偶數尺寸，實際為 %dx%d" % (h, w))
    return x.reshape(n, c, h // 2, 2, w // 2, 2).max(axis=(3, 5))


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - logits.max(axis=1, keepdims=True)
    exp = np.exp(shifted)
    return exp / exp.sum(axis=1, keepdims=True)


class DigitModel:
    """單一 checkpoint 的推論包裝。"""

    def __init__(self, path: str, load: bool = True):
        self.path = os.path.abspath(path)
        self.filename = os.path.basename(self.path)
        self.weights: Dict[str, np.ndarray] = {}
        self.verification: Dict[str, object] = {}
        if load:
            self.load()

    def load(self) -> None:
        try:
            weights = load_checkpoint(self.path)
        except CheckpointError as exc:
            raise ModelError(str(exc)) from exc
        self.weights = weights
        self.verification = self._verify_weights(weights)

    def _verify_weights(self, weights: Dict[str, np.ndarray]) -> Dict[str, object]:
        missing = [name for name in EXPECTED_SHAPES if name not in weights]
        wrong_shapes = []
        for name, expected in EXPECTED_SHAPES.items():
            if name in weights and tuple(weights[name].shape) != expected:
                wrong_shapes.append({
                    "name": name,
                    "expected": list(expected),
                    "actual": list(weights[name].shape),
                })
        unexpected = sorted(set(weights) - set(EXPECTED_SHAPES))
        non_finite = []
        for name in EXPECTED_SHAPES:
            arr = weights.get(name)
            if arr is not None and not np.isfinite(arr).all():
                non_finite.append(name)
        if missing or wrong_shapes:
            parts = []
            if missing:
                parts.append("缺少 tensor：%s" % ", ".join(missing))
            if wrong_shapes:
                parts.append("形狀不符：%s" % wrong_shapes)
            raise ModelError("checkpoint 與模型結構不匹配；" + "；".join(parts))
        if non_finite:
            raise ModelError("checkpoint 含 NaN/Inf：%s" % ", ".join(non_finite))
        return {
            "ok": True,
            "tensor_count": len(weights),
            "expected_tensor_count": len(EXPECTED_SHAPES),
            "missing": missing,
            "unexpected": unexpected,
            "shape_mismatch": wrong_shapes,
            "non_finite": non_finite,
            "sha256": sha256_file(self.path),
            "bytes": os.path.getsize(self.path),
            "architecture": {
                "input": [1, 28, 28],
                "conv1": [32, 1, 3, 3],
                "conv2": [64, 32, 3, 3],
                "flatten": 3136,
                "hidden": 128,
                "classes": 10,
                "batch_norm_eps": BN_EPS,
                "inference_mode": True,
            },
            "class_mapping": {str(i): str(i) for i in range(10)},
        }

    def forward_logits(self, images: np.ndarray) -> np.ndarray:
        """images: N×28×28 或 N×1×28×28；回傳 N×10 logits。"""
        x = np.asarray(images, dtype=np.float32)
        if x.ndim == 3:
            x = x[:, None, :, :]
        if x.ndim != 4 or x.shape[1:] != (1, 28, 28):
            raise ModelError("輸入形狀必須是 N×1×28×28，實際為 %r" % (x.shape,))
        if not np.isfinite(x).all():
            raise ModelError("輸入含 NaN/Inf")
        x = _conv_bn_relu(x, self.weights, "features.0", "features.1")
        x = _max_pool2(x)
        x = _conv_bn_relu(x, self.weights, "features.4", "features.5")
        x = _max_pool2(x)
        x = x.reshape(x.shape[0], -1)
        x = np.maximum(
            x @ self.weights["classifier.0.weight"].T + self.weights["classifier.0.bias"],
            0,
        )
        return x @ self.weights["classifier.3.weight"].T + self.weights["classifier.3.bias"]

    def predict_proba(self, images: np.ndarray, batch_size: int = 128) -> np.ndarray:
        """回傳 N×10 機率；分批以控制記憶體。"""
        x = np.asarray(images, dtype=np.float32)
        if x.ndim == 3:
            x = x[:, None, :, :]
        if x.shape[0] == 0:
            return np.zeros((0, 10), dtype=np.float32)
        chunks: List[np.ndarray] = []
        for start in range(0, x.shape[0], max(1, int(batch_size))):
            chunks.append(_softmax(self.forward_logits(x[start:start + batch_size])))
        return np.concatenate(chunks, axis=0)

    def predict(self, image: np.ndarray) -> Dict[str, object]:
        """單張 28×28（或 1×28×28）→ 預測、信心與前 3 名。"""
        x = np.asarray(image, dtype=np.float32)
        if x.ndim == 2:
            x = x[None, None, :, :]
        elif x.ndim == 3:
            x = x[None, :, :, :]
        probs = self.predict_proba(x)[0]
        order = np.argsort(probs)[::-1]
        top3 = [
            {"label": int(i), "confidence": round(float(probs[i]), 6)}
            for i in top3_indices(order)
        ]
        label = int(order[0])
        return {
            "prediction": label,
            "label": str(label),
            "confidence": round(float(probs[label]), 6),
            "probabilities": [round(float(v), 6) for v in probs],
            "top3": top3,
        }

    def status(self) -> Dict[str, object]:
        return {
            "loaded": True,
            "file": self.filename,
            "path": self.path,
            "verification": self.verification,
        }


def top3_indices(order: Sequence[int]) -> List[int]:
    """分開成函式，讓 predict 的排版與 Python 版本相容。"""
    return [int(v) for v in list(order)[:3]]
