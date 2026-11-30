"""產生 DOCX／PPTX／XLSX 測試檔（不屬於使用者上傳資料）。"""
import os

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.shared import Inches, Pt
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from PIL import Image, ImageDraw
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches as PInches

HERE = os.path.dirname(os.path.abspath(__file__))
M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def make_docx():
    doc = Document()
    doc.add_heading("山區小流域洪水預報方法研究", level=0)
    p = doc.add_paragraph()
    r = p.add_run("摘要：")
    r.bold = True
    p.add_run(
        "山區小流域資料稀缺，本文建立降雨逕流預報模型，並以三個流域進行檢驗。"
        "結果表明，檢驗期納什效率係數達到 0.78，較傳統方法提高 0.15。"
        "本文方法在資料不足時仍存在一定限制，後續需加入更多測站資料。"
    )
    p2 = doc.add_paragraph()
    p2.add_run("關鍵詞：").bold = True
    p2.add_run("山區小流域；洪水預報；納什效率係數")

    doc.add_heading("1. 引言", level=1)
    doc.add_paragraph(
        "山區小流域洪水突發性強，現有預報方法常受資料不足影響。"
        "本文以官山河流域為例，研究建立適用於資料稀缺地區的洪水預報方法，並進行預報檢驗。"
    )
    doc.add_heading("2. 研究方法", level=1)
    doc.add_paragraph(
        "本文採用長短期記憶模型（LSTM），選取 1975 至 1987 年逐日降雨與流量資料進行訓練，"
        "並以新安江模型作為對照。模型輸入包括前期降雨、流量與流域平均坡度。"
    )
    table = doc.add_table(rows=4, cols=3)
    table.style = "Table Grid"
    for i, row in enumerate([
        ["項目", "LSTM", "新安江"],
        ["NSE", "0.78", "0.55"],
        ["洪峰誤差", "8.2%", "15.6%"],
        ["樣本數", "2472", "2472"],
    ]):
        for j, value in enumerate(row):
            table.cell(i, j).text = value
    doc.add_paragraph("表1. 模型檢驗結果")

    doc.add_heading("3. 結果與分析", level=1)
    doc.add_paragraph(
        "結果表明，LSTM 在檢驗期的納什效率係數為 0.78，洪峰誤差為 8.2%，"
        "均優於新安江模型的 0.55 與 15.6%。這說明在降雨資料缺少的地區，"
        "LSTM 仍能取得較好的預報效果。"
    )
    doc.add_heading("4. 討論", level=1)
    doc.add_paragraph(
        "本文方法仍有研究限制：模型對訓練期資料品質較敏感，且未考慮融雪與地下水補給，"
        "在極端乾旱年份可能出現較大偏差。未來可加入遙測資料改善。"
    )
    # 插入一個真正的 OMML 公式，測試標註後公式是否保留。
    formula_p = doc.add_paragraph("水量平衡公式：")
    formula_xml = (
        '<m:oMathPara xmlns:m="%s"><m:oMath><m:r><m:t>P = Q + E + ΔW</m:t></m:r></m:oMath></m:oMathPara>'
        % M_NS
    )
    formula_p._p.append(parse_xml(formula_xml))

    doc.add_heading("5. 結論", level=1)
    doc.add_paragraph(
        "本文建立的 LSTM 洪水預報方法在三個流域的檢驗期平均納什效率係數為 0.78，"
        "可作為資料稀缺山區小流域的預報參考。"
    )

    # 圖片與圖說（用來測試 DOCX 圖片框與圖說配色）。
    img_path = os.path.join(HERE, "docx_figure.png")
    img = Image.new("RGB", (480, 260), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, 460, 240), outline="#336699", width=3)
    draw.line((40, 220, 440, 40), fill="#cc3333", width=3)
    draw.text((60, 30), "LSTM vs Xin'anjiang", fill="#333333")
    img.save(img_path)
    pic_p = doc.add_paragraph()
    pic_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pic_p.add_run().add_picture(img_path, width=Inches(3.2))
    cap = doc.add_paragraph("图1. LSTM 與新安江模型檢驗結果比較")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER

    path = os.path.join(HERE, "paper_with_formula.docx")
    doc.save(path)
    return path


def make_pptx():
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = "機器學習入門"
    slide.placeholders[1].text = "第三週：線性迴歸與梯度下降"

    slide = prs.slides.add_slide(prs.slide_layouts[1])
    slide.shapes.title.text = "線性迴歸"
    tf = slide.placeholders[1].text_frame
    tf.text = "知識點：用一條直線擬合資料"
    for text, level in [
        ("模型：y = wx + b", 0),
        ("損失函數：均方誤差", 0),
        ("例題：給定三點，求最佳直線", 0),
        ("重點：梯度下降逐步更新參數", 1),
    ]:
        p = tf.add_paragraph()
        p.text = text
        p.level = level

    slide = prs.slides.add_slide(prs.slide_layouts[5])
    slide.shapes.title.text = "訓練結果"
    rows, cols = 3, 2
    table = slide.shapes.add_table(rows, cols, PInches(1), PInches(2), PInches(5), PInches(1.5)).table
    for i, row in enumerate([["模型", "誤差"], ["線性迴歸", "0.42"], ["基準模型", "0.71"]]):
        for j, value in enumerate(row):
            table.cell(i, j).text = value
    chart_data = CategoryChartData()
    chart_data.categories = ["第一週", "第二週", "第三週"]
    chart_data.add_series("誤差", (0.8, 0.6, 0.42))
    slide.shapes.add_chart(
        XL_CHART_TYPE.LINE_MARKERS, PInches(1), PInches(3.7), PInches(6), PInches(3), chart_data
    )

    path = os.path.join(HERE, "slides.pptx")
    prs.save(path)
    return path


def make_xlsx():
    wb = Workbook()
    ws = wb.active
    ws.title = "銷售資料"
    headers = ["月份", "銷售額（萬元）", "成本（萬元）", "備註"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="DDEBF7")
    rows = [
        ["1月", 120.5, 80.0, "春節"],
        ["2月", 98.0, 75.5, ""],
        ["3月", 150.2, 90.0, "促銷"],
        ["4月", 130.8, 88.5, ""],
        ["5月", 170.0, 95.0, "新品"],
    ]
    for row in rows:
        ws.append(row)
    ws.append(["合計", "=SUM(B2:B6)", "=SUM(C2:C6)", ""])
    ws.column_dimensions["A"].width = 12
    ws.column_dimensions["B"].width = 16
    ws.column_dimensions["C"].width = 16
    ws.column_dimensions["D"].width = 14

    ws2 = wb.create_sheet("成績")
    ws2.append(["學生", "數學", "英文"])
    for row in [["小明", 85, 78], ["小美", 92, 88], ["小華", 76, 95]]:
        ws2.append(row)

    path = os.path.join(HERE, "spreadsheet.xlsx")
    wb.save(path)
    return path


if __name__ == "__main__":
    print(make_docx())
    print(make_pptx())
    print(make_xlsx())
