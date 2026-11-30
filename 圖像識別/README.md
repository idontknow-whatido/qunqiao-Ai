# 圖像識別｜拍照搜題與 AI 講解

學生在 `/student` → AI 學習助手 → 圖片按鈕：

```
手機：拍照／從相簿選取　　桌面：選擇圖片
  → 原圖預覽＋自動上傳（不需再按確認）
  → 原圖送華為雲 MaaS 視覺模型（同時背景跑 PaddleOCR）
  → 原圖下方顯示「答案」與「解題步驟」
      → 選擇題標明所選選項；圖表／幾何題列出用到的數值、座標、刻度
      → 多題未指定 → 先顯示選題清單，選好後帶 question_index 重送同一張原圖
      → 關鍵條件模糊 → 顯示需要補拍的位置，不硬給答案
  → 「查看辨識文字」展開 OCR／題庫比對
      → 題庫原題（答案／解析／前往練習／請 AI 講解）與本次 AI 講解分開標示
      → 未命中（候選題／相似題／請 AI 講解）
      → 同一聊天追問（保留最近確認的題目）
```

- 拍照 input 使用 `capture="environment"`，手機優先後置鏡頭；桌面隱藏拍照，只顯示「選擇圖片」。
- 選圖即自動上傳與解題；前端與後端都檢查 JPG／PNG／WebP 與 8 MB 上限。
- 原圖會保留在 `data/snap-uploads/`（2 小時後自動清理），解題時以原圖 bytes 送 MaaS；OCR 沒有文字也照樣送視覺模型。
- 上傳／解題期間星號送出與 Enter 會被暫停，重複點擊由 `solving` 旗標與 request token 擋掉；更換或移除後舊回應以 token 丟棄。
- 未設定 MaaS 憑證或請求失敗時，畫面明確顯示失敗原因，不會用純文字回覆冒充看圖結果。

## 檔案

| 檔案 | 說明 |
|---|---|
| `service.py` | 對外服務層：上傳、OCR、視覺解題、搜尋、題庫異動 hook |
| `vision.py` | 華為雲 MaaS 視覺模型客戶端（OpenAI 相容 `image_url`；原圖＋解題指令 → 結構化答案） |
| `ocr.py` | PaddleOCR 3.7 封装；模型延遲載入、圖片驗證與預處理 |
| `parser.py` | OCR 行排序、文字重組、題號切題、選項解析、警告代碼 |
| `normalize.py` | LaTeX→純文字、全半形／繁簡、標點清理；保留數字、負號、不等號、指數、選項 |
| `matcher.py` | 嚴格原題比對（題幹＋選項）與模糊候選；30 秒快取 |
| `embeddings.py` | 第二階段 FlagEmbedding 向量索引與語意檢索（可選） |
| `tests/` | 測試圖片產生器、Paddle API 探測、後端與前端驗收腳本 |
| `VALIDATION.md` | 本次實測結果、已跑通路徑與待設定項目 |
| `SOURCES.md` | 第三方來源、版本、授權 |

## 環境變數（沿用專案 `config.py`）

| 變數 | 預設 | 說明 |
|---|---|---|
| `MAAS_BASE_URL` | 空 | 華為雲 MaaS 端點；可填完整 `.../chat/completions` 或只填根網址 |
| `MAAS_API_PATH` | `/v1/chat/completions` | `MAAS_BASE_URL` 只填根網址時自動接上的路徑 |
| `MAAS_API_KEY` | 空 | 華為雲 MaaS API Key；只放後端，不會送到瀏覽器 |
| `MAAS_VISION_MODEL` | 空 | 你的帳戶已開通、支援圖片輸入的模型 ID（程式不猜測） |
| `MAAS_TIMEOUT` | `120` | 視覺模型請求逾時秒數 |
| `MAAS_MAX_TOKENS` | `2000` | 回覆長度上限 |
| `MAAS_TEMPERATURE` | `0.2` | 解題溫度；偏低以減少臆測 |
| `OCR_ENABLED` | `1` | 關閉時 OCR API 回 503，仍可手動輸入題目；不影響視覺解題 |
| `OCR_LANG` | `ch` | PaddleOCR 語言；繁中可用 `chinese_cht` |
| `OCR_DEVICE` | `cpu` | `cpu` 或 `gpu` |
| `OCR_ENABLE_MKLDNN` | `0` | Windows + Paddle 3.3.1 必須關閉；Linux 可設 `1` 加速 |
| `OCR_MAX_IMAGE_MB` | `8` | 上傳大小上限 |
| `OCR_MAX_SIDE` | `2200` | 伺服器端縮圖的最長邊 |
| `OCR_MIN_SCORE` | `0.55` | 保留給後續信心度過濾 |
| `QMATCH_FUZZY_MIN` | `0.55` | 候選題最低相似度 |
| `QMATCH_AMBIGUOUS_MIN` | `0.90` | 未確認命中的相似度門檻 |
| `EMBEDDING_ENABLED` | `0` | 第二階段總開關 |
| `EMBEDDING_MODEL` | `BAAI/bge-small-zh-v1.5` | FlagEmbedding 模型 |
| `EMBEDDING_MIN_SCORE` | `0.62` | 相似題分數門檻 |
| `EMBEDDING_TOP_K` | `5` | 最多回傳幾題相似題 |
| `EMBEDDING_DEVICE` | `cpu` | 模型裝置 |
| `SECRET_KEY` | 空 | Flask session 簽章；由 `.env` 提供，未設定時啟動會明確報錯 |

## 安裝與華為雲 MaaS 設定

```powershell
# 主要套件（含 .env 讀取與圖片驗證 Pillow）
python -m pip install -r requirements.txt

# OCR（可選；沒有 OCR 仍可用視覺模型解題）
python -m pip install -r 圖像識別/requirements-ocr.txt

# 第二階段相似題（可選）
python -m pip install -r 圖像識別/requirements-embeddings.txt
```

複製 `.env.example` 為 `.env`，填入你的華為雲 MaaS 設定：

```dotenv
MAAS_BASE_URL=https://<你的 MaaS 端點>
MAAS_API_PATH=/v1/chat/completions
MAAS_API_KEY=<你的 MaaS API Key>
MAAS_VISION_MODEL=<你的帳戶已開通、支援圖片輸入的模型 ID>
```

- 端點與模型名稱依你帳戶實際開通的服務填寫；程式不猜測模型。
- 介面採 OpenAI 相容 `messages` + `image_url` data URL；模型需支援這種圖片輸入。
- 未設定齊全時 `/api/snap/solve` 回 `vision_not_configured`，前端顯示明確失敗。
- 也可以用系統環境變數（不建 `.env`）；系統環境變數優先，沒有設定時才採用 `.env` 的值。

首次 OCR 會下載約數十 MB 的 PP-OCRv6 模型到 `~/.paddlex/official_models/`，第一個請求會比較慢。可先預熱：

```powershell
python -c "from 圖像識別 import ocr; print(ocr.warmup())"
```

## 啟動

```powershell
python app.py
# http://127.0.0.1:8000/student
```

公開測試（本機 Cloudflare Tunnel）：

```powershell
cloudflared --config C:\Users\user\.cloudflared\unu.yml tunnel run
# https://ict.qunqiao.stream/student
```

## 建立第二階段向量索引

```powershell
$env:EMBEDDING_ENABLED = "1"
python scripts/build_question_vectors.py
```

索引存在 `knowledge.db` 的 `question_vectors` 表。教師端新增／修改／刪除題目時，`app.py` 會呼叫 `service.on_question_changed()` 同步更新（需 `EMBEDDING_ENABLED=1`）。

## API

| 端點 | 方法 | 內容 |
|---|---|---|
| `/api/snap/status` | GET | OCR／向量索引狀態與圖片上限 |
| `/api/snap/upload` | POST | `{image: dataURL}` → 驗證、暫存，回傳 `upload_id`、尺寸、格式 |
| `/api/snap/upload/delete` | POST | `{upload_id}` → 立即刪除暫存圖片 |
| `/api/snap/solve` | POST | `{upload_id}` 或 `{image: dataURL}`，可加 `question_index` → 原圖送 MaaS，回答案／步驟／選題或補拍狀態 |
| `/api/snap/ocr` | POST | `{upload_id}` 或 `{image: dataURL}` → 文字、行、切題、警告、信心度 |
| `/api/snap/search` | POST | `{question, options?}` → 原題／候選／相似題／狀態 |
| `/api/chat` | POST | 既有對話端點；新增 `question_context`，帶入最近確認的題目 |

`/api/snap/search` 的 `status`：

- `found`：唯一且題幹＋選項完整核對的原題
- `ambiguous`：題幹相符但選項無法核對、多筆重複、或極度相近但非完全相同
- `not_found`：沒有原題；`candidates`／`similar` 可作提示或延伸練習

## 題庫比對規則

1. 先做 LaTeX→純文字、NFKC、繁簡、去空白與句讀；**保留** `+ - * / = < > ≤ ≥ ≠ ± ^ _ ( ) . , : | % √ π`。
2. 題號（`1.`、`第 1 題`）不列入數字簽名。
3. 原題必須「正規化題幹完全相等」，且：
   - 雙方都有選項 → 選項標籤＋內容必須一致；
   - 雙方都沒有選項 → 成立；
   - 只有一邊有選項 → 只能算 `ambiguous`。
4. 數字（含正負號）或比較符不同 → 永不標為原題。
5. 模糊候選使用 2-gram 預篩 + `SequenceMatcher`，只作提示，不改原題判定。

## 已知限制

- 視覺解題的準確度取決於你開通的 MaaS 模型；本專案只負責把原圖與繁體中文解題指令送出，
  並把模型回的答案／步驟／補拍提示呈現出來。模型不支援圖片輸入時會回 HTTP 錯誤，畫面會明確失敗。
- 原圖以 base64 data URL 送出；若你的 MaaS 對單次請求大小有限制，請調低 `OCR_MAX_IMAGE_MB`
  或在該服務端放寬限制（本專案不擅自縮圖，以保留原始圖片）。
- 版面以手機拍攝的單欄題目為主；雙欄／多欄只做基本分群，必要時請學生自行選取文字。
- PaddleOCR 對部分數學符號（`≈`、`π`、上下標）仍可能誤讀；UI 會提示核對，並允許編輯後再搜尋。
- PP-FormulaNet 未啟用（見 `SOURCES.md` 的評估）。
- 確認上傳後圖片暫存於 `data/snap-uploads/`（最長 2 小時）；移除／換圖時前端會呼叫刪除，狀態查詢也會清理過期檔。未確認的圖片只存在瀏覽器記憶體。
- 實機鏡頭拍攝需在手機瀏覽器確認；本專案的桌面測試以「選擇圖片」與手機模擬驗證，`capture="environment"` 已設定為後置鏡頭。
- Windows + Paddle 3.3.1 的 oneDNN 有已知錯誤，`OCR_ENABLE_MKLDNN=0` 是必要設定。

## 驗收

```powershell
python -m unittest 圖像識別.tests.test_solve_vision -v   # 視覺解題後端 22 項（不需真實憑證）
python 圖像識別/tests/test_solve_ui_playwright.py         # 視覺解題前端端到端（本機假 MaaS）
python 圖像識別/tests/make_images.py                     # 產生測試圖片（含實拍風格與 EXIF 旋轉）
python 圖像識別/tests/run_acceptance.py                  # 原有後端 8 項驗收（可加 --with-ai）
python 圖像識別/tests/test_ui_playwright.py               # 原有上傳／OCR／重試／方向驗收
```

- `tests/results/solve_ui_acceptance.json`：拍照解題端到端結果（假 MaaS／假 OCR）。
- `tests/results/acceptance.json`：原有後端驗收結果。
- 真實 MaaS 模型調用需要先填好 `.env`；未填時本機測試驗證的是請求格式、原圖傳遞、
  失敗顯示與 UI 狀態，不會產生真實看圖答案。

- `tests/results/acceptance.json`：後端驗收結果
- `tests/results/acceptance-core.json`：`EMBEDDING_ENABLED=0` 的結果
- `tests/results/acceptance-embeddings.json`：啟用 FlagEmbedding 的結果
- `previews/upload-*.png`、`previews/upload-mobile-*.png`：桌面與手機實測截圖
