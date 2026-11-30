"""一般文章模式：主旨、段落重點與可追問的段落。"""
import re
from collections import Counter

from . import detect


def _sentences(text):
    parts = [s.strip() for s in re.split(r"(?<=[。！？!?；;])\s*", text or "") if s.strip()]
    return parts


def _keywords(text, limit=8):
    # 不做斷詞，改用 2～4 字中文片段計數，足以挑出段落主題詞。
    chunks = re.findall(r"[㐀-鿿]{2,4}", text or "")
    return [word for word, _ in Counter(chunks).most_common(limit)]


def analyze(extracted):
    detect.assign_sections(extracted)
    paragraphs = extracted.get("paragraphs") or []
    payload = []
    units = []
    all_text = ""

    for para in paragraphs:
        text = (para.get("text") or "").strip()
        if not text or para.get("section_kind") == "references":
            continue
        if para.get("in_table"):
            continue
        sentences = _sentences(text)
        first = sentences[0] if sentences else text[:120]
        item = {
            "index": para.get("index"),
            "text": text,
            "summary": first[:240],
            "section_kind": para.get("section_kind") or "other",
            "section_title": para.get("section_title") or "",
            "is_heading": bool(para.get("is_heading")),
            "is_caption": bool(para.get("is_caption")),
            "keywords": _keywords(text),
            "page": para.get("page_start"),
            "paragraph_number": (para.get("index") or 0) + 1,
        }
        payload.append(item)
        all_text += text + "\n"
        if not item["is_heading"]:
            unit = {
                "id": "p%d" % (len(units) + 1),
                "text": text,
                "label": "段落",
                "labels": ["段落"],
                "color": "",
                "confidence": 1.0,
                "model_label": "",
                "model_confidence": 0.0,
                "label_source": "paragraph",
                "reason": "一般文章段落",
                "uncertain": False,
                "highlight": False,
                "section_kind": item["section_kind"],
                "section_label": item["section_title"] or "正文",
                "paragraph_index": para.get("index"),
                "location": (
                    {"page": para.get("page_start"),
                     "rects": [[round(v, 2) for v in line["bbox"]] for line in para.get("lines") or []],
                     "pages": sorted(set(para.get("pages") or [para.get("page_start")]))}
                    if extracted.get("kind") == "pdf"
                    else {"paragraph": para.get("index"), "paragraph_number": (para.get("index") or 0) + 1}
                ),
                "summary": first[:240],
            }
            units.append(unit)

    # 主旨：取前三個非標題段落的第一句，加上高頻主題詞。
    lead = [p["summary"] for p in payload if not p["is_heading"]][:3]
    keywords = _keywords(all_text, 10)
    overview = ""
    if lead:
        overview = "主旨：" + " ".join(lead)[:700]
    if keywords:
        overview += ("\n主題詞：" + "、".join(keywords[:8])) if overview else ("主題詞：" + "、".join(keywords[:8]))

    warnings = []
    if not payload:
        warnings.append("沒有抓到可分析的段落，這份文件可能是掃描影像。")
    return {
        "mode": "article",
        "title": extracted.get("title") or "",
        "overview": overview.strip(),
        "sections": extracted.get("sections") or [],
        "paragraphs": payload,
        "units": units,
        "figures": [],
        "label_counts": {"段落": len(units)},
        "legend": [{"label": "段落", "name": "段落", "color": "", "count": len(units)}],
        "stats": {
            "pages": extracted.get("page_count") or 0,
            "paragraphs": len(payload),
            "sentences": len(units),
            "figures": 0,
        },
        "warnings": warnings,
    }
