"""以資料包的 annotations.json 核對 P05 的標註位置。

用法：
    python 文件閱讀/evaluate_annotations.py
輸出：
    文件閱讀/tests/results/p05_annotation_eval.json
    文件閱讀/tests/results/p05_annotation_eval.md
"""
import json
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
sys.path.insert(0, ROOT)
sys.path.insert(0, BASE)

from 文件閱讀 import annotate_pdf, extract, paper  # noqa: E402

P05_DIR = os.path.join(BASE, "data", "real_chinese_papers", "test", "P05")
RESULT_DIR = os.path.join(BASE, "tests", "results")
GT_PATH = os.path.join(P05_DIR, "annotations.json")


def norm(text):
    return re.sub(r"[\s，。、,.!！?？:：;；（）()【】\[\]\"'“”‘’「」『』]", "", (text or "").lower())


def bigrams(text):
    text = norm(text)
    return {text[i:i + 2] for i in range(max(0, len(text) - 1))} if len(text) > 1 else {text}


def text_score(a, b):
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return 0.0
    shorter, longer = (na, nb) if len(na) <= len(nb) else (nb, na)
    # 太短的片段（例如「星」「确定」）不能因為是子字串就當成整句匹配。
    if shorter in longer and len(shorter) >= max(6, len(longer) * 0.35):
        return 1.0
    ga, gb = bigrams(a), bigrams(b)
    if not ga or not gb:
        return 0.0
    return len(ga & gb) / len(ga | gb)


def iou(a, b):
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    inter = (x1 - x0) * (y1 - y0)
    area_a = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / max(1.0, area_a + area_b - inter)


def best_position(gt, units):
    best = 0.0
    for rect in gt.get("rectangles") or []:
        for unit in units:
            loc = unit.get("location") or {}
            if loc.get("page") != gt.get("page"):
                # 跨頁單位的 rect_pages 可能不同
                pass
            for i, prect in enumerate(loc.get("rects") or []):
                page = (loc.get("rect_pages") or [loc.get("page")])[i] if i < len(loc.get("rect_pages") or []) else loc.get("page")
                if page != gt.get("page"):
                    continue
                best = max(best, iou(rect, prect))
    return best


def main():
    os.makedirs(RESULT_DIR, exist_ok=True)
    ground = json.load(open(GT_PATH, encoding="utf-8"))
    extracted = extract.extract_pdf(os.path.join(P05_DIR, "original.pdf"))
    analysis = paper.analyze(extracted)
    units = analysis.get("units") or []

    rows = []
    for gt in ground:
        candidates = []
        for unit in units:
            score = text_score(gt.get("text"), unit.get("text"))
            if score >= 0.35:
                candidates.append((score, unit))
        candidates.sort(key=lambda x: -x[0])
        best_text, best_unit = (candidates[0] if candidates else (0.0, None))
        labels_ok = bool(best_unit and gt.get("label") in (best_unit.get("labels") or []))
        # 位置核對用所有文字相近的候選，避免把「文字對上但標籤不同」誤算成沒標到。
        same_text = [u for s, u in candidates if s >= 0.35]
        position = best_position(gt, same_text or ([best_unit] if best_unit else []))
        rows.append({
            "page": gt.get("page"),
            "label": gt.get("label"),
            "text": gt.get("text")[:80],
            "matched_text": best_unit.get("text")[:80] if best_unit else "",
            "text_score": round(best_text, 3),
            "matched_label": best_unit.get("label") if best_unit else "",
            "labels_ok": labels_ok,
            "position_iou": round(position, 3),
        })

    by_label = {}
    for row in rows:
        item = by_label.setdefault(row["label"], {"total": 0, "label_ok": 0, "text_ok": 0,
                                                   "pos_03": 0, "pos_05": 0, "ious": []})
        item["total"] += 1
        item["label_ok"] += int(row["labels_ok"])
        item["text_ok"] += int(row["text_score"] >= 0.6)
        item["pos_03"] += int(row["position_iou"] >= 0.3)
        item["pos_05"] += int(row["position_iou"] >= 0.5)
        if row["label"] != "其他":
            item["ious"].append(row["position_iou"])
    for item in by_label.values():
        ious = item.pop("ious")
        item["mean_iou"] = round(sum(ious) / len(ious), 3) if ious else 0.0

    annotated = os.path.join(RESULT_DIR, "P05_已標註.pdf")
    result = annotate_pdf.annotate(os.path.join(P05_DIR, "original.pdf"), annotated, analysis)
    result["evaluation"] = {
        "ground_truth": len(rows),
        "rows": rows,
        "by_label": by_label,
        "overall": {
            "label_ok": sum(int(r["labels_ok"]) for r in rows),
            "text_ok": sum(int(r["text_score"] >= 0.6) for r in rows),
            "pos_03": sum(int(r["position_iou"] >= 0.3) for r in rows),
            "pos_05": sum(int(r["position_iou"] >= 0.5) for r in rows),
        },
        "analysis_counts": analysis.get("label_counts"),
        "figures": analysis.get("figures"),
        "sections": analysis.get("sections"),
    }
    with open(os.path.join(RESULT_DIR, "p05_annotation_eval.json"), "w", encoding="utf-8") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)

    lines = ["# P05 標註核對", "", "| 類別 | GT | 文字對上 | 標籤對上 | IoU≥0.3 | IoU≥0.5 | 平均 IoU |", "|---|---:|---:|---:|---:|---:|---:|"]
    for label, item in by_label.items():
        lines.append("| %s | %d | %d | %d | %d | %d | %.3f |" % (
            label, item["total"], item["text_ok"], item["label_ok"],
            item["pos_03"], item["pos_05"], item["mean_iou"]))
    lines += ["", "標註檔：`%s`" % os.path.relpath(annotated, ROOT).replace("\\", "/"),
              "分析類別數：`%s`" % json.dumps(analysis.get("label_counts"), ensure_ascii=False)]
    with open(os.path.join(RESULT_DIR, "p05_annotation_eval.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")

    print(json.dumps({
        "gt": len(rows),
        "label_ok": result["evaluation"]["overall"]["label_ok"],
        "text_ok": result["evaluation"]["overall"]["text_ok"],
        "pos_03": result["evaluation"]["overall"]["pos_03"],
        "pos_05": result["evaluation"]["overall"]["pos_05"],
        "annotated": annotated,
        "by_label": by_label,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
