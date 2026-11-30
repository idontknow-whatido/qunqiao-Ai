"""從 PDF／DOCX／PPTX／XLSX 抽取可分析的版面與文字。

所有抽取結果都是純 dict，方便存成 analysis.json 與前端顯示。
PDF 會保留每一行的 bbox，後續才能在原座標畫高亮；
DOCX 會保留段落索引與 run 位移，後續才能只為指定文字加底色。
"""
import os
import re
import statistics

import config

_CJK_RE = re.compile(r"[㐀-鿿]")
_SPACE_RE = re.compile(r"[ \t ]+")
_SENT_END = "。！？!?；;"
_HEADING_NUM_RE = re.compile(r"^\s*(?:\d+(?:\.\d+)*[\.、)]?|[一二三四五六七八九十]+[、.])\s*")
_CAPTION_RE = re.compile(
    r"^\s*(?:图|圖|figure|fig\.?|表|table)\s*\d+[\.\s、:：]", re.I
)


def _clean_line(text):
    text = (text or "").replace(" ", " ")
    text = _SPACE_RE.sub(" ", text).strip()
    return text


def _median(values, default=10.0):
    values = [v for v in values if v and v > 0]
    return float(statistics.median(values)) if values else default


def _text_has_cjk(text):
    return bool(_CJK_RE.search(text or ""))


def _looks_like_caption(text):
    return bool(_CAPTION_RE.match(text or ""))


def _looks_like_heading(text, size, bold, body_size):
    text = _clean_line(text)
    if not text or len(text) > 90:
        return False
    if len(re.findall(r"[A-Za-z㐀-鿿]", text)) < 2:
        return False
    if _looks_like_caption(text):
        return False
    if re.match(r"^(摘\s*要|abstract|关键词|關鍵詞|keywords?|参考文献|參考文獻|references)\b", text, re.I):
        return len(text) <= 40
    if size >= body_size * 1.12 and len(text) <= 60:
        return True
    if bold and len(text) <= 55 and _HEADING_NUM_RE.match(text):
        return True
    if _HEADING_NUM_RE.match(text) and len(text) <= 45 and size >= body_size * 1.02:
        return True
    return False


def _merge_line_text(prev, text):
    if not prev:
        return text
    if prev.endswith(" ") or text.startswith(" "):
        return prev + text
    # 中文直接接；英文跨行時補一個空白。
    if re.search(r"[A-Za-z0-9,;:]$", prev) and re.match(r"[A-Za-z0-9(]", text):
        return prev + " " + text
    return prev + text


def _build_line_text(line):
    spans = line.get("spans") or []
    raw = "".join((span.get("text") or "") for span in spans)
    sizes = [float(span.get("size") or 0) for span in spans if (span.get("text") or "").strip()]
    flags = 0
    for span in spans:
        try:
            flags |= int(span.get("flags") or 0)
        except (TypeError, ValueError):
            pass
    return {
        "text": _clean_line(raw),
        "bbox": [float(v) for v in line.get("bbox") or (0, 0, 0, 0)],
        "size": max(sizes) if sizes else 10.0,
        "bold": bool(flags & 16),
    }


def _dedupe_headers(pages):
    """把每頁重複的頁眉、頁腳與純頁碼標成 ignored，不參與分析。"""
    seen = {}
    for page in pages:
        for line in page["lines"]:
            key = re.sub(r"\s+", "", line["text"])
            if key:
                seen.setdefault(key, set()).add(page["number"])
    page_count = max(1, len(pages))
    for page in pages:
        height = page["height"]
        for line in page["lines"]:
            key = re.sub(r"\s+", "", line["text"])
            y0, y1 = line["bbox"][1], line["bbox"][3]
            near_edge = y0 < 105 or y1 > height - 105
            repeated = len(seen.get(key, ())) >= max(2, int(page_count * 0.5))
            line["ignored"] = bool(
                (near_edge and repeated)
                or (near_edge and re.fullmatch(r"\d{1,4}", key or ""))
                or not key
            )


def _page_table_rects(page):
    rects = []
    try:
        finder = page.find_tables()
        for table in getattr(finder, "tables", []) or []:
            try:
                rects.append(tuple(float(v) for v in table.bbox))
            except (TypeError, ValueError):
                continue
    except Exception:
        pass
    return rects


def _inside_any(rect, boxes):
    x0, y0, x1, y1 = rect
    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    for bx0, by0, bx1, by1 in boxes:
        if bx0 - 1 <= cx <= bx1 + 1 and by0 - 1 <= cy <= by1 + 1:
            return True
    return False


def _build_pdf_paragraphs(pages):
    body_sizes = []
    x_counter = {}
    for page in pages:
        for line in page["lines"]:
            if line["ignored"] or line["size"] < 7:
                continue
            if len(line["text"]) >= 6 and not _looks_like_caption(line["text"]):
                body_sizes.append(line["size"])
                x_counter[round(line["bbox"][0], 1)] = x_counter.get(round(line["bbox"][0], 1), 0) + 1
    body_size = _median(body_sizes, 10.0)
    body_left = min(x_counter, key=lambda k: (-x_counter[k], k)) if x_counter else 0.0

    heights = {page["number"]: page["height"] for page in pages}
    paragraphs = []
    current = None
    prev = None
    for page in pages:
        for line in page["lines"]:
            if line["ignored"]:
                continue
            text = line["text"]
            if not text:
                continue
            heading = _looks_like_heading(text, line["size"], line["bold"], body_size)
            caption = _looks_like_caption(text)
            formula_like = (
                len(_CJK_RE.findall(text)) <= 1
                and len(text) <= 8
                and re.search(r"[=+\-−×÷()（）\d]", text)
            )
            kind = "heading" if heading else ("caption" if caption else ("formula" if formula_like else "text"))
            gap = None
            if prev is not None:
                gap = line["bbox"][1] - prev["bbox"][3]

            start_new = current is None
            if current is not None:
                if kind in ("heading", "caption"):
                    start_new = True
                elif current["kind"] == "heading":
                    start_new = True
                elif line["page"] != current["page"]:
                    # 跨頁／跨欄：上一頁（欄）底部還沒結束句子，新頁（欄）頂部由正文接續。
                    last = current["lines"][-1]
                    prev_height = heights.get(last.get("page"), 800.0)
                    next_height = heights.get(line["page"], 800.0)
                    prev_at_bottom = last["bbox"][3] > prev_height * 0.55
                    next_at_top = line["bbox"][1] < next_height * 0.35
                    if (not last["text"].rstrip().endswith(tuple(_SENT_END))
                            and line["bbox"][0] <= body_left + 4
                            and prev_at_bottom and next_at_top):
                        start_new = False
                    else:
                        start_new = True
                elif line["bbox"][0] > body_left + 7:
                    start_new = True
                elif gap is not None and gap > max(5.0, body_size * 0.75):
                    start_new = True
                elif (prev is not None and prev["text"].rstrip().endswith(tuple(_SENT_END))
                      and gap is not None and gap > 2.5):
                    start_new = True

            if start_new:
                if current:
                    paragraphs.append(current)
                current = {
                    "index": len(paragraphs),
                    "page": line["page"],
                    "page_start": line["page"],
                    "page_end": line["page"],
                    "lines": [],
                    "kind": kind,
                    "section_kind": "other",
                    "section_title": "",
                    "in_table": False,
                    "text": "",
                }
            current["pages"] = sorted(set(current.get("pages", []) + [line["page"]]))
            current["page_end"] = line["page"]
            current["lines"].append(line)
            current["kind"] = current["kind"] if current["kind"] != "text" else kind
            prev = line

    if current:
        paragraphs.append(current)

    # 合併段落文字，並記錄每個字元落在哪一行（供句子→矩形換算）。
    for para in paragraphs:
        text = ""
        for line in para["lines"]:
            line["char_start"] = len(text)
            text = _merge_line_text(text, line["text"])
            line["char_end"] = len(text)
        para["text"] = text
        para["in_table"] = False
        para["char_count"] = len(text)

    # 表格區域內的段落不當論文句子（表格另有 table 資料可追問）。
    for page in pages:
        boxes = page.get("table_rects") or []
        if not boxes:
            continue
        for para in paragraphs:
            if para["page_start"] == page["number"] and para["page_end"] == page["number"]:
                if para["lines"] and _inside_any(para["lines"][0]["bbox"], boxes):
                    para["in_table"] = True
    return paragraphs, body_size, body_left


def _sentence_ranges(text):
    """中文為主、英文為輔的句子切分；保留標點。"""
    ranges = []
    start = 0
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch in _SENT_END:
            # 連續標點（?!、……」）一起收進同一句。
            j = i + 1
            while j < n and text[j] in _SENT_END + "」』”’）)":
                j += 1
            piece = text[start:j].strip()
            if piece:
                ranges.append((start, j, piece))
            start = j
            i = j
            continue
        if ch == "." and i + 1 < n and text[i + 1] == " ":
            # 英文句點：下一個字是大寫或數字才切，避免 0.5 被切開。
            nxt = text[i + 2] if i + 2 < n else ""
            if nxt and (nxt.isupper() or nxt.isdigit()):
                piece = text[start:i + 1].strip()
                if piece:
                    ranges.append((start, i + 1, piece))
                start = i + 1
        i += 1
    tail = text[start:].strip()
    if tail:
        tail_start = start + len(text[start:]) - len(text[start:].lstrip())
        ranges.append((tail_start, n, tail))
    return ranges


def _sentence_rects(lines, start, end):
    """把句子字元範圍換成每行一個矩形；部分行依字元比例縮小。"""
    rects = []
    for line in lines:
        ls, le = line.get("char_start", 0), line.get("char_end", 0)
        if le <= start or ls >= end:
            continue
        local_start = max(start, ls) - ls
        local_end = min(end, le) - ls
        full_text = line.get("text") or ""
        if not full_text or le <= ls:
            continue
        x0, y0, x1, y1 = line["bbox"]
        width = max(0.5, x1 - x0)
        n = max(1, len(full_text))
        px0 = x0 + width * (local_start / n)
        px1 = x0 + width * (local_end / n)
        if px1 - px0 < 1.0:
            px1 = min(x1, px0 + 1.0)
        rects.append([round(px0, 2), round(y0, 2), round(px1, 2), round(y1, 2)])
    return rects


def _pdf_figure_candidates(fitz_page, page):
    out = []
    for info in fitz_page.get_image_info():
        bbox = [float(v) for v in info.get("bbox") or (0, 0, 0, 0)]
        if bbox[2] - bbox[0] >= 55 and bbox[3] - bbox[1] >= 35:
            out.append({"bbox": bbox, "source": "image"})

    # 向量圖：把鄰近的 drawing 矩形合併成大型區塊。
    rects = []
    for drawing in fitz_page.get_drawings():
        try:
            r = drawing.get("rect")
            if r is None:
                continue
            bbox = [float(r.x0), float(r.y0), float(r.x1), float(r.y1)]
        except Exception:
            continue
        w, h = bbox[2] - bbox[0], bbox[3] - bbox[1]
        if w < 8 or h < 8:
            continue
        # 只排除完全落在頁眉／頁腳的裝飾線；圖表本身可能從 89pt 就開始。
        if bbox[3] < 95 or bbox[1] > page["height"] - 95:
            continue
        rects.append(bbox)

    table_boxes = page.get("table_rects") or []
    clusters = []
    for bbox in sorted(rects, key=lambda b: (b[1], b[0])):
        merged = False
        for cluster in clusters:
            cb = cluster["bbox"]
            if not (bbox[2] < cb[0] - 30 or bbox[0] > cb[2] + 30 or
                    bbox[3] < cb[1] - 30 or bbox[1] > cb[3] + 30):
                cluster["bbox"] = [min(cb[0], bbox[0]), min(cb[1], bbox[1]),
                                   max(cb[2], bbox[2]), max(cb[3], bbox[3])]
                merged = True
                break
        if not merged:
            clusters.append({"bbox": list(bbox)})
    for cluster in clusters:
        bbox = cluster["bbox"]
        if bbox[2] - bbox[0] < 150 or bbox[3] - bbox[1] < 75:
            continue
        # 不排除 find_tables 判定的區域：PyMuPDF 常把座標圖誤判成表格。
        out.append({"bbox": [round(v, 2) for v in bbox], "source": "drawing"})
    return out


def extract_pdf(path):
    import pymupdf as fitz

    doc = fitz.open(path)
    try:
        if doc.is_encrypted:
            raise ValueError("PDF 有密碼保護。")
        if doc.page_count > config.DOC_MAX_PDF_PAGES:
            raise ValueError("PDF 頁數超過 %d 頁上限。" % config.DOC_MAX_PDF_PAGES)
        pages = []
        total_chars = 0
        for index, page in enumerate(doc):
            width, height = float(page.rect.width), float(page.rect.height)
            lines = []
            for block in page.get_text("dict").get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    item = _build_line_text(line)
                    if not item["text"]:
                        continue
                    item["page"] = index + 1
                    lines.append(item)
                    total_chars += len(item["text"])
                    if total_chars > config.DOC_MAX_TEXT_CHARS:
                        raise ValueError("文件文字量過大，請先分割後再上傳。")
            page_info = {
                "number": index + 1,
                "width": width,
                "height": height,
                "lines": lines,
                "table_rects": _page_table_rects(page),
            }
            page_info["figure_candidates"] = _pdf_figure_candidates(page, page_info)
            pages.append(page_info)
        _dedupe_headers(pages)
        paragraphs, body_size, body_left = _build_pdf_paragraphs(pages)
        title = _pdf_title(pages, body_size)
        return {
            "kind": "pdf",
            "path": path,
            "title": title,
            "page_count": len(pages),
            "pages": pages,
            "paragraphs": paragraphs,
            "body_size": body_size,
            "body_left": body_left,
            "warnings": [],
        }
    finally:
        doc.close()


def _pdf_title(pages, body_size):
    best = None
    best_score = 0
    for page in pages[:2]:
        for line in page["lines"]:
            if line["ignored"] or _looks_like_caption(line["text"]):
                continue
            text = line["text"]
            if len(text) < 4 or len(text) > 160:
                continue
            score = line["size"] * (2.0 if line["bold"] else 1.0) + min(len(text), 60) * 0.03
            if line["size"] >= body_size * 1.25 and score > best_score:
                best, best_score = text, score
    return best or ""


# ---------------------------------------------------------------- DOCX
def _docx_heading_level(paragraph):
    try:
        name = (paragraph.style.name or "") if paragraph.style is not None else ""
    except Exception:
        name = ""
    m = re.search(r"(?:heading|標題|标题)\s*(\d+)", name, re.I)
    if m:
        return int(m.group(1))
    # outlineLvl 在 pPr 裡，代表大綱層級。
    try:
        ppr = paragraph._p.pPr
        if ppr is not None:
            lvl = ppr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}outlineLvl")
            if lvl is not None:
                return int(lvl.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val")) + 1
    except Exception:
        pass
    return 0


def _docx_para_runs(paragraph):
    runs = []
    cursor = 0
    for run in paragraph.runs:
        text = run.text or ""
        if not text:
            continue
        runs.append({
            "text": text,
            "start": cursor,
            "end": cursor + len(text),
            "bold": bool(run.bold),
        })
        cursor += len(text)
    return runs


def extract_docx(path):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph

    doc = Document(path)
    paragraphs = []
    tables = []
    body = doc.element.body
    table_index = 0
    total_chars = 0

    for child in body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            para = Paragraph(child, doc)
            text = _clean_line(para.text)
            formula_count = len(child.xpath(".//m:oMath")) if hasattr(child, "xpath") else 0
            has_image = bool(child.xpath(".//w:drawing"))
            if not text and not formula_count and not has_image:
                continue
            level = _docx_heading_level(para)
            style_name = ""
            try:
                style_name = para.style.name or ""
            except Exception:
                style_name = ""
            # 「摘要：……」是摘要正文，不是標題；只有單獨的「摘要」二字才算標題。
            heading = level > 0 or bool(re.match(
                r"^(摘\s*要|abstract|关键词|關鍵詞|keywords?|参考文献|參考文獻|references)"
                r"\s*[:：]?\s*$", text, re.I
            ))
            caption = _looks_like_caption(text)
            item = {
                "index": len(paragraphs),
                "text": text or ("[公式]" if formula_count else "[圖片]"),
                "display_text": text + ("  [公式]" if formula_count else ""),
                "style": style_name,
                "heading_level": level,
                "is_heading": heading,
                "is_caption": caption,
                "has_image": has_image,
                "formula_count": formula_count,
                "in_table": False,
                "table_index": None,
                "runs": _docx_para_runs(para),
                "section_kind": "other",
                "section_title": "",
            }
            paragraphs.append(item)
            total_chars += len(item["text"])
            if total_chars > config.DOC_MAX_TEXT_CHARS:
                raise ValueError("文件文字量過大，請先分割後再上傳。")
        elif tag == "tbl":
            table = Table(child, doc)
            rows = []
            for row in table.rows:
                rows.append([_clean_line(cell.text) for cell in row.cells])
            tables.append({"index": table_index, "rows": rows})
            table_index += 1

    if len(paragraphs) > config.DOC_MAX_DOCX_PARAGRAPHS:
        raise ValueError("Word 段落過多，請先分割後再上傳。")
    # Word 的第一個非圖說段落通常就是標題；不要又被後面的「1. 引言」覆寫。
    title = ""
    for para in paragraphs[:20]:
        if para["text"] and not para["is_caption"] and not para["text"].startswith(("摘要：", "摘要:")):
            title = para["text"]
            break
    if not title:
        for para in paragraphs[:20]:
            if para["is_heading"] and para["text"]:
                title = para["text"]
                break
    return {
        "kind": "docx",
        "path": path,
        "title": title[:160],
        "paragraphs": paragraphs,
        "tables": tables,
        "warnings": [],
    }


# ---------------------------------------------------------------- PPTX
def extract_pptx(path):
    from pptx import Presentation

    prs = Presentation(path)
    slides = []
    if len(prs.slides) > config.DOC_MAX_PPTX_SLIDES:
        raise ValueError("投影片數量超過 %d 張上限。" % config.DOC_MAX_PPTX_SLIDES)
    for index, slide in enumerate(prs.slides):
        title = ""
        try:
            if slide.shapes.title is not None:
                title = _clean_line(slide.shapes.title.text)
        except Exception:
            title = ""
        items = []
        pictures = []
        charts = []
        tables = []
        for shape in slide.shapes:
            try:
                shape_type = shape.shape_type
                name = shape.name or ""
                bbox = [float(shape.left or 0) / 914400, float(shape.top or 0) / 914400,
                        float((shape.left or 0) + (shape.width or 0)) / 914400,
                        float((shape.top or 0) + (shape.height or 0)) / 914400]
            except Exception:
                bbox = [0, 0, 0, 0]
                name = ""
            if getattr(shape, "has_text_frame", False):
                for p in shape.text_frame.paragraphs:
                    text = _clean_line("".join(r.text for r in p.runs) or p.text)
                    if not text:
                        continue
                    if text == title:
                        continue
                    items.append({
                        "kind": "text",
                        "text": text,
                        "level": int(p.level or 0),
                        "bold": any(bool(r.font.bold) for r in p.runs),
                        "bbox": bbox,
                    })
            if getattr(shape, "has_table", False):
                rows = []
                for row in shape.table.rows:
                    rows.append([_clean_line(cell.text) for cell in row.cells])
                tables.append({"bbox": bbox, "rows": rows, "name": name})
            if getattr(shape, "has_chart", False):
                chart = shape.chart
                series = []
                try:
                    for s in chart.series:
                        vals = [v for v in (s.values or [])]
                        series.append({"name": s.name or "", "values": vals[:80]})
                except Exception:
                    pass
                charts.append({
                    "bbox": bbox,
                    "chart_type": str(getattr(chart, "chart_type", "") or ""),
                    "series": series,
                    "name": name,
                })
            if str(shape_type).lower().endswith("picture") or shape_type == 13:
                pictures.append({"bbox": bbox, "name": name})
        notes = ""
        try:
            if slide.has_notes_slide:
                notes = _clean_line(slide.notes_slide.notes_text_frame.text)
        except Exception:
            notes = ""
        if not title:
            for item in items:
                if item["text"]:
                    title = item["text"][:60]
                    break
        slides.append({
            "number": index + 1,
            "title": title,
            "items": items,
            "pictures": pictures,
            "charts": charts,
            "tables": tables,
            "notes": notes,
        })
    title = ""
    if slides:
        title = slides[0]["title"]
    return {
        "kind": "pptx",
        "path": path,
        "title": title[:160],
        "slides": slides,
        "warnings": [],
    }


# ---------------------------------------------------------------- XLSX
_UNIT_RE = re.compile(r"[（(]\s*(?:單位|单位|unit)\s*[:：]?\s*([^）)]{1,20})[）)]", re.I)
_TRAILING_UNIT_RE = re.compile(r"[（(]\s*([^）)]{1,12})\s*[）)]\s*$")


def _cell_value(cell):
    value = cell.value
    if value is None:
        return ""
    if hasattr(value, "isoformat"):
        try:
            return value.isoformat(sep=" ")
        except TypeError:
            return value.isoformat()
    return value


def _column_letter(index):
    from openpyxl.utils import get_column_letter
    return get_column_letter(index)


def _eval_simple_formula(formula, coord_map):
    from openpyxl.utils import column_index_from_string
    import re as _re

    match = _re.match(r"^=\s*(SUM|AVERAGE|AVG)\s*\(\s*([A-Z]+\d+)\s*:\s*([A-Z]+\d+)\s*\)\s*$",
                      formula or "", _re.I)
    if not match:
        return None
    kind, start, end = match.group(1).upper(), match.group(2), match.group(3)
    m1 = _re.match(r"([A-Z]+)(\d+)", start)
    m2 = _re.match(r"([A-Z]+)(\d+)", end)
    if not m1 or not m2:
        return None
    c1, r1 = column_index_from_string(m1.group(1)), int(m1.group(2))
    c2, r2 = column_index_from_string(m2.group(1)), int(m2.group(2))
    values = []
    for r in range(min(r1, r2), max(r1, r2) + 1):
        for c in range(min(c1, c2), max(c1, c2) + 1):
            coord = _column_letter(c) + str(r)
            cell = coord_map.get(coord)
            if not cell:
                continue
            value = cell.get("value")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                values.append(float(value))
    if not values:
        return None
    return sum(values) if kind == "SUM" else sum(values) / len(values)


def extract_xlsx(path):
    import openpyxl

    wb = openpyxl.load_workbook(path, data_only=True, read_only=False)
    # 另外讀一份公式本，讓 =SUM(...) 這類簡單公式在預覽中也能顯示結果；
    # 計算欄位仍只使用 data_only 的數值，避免把「合計列」重複加總。
    try:
        wb_formula = openpyxl.load_workbook(path, data_only=False, read_only=False)
    except Exception:
        wb_formula = None
    sheets = []
    for ws in wb.worksheets:
        max_row = min(int(ws.max_row or 0), config.DOC_MAX_XLSX_ROWS)
        max_col = min(int(ws.max_column or 0), config.DOC_MAX_XLSX_COLS)
        rows = []
        for r in range(1, max_row + 1):
            row = []
            for c in range(1, max_col + 1):
                cell = ws.cell(row=r, column=c)
                value = _cell_value(cell)
                formula = ""
                if wb_formula is not None:
                    try:
                        raw = wb_formula[ws.title].cell(row=r, column=c).value
                        if isinstance(raw, str) and raw.startswith("="):
                            formula = raw
                    except Exception:
                        formula = ""
                row.append({
                    "value": value,
                    "display_value": value,
                    "formula": formula,
                    "coordinate": cell.coordinate,
                    "number_format": cell.number_format or "",
                    "type": cell.data_type,
                })
            rows.append(row)
        # 計算簡單的 SUM／AVERAGE 公式，只放進 display_value 供預覽。
        coord_map = {}
        for row in rows:
            for cell in row:
                coord_map[cell.get("coordinate")] = cell
        for row in rows:
            for cell in row:
                if cell.get("formula"):
                    computed = _eval_simple_formula(cell["formula"], coord_map)
                    if computed is not None:
                        cell["display_value"] = computed
        # 表頭：第一個至少兩個非空字串的列。
        header_row = 0
        for i, row in enumerate(rows[:12]):
            strings = [str(c["value"]).strip() for c in row if str(c["value"]).strip()]
            if len(strings) >= 2:
                header_row = i
                break
        header = rows[header_row] if rows else []
        columns = []
        for c in range(max_col):
            name = str(header[c]["value"]).strip() if c < len(header) else ""
            if not name:
                name = "欄%s" % _column_letter(c + 1)
            unit = ""
            m = _UNIT_RE.search(name)
            if m:
                unit = m.group(1).strip()
            else:
                m2 = _TRAILING_UNIT_RE.search(name)
                if m2:
                    unit = m2.group(1).strip()
            values = []
            numeric = 0
            last_numeric_row = header_row + 1
            last_value_row = header_row + 1
            for r in range(header_row + 1, len(rows)):
                val = rows[r][c]["value"] if c < len(rows[r]) else ""
                if val == "" or val is None:
                    continue
                last_value_row = max(last_value_row, r + 1)
                if isinstance(val, (int, float)) and not isinstance(val, bool):
                    numeric += 1
                    values.append(float(val))
                    last_numeric_row = max(last_numeric_row, r + 1)
                else:
                    try:
                        f = float(str(val).replace(",", "").strip())
                        numeric += 1
                        values.append(f)
                        last_numeric_row = max(last_numeric_row, r + 1)
                    except ValueError:
                        pass
            end_row = last_numeric_row if numeric else last_value_row
            columns.append({
                "index": c + 1,
                "letter": _column_letter(c + 1),
                "name": name,
                "unit": unit,
                "numeric_count": numeric,
                "sample_values": values[:8],
                "value_start_row": header_row + 2,
                "value_end_row": end_row,
                "range": "%s%d:%s%d" % (
                    _column_letter(c + 1), header_row + 2,
                    _column_letter(c + 1), end_row,
                ),
            })
        charts = []
        try:
            for ch in ws._charts:
                title = ""
                try:
                    if ch.title is not None:
                        title = str(ch.title)
                except Exception:
                    title = ""
                charts.append({"title": title[:120]})
        except Exception:
            pass
        sheets.append({
            "name": ws.title,
            "max_row": max_row,
            "max_col": max_col,
            "header_row": header_row + 1,
            "rows": rows,
            "columns": columns,
            "charts": charts,
            "merged": [str(rng) for rng in ws.merged_cells.ranges][:80],
        })
    wb.close()
    if wb_formula is not None:
        try:
            wb_formula.close()
        except Exception:
            pass
    title = ""
    if sheets:
        title = sheets[0]["name"]
    return {
        "kind": "xlsx",
        "path": path,
        "title": title[:160],
        "sheets": sheets,
        "warnings": [],
    }


def extract(path, ext):
    ext = (ext or "").lower()
    if ext == "pdf":
        return extract_pdf(path)
    if ext == "docx":
        return extract_docx(path)
    if ext == "pptx":
        return extract_pptx(path)
    if ext == "xlsx":
        return extract_xlsx(path)
    raise ValueError("不支援的文件格式：" + ext)
