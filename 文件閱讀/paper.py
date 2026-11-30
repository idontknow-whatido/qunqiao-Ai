"""論文模式：章節範圍、句子功能分類、圖說與圖片配對。"""
import re
from collections import Counter

from . import classify, detect, labels


def _unit_id(index):
    return "s%d" % (index + 1)


def _caption_rects(para):
    if para.get("lines"):
        return [[round(v, 2) for v in line["bbox"]] for line in para["lines"]]
    return []


def _caption_rect_pages(para):
    return [line.get("page") for line in para.get("lines") or []]


def _figure_candidates(extracted):
    if extracted.get("kind") != "pdf":
        return {}
    out = {}
    for page in extracted.get("pages") or []:
        out[page["number"]] = page.get("figure_candidates") or []
    return out


def _bbox_iou(a, b):
    if len(a) != 4 or len(b) != 4:
        return 0.0
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1, y1 = min(a[2], b[2]), min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    inter = (x1 - x0) * (y1 - y0)
    area_a = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    area_b = max(1.0, (b[2] - b[0]) * (b[3] - b[1]))
    return inter / max(1.0, area_a + area_b - inter)


def _pick_figure(caption_para, caption_rect, candidates_by_page):
    """依圖號、圖說與版面位置配對；不明確時回 paired=False/uncertain=True。"""
    page = caption_para.get("page_start")
    cap_top = min((r[1] for r in caption_rect), default=None)
    cap_left = min((r[0] for r in caption_rect), default=None)
    cap_right = max((r[2] for r in caption_rect), default=None)
    options = []
    for pno in (page, page - 1 if page else None):
        if not pno:
            continue
        for cand in candidates_by_page.get(pno, []):
            bbox = cand["bbox"]
            if pno == page:
                if bbox[3] > cap_top and bbox[1] < cap_top:
                    # 向量圖的 drawing 群組可能連圖說底色一起框進來；先切到圖說上緣。
                    bbox = list(bbox)
                    bbox[3] = cap_top - 2
                    cand = dict(cand)
                    cand["bbox"] = bbox
                    gap = 0
                elif bbox[3] <= cap_top + 4:
                    gap = cap_top - bbox[3]
                elif bbox[1] >= (max(r[3] for r in caption_rect) if caption_rect else cap_top) - 2:
                    gap = bbox[1] - max(r[3] for r in caption_rect)
                else:
                    gap = 999
                # 水平方向要和圖說有重疊，避免抓到另一欄的圖。
                if cap_left is not None and (bbox[2] < cap_left - 30 or bbox[0] > cap_right + 30):
                    gap += 80
            else:
                gap = 90 + abs((page or 0) - pno) * 10
            if gap <= 130:
                options.append((gap, cand))
    if not options:
        return None, False, True
    options.sort(key=lambda x: (x[0], 0 if x[1].get("source") == "image" else 1))
    chosen = None
    for gap, candidate in options:
        best = dict(candidate)
        bbox = list(best.get("bbox") or [])
        if len(bbox) == 4 and cap_top is not None and bbox[3] > cap_top - 1:
            bbox[3] = cap_top - 2
            best["bbox"] = bbox
        if len(bbox) != 4 or bbox[3] - bbox[1] < 25 or bbox[2] - bbox[0] < 60:
            continue
        chosen = (gap, best)
        break
    if chosen is None:
        return None, False, True
    gap, best = chosen
    close = [c for g, c in options if abs(g - gap) <= 12]
    uncertain = gap > 45 or len(close) > 1
    return best, True, uncertain


def analyze(extracted):
    sections = detect.assign_sections(extracted)
    paragraphs = extracted.get("paragraphs") or []
    units = []
    para_payload = []
    label_counts = Counter()
    candidates = _figure_candidates(extracted)

    for para in paragraphs:
        text = (para.get("text") or "").strip()
        if not text:
            continue
        sec_kind = para.get("section_kind") or "other"
        if para.get("is_heading"):
            para_payload.append({
                "index": para.get("index"),
                "text": text,
                "section_kind": sec_kind,
                "section_title": para.get("section_title") or "",
                "is_heading": True,
                "is_caption": False,
                "abstract": False,
                "sentence_ids": [],
            })
            continue
        if sec_kind == "references":
            continue
        if para.get("in_table"):
            continue

        is_caption = bool(para.get("is_caption") or para.get("kind") == "caption")
        if is_caption or re.match(r"^\s*(?:图|圖|figure|fig\.?|表|table)\s*\d+[\.\s、:：]", text, re.I):
            # 圖說整段是一個單位，不再切成英文句點。
            para_units = [{
                "text": text,
                "char_start": 0,
                "char_end": len(text),
                "section_kind": sec_kind,
                "section_title": para.get("section_title") or "",
                "paragraph_index": para.get("index"),
                "page": para.get("page_start"),
                "in_table": False,
                "kind": "caption",
                "location": (
                    {"page": para.get("page_start"), "rects": _caption_rects(para),
                     "rect_pages": _caption_rect_pages(para),
                     "pages": sorted(set(para.get("pages") or [para.get("page_start")]))}
                    if extracted.get("kind") == "pdf"
                    else {"paragraph": para.get("index"),
                          "paragraph_number": (para.get("index") or 0) + 1}
                ),
            }]
        else:
            # 公式行或純數字行不當句子。
            if len(re.findall(r"[㐀-鿿]", text)) == 0 and len(text) < 12:
                continue
            para_units = detect.paragraph_sentences(extracted, para)

        ids = []
        for unit in para_units:
            raw_text = unit["text"]
            is_noise = (
                not unit.get("kind") == "caption"
                and (
                    len(re.findall(r"[㐀-鿿A-Za-z]", raw_text)) < 5
                    or (
                        not re.search(r"[。！？!?；;]", raw_text)
                        and len(raw_text) < 24
                        and not re.search(r"本文|本研究|結果|结果|表明|顯示|显示|採用|采用|模型|方案|精度", raw_text)
                    )
                )
            )
            if is_noise:
                unit.update({
                    "id": _unit_id(len(units)),
                    "label": "其他",
                    "labels": ["其他"],
                    "color": "",
                    "confidence": 0.3,
                    "model_label": "",
                    "model_confidence": 0.0,
                    "label_source": "layout",
                    "reason": "表格或圖內短標籤",
                    "uncertain": False,
                    "highlight": False,
                    "section_kind": sec_kind,
                    "section_label": labels.SECTION_KINDS.get(sec_kind, "正文"),
                    "is_abstract": sec_kind == "abstract",
                })
                units.append(unit)
                ids.append(unit["id"])
                label_counts["其他"] += 1
                continue
            decision = classify.classify(
                unit["text"], sec_kind, is_caption=(unit.get("kind") == "caption")
            )
            unit_id = _unit_id(len(units))
            unit.update({
                "id": unit_id,
                "label": decision["label"],
                "labels": decision["labels"],
                "color": labels.color_of(decision["label"]),
                "confidence": decision["confidence"],
                "model_label": decision["model_label"],
                "model_confidence": decision["model_confidence"],
                "label_source": decision["label_source"],
                "reason": decision["reason"],
                "uncertain": decision["uncertain"],
                "highlight": decision["highlight"],
                "section_kind": sec_kind,
                "section_label": labels.SECTION_KINDS.get(sec_kind, "正文"),
                "is_abstract": sec_kind == "abstract",
            })
            units.append(unit)
            ids.append(unit_id)
            for lab in decision["labels"]:
                label_counts[lab] += 1

        para_payload.append({
            "index": para.get("index"),
            "text": text,
            "section_kind": sec_kind,
            "section_title": para.get("section_title") or "",
            "is_heading": False,
            "is_caption": is_caption,
            "abstract": sec_kind == "abstract",
            "sentence_ids": ids,
            "has_image": bool(para.get("has_image")),
            "formula_count": int(para.get("formula_count") or 0),
        })

    # 圖說與圖片配對（PDF 才有 bbox；DOCX 只保留圖說與段落位置）。
    figures = []
    for unit in units:
        if unit["label"] != "圖說":
            continue
        caption_text = unit["text"]
        is_table_caption = bool(re.match(r"^\s*(?:表|table)\s*\d+", caption_text, re.I))
        caption_para = next((p for p in paragraphs if p.get("index") == unit.get("paragraph_index")), None)
        rect = (unit.get("location") or {}).get("rects") or []
        fig = {
            "id": "fig%d" % (len(figures) + 1),
            "kind": "table_caption" if is_table_caption else "figure",
            "caption": caption_text,
            "caption_unit_id": unit["id"],
            "caption_unit_ids": [unit["id"]],
            "page": unit.get("page"),
            "caption_rects": rect,
            "bbox": [],
            "paired": False,
            "uncertain": False if is_table_caption else True,
            "source": "",
            "note": "表格標題，不畫圖片框" if is_table_caption else "",
        }
        if not is_table_caption and caption_para and rect:
            best, paired, uncertain = _pick_figure(caption_para, rect, candidates)
            if best:
                fig["bbox"] = best["bbox"]
                fig["source"] = best.get("source") or ""
                fig["paired"] = paired
                fig["uncertain"] = uncertain
                fig["note"] = "位置配對待確認" if uncertain else "依位置配對"
            else:
                fig["note"] = "找不到可配對的圖片框，只標圖說"
        elif extracted.get("kind") == "docx" and not is_table_caption:
            # Word 沒有穩定的圖片座標；用文件順序找圖說前後 2 段內的圖片段落。
            cap_idx = unit.get("paragraph_index")
            image_paras = [p for p in paragraphs if p.get("has_image")]
            near = []
            for image_para in image_paras:
                distance = abs(int(image_para.get("index") or 0) - int(cap_idx or 0))
                if distance <= 2:
                    near.append((distance, image_para))
            if near:
                near.sort(key=lambda x: x[0])
                fig["paired"] = True
                fig["uncertain"] = False
                fig["note"] = "Word 圖片段落配對"
                fig["image_paragraph"] = near[0][1].get("index")
            else:
                fig["note"] = "找不到鄰近的 Word 圖片段落，只標圖說"
        # 英文圖說與中文圖說常指向同一張圖：同一頁、框線重疊就合併。
        merged = False
        if fig.get("paired"):
            for old in figures:
                if old.get("kind") != "figure" or not old.get("paired"):
                    continue
                if old.get("page") != fig.get("page"):
                    continue
                ob, nb = old.get("bbox") or [], fig.get("bbox") or []
                if len(ob) == 4 and len(nb) == 4 and _bbox_iou(ob, nb) >= 0.85:
                    old["caption"] = old["caption"] + " / " + fig["caption"]
                    old["caption_unit_ids"].append(fig["caption_unit_id"])
                    old["caption_rects"] = (old.get("caption_rects") or []) + (fig.get("caption_rects") or [])
                    merged = True
                    break
        if not merged:
            figures.append(fig)

    findings = [u["text"] for u in units if u["label"] == "主要發現"][:2]
    purposes = [u["text"] for u in units if u["label"] == "研究目的"][:1]
    methods = [u["text"] for u in units if u["label"] == "研究方法"][:1]
    limits = [u["text"] for u in units if u["label"] == "研究限制"][:1]
    abstract_text = "".join(p["text"] for p in paragraphs if p.get("section_kind") == "abstract")[:700]
    overview_parts = []
    if purposes:
        overview_parts.append("研究目的：" + purposes[0])
    if methods:
        overview_parts.append("研究方法：" + methods[0])
    if findings:
        overview_parts.append("主要發現：" + "；".join(findings))
    if limits:
        overview_parts.append("研究限制：" + limits[0])
    if not overview_parts and abstract_text:
        overview_parts.append("摘要：" + abstract_text)
    overview = "\n".join(overview_parts)[:1400]

    warnings = []
    if not units:
        warnings.append("沒有抓到可分析的正文句子，請確認文件不是掃描影像。")
    if not any(u["section_kind"] == "abstract" for u in units):
        warnings.append("找不到明確的摘要章節，摘要黃色標記可能從缺。")
    if any(f["uncertain"] and f["paired"] for f in figures):
        warnings.append("部分圖片框與圖說的配對不明確，已標為待確認。")
    model_status = classify.model_status()
    if not model_status["loaded"]:
        warnings.append(model_status.get("error") or "論文分類模型尚未載入。")

    return {
        "mode": "paper",
        "title": extracted.get("title") or "",
        "overview": overview,
        "abstract_text": abstract_text,
        "sections": sections,
        "paragraphs": para_payload,
        "units": units,
        "figures": figures,
        "label_counts": dict(label_counts),
        "legend": labels.legend_payload(label_counts),
        "stats": {
            "pages": extracted.get("page_count") or 0,
            "paragraphs": len(paragraphs),
            "sentences": len(units),
            "figures": sum(1 for f in figures if f.get("kind") == "figure"),
            "label_counts": dict(label_counts),
        },
        "model": {
            "loaded": model_status["loaded"],
            "path": model_status["path"],
            "error": model_status["error"],
            "training_note": "小型中文水文論文資料（5 篇，同一期刊）訓練；結果只適用於本樣本。",
            "test": (model_status.get("metrics") or {}).get("test_report", {}),
        },
        "warnings": warnings,
    }
