# 均穚 AI｜低資源地區普惠 AI 教育平台

Flask + 原生 HTML/CSS/JS 的普惠 AI 教育平台，服務資源有限地區的學生與教師。
文字聊天的核心集中在 [`文字聊天/`](文字聊天/)：AI 客戶端、RAG、查詢正規化、
聯網搜尋、學生人設與 `/api/chat` 路由。

本專案採用 MIT 許可證開源（詳見 LICENSE）。

## 目錄結構

| 路徑 | 說明 |
|---|---|
| `app.py` | 主程式（Flask 路由與 API） |
| `config.py` | 全域設定（API 金鑰只在後端，不會進瀏覽器） |
| `文字聊天/` | 文字聊天（AI）：模型客戶端、RAG、查詢正規化、聯網搜尋、學生人設、`/api/chat` 路由 |
| `kb.py` | 舊題庫（SQLite；AI 檢索的舊介面） |
| `knowledge.py` | 統一知識點索引（課本 + K12） |
| `seed_data.py` | 種子題庫（AI 人設已移至 `文字聊天/persona.py`） |
| `textbook.py` | 教材資料存取（課文／故事／大綱／測驗） |
| `圖像識別/` | 拍照解題：原圖送華為雲 MaaS 視覺模型、PaddleOCR 輔助、題庫比對、可選 FlagEmbedding 相似題 |
| `文件閱讀/` | 匯入 PDF／Word／PowerPoint／Excel、論文彩色標註、下載標註檔、文件追問 |
| `data/` | 生成的資料（`knowledge_summary.json`、暫存上傳） |
| `scripts/` | 建置腳本（`build_knowledge.py`、`build_question_vectors.py`） |
| `ChinaTextbookStudyFree-main/` | 第三方教材資料與素材（課文、掃描頁、語音、K12 知識點） |
| `static/` | 前端 CSS / JS |
| `templates/` | 頁面模板 |

## 啟動

```bash
python app.py
# 開啟 http://127.0.0.1:8000/student
```

### 拍照解題（需華為雲 MaaS；OCR 可選）

```bash
# 主要套件（含 .env 讀取與圖片驗證 Pillow）
python -m pip install -r requirements.txt

# OCR（可選；沒有 OCR 仍可用視覺模型看圖解題）
python -m pip install -r 圖像識別/requirements-ocr.txt

# 第二階段：FlagEmbedding 相似題（可選）
python -m pip install -r 圖像識別/requirements-embeddings.txt
python scripts/build_question_vectors.py

# 以向量搜尋啟動（Windows PowerShell）
$env:EMBEDDING_ENABLED = "1"
python app.py
```

學生端 → AI 學習助手 → 圖片按鈕 → 拍照／從相簿選取 → 立即顯示原圖並自動解題
→ 原圖下方顯示「答案」與「解題步驟」；OCR／題庫比對收在「查看辨識文字」。
詳細設定、API 與限制見 [`圖像識別/README.md`](圖像識別/README.md)。

### 文件閱讀（PDF／Word／PowerPoint／Excel）

```bash
# 文件分析與標註套件（scikit-learn、PyMuPDF、python-pptx、openpyxl）
python -m pip install -r requirements.txt

# 訓練論文句子分類模型（資料包已解壓到 文件閱讀/data/）
python 文件閱讀/train_paper_model.py
```

學生端聊天輸入框旁的文件圖示 → 匯入檔案 → 自動判斷論文／課件／文章／數據表，
可在文件視窗手動切換模式；論文可下載 `原檔名_已標註.pdf` 或 `.docx`。

詳細架構、模型分數、API、測試結果與限制見 [`文件閱讀/README.md`](文件閱讀/README.md)。

學生端每則完成的 AI 回答（文字聊天、拍照解題、文件分析）下方都有「匯出為 Word」；
後端依訊息 ID 取回已生成回答，支援標題、粗體、編號步驟、清單、表格，
公式優先轉成可編輯 Word 公式。詳見 [`文字聊天/README.md`](文字聊天/README.md)。

### 華為雲 MaaS 視覺模型（拍照解題必填）

拍照解題會把「原圖＋解題指令」送到華為雲 MaaS 的 OpenAI 相容視覺模型；
未設定時只會明確顯示失敗，不會用純文字冒充看圖結果。金鑰只放後端。
複製 `.env.example` 為 `.env` 並填寫：

```bash
MAAS_BASE_URL=https://<你的 MaaS 端點>
MAAS_API_PATH=/v1/chat/completions
MAAS_API_KEY=<你的 MaaS API Key>
MAAS_VISION_MODEL=<你的帳戶已開通、支援圖片輸入的模型 ID>
SECRET_KEY=<至少 32 字元的隨機字串>
DEMO_STUDENT_PASSWORD=<示範學生密碼>
DEMO_TEACHER_PASSWORD=<示範教師密碼>
```

也可直接用系統環境變數設定；`.env` 已被 `.gitignore` 排除，請勿提交。文字聊天使用 `AI_API_KEY`／`AI_BASE_URL`／`AI_MODEL`，
預設端點為 `https://api.modelarts-maas.com/openai/v1/chat/completions`；兩套設定互不影響。
華為雲 MaaS 的 API Key 需要在主控台設定允許的模型（model allowlist），否則會回
`ModelArts.81015`。

## 重建知識點索引

課本大綱或 K12 知識點有變動時：

```bash
python scripts/build_knowledge.py
```

會重新產出 `data/knowledge_summary.json`（課本知識點 + K12 知識點的統一索引）。

## 澳門風格介面（v2）與學生 AI 學習記錄

學生端、教師登入與教師工作台已套用澳門風格視覺層：

- `static/css/macau-v2.css`：暖白牆、葡式藍、窗框綠、珊瑚／蛋黃點綴、圓拱、細線框、單條花磚分隔線與手機版導覽。
- `static/css/learning.css`：學生端 AI 學習記錄側欄與記錄 modal。
- 原有 DOM id、聊天、拍照解題、文件閱讀、手寫數字、教師工具與 API 全部保留；只覆寫視覺。

學生端 AI 學習記錄：

- 資料表 `ai_learning_records`（`schema.sql`），一問一答一列，記錄 `kind`（chat／image／document／photo）、來源、訊息 ID、語言與時間。
- `GET /api/learning-records?kind=chat&limit=50`：只回傳目前 session／示範學生的記錄，附累計提問、本週、活躍天數、連續天數與來源分佈；不接受任意 `user_id` 讀取他人記錄。
- 前端 `static/js/learning.js`：AI 對話區右側顯示最近三則與統計；「查看全部記錄」可篩選種類、展開完整回答。AI 回答完成或拍照解題完成後會自動更新。
- 文字聊天（`文字聊天/routes.py`）與拍照解題（`app.py`）成功回覆時自動寫入；記錄失敗不影響 AI 回答。

測試：

```bash
python -m unittest discover -s 文字聊天/tests -p "test_*.py" -v
```

`test_learning_records.py` 覆蓋資料層、聊天 hook、API 與「不接受任意 user_id」的隔離行為。

## GitHub 版本說明

這個 repository 只放程式碼、模板、靜態資源、測試與小型模型檔；以下大型資料不進 Git：

- `ChinaTextbookStudyFree-main/`（約 2.4 GB 第三方教材與素材）
- `knowledge.db`（執行期 SQLite，會由 `schema.sql` 自動建立）
- `real_chinese_papers.zip`、`previews/`
- `.env`（只提交 `.env.example`）

 clone 後請建立 `.env`，並依 `README` 的說明準備教材資料；沒有第三方教材時，網站仍可啟動，但課本相關內容會是空的。手寫數字的 checkpoint 已包含在 `手寫數字/models/`。

## Function Calling（工具呼叫）

文字聊天（`/api/chat`）已改為真正的 OpenAI Function Calling：

- `文字聊天/function_calling.py`：定義 `search_knowledge_base` 與 `web_search` 兩個 tools，模型自行決定呼叫哪一個。
- 第一次呼叫模型 → 執行 tool_calls → 把結果用 `role="tool"` 送回 → 第二次呼叫產生最終回答。
- 本地知識庫優先；本地查無結果才使用網路搜尋；沒有工具結果時系統提示禁止編造事實。
- 需要 `openai` 官方 SDK（已加入 `requirements.txt`）。
- 可用 `AI_TOOL_MODEL` 指定支援 tools 的模型；留空沿用 `AI_MODEL`。
- 學生對話框下方有「自動／本地知識庫／聯網搜尋」切換；前端以 `search_mode` 傳給 `/api/chat`，後端限制可用 tools。
- 若供應商不支援 tools，會明確退回舊的 `rag.ask()`，不會中斷聊天。

## 授權與第三方資料

已盤點 Git 追蹤內容：

- 專案程式、模板、樣式與測試：Team 585504（Project JUNQIAO AI），MIT。
- `文件閱讀/data/real_chinese_papers/`：五篇水文論文，依 **CC BY 4.0** 使用；作者、原始 PDF 網址與授權見 `sources.csv`，`marked.pdf` 為加上標註的衍生版本。
- `手寫數字/models/`：專案提供的手寫數字 checkpoint。
- `手寫數字/data/mnist/` 與 `手寫數字/tests/fixtures/`：**不進 Git**；MNIST t10k 需從官方來源下載，測試 fixtures 為本機產生。
- `ChinaTextbookStudyFree-main/`、`real_chinese_papers.zip`、`previews/`、`knowledge.db`、`.env`：不進 Git。

依目前盤點，Git 追蹤內容沒有夾帶未經授權的第三方素材或外部資料集；唯一納入 Git 的外部資料是上述 CC BY 4.0 論文資料，並保留來源與授權資訊。

## 公開網址與自動保持運行

- 公開網址：https://ict.qunqiao.stream/student
- Windows 本機由 `scripts/keep_site_running.ps1` 監看 Flask（`127.0.0.1:8000`）與 Cloudflare Tunnel；缺少任一個就自動啟動。
- 已建立登入時自動啟動的 Windows 排程工作：`JunqiaoAI Site Watchdog`。
- 執行日誌寫入 `logs/`（不進 Git）。

手動啟動監看程式：

```powershell
powershell -NoProfile -WindowStyle Hidden -File scripts\keep_site_running.ps1
```

