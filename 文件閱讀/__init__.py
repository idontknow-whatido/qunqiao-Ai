"""文件閱讀：PDF／Word／PowerPoint／Excel 匯入、分析與彩色標註。

這個套件集中所有「文件」相關程式：
- 檔案驗證與暫存（store.py）
- 文字／版面抽取（extract.py）
- 文件類型與章節判斷（detect.py）
- 論文句子分類（classify.py，載入 scikit-learn 模型）
- 論文／課件／文章／數據表分析（paper.py、slides.py、article.py、spreadsheet.py）
- PDF／DOCX 彩色標註輸出（annotate_pdf.py、annotate_docx.py）
- 文件追問上下文（chat_context.py）
- Flask Blueprint（routes.py）
"""

__all__ = ["service", "labels"]
