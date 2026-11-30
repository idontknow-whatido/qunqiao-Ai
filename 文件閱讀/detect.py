"""文件類型、標題、章節範圍與句子切分。"""
import re

from . import labels
from .extract import _sentence_ranges, _sentence_rects

_HEADING_KEYWORDS = [
    (r"摘\s*要|abstract", "abstract"),
    (r"关键词|關鍵詞|keywords?", "keywords"),
    (r"参考文献|參考文獻|references|bibliography", "references"),
    (r"结\s*论|結\s*論|conclusion|conclusions|结语|結語", "conclusion"),
    (r"结\s*果|結\s*果|results?|结果与分析|結果與分析", "results"),
    (r"讨\s*论|討\s*論|discussion", "discussion"),
    (r"方\s*法|method|methods|研究方法|数据与方法|資料與方法|研究设计|研究設計", "method"),
    (r"引\s*言|前\s*言|introduction|绪论|緒論|背景", "intro"),
]
_CAPTION_RE = re.compile(r"^\s*(?:图|圖|figure|fig\.?|表|table)\s*\d+[\.\s、:：]", re.I)


def kind_for_heading(title):
    text = re.sub(r"\s+", "", title or "")
    for pattern, kind in _HEADING_KEYWORDS:
        if re.search(pattern, text, re.I):
            return kind
    return "other"


def _heading_level(title):
    m = re.match(r"^\s*(\d+(?:\.\d+)*)", title or "")
    if not m:
        return 1
    return m.group(1).count(".") + 1


def detect_mode(extracted):
    kind = extracted.get("kind")
    if kind == "xlsx":
        return "spreadsheet"
    if kind == "pptx":
        return "slides"
    if kind == "pdf":
        pages = extracted.get("pages") or []
        # 投影片匯出的 PDF 通常橫向、每頁文字少。
        landscape = sum(1 for p in pages if p["width"] > p["height"] * 1.15)
        avg_lines = sum(len([l for l in p["lines"] if not l.get("ignored")]) for p in pages) / max(1, len(pages))
        if landscape >= max(1, len(pages) * 0.7) and avg_lines < 22:
            return "slides"
        text = _all_text(extracted)
        if re.search(r"摘\s*要|abstract", text, re.I) and re.search(
                r"参考文献|參考文獻|references", text, re.I):
            return "paper"
        if re.search(r"摘\s*要|abstract", text, re.I) and re.search(r"研究方法|方法|method", text, re.I):
            return "paper"
        return "article"
    if kind == "docx":
        text = _all_text(extracted)
        if re.search(r"摘\s*要|abstract", text, re.I) and re.search(
                r"参考文献|參考文獻|references|研究方法|method", text, re.I):
            return "paper"
        return "article"
    return "article"


def _all_text(extracted):
    if extracted.get("kind") in ("pdf", "docx"):
        return "\n".join(p.get("text") or "" for p in extracted.get("paragraphs") or [])
    if extracted.get("kind") == "pptx":
        parts = []
        for s in extracted.get("slides") or []:
            parts.append(s.get("title") or "")
            parts.extend(i.get("text") or "" for i in s.get("items") or [])
        return "\n".join(parts)
    return ""


def assign_sections(extracted):
    """就地寫入 paragraph.section_kind／section_title，回傳章節清單。"""
    kind = extracted.get("kind")
    if kind not in ("pdf", "docx"):
        return []
    paragraphs = extracted.get("paragraphs") or []
    headings = []
    body_size = float(extracted.get("body_size") or 10.0)
    doc_title = re.sub(r"\s+", "", extracted.get("title") or "")
    for para in paragraphs:
        title = (para.get("text") or "").strip()
        if not title:
            continue
        is_heading = bool(para.get("is_heading")) or (para.get("kind") == "heading")
        # PDF 的摘要標題常被排成「摘  要」，即使字級判斷失準也要收進來。
        if re.match(r"^(摘\s*要|abstract|关键词|關鍵詞|keywords?|参考文献|參考文獻|references)\b",
                    title, re.I) and len(title) <= 40:
            is_heading = True
        if is_heading and not _CAPTION_RE.match(title):
            hkind = kind_for_heading(title)
            if hkind == "keywords":
                hkind = "other"
            # 第 1 頁的大字通常是論文標題，不是章節；不要讓它變成一個 method 段。
            sizes = [line.get("size") or 0 for line in para.get("lines") or []]
            big_title = bool(sizes) and max(sizes) >= body_size * 1.3
            same_as_title = bool(doc_title) and re.sub(r"\s+", "", title) == doc_title
            if (hkind == "other" and (big_title or same_as_title)
                    and (para.get("page_start") == 1)):
                para["is_heading"] = True
                para["_heading_kind"] = "other"
                continue
            headings.append({
                "index": para["index"],
                "title": title,
                "kind": hkind,
                "level": para.get("heading_level") or _heading_level(title),
                "page": para.get("page_start"),
            })
            para["is_heading"] = True
            para["_heading_kind"] = kind_for_heading(title)

    # 如果沒有抓到摘要標題，退而找正文中第一個以「摘要」開頭的長段落。
    if not any(h["kind"] == "abstract" for h in headings):
        for para in paragraphs[:80]:
            text = (para.get("text") or "").strip()
            if len(text) >= 25 and re.match(r"^摘\s*要", text):
                headings.append({
                    "index": para["index"],
                    "title": "摘要",
                    "kind": "abstract",
                    "level": 1,
                    "page": para.get("page_start"),
                    "implicit": True,
                    "include_heading": True,
                })
                break
    headings.sort(key=lambda h: h["index"])

    # 先全部歸到 other，再依 heading 範圍覆寫。
    for para in paragraphs:
        para["section_kind"] = "other"
        para["section_title"] = ""

    sections = []
    for i, heading in enumerate(headings):
        start = heading["index"] if heading.get("include_heading") else heading["index"] + 1
        end = headings[i + 1]["index"] if i + 1 < len(headings) else len(paragraphs)
        if start >= end:
            continue
        # 摘要範圍在「關鍵詞」標題前就結束，避免把關鍵詞也算摘要。
        for j in range(i + 1, len(headings)):
            if headings[j]["kind"] == "keywords":
                end = min(end, headings[j]["index"])
                break
        if heading["kind"] == "abstract":
            for j in range(start, end):
                if re.match(r"^(关键词|關鍵詞|keywords?)\s*[:：]?", paragraphs[j].get("text") or "", re.I):
                    end = j
                    break
        sec_kind = heading["kind"]
        if sec_kind == "keywords":
            sec_kind = "other"
        elif heading.get("_heading_kind") == "keywords":
            sec_kind = "other"
        # 小節標題若明顯是「結果／評定／檢驗」，就從方法切成結果，
        # 讓「研究發現」規則知道目前在看結果段。
        title = heading["title"]
        if heading["kind"] == "other" and re.search(r"评定|評定|检验|檢驗|结果|結果|误差分析|誤差分析", title):
            sec_kind = "results"
        elif heading["kind"] == "other" and re.search(
                r"方案|模型|研制|研製|方法|步骤|步驟|预报|預報|应用|應用|确定|確定|计算|計算", title):
            sec_kind = "method"
        elif heading["kind"] == "other" and re.search(r"分析|讨论|討論", title):
            sec_kind = "results"
        for para in paragraphs[start:end]:
            para["section_kind"] = sec_kind
            para["section_title"] = heading["title"]
        first = paragraphs[start]
        last = paragraphs[end - 1]
        sections.append({
            "title": heading["title"],
            "kind": sec_kind,
            "heading_index": heading["index"],
            "start_index": start,
            "end_index": end - 1,
            "page_start": first.get("page_start") or heading.get("page"),
            "page_end": last.get("page_end") or last.get("page_start"),
            "paragraph_start": start if kind == "docx" else None,
            "paragraph_end": end - 1 if kind == "docx" else None,
        })
    extracted["sections"] = sections
    return sections


def paragraph_sentences(extracted, para):
    """把一個段落切成句子；PDF 會附上每行矩形，DOCX 附字元位移。"""
    text = para.get("text") or ""
    if not text:
        return []
    units = []
    for start, end, sentence in _sentence_ranges(text):
        sentence = sentence.strip()
        if len(sentence) < 2:
            continue
        # 去掉句首尾空白後，位移也要同步，PDF 矩形才會對準。
        lead = len(text[start:end]) - len(text[start:end].lstrip())
        trail = len(text[start:end]) - len(text[start:end].rstrip())
        s0, s1 = start + lead, end - trail
        unit = {
            "text": sentence,
            "char_start": s0,
            "char_end": s1,
            "section_kind": para.get("section_kind") or "other",
            "section_title": para.get("section_title") or "",
            "paragraph_index": para.get("index"),
            "page": para.get("page_start"),
            "in_table": bool(para.get("in_table")),
            "kind": "caption" if para.get("is_caption") or para.get("kind") == "caption" else "sentence",
            "location": {},
        }
        if extracted.get("kind") == "pdf":
            rects = []
            rect_pages = []
            for line in para.get("lines") or []:
                ls, le = line.get("char_start", 0), line.get("char_end", 0)
                if le <= s0 or ls >= s1:
                    continue
                local_start = max(s0, ls) - ls
                local_end = min(s1, le) - ls
                line_rects = _sentence_rects([line], ls + local_start, ls + local_end)
                if line_rects:
                    rects.append(line_rects[0])
                    rect_pages.append(line.get("page"))
            unit["location"] = {
                "page": para.get("page_start"),
                "rects": rects,
                "rect_pages": rect_pages,
                "pages": sorted({p for p in para.get("pages") or [para.get("page_start")] if p}),
            }
        else:
            unit["location"] = {
                "paragraph": para.get("index"),
                "paragraph_number": (para.get("index") or 0) + 1,
            }
        units.append(unit)
    return units


def section_label(kind):
    return labels.SECTION_KINDS.get(kind, "正文")
