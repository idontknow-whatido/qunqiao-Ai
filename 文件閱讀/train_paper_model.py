"""訓練論文句子功能分類模型。

用法（在專案根目錄）：
    python 文件閱讀/train_paper_model.py

資料包已解壓到 文件閱讀/data/real_chinese_papers/。若不存在，會嘗試從
專案根目錄的 real_chinese_papers.zip 解壓（只解到這個資料夾）。

流程：
1. 檢查 train.csv／validation.csv／test.csv 欄位與各類樣本數。
2. 只用 train.csv 擬合 TfidfVectorizer＋LinearSVC。
3. 在 validation.csv 上調整字元 n-gram 與 C。
4. 選定參數後只再用 train.csv 重新擬合，最後才評估 test.csv。
5. 以 joblib 儲存完整 Pipeline 與 model_metrics.json。
"""
import csv
import io
import json
import os
import sys
import zipfile
from collections import Counter
from datetime import datetime, timezone

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
DATA_DIR = os.path.join(BASE, "data", "real_chinese_papers")
ZIP_PATH = os.path.join(ROOT, "real_chinese_papers.zip")
MODEL_DIR = os.path.join(BASE, "models")
MODEL_PATH = os.path.join(MODEL_DIR, "paper_classifier.joblib")
METRICS_PATH = os.path.join(MODEL_DIR, "model_metrics.json")
LABELS = ["研究目的", "研究方法", "主要發現", "研究限制", "其他"]
SPLITS = ["train", "validation", "test"]


def ensure_dataset():
    if os.path.isdir(DATA_DIR) and os.path.isfile(os.path.join(DATA_DIR, "train.csv")):
        return DATA_DIR
    if not os.path.isfile(ZIP_PATH):
        raise SystemExit("找不到資料包：%s" % ZIP_PATH)
    os.makedirs(DATA_DIR, exist_ok=True)
    with zipfile.ZipFile(ZIP_PATH) as zf:
        for info in zf.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                raise SystemExit("資料包含不安全路徑：%s" % name)
        zf.extractall(DATA_DIR)
    return DATA_DIR


def load_rows(split):
    path = os.path.join(DATA_DIR, split + ".csv")
    with open(path, encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    required = {"paper_id", "section", "text", "label", "page"}
    if not rows:
        raise SystemExit("%s 是空的。" % path)
    missing = required - set(rows[0].keys())
    if missing:
        raise SystemExit("%s 缺少欄位：%s" % (path, ", ".join(sorted(missing))))
    for row in rows:
        row["text"] = (row.get("text") or "").strip()
        row["label"] = (row.get("label") or "").strip()
        row["section"] = (row.get("section") or "").strip()
        if not row["text"] or row["label"] not in LABELS:
            raise SystemExit("資料列格式不正確：%r" % row)
    return rows


def features(rows):
    # 把「摘要／正文」一起放進特徵；模型仍然只吃文字，但知道章節脈絡。
    return ["[%s] %s" % (r["section"], r["text"]) for r in rows]


def labels_of(rows):
    return [r["label"] for r in rows]


def report_for(model, rows):
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, recall_score, f1_score

    y_true = labels_of(rows)
    y_pred = model.predict(features(rows)).tolist()
    present = [label for label in LABELS if label in set(y_true)]
    missing = [label for label in LABELS if label not in set(y_true)]
    report = classification_report(y_true, y_pred, labels=present, output_dict=True, zero_division=0)
    per_class = {}
    for label in present:
        item = report.get(label, {})
        per_class[label] = {
            "precision": round(float(item.get("precision", 0)), 4),
            "recall": round(float(item.get("recall", 0)), 4),
            "f1": round(float(item.get("f1-score", 0)), 4),
            "support": int(item.get("support", 0)),
        }
    return {
        "samples": len(rows),
        "papers": sorted({r["paper_id"] for r in rows}),
        "class_counts": dict(Counter(y_true)),
        "missing_classes": missing,
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "macro_recall": round(float(recall_score(y_true, y_pred, labels=present, average="macro", zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, labels=present, average="macro", zero_division=0)), 4),
        "weighted_f1": round(float(f1_score(y_true, y_pred, labels=present, average="weighted", zero_division=0)), 4),
        "per_class": per_class,
        "confusion_matrix": {
            "labels": present,
            "rows_true_cols_pred": confusion_matrix(y_true, y_pred, labels=present).tolist(),
        },
        "predictions": [
            {"text": r["text"][:160], "true": t, "pred": p}
            for r, t, p in zip(rows, y_true, y_pred)
        ],
    }


def main():
    ensure_dataset()
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics import accuracy_score, f1_score
    from sklearn.pipeline import Pipeline
    from sklearn.svm import LinearSVC
    import joblib

    train = load_rows("train")
    validation = load_rows("validation")
    test = load_rows("test")

    candidates = []
    for analyzer in ("char_wb", "char"):
        for ngram in ((1, 3), (1, 4), (2, 4), (2, 5)):
            for c in (0.1, 0.2, 0.3, 0.5, 1.0):
                candidates.append((analyzer, ngram, c))

    best = None
    tuning = []
    for analyzer, ngram, c in candidates:
        model = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer=analyzer,
                ngram_range=ngram,
                min_df=1,
                sublinear_tf=True,
                lowercase=False,
            )),
            ("svc", LinearSVC(C=c, class_weight="balanced", random_state=42, max_iter=5000)),
        ])
        model.fit(features(train), labels_of(train))
        pred = model.predict(features(validation)).tolist()
        true = labels_of(validation)
        present = [label for label in LABELS if label in set(true)]
        macro_f1 = float(f1_score(true, pred, labels=present, average="macro", zero_division=0))
        acc = float(accuracy_score(true, pred))
        tuning.append({
            "analyzer": analyzer,
            "ngram_range": list(ngram),
            "C": c,
            "validation_accuracy": round(acc, 4),
            "validation_macro_f1": round(macro_f1, 4),
        })
        key = (macro_f1, acc)
        if best is None or key > best[0]:
            best = (key, analyzer, ngram, c)

    _, analyzer, ngram, c = best

    # 依題目要求：只用訓練集擬合最終模型與詞彙表，驗證集只拿來調參。
    final_model = Pipeline([
        ("tfidf", TfidfVectorizer(
            analyzer=analyzer,
            ngram_range=ngram,
            min_df=1,
            sublinear_tf=True,
            lowercase=False,
        )),
        ("svc", LinearSVC(C=c, class_weight="balanced", random_state=42, max_iter=5000)),
    ])
    final_model.fit(features(train), labels_of(train))

    metrics = {
        "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "path": os.path.relpath(DATA_DIR, ROOT).replace("\\", "/"),
            "note": "小型中文水文論文資料包（5 篇，同一期刊），結果只適用於本樣本。",
        },
        "labels": LABELS,
        "selected": {
            "analyzer": analyzer,
            "ngram_range": list(ngram),
            "C": c,
            "class_weight": "balanced",
            "uses_section_prefix": True,
        },
        "splits": {
            "train": {
                "papers": sorted({r["paper_id"] for r in train}),
                "samples": len(train),
                "class_counts": dict(Counter(labels_of(train))),
            },
            "validation": {
                "papers": sorted({r["paper_id"] for r in validation}),
                "samples": len(validation),
                "class_counts": dict(Counter(labels_of(validation))),
            },
            "test": {
                "papers": sorted({r["paper_id"] for r in test}),
                "samples": len(test),
                "class_counts": dict(Counter(labels_of(test))),
            },
        },
        "tuning": sorted(tuning, key=lambda x: (x["validation_macro_f1"], x["validation_accuracy"]), reverse=True)[:10],
        "train_report": report_for(final_model, train),
        "validation_report": report_for(final_model, validation),
        "test_report": report_for(final_model, test),
        "notes": [
            "資料包採選段標註；未上色文字視為未標註，不是負例。",
            "只有明確標為「其他」的樣本才屬於其他類。",
            "測試集沒有「研究限制」樣本，因此該類的測試召回率無法計算。",
            "訓練樣本僅 31 句，模型分數波動大，不宜外推到所有論文。",
            "網站最終標註會再加上章節與線索規則；模型分數只代表句子分類器本身。",
        ],
    }

    os.makedirs(MODEL_DIR, exist_ok=True)
    joblib.dump(final_model, MODEL_PATH)
    with open(METRICS_PATH, "w", encoding="utf-8") as fh:
        json.dump(metrics, fh, ensure_ascii=False, indent=2)

    print("模型已儲存：%s" % MODEL_PATH)
    print("參數：%s %s C=%s" % (analyzer, ngram, c))
    print("train：%s" % metrics["splits"]["train"]["class_counts"])
    print("validation：%s" % metrics["splits"]["validation"]["class_counts"])
    print("test：%s" % metrics["splits"]["test"]["class_counts"])
    print("test accuracy=%.4f macro-F1=%.4f" % (
        metrics["test_report"]["accuracy"], metrics["test_report"]["macro_f1"]))
    print("測試集缺少類別：%s" % (metrics["test_report"]["missing_classes"] or "無"))


if __name__ == "__main__":
    main()
