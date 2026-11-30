"""用 PyMuPDF 在原始 PDF 座標上寫入高亮與圖框。

輸出的 PDF 是原檔的副本，原始檔不動；高亮是標準 PDF Highlight annotation，
Acrobat、Edge、Chrome、Foxit 等獨立閱讀器都會顯示。
"""
import os

import pymupdf as fitz

from . import labels


def _rgb(hex_color):
    return labels.hex_to_rgb01(hex_color) or (1.0, 0.9, 0.42)


def _clamp_rect(page, rect):
    r = fitz.Rect(rect)
    r.x0 = max(page.rect.x0, min(r.x0, page.rect.x1))
    r.x1 = max(page.rect.x0, min(r.x1, page.rect.x1))
    r.y0 = max(page.rect.y0, min(r.y0, page.rect.y1))
    r.y1 = max(page.rect.y0, min(r.y1, page.rect.y1))
    if r.x1 - r.x0 < 1:
        r.x1 = min(page.rect.x1, r.x0 + 1)
    if r.y1 - r.y0 < 1:
        r.y1 = min(page.rect.y1, r.y0 + 1)
    return r


def _add_highlight(page, rect, label, text, opacity=0.5):
    try:
        annot = page.add_highlight_annot(_clamp_rect(page, rect))
        annot.set_colors(stroke=_rgb(labels.color_of(label)))
        annot.set_opacity(opacity)
        annot.set_info(content=(label + "：" + (text or "")[:100]).strip())
        annot.update()
        return annot
    except Exception:
        return None


def _add_figure_border(page, bbox, uncertain=False, note=""):
    try:
        annot = page.add_rect_annot(_clamp_rect(page, bbox))
        annot.set_colors(stroke=(0.05, 0.56, 0.58))
        if uncertain:
            annot.set_border(width=1.0, dashes=[3, 2])
        else:
            annot.set_border(width=1.2)
        annot.set_info(content=("圖說配對" + ("（待確認）" if uncertain else "") +
                                (("：" + note) if note else "")))
        annot.update()
        return annot
    except Exception:
        return None


def annotate(input_path, output_path, analysis):
    """回傳統計 dict；失敗時拋出例外，呼叫端負責標記錯誤。"""
    if not os.path.isfile(input_path):
        raise FileNotFoundError(input_path)
    doc = fitz.open(input_path)
    try:
        if doc.is_encrypted:
            raise ValueError("PDF 有密碼保護，無法寫入標註。")
        highlights = 0
        figure_boxes = 0
        pages = {page.number + 1: page for page in doc}
        for unit in analysis.get("units") or []:
            location = unit.get("location") or {}
            rects = location.get("rects") or []
            rect_pages = location.get("rect_pages") or []
            if not rects:
                continue
            labels_to_draw = unit.get("labels") or [unit.get("label")]
            # 摘要黃色先畫，功能色後畫，重疊時功能色在上層。
            ordered = []
            for lab in labels_to_draw:
                if lab == "摘要":
                    ordered.insert(0, lab)
                else:
                    ordered.append(lab)
            for lab in ordered:
                if lab == "其他" or not labels.color_of(lab):
                    continue
                for index, rect in enumerate(rects):
                    pno = rect_pages[index] if index < len(rect_pages) else None
                    pno = pno or location.get("page") or unit.get("page") or 0
                    page = pages.get(int(pno))
                    if page is None:
                        continue
                    if _add_highlight(page, rect, lab, unit.get("text")):
                        highlights += 1
        for fig in analysis.get("figures") or []:
            bbox = fig.get("bbox") or []
            if not fig.get("paired") or len(bbox) != 4:
                continue
            page = pages.get(int(fig.get("page") or 0))
            if page is None:
                continue
            if _add_figure_border(page, bbox, bool(fig.get("uncertain")), fig.get("note") or fig.get("caption") or ""):
                figure_boxes += 1
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        doc.save(output_path, garbage=3, deflate=True)
        return {
            "highlights": highlights,
            "figure_boxes": figure_boxes,
            "output": output_path,
        }
    finally:
        doc.close()
