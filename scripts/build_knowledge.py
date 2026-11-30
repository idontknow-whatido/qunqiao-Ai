"""把「課本知識點」與「K12 知識點」彙整成一份精簡索引 knowledge_summary.json。

- 課本知識點：output/<subject>/outlines/*.json（units → knowledge_points）
- K12 知識點：k12-knowledge-points-main/split/<學段>/<科目>.json

兩份都用「科目＋學段」對齊，供 knowledge.py 載入後搜尋（名稱／別名／描述）。
執行：python build_knowledge.py
"""
import json
import os
import sys

# scripts/ 下的腳本：把專案根目錄加進 sys.path，才能 import config、textbook
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import textbook

SUBJECT_MAP = {
    "chinese": "語文",
    "english": "英語",
    "math": "數學",
    "science": "科學",
}
K12_TO_KEY = {
    "语文": "chinese",
    "英语": "english",
    "数学": "math",
    "科学": "science",
}


def _load(path):
    try:
        with open(path, encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, ValueError):
        return None


def _as_list(v):
    return v if isinstance(v, list) else []


def _json_native(v):
    """aliases／annotations 在 split 檔是原生型別、在全量檔是 JSON 字串，統一處理。"""
    if isinstance(v, str):
        try:
            return json.loads(v)
        except ValueError:
            return None
    return v


def collect_k12():
    out = []
    for band in sorted(os.listdir(config.K12_SPLIT_DIR)):
        band_dir = os.path.join(config.K12_SPLIT_DIR, band)
        if not os.path.isdir(band_dir):
            continue
        for sf in sorted(os.listdir(band_dir)):
            if not sf.endswith(".json"):
                continue
            data = _load(os.path.join(band_dir, sf))
            if not data:
                continue
            for p in data.get("knowledge_points", []):
                ann = _json_native(p.get("annotations")) or {}
                subject = p.get("subject") or ""
                out.append({
                    "name": (p.get("canonical_name") or "").strip(),
                    "subject": subject,
                    "subject_key": K12_TO_KEY.get(subject, subject),
                    "grade_band": p.get("grade_band") or "",
                    "aliases": _as_list(_json_native(p.get("aliases"))),
                    "summary": (p.get("summary") or "").strip(),
                    "misconceptions": _as_list((ann.get("misconceptions") or {}).get("value")),
                    "objectives": _as_list((ann.get("learningObjectives") or {}).get("value")),
                    "difficulty": (ann.get("difficulty") or {}).get("value"),
                    "kind": (ann.get("knowledgeType") or {}).get("value") or "",
                    "book_id": "",
                    "unit": None,
                    "source": "k12",
                })
    return out


def collect_textbook():
    out = []
    for sid, subj_name in SUBJECT_MAP.items():
        odir = os.path.join(config.TEXTBOOK_DATA_DIR, sid, "outlines")
        if not os.path.isdir(odir):
            continue
        for f in sorted(os.listdir(odir)):
            if not f.endswith(".json"):
                continue
            data = _load(os.path.join(odir, f))
            if not data:
                continue
            bid = textbook.book_id(sid, f[:-5])
            grade, _volume = textbook.parse_book_name(f[:-5])
            if grade and grade <= 6:
                band = "小学"
            elif grade and grade <= 9:
                band = "初中"
            elif grade and grade <= 12:
                band = "高中"
            else:
                band = "小学"
            for u in data.get("units", []):
                unit = u.get("unit_number")
                for kp in u.get("knowledge_points", []):
                    name = (kp.get("name") or "").strip()
                    if not name:
                        continue
                    out.append({
                        "name": name,
                        "subject": subj_name,
                        "subject_key": sid,
                        "grade_band": band,
                        "aliases": [],
                        "summary": (kp.get("description") or "").strip(),
                        "misconceptions": [],
                        "objectives": [],
                        "difficulty": kp.get("difficulty"),
                        "kind": "",
                        "book_id": bid,
                        "unit": unit,
                        "source": "textbook",
                    })
    return out


def main():
    points = collect_textbook() + collect_k12()
    with open(config.KNOWLEDGE_SUMMARY_PATH, "w", encoding="utf-8") as fp:
        json.dump(points, fp, ensure_ascii=False)
    n_tb = sum(1 for p in points if p["source"] == "textbook")
    n_k12 = sum(1 for p in points if p["source"] == "k12")
    print("已產生 %s" % config.KNOWLEDGE_SUMMARY_PATH)
    print("知識點總數 %d（課本 %d / K12 %d）" % (len(points), n_tb, n_k12))


if __name__ == "__main__":
    main()
