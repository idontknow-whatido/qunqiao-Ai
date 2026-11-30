# 文件閱讀（Document Reading）

學生端「匯入文件 → 自動分析 → 原文彩色標註 → 下載標註檔 → 針對文件追問」的完整實作。
所有文件相關程式、資料包、模型與測試都在這個資料夾。

## 支援格式與模式

| 格式 | 自動模式 | 可手動切換 |
|---|---|---|
| PDF | 論文／課件／一般文章 | 論文、課件、一般文章 |
| DOCX | 論文／一般文章 | 論文、一般文章 |
| PPTX | 課件 | 課件 |
| XLSX | 數據表 | 數據表 |

判斷依據包含標題、章節標題、摘要／參考文獻、頁面方向與文字密度。
切換模式會重新分析同一份原檔，不會覆寫原檔。

## 論文標註流程

1. `extract.py` 抽取 PDF 行座標（每行 bbox）、Word 段落與 run 位移、圖片框、表格。
2. `detect.py` 找出摘要、方法、結果、討論、結論、參考文獻等章節範圍。
3. `classify.py` 載入 `models/paper_classifier.joblib`：
   - `TfidfVectorizer`（中文字元 n-gram，訓練時使用 `char_wb` 1–3）
   - `LinearSVC(class_weight="balanced", C=0.3)`
   - 模型輸入是「[摘要/正文] + 句子」，讓模型知道章節脈絡。
   - 推論時再加上章節與線索規則：
     - 摘要整段先標淺黃；摘要中的明確發現再疊加淺綠。
     - 研究限制只標本文／本研究／本模型等自身限制；作者回顧前人研究不足時標「其他」。
     - 圖說由版面規則直接標記。
4. `annotate_pdf.py` 用 PyMuPDF 在原始座標寫入 Highlight／Square annotation；
   逐行、跨行、跨頁（`rect_pages`）處理。
5. `annotate_docx.py` 複製原檔後只改文字 run 的 `w:shd` 底色，
   不重建文件；段落、字體、公式（OMML）、表格、圖片都保留。
6. 下載檔名為 `原檔名_已標註.pdf` 或 `原檔名_已標註.docx`。

顏色：

| 標籤 | 顏色 |
|---|---|
| 摘要 | 淺黃 `#FFE66B` |
| 研究目的 | 淺紫 `#DCC2F2` |
| 研究方法 | 淺藍 `#B4D7F7` |
| 主要發現 | 淺綠 `#A9E3BC` |
| 研究限制 | 淺粉 `#F3BED3` |
| 圖說 | 淺青 `#AEEBEB` |
| 其他 | 不著色 |

## 資料包與模型

資料包：`data/real_chinese_papers/`（由專案根目錄 `real_chinese_papers.zip` 解壓）。
五篇中文水文論文，同一期刊；train=P01–P03、validation=P04、test=P05。

```powershell
# 安裝
pip install -r requirements.txt
pip install -r 文件閱讀/requirements.txt

# 訓練（會產生 models/paper_classifier.joblib 與 model_metrics.json）
python 文件閱讀/train_paper_model.py

# 對 P05 核對位置
python 文件閱讀/evaluate_annotations.py
```

模型載入位置：`config.DOC_MODEL_PATH`，預設
`文件閱讀/models/paper_classifier.joblib`。後端第一次需要分析論文時 lazy load。

### 目前測試集結果（只適用於本樣本）

- train：31 句（P01–P03）
- validation：10 句（P04）
- test：9 句（P05）
- test accuracy = **0.7778**
- test macro recall = **0.5**
- test macro-F1 = **0.4365**
- test per-class：
  - 研究方法 recall 1.00
  - 主要發現 recall 1.00
  - 研究目的 recall 0.00
  - 其他 recall 0.00
- 測試集**沒有「研究限制」樣本**，因此該類測試召回率無法計算。
- 訓練樣本只有 31 句，分數波動大，不宜外推到所有論文。
- 網站最終標註是「模型＋章節／線索規則」；上面的分數只代表句子分類器本身。
- 資料包是選段標註：未上色文字是未標註，不是負例；只有明確標為「其他」的樣本才屬於其他類。

### P05 位置核對

`evaluate_annotations.py` 以 `annotations.json` 比對：

- 17 個 ground-truth 標註
- 標籤對上 16/17；文字嚴格匹配 14/17
- IoU ≥ 0.3：16/17
- IoU ≥ 0.5：15/17（「其他」依設計不著色，位置不計）
- 3 張圖的圖框皆配對成功；表格標題不畫圖片框。

## 非論文模式

- 課件：整理知識點、公式、例題、表格與圖表；標第幾張投影片。
- 一般文章：主旨、段落重點、主題詞；標 PDF 頁碼或 Word 段號。
- 數據表：顯示欄位、單位、範圍、前 30 列預覽；
  學生問總和／平均／排名時，由 Python 直接計算，不讓模型猜數字；
  回答標工作表與儲存格範圍。簡單 `=SUM()`／`=AVERAGE()` 會在預覽中計算顯示。

## API

- `POST /api/doc/upload`（multipart：`file`、`conversation_id`）
- `GET /api/doc/<doc_id>?conversation_id=...`
- `POST /api/doc/<doc_id>/mode`（JSON：`mode`、`conversation_id`）
- `POST /api/doc/<doc_id>/retry`
- `POST /api/doc/<doc_id>/delete`
- `GET /api/doc/<doc_id>/page/<n>.png?conversation_id=...`
- `GET /api/doc/<doc_id>/download/pdf|docx|original?conversation_id=...`
- `GET /api/doc/status`

文件綁定 Flask session（`doc_sid`）與前端 `conversation_id`；
不同學生或不同對話會回 403。上傳目錄 `uploads/` 不進版控。

## 前端

- `static/js/doc.js`：匯入、dock、模式切換、PDF 頁面圖＋覆蓋色塊、
  Word 段落內嵌色塊、PPTX 卡片、XLSX 表格與計算按鈕、選取後追問。
- `static/js/i18n-doc.js`：英文／繁中／簡中文字。
- `static/css/doc.css`：文件 dock 與 modal 樣式。
- 聊天請求會帶 `doc_id`、`conversation_id`、一次性的 `doc_selection`；
  回覆的 `doc_citations` 顯示 PDF 頁碼／Word 段號／投影片張數／Excel 儲存格。

## 測試

```powershell
# 文件閱讀 10 項
python -c "import sys,unittest; sys.path.insert(0,'.'); import 文件閱讀.tests.test_doc_reading as t; sys.exit(0 if unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromModule(t)).wasSuccessful() else 1)"

# 舊有文字聊天／看圖解題
python -c "import sys,unittest; sys.path.insert(0,'.'); import 文字聊天.tests.test_text_chat as a, 圖像識別.tests.test_solve_vision as b; s=unittest.TestSuite(); [s.addTests(unittest.defaultTestLoader.loadTestsFromModule(m)) for m in (a,b)]; sys.exit(0 if unittest.TextTestRunner().run(s).wasSuccessful() else 1)"
```

另有 `tests/fixtures/make_fixtures.py` 產生 DOCX（含 OMML 公式、表格、圖片）、PPTX、XLSX 測試檔。
`tests/results/` 是本機測試輸出，已加入 `.gitignore`。

## 已驗證與未驗證

已驗證：

- 學生端上傳 P05 `original.pdf`、下載彩色 PDF、與 `marked.pdf`／`annotations.json` 核對。
- 摘要邊界、跨行高亮、跨頁句子（合成 PDF）、3 張圖的圖說配對、表格標題。
- DOCX 含公式／表格／圖片；下載後用 WPS 開啟仍看到底色與圖框。
- PPTX、XLSX 非論文模式。
- 真實華為 MaaS 文件追問（繁中回答、引用 PDF 第 5 頁）。

未驗證／限制：

- 掃描型 PDF（只有圖片、沒有文字層）目前不做文件 OCR，會提示沒有可分析文字。
- 直排中文、複雜多欄排版、跨欄同一句、旋轉頁面的座標可能需人工確認。
- 表頭自動偵測假設第一個文字列是表頭；沒有表頭的資料表會用「欄A」等名稱。
- Excel 只計算簡單 SUM／AVERAGE 預覽；複雜公式、樞紐分析、外部連結不計算。
- PPTX 的 OMML 公式若未轉成文字，可能只看到周邊文字。
- 這批模型只在 5 篇中文水文論文上測試，不能宣稱適用所有學科。
