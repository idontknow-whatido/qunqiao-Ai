"""把已生成的 AI 回答轉成 Word。

- 只讀 message_store 內的內容，不會重新呼叫 AI。
- 支援標題、粗體、編號步驟、項目清單、Markdown 表格。
- 數學公式優先轉成 Word OMML（可編輯）；轉換失敗才用公式圖片。
- 文件回答會保留原檔名、PDF 頁碼／Word 段號／投影片張號／Excel 儲存格。
"""
import io
import os
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

_M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_MATH_TOKEN = re.compile(
    r"(\*\*.+?\*\*|__.+?__|`[^`\n]+`|\$[^$\n]+\$|\\\(.+?\\\)|\*[^*\n]+\*)"
)
_MATH_LINE_LABEL = re.compile(
    r"^(答案|結論|结论|公式|所以|因此|其中|驗證|验证|原因|線索|线索|步驟|步骤)[：:]\s*(.+)$"
)
_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{3,}:?\s*(\|\s*:?-{3,}:?\s*)+\|?\s*$")


def _safe_filename(text, suffix):
    base = re.sub(r'[\\/:*?"<>|\r\n\t]', "", str(text or "")).strip()
    base = re.sub(r"\s+", " ", base)[:48].strip() or "AI回覆"
    return base + suffix


def _strip_markdown(text):
    text = re.sub(r"```(?:[a-zA-Z0-9_+-]+)?\s*", "", text or "")
    text = text.replace("```", "")
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", text)
    text = text.replace("$", "")
    return text.strip()




def _topic(message):
    """從題目／問題取一個適合當檔名與標題的短主題。"""
    text = str(message.get("title") or message.get("question") or "").strip()
    text = re.sub(r"\$[^$]*\$", "", text)
    text = re.sub(r"\\\([^)]*\\\)", "", text)
    text = re.sub(r"\\\[.*?\\\]", "", text)
    text = re.split(r"[。！？\n]", text)[0].strip()
    text = re.sub(r"^(?:請幫我|請你|請解|請計算|請說明|請|幫我|麻煩|求解|解釋|計算|解)\s*", "", text)
    text = re.split(r"[，,]\s*(?:答案|步驟|請|並|而且)", text)[0].strip(" ：:，,")
    return text or str(message.get("question") or message.get("title") or "AI 回答").strip()


def _doc_filename(message):
    md = message.get("metadata") or {}
    doc = md.get("doc") or (md.get("analysis") or {}).get("doc") or {}
    kind = message.get("kind") or "chat"
    if doc.get("filename") and kind in ("doc_chat", "document_analysis"):
        stem = os.path.splitext(os.path.basename(doc["filename"]))[0]
        return _safe_filename(stem, "_文件分析.docx")
    topic = _topic(message)
    # 「數列通項公式 1,4,9,16,25」→「數列通項公式」，檔名更像題目／主題。
    topic = re.sub(r"[\s,，、:：]*(?:\d+[\s,，、]*)+$", "", topic).strip() or topic
    if kind == "solve":
        return _safe_filename(_strip_markdown(topic)[:40], "_解題講解.docx")
    if kind == "image_chat":
        return _safe_filename(_strip_markdown(topic)[:40], "_看圖講解.docx")
    if re.search(r"解|計算|数列|數列|方程|公式|證明|求", topic):
        return _safe_filename(_strip_markdown(topic)[:40], "_解題講解.docx")
    return _safe_filename(_strip_markdown(topic)[:40], "_AI回覆.docx")


def _set_base_font(doc):
    style = doc.styles["Normal"]
    style.font.name = "Microsoft JhengHei"
    style.font.size = Pt(10.5)
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    rfonts.set(qn("w:eastAsia"), "Microsoft JhengHei")


def _omml_element(latex, display=False):
    """LaTeX → OMML；失敗回 None。"""
    try:
        import latex2mathml.converter
        import mathml2omml

        formula = str(latex or "").strip()
        formula = re.sub(r"^\$\$?|\$\$?$", "", formula).strip()
        formula = re.sub(r"^\\\[|\\\]$", "", formula).strip()
        formula = re.sub(r"^\\\(|\\\)$", "", formula).strip()
        if not formula:
            return None
        mathml = latex2mathml.converter.convert(formula)
        omml = mathml2omml.convert(mathml)
        if "<m:oMath" not in omml:
            return None
        if "xmlns:m=" not in omml:
            omml = omml.replace("<m:oMath", '<m:oMath xmlns:m="%s"' % _M_NS, 1)
        if display:
            omml = '<m:oMathPara xmlns:m="%s">%s</m:oMathPara>' % (_M_NS, omml)
        return parse_xml(omml)
    except Exception:
        return None


def _formula_png(latex):
    """matplotlib 公式圖片；mathtext 失敗時退回清晰文字圖片。"""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        formula = str(latex or "").strip()
        formula = re.sub(r"^\$\$?|\$\$?$", "", formula).strip()
        formula = re.sub(r"^\\\[|\\\]$", "", formula).strip()
        formula = re.sub(r"^\\\(|\\\)$", "", formula).strip()
        for use_math in (True, False):
            try:
                fig = plt.figure(figsize=(max(1.4, min(7.0, len(formula) * 0.11)), 0.8), dpi=220)
                fig.patch.set_alpha(0)
                shown = "$%s$" % formula if use_math else formula
                fig.text(0.01, 0.5, shown, fontsize=15 if use_math else 11,
                         va="center", color="#17283e", family="DejaVu Sans")
                buf = io.BytesIO()
                fig.savefig(buf, format="png", transparent=True, bbox_inches="tight", pad_inches=0.04)
                plt.close(fig)
                buf.seek(0)
                return buf
            except Exception:
                try:
                    plt.close(fig)
                except Exception:
                    pass
        return None
    except Exception:
        return None


def _add_formula(paragraph, latex, display=False):
    element = _omml_element(latex, display=display)
    if element is not None:
        paragraph._p.append(element)
        return True
    stream = _formula_png(latex)
    if stream is not None:
        try:
            paragraph.add_run().add_picture(stream, width=Inches(min(5.8, max(1.2, len(latex) * 0.09))))
            return True
        except Exception:
            pass
    fallback = re.sub(r"^\$\$?|\$\$?$", "", str(latex or "")).strip()
    run = paragraph.add_run(fallback or str(latex))
    run.font.name = "Cambria Math"
    run.italic = True
    return False


def _add_inline_runs(paragraph, text, bold=False, italic=False):
    """解析粗體、斜體、inline code、$公式$。"""
    pos = 0
    for match in _MATH_TOKEN.finditer(text or ""):
        if match.start() > pos:
            run = paragraph.add_run(text[pos:match.start()])
            run.bold = bold or None
            run.italic = italic or None
        token = match.group(0)
        if token.startswith("**") and token.endswith("**"):
            _add_inline_runs(paragraph, token[2:-2], bold=True, italic=italic)
        elif token.startswith("__") and token.endswith("__"):
            _add_inline_runs(paragraph, token[2:-2], bold=True, italic=italic)
        elif token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
        elif token.startswith("$") and token.endswith("$"):
            if not _add_formula(paragraph, token[1:-1]):
                run = paragraph.add_run(token[1:-1])
                run.italic = True
        elif token.startswith("\\(") and token.endswith("\\)"):
            if not _add_formula(paragraph, token[2:-2]):
                run = paragraph.add_run(token[2:-2])
                run.italic = True
        elif token.startswith("*") and token.endswith("*"):
            run = paragraph.add_run(token[1:-1])
            run.italic = True
        pos = match.end()
    if pos < len(text or ""):
        run = paragraph.add_run(text[pos:])
        run.bold = bold or None
        run.italic = italic or None


def _rich_paragraph(doc, text, style=None, bold=False):
    paragraph = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    _add_inline_runs(paragraph, text, bold=bold)
    return paragraph


def _looks_like_formula(text):
    text = (text or "").strip()
    if not text or len(text) > 140:
        return False
    if re.search(r"[。！？；]", text):
        return False
    if not re.search(r"[=＝^_\\]|\\frac|\\sqrt|\\sum|\\int", text):
        return False
    return len(re.findall(r"[㐀-鿿]", text)) <= 2


def _display_math_line(line):
    text = (line or "").strip()
    if text.startswith("$$") and text.endswith("$$") and len(text) > 4:
        return text[2:-2].strip()
    if text.startswith("\\[") and text.endswith("\\]"):
        return text[2:-2].strip()
    if text.startswith("$") and text.endswith("$") and text.count("$") == 2:
        return text[1:-1].strip()
    if _looks_like_formula(text):
        return text
    return ""


def _table_rows(lines, start):
    rows = []
    i = start
    while i < len(lines) and "|" in lines[i] and lines[i].strip():
        raw = lines[i].strip()
        if _TABLE_SEP.match(raw):
            i += 1
            continue
        cells = [c.strip() for c in raw.strip("|").split("|")]
        rows.append(cells)
        i += 1
    if len(rows) < 2:
        return None, start
    return rows, i


def _write_table(doc, rows):
    cols = max(len(r) for r in rows)
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    for r_idx, row in enumerate(rows):
        for c_idx in range(cols):
            cell = table.cell(r_idx, c_idx)
            cell.text = ""
            paragraph = cell.paragraphs[0]
            value = row[c_idx] if c_idx < len(row) else ""
            _add_inline_runs(paragraph, value, bold=(r_idx == 0))
            if r_idx == 0:
                shd = cell._tc.get_or_add_tcPr().makeelement(qn("w:shd"), {
                    qn("w:val"): "clear", qn("w:color"): "auto", qn("w:fill"): "E7EEF7",
                })
                cell._tc.get_or_add_tcPr().append(shd)
    doc.add_paragraph()


def _write_content(doc, text):
    lines = (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("```"):
            i += 1
            continue
        table_next = lines[i + 1].strip() if i + 1 < len(lines) else ""
        if stripped.startswith("|") or ("|" in stripped and _TABLE_SEP.match(table_next)):
            rows, next_i = _table_rows(lines, i)
            if rows:
                _write_table(doc, rows)
                i = next_i
                continue
        heading = re.match(r"^(#{1,6})\s+(.+)$", stripped)
        if heading:
            level = min(4, len(heading.group(1)))
            doc.add_heading(_strip_markdown(heading.group(2)), level=level)
            i += 1
            continue
        if re.match(r"^(答案|解題步驟|解题步骤|步驟|步骤|結論|结论|分析摘要|摘要|建議|建议|來源|来源)[：:]?$", stripped):
            doc.add_heading(stripped.rstrip("：:"), level=1)
            i += 1
            continue
        label_text = re.match(
            r"^(答案|結論|结论|分析|建議|建议|驗證|验证|原因|線索|线索|步驟|步骤|解題步驟|解题步骤)[：:]\s*(.+)$",
            stripped,
        )
        if label_text and not _looks_like_formula(label_text.group(2)):
            paragraph = doc.add_paragraph()
            run = paragraph.add_run(label_text.group(1) + "：")
            run.bold = True
            _add_inline_runs(paragraph, label_text.group(2))
            i += 1
            continue
        labeled = _MATH_LINE_LABEL.match(stripped)
        if labeled and _looks_like_formula(labeled.group(2)):
            paragraph = doc.add_paragraph()
            run = paragraph.add_run(labeled.group(1) + "：")
            run.bold = True
            _add_formula(paragraph, labeled.group(2))
            i += 1
            continue
        numbered = re.match(r"^\s*(?:\d+[.)、]|[（(]\d+[）)])\s+(.+)$", line)
        if numbered:
            content = numbered.group(1)
            paragraph = doc.add_paragraph(style="List Number")
            if _looks_like_formula(content):
                _add_formula(paragraph, content)
            else:
                _add_inline_runs(paragraph, content)
            i += 1
            continue
        bullet = re.match(r"^\s*[-*•·]\s+(.+)$", line)
        if bullet:
            content = bullet.group(1)
            paragraph = doc.add_paragraph(style="List Bullet")
            if _looks_like_formula(content):
                _add_formula(paragraph, content)
            else:
                _add_inline_runs(paragraph, content)
            i += 1
            continue
        math = _display_math_line(stripped)
        if math:
            paragraph = doc.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _add_formula(paragraph, math, display=True)
            i += 1
            continue
        blockquote = re.match(r"^\s*>\s?(.*)$", line)
        if blockquote:
            paragraph = _rich_paragraph(doc, blockquote.group(1))
            paragraph.paragraph_format.left_indent = Inches(0.3)
            i += 1
            continue
        _rich_paragraph(doc, stripped)
        i += 1


def _write_solve(doc, message):
    md = message.get("metadata") or {}
    solve = md.get("solve") or {}
    question = solve.get("question_text") or message.get("question") or ""
    if question:
        doc.add_heading("題目", level=1)
        _write_content(doc, question)
    answer = solve.get("answer") or message.get("content") or ""
    if answer:
        doc.add_heading("答案", level=1)
        _write_content(doc, answer)
    steps = solve.get("steps") or []
    if not answer and not steps and solve.get("raw_text"):
        doc.add_heading("回答", level=1)
        _write_content(doc, solve["raw_text"])
    if steps:
        doc.add_heading("解題步驟", level=1)
        for step in steps:
            text = str(step)
            paragraph = doc.add_paragraph(style="List Number")
            if _looks_like_formula(text):
                _add_formula(paragraph, text)
            else:
                _add_inline_runs(paragraph, text)
    if solve.get("used_values"):
        doc.add_heading("使用數值", level=1)
        _write_content(doc, solve["used_values"])
    if solve.get("selected_option"):
        paragraph = doc.add_paragraph()
        paragraph.add_run("選項：").bold = True
        paragraph.add_run(str(solve["selected_option"]))
    if solve.get("model"):
        paragraph = doc.add_paragraph()
        paragraph.add_run("AI 模型：").bold = True
        paragraph.add_run(str(solve["model"]))


def _label_name(label):
    return "其他（不著色）" if label == "其他" else label


def _write_analysis(doc, message):
    analysis = (message.get("metadata") or {}).get("analysis") or {}
    doc_info = analysis.get("doc") or {}
    title = analysis.get("title") or doc_info.get("filename") or message.get("title") or "文件分析"
    doc.add_heading("文件資訊", level=1)
    rows = [
        ["項目", "內容"],
        ["原檔名", doc_info.get("filename") or ""],
        ["格式", (doc_info.get("ext") or "").upper()],
        ["分析模式", analysis.get("mode") or ""],
        ["頁數／張數", str((analysis.get("stats") or {}).get("pages") or (analysis.get("stats") or {}).get("slides") or "")],
    ]
    _write_table(doc, rows)
    if analysis.get("overview"):
        doc.add_heading("分析摘要", level=1)
        _write_content(doc, analysis["overview"])
    counts = analysis.get("label_counts") or {}
    if counts:
        doc.add_heading("標籤統計", level=1)
        _write_table(doc, [["標籤", "數量"]] + [[_label_name(k), str(v)] for k, v in counts.items()])
    sections = analysis.get("sections") or []
    if sections:
        doc.add_heading("章節", level=1)
        for section in sections:
            if section.get("title"):
                _rich_paragraph(doc, "%s（%s）" % (section.get("title"), section.get("kind") or ""), style="List Bullet")
    units = analysis.get("units") or []
    if units:
        doc.add_heading("標註內容", level=1)
        for unit in units[:300]:
            label = unit.get("label") or "其他"
            if label == "其他":
                continue
            loc = unit.get("location") or {}
            where = ""
            if loc.get("page"):
                where = "PDF 第%s頁" % loc["page"]
            elif loc.get("paragraph_number"):
                where = "Word 第%s段" % loc["paragraph_number"]
            elif loc.get("slide"):
                where = "投影片第%s張" % loc["slide"]
            elif loc.get("sheet"):
                where = "工作表「%s」%s" % (loc.get("sheet"), loc.get("range") or "")
            paragraph = doc.add_paragraph()
            run = paragraph.add_run("【%s%s】" % (label, (" · " + where) if where else ""))
            run.bold = True
            _add_inline_runs(paragraph, " " + (unit.get("text") or ""))


def _write_sources(doc, message):
    md = message.get("metadata") or {}
    citations = md.get("citations") or []
    doc_info = md.get("doc") or (md.get("analysis") or {}).get("doc") or {}
    filename = doc_info.get("filename") or ""
    if not citations and not filename:
        return
    doc.add_heading("來源", level=1)
    if filename:
        paragraph = doc.add_paragraph(style="List Bullet")
        paragraph.add_run("原始檔案：").bold = True
        paragraph.add_run(filename)
    seen = set()
    for citation in citations:
        if not isinstance(citation, dict):
            continue
        label = citation.get("text") or ""
        if not label and citation.get("sheet"):
            label = "工作表「%s」%s" % (citation.get("sheet"), citation.get("range") or "")
        if not label:
            continue
        if label in seen:
            continue
        seen.add(label)
        paragraph = doc.add_paragraph(style="List Bullet")
        paragraph.add_run(label)


def build_message_docx(message):
    doc = Document()
    _set_base_font(doc)
    title = _strip_markdown(_topic(message))[:80] or "AI 回答"
    doc.add_heading(title, level=0)
    meta = doc.add_paragraph()
    kind_names = {
        "solve": "拍照解題",
        "doc_chat": "文件分析回答",
        "document_analysis": "文件分析結果",
        "image_chat": "看圖講解",
        "chat": "AI 回答",
    }
    meta.add_run(kind_names.get(message.get("kind"), "AI 回答")).bold = True
    if message.get("created_at"):
        meta.add_run(" · " + str(message["created_at"]).replace("T", " ")[:19])
    kind = message.get("kind")
    if kind == "solve":
        _write_solve(doc, message)
    elif kind == "document_analysis":
        _write_analysis(doc, message)
    else:
        _write_content(doc, message.get("content") or "")
    _write_sources(doc, message)
    footer = doc.add_paragraph()
    footer.add_run("由均穚 AI 依已完成回答匯出；此檔不重新呼叫 AI。").italic = True
    footer.runs[0].font.size = Pt(8)
    footer.runs[0].font.color.rgb = RGBColor(0x6B, 0x7B, 0x8A)
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf, _doc_filename(message)


def export_message(message):
    return build_message_docx(message)
