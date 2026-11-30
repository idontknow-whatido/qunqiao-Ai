"""課件模式：投影片知識點、公式、例題與圖表。"""
import re

SLIDE_COLORS = {
    "知識點": "#C9E0F7",
    "重點": "#FFF0A8",
    "公式": "#E4D4F4",
    "例題": "#C8EBD4",
    "圖表": "#C6EEEE",
}
_FORMULA_RE = re.compile(r"[=＝≈∑∫√±×÷]|\^|\\frac|公式|方程式")
_EXAMPLE_RE = re.compile(r"例題|例题|例如|例子|example", re.I)
_CHART_NAMES = {
    "LINE": "折線圖", "LINE_MARKERS": "折線圖", "COLUMN": "柱狀圖", "BAR": "條形圖",
    "PIE": "圓餅圖", "AREA": "面積圖", "SCATTER": "散點圖", "DOUGHNUT": "環形圖",
}


def _kind_of(text):
    if _EXAMPLE_RE.search(text or ""):
        return "例題"
    if _FORMULA_RE.search(text or ""):
        return "公式"
    return "知識點"


def _unit(slide_no, text, kind, index, extra=None):
    item = {
        "id": "sl%d_%d" % (slide_no, index),
        "text": text,
        "label": kind,
        "labels": [kind],
        "color": SLIDE_COLORS.get(kind, ""),
        "confidence": 1.0,
        "model_label": "",
        "model_confidence": 0.0,
        "label_source": "layout",
        "reason": "投影片版面",
        "uncertain": False,
        "highlight": bool(SLIDE_COLORS.get(kind)),
        "section_kind": "slide",
        "section_label": "第%d張" % slide_no,
        "slide": slide_no,
        "location": {"slide": slide_no, "slide_number": slide_no},
    }
    if extra:
        item.update(extra)
    return item


def _analyze_pptx(extracted):
    slides_payload = []
    units = []
    for slide in extracted.get("slides") or []:
        number = slide["number"]
        items = []
        for item in slide.get("items") or []:
            text = item.get("text") or ""
            if not text:
                continue
            kind = _kind_of(text)
            if item.get("level", 0) > 0 and kind == "知識點":
                kind = "重點"
            items.append({"text": text, "kind": kind, "level": item.get("level", 0)})
            units.append(_unit(number, text, kind, len(units) + 1))
        for table in slide.get("tables") or []:
            rows = table.get("rows") or []
            text = "表格：" + "；".join(" / ".join(r) for r in rows[:4])
            items.append({"text": text, "kind": "圖表", "level": 0})
            units.append(_unit(number, text, "圖表", len(units) + 1,
                               {"table": rows[:12]}))
        for chart in slide.get("charts") or []:
            series_text = []
            for s in chart.get("series") or []:
                vals = s.get("values") or []
                if vals:
                    series_text.append("%s：%s" % (s.get("name") or "系列", ", ".join(str(v) for v in vals[:8])))
            chart_type = str(chart.get("chart_type") or "")
            chart_label = _CHART_NAMES.get(chart_type.split(" ")[0].upper(), "圖表")
            text = chart_label
            if series_text:
                text += "：" + "；".join(series_text)
            items.append({"text": text, "kind": "圖表", "level": 0})
            units.append(_unit(number, text, "圖表", len(units) + 1,
                               {"chart": chart}))
        slides_payload.append({
            "number": number,
            "title": slide.get("title") or "第%d張" % number,
            "items": items,
            "notes": slide.get("notes") or "",
            "pictures": slide.get("pictures") or [],
        })
    formulas = sum(1 for u in units if u["label"] == "公式")
    examples = sum(1 for u in units if u["label"] == "例題")
    charts = sum(1 for u in units if u["label"] == "圖表")
    overview = "共 %d 張投影片。" % len(slides_payload)
    if slides_payload:
        overview += "主題：" + "、".join(s["title"] for s in slides_payload[:8] if s["title"])
    return {
        "mode": "slides",
        "title": extracted.get("title") or "",
        "overview": overview,
        "sections": [],
        "slides": slides_payload,
        "units": units,
        "figures": [],
        "label_counts": {"知識點": sum(1 for u in units if u["label"] == "知識點"),
                         "重點": sum(1 for u in units if u["label"] == "重點"),
                         "公式": formulas, "例題": examples, "圖表": charts},
        "legend": [
            {"label": k, "name": k, "color": v,
             "count": sum(1 for u in units if u["label"] == k)}
            for k, v in SLIDE_COLORS.items()
        ],
        "stats": {
            "slides": len(slides_payload),
            "sentences": len(units),
            "formulas": formulas,
            "examples": examples,
            "charts": charts,
        },
        "warnings": [] if units else ["這份課件沒有抓到文字，可能是圖片型投影片。"],
    }


def _analyze_pdf_slides(extracted):
    slides_payload = []
    units = []
    for page in extracted.get("pages") or []:
        lines = [l for l in page["lines"] if not l.get("ignored") and l["text"]]
        if not lines:
            continue
        title = max(lines, key=lambda l: l["size"])["text"] if lines else "第%d頁" % page["number"]
        items = []
        for line in lines:
            if line["text"] == title:
                continue
            kind = _kind_of(line["text"])
            items.append({"text": line["text"], "kind": kind, "level": 0,
                          "bbox": line["bbox"]})
            units.append(_unit(page["number"], line["text"], kind, len(units) + 1))
        slides_payload.append({
            "number": page["number"],
            "title": title,
            "items": items,
            "notes": "",
            "pictures": [{"bbox": c["bbox"]} for c in page.get("figure_candidates") or []],
        })
    return {
        "mode": "slides",
        "title": extracted.get("title") or "",
        "overview": "共 %d 頁投影片。" % len(slides_payload),
        "sections": [],
        "slides": slides_payload,
        "units": units,
        "figures": [],
        "label_counts": {},
        "legend": [{"label": k, "name": k, "color": v,
                    "count": sum(1 for u in units if u["label"] == k)}
                   for k, v in SLIDE_COLORS.items()],
        "stats": {"slides": len(slides_payload), "sentences": len(units)},
        "warnings": [],
    }


def analyze(extracted):
    if extracted.get("kind") == "pptx":
        return _analyze_pptx(extracted)
    return _analyze_pdf_slides(extracted)
