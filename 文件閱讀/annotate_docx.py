"""在原始 DOCX 的文字 run 上加入底色，不重建整份文件。

作法是複製原檔後，只對有標註的字元範圍加 w:shd（character shading）：
- 段落、字體、表格、圖片、公式與其他 XML 都保持原樣。
- 摘要段落加整段淺黃底，摘要中的功能句再用 run 底色疊上。
- 圖片段落加細框；圖說文字加淺青底。
"""
import copy
import os
import shutil

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from . import labels

_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def _shade_run(run, color):
    if not color:
        return
    rpr = run._r.get_or_add_rPr()
    for old in rpr.findall(qn("w:shd")):
        rpr.remove(old)
    shd = rpr.makeelement(qn("w:shd"), {
        qn("w:val"): "clear",
        qn("w:color"): "auto",
        qn("w:fill"): color.lstrip("#"),
    })
    rpr.append(shd)


def _shade_paragraph(paragraph, color):
    if not color:
        return
    ppr = paragraph._p.get_or_add_pPr()
    for old in ppr.findall(qn("w:shd")):
        ppr.remove(old)
    shd = ppr.makeelement(qn("w:shd"), {
        qn("w:val"): "clear",
        qn("w:color"): "auto",
        qn("w:fill"): color.lstrip("#"),
    })
    ppr.append(shd)


def _border_paragraph(paragraph, color="0E8F8F"):
    ppr = paragraph._p.get_or_add_pPr()
    for old in ppr.findall(qn("w:pBdr")):
        ppr.remove(old)
    border = ppr.makeelement(qn("w:pBdr"), {})
    for side in ("top", "left", "bottom", "right"):
        border.append(ppr.makeelement(qn("w:" + side), {
            qn("w:val"): "single",
            qn("w:sz"): "4",
            qn("w:space"): "4",
            qn("w:color"): color,
        }))
    ppr.append(border)


def _border_inline_images(paragraph, color="0E8F8F"):
    """直接為圖片本體加細框；找不到圖片時回 False，呼叫端可退回段落框。"""
    found = False
    for pic in paragraph._p.findall(".//" + qn("pic:pic")):
        sp_pr = pic.find(qn("pic:spPr"))
        if sp_pr is None:
            continue
        for old in sp_pr.findall(qn("a:ln")):
            sp_pr.remove(old)
        ln = OxmlElement("a:ln")
        ln.set("w", "12700")  # 1 pt
        solid = OxmlElement("a:solidFill")
        clr = OxmlElement("a:srgbClr")
        clr.set("val", color)
        solid.append(clr)
        ln.append(solid)
        sp_pr.append(ln)
        found = True
    return found


def _has_complex_content(run):
    """含圖片、公式、tab、換行的 run 不切，避免破壞內容。"""
    for child in run._r:
        tag = child.tag
        if tag in (qn("w:rPr"), qn("w:t")):
            continue
        return True
    return False


def _split_run(run, offset):
    """把 run 在 offset 處切成兩個 run；回傳右半，失敗回 None。"""
    if offset <= 0 or _has_complex_content(run):
        return None
    full = run.text or ""
    if offset >= len(full):
        return None
    left_text, right_text = full[:offset], full[offset:]
    parent = run._parent

    # 原 run 只保留左半文字（保留 rPr 與其他屬性）。
    for t in run._r.findall(qn("w:t")):
        run._r.remove(t)
    left_t = OxmlElement("w:t")
    left_t.text = left_text
    if left_text != left_text.strip():
        left_t.set(qn("xml:space"), "preserve")
    run._r.append(left_t)

    right_r = copy.deepcopy(run._r)
    for t in right_r.findall(qn("w:t")):
        right_r.remove(t)
    right_t = OxmlElement("w:t")
    right_t.text = right_text
    if right_text != right_text.strip():
        right_t.set(qn("xml:space"), "preserve")
    right_r.append(right_t)
    run._r.addnext(right_r)

    from docx.text.run import Run
    return Run(right_r, parent)


def _split_boundary(paragraph, offset):
    if offset <= 0:
        return True
    cursor = 0
    for run in list(paragraph.runs):
        length = len(run.text or "")
        end = cursor + length
        if cursor < offset < end:
            return _split_run(run, offset - cursor) is not None
        if offset == cursor:
            return True
        cursor = end
    return True


def _apply_span(paragraph, start, end, color):
    if end <= start or not color:
        return False
    _split_boundary(paragraph, start)
    _split_boundary(paragraph, end)
    applied = False
    cursor = 0
    for run in list(paragraph.runs):
        length = len(run.text or "")
        run_start, run_end = cursor, cursor + length
        cursor = run_end
        if run_end <= start or run_start >= end:
            continue
        if run_start >= start and run_end <= end:
            _shade_run(run, color)
            applied = True
        elif run_start < start or run_end > end:
            # 切分失敗（例如 run 內有圖片／tab）：整段上色，至少保留可見標記。
            _shade_run(run, color)
            applied = True
    return applied


def annotate(input_path, output_path, analysis):
    if not os.path.isfile(input_path):
        raise FileNotFoundError(input_path)
    shutil.copy2(input_path, output_path)
    doc = Document(output_path)
    # 抽取時只計入有文字／公式／圖片的段落；這裡要用同一個索引規則。
    paragraphs = []
    for paragraph in doc.paragraphs:
        has_formula = bool(paragraph._p.findall(".//" + qn("m:oMath")))
        has_drawing = bool(paragraph._p.findall(".//" + qn("w:drawing")))
        if (paragraph.text or "").strip() or has_formula or has_drawing:
            paragraphs.append(paragraph)
    para_payload = {p.get("index"): p for p in (analysis.get("paragraphs") or [])}
    units_by_para = {}
    for unit in analysis.get("units") or []:
        location = unit.get("location") or {}
        idx = location.get("paragraph")
        if idx is None:
            idx = unit.get("paragraph_index")
        if idx is None:
            continue
        units_by_para.setdefault(int(idx), []).append(unit)

    shaded_runs = 0
    bordered = 0
    for index, paragraph in enumerate(paragraphs):
        info = para_payload.get(index)
        if info is None:
            continue
        if info.get("abstract"):
            _shade_paragraph(paragraph, labels.color_of("摘要"))
        if info.get("has_image"):
            if not _border_inline_images(paragraph):
                _border_paragraph(paragraph)
            bordered += 1
        for unit in units_by_para.get(index, []):
            start = int(unit.get("char_start") or 0)
            end = int(unit.get("char_end") or 0)
            draw_labels = unit.get("labels") or [unit.get("label")]
            # 摘要黃底已由段落底色處理；這裡只畫功能色。
            if info.get("abstract"):
                draw_labels = [lab for lab in draw_labels if lab != "摘要"]
            for lab in draw_labels:
                color = labels.color_of(lab)
                if not color or lab == "其他":
                    continue
                if _apply_span(paragraph, start, end, color):
                    shaded_runs += 1
    doc.save(output_path)
    return {
        "shaded_runs": shaded_runs,
        "bordered_images": bordered,
        "output": output_path,
    }
