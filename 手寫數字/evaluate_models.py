"""比較兩個 checkpoint，並把實測結果寫成 model_report.json。

用法（在專案根目錄）：
    python 手寫數字/evaluate_models.py
    python 手寫數字/evaluate_models.py --limit 2000   # 只做快速檢查

預設使用 手寫數字/data/mnist/ 的官方 MNIST t10k 測試圖片（10,000 張）。
這批圖片只用來評估，不參與任何訓練；但專案沒有訓練程式，無法從程式碼
證明 checkpoint 的訓練流程「絕對」沒有看過這批測試圖，報告中會明確標示。
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import struct
import sys
import time
from datetime import datetime, timezone
from typing import Dict, List, Tuple

import numpy as np

# 允許直接執行 `python 手寫數字/evaluate_models.py`。
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from 手寫數字.model import DigitModel  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(HERE, "data", "mnist")
MODEL_DIR = os.path.join(HERE, "models")
IMAGE_FILE = "t10k-images-idx3-ubyte.gz"
LABEL_FILE = "t10k-labels-idx1-ubyte.gz"
MODELS = ("base_mnist.ckpt", "final_digit.ckpt")


def load_mnist(limit: int = 0) -> Tuple[np.ndarray, np.ndarray]:
    image_path = os.path.join(DATA_DIR, IMAGE_FILE)
    label_path = os.path.join(DATA_DIR, LABEL_FILE)
    if not os.path.isfile(image_path) or not os.path.isfile(label_path):
        raise SystemExit(
            "找不到 MNIST 測試資料：\n  %s\n  %s\n"
            "請從 https://storage.googleapis.com/cvdf-datasets/mnist/ 下載後放進 %s。"
            % (image_path, label_path, DATA_DIR)
        )
    with gzip.open(image_path, "rb") as fp:
        magic, count, rows, cols = struct.unpack(">IIII", fp.read(16))
        if magic != 2051:
            raise SystemExit("MNIST image magic 不正確：%s" % magic)
        images = np.frombuffer(fp.read(), dtype=np.uint8).reshape(count, rows, cols)
    with gzip.open(label_path, "rb") as fp:
        magic, count2 = struct.unpack(">II", fp.read(8))
        if magic != 2049 or count2 != count:
            raise SystemExit("MNIST label 檔不正確")
        labels = np.frombuffer(fp.read(), dtype=np.uint8)
    if limit and limit > 0:
        images, labels = images[:limit], labels[:limit]
    return images, labels


def normalize(images: np.ndarray, mode: str) -> np.ndarray:
    x = images.astype(np.float32) / 255.0
    if mode == "unit":
        return x[:, None, :, :]
    if mode == "mnist":
        return ((x - 0.1307) / 0.3081)[:, None, :, :]
    if mode == "half":
        return ((x - 0.5) / 0.5)[:, None, :, :]
    raise ValueError(mode)


def confusion_matrix(labels: np.ndarray, predictions: np.ndarray) -> np.ndarray:
    matrix = np.zeros((10, 10), dtype=np.int64)
    for actual, predicted in zip(labels, predictions):
        matrix[int(actual), int(predicted)] += 1
    return matrix


def metrics_for(matrix: np.ndarray) -> Dict[str, object]:
    total = int(matrix.sum())
    correct = int(np.trace(matrix))
    per_class = []
    for digit in range(10):
        support = int(matrix[digit].sum())
        hit = int(matrix[digit, digit])
        per_class.append({
            "digit": digit,
            "support": support,
            "correct": hit,
            "recall": round(hit / support, 6) if support else 0.0,
        })
    confusions = [
        {"true": int(actual), "predicted": int(predicted), "count": int(matrix[actual, predicted])}
        for actual in range(10)
        for predicted in range(10)
        if actual != predicted and matrix[actual, predicted] > 0
    ]
    confusions.sort(key=lambda item: item["count"], reverse=True)
    return {
        "count": total,
        "correct": correct,
        "accuracy": round(correct / total, 6) if total else 0.0,
        "per_class": per_class,
        "top_confusions": confusions[:12],
    }


def evaluate(model: DigitModel, images: np.ndarray, labels: np.ndarray, mode: str) -> Dict[str, object]:
    started = time.perf_counter()
    probabilities = model.predict_proba(normalize(images, mode), batch_size=128)
    predictions = probabilities.argmax(axis=1)
    matrix = confusion_matrix(labels, predictions)
    result = metrics_for(matrix)
    result["normalization"] = mode
    result["elapsed_sec"] = round(time.perf_counter() - started, 2)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0, help="只評估前 N 張（0 = 全部）")
    args = parser.parse_args()
    images, labels = load_mnist(args.limit)
    print("測試圖片：%d 張（MNIST t10k）" % len(labels))

    report: Dict[str, object] = {
        "test_set": "MNIST t10k（官方測試集）",
        "count": int(len(labels)),
        "full_test_set": not bool(args.limit),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "inference": "NumPy float32；BatchNorm inference 模式（eps=1e-5）",
        "input_preprocessing": (
            "灰階、黑底白字、筆畫 bounding box 置中、等比例縮到 20×20 後貼到 28×28、pixel/255"
        ),
        "training_settings_status": (
            "推論架構、前處理與正規化由 checkpoint 形狀與實測還原；"
            "專案未提供訓練 Notebook／腳本，因此無法核對原始 transform、class mapping 與訓練資料切分。"
        ),
        "assumption": (
            "假設 checkpoint 未使用這批 MNIST t10k 測試圖片訓練；"
            "因訓練程式缺失，無法從程式碼完全證明。"
        ),
        "normalizations": {},
        "models": {},
    }

    for filename in MODELS:
        path = os.path.join(MODEL_DIR, filename)
        if not os.path.isfile(path):
            raise SystemExit("找不到模型：%s" % path)
        print("\n載入 %s…" % filename)
        model = DigitModel(path)
        verification = model.verification
        print("  權重核對：%d/%d tensors，sha256=%s" % (
            verification["tensor_count"], verification["expected_tensor_count"],
            str(verification["sha256"])[:16] + "…",
        ))
        comparisons = {}
        for mode in ("unit", "mnist", "half"):
            print("  評估 normalization=%s…" % mode)
            comparisons[mode] = evaluate(model, images, labels, mode)
            print("    accuracy=%.4f（%d/%d）" % (
                comparisons[mode]["accuracy"], comparisons[mode]["correct"], comparisons[mode]["count"],
            ))
        primary = comparisons["unit"]
        report["normalizations"][filename] = {
            mode: {
                "accuracy": comparisons[mode]["accuracy"],
                "correct": comparisons[mode]["correct"],
                "count": comparisons[mode]["count"],
            }
            for mode in comparisons
        }
        report["models"][filename] = {
            "accuracy": primary["accuracy"],
            "correct": primary["correct"],
            "count": primary["count"],
            "normalization": "unit",
            "per_class": primary["per_class"],
            "top_confusions": primary["top_confusions"],
            "elapsed_sec": primary["elapsed_sec"],
            "verification": verification,
        }

    selected = max(
        MODELS,
        key=lambda name: (report["models"][name]["accuracy"], report["models"][name]["correct"]),
    )
    runner_up = [name for name in MODELS if name != selected][0]
    report["selected"] = selected
    report["selection_reason"] = (
        "%s 的實測 accuracy 為 %.4f（%d/%d），高於 %s 的 %.4f（%d/%d），因此部署 %s。"
        % (
            selected,
            report["models"][selected]["accuracy"],
            report["models"][selected]["correct"],
            report["models"][selected]["count"],
            runner_up,
            report["models"][runner_up]["accuracy"],
            report["models"][runner_up]["correct"],
            report["models"][runner_up]["count"],
            selected,
        )
    )
    report["most_confused"] = {
        filename: report["models"][filename]["top_confusions"][:5]
        for filename in MODELS
    }

    os.makedirs(MODEL_DIR, exist_ok=True)
    out_path = os.path.join(MODEL_DIR, "model_report.json")
    with open(out_path, "w", encoding="utf-8") as fp:
        json.dump(report, fp, ensure_ascii=False, indent=2)
        fp.write("\n")
    print("\n部署版本：%s" % selected)
    print("報告：%s" % out_path)
    print("最常混淆（%s）：%s" % (selected, report["models"][selected]["top_confusions"][:5]))


if __name__ == "__main__":
    main()
