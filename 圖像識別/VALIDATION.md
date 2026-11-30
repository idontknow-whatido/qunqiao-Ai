# 拍照上傳題目｜驗收紀錄

> **2026-11-25 更新**：拍照流程已改為「選圖後自動上傳並送華為雲 MaaS 視覺模型」，
> 原圖下方直接顯示答案與步驟；OCR／題庫比對收在「查看辨識文字」。
> 以下第一～六節是 2026-11-18 的舊版紀錄（仍需按「確認上傳」），保留作歷史對照；
> 最新測試結果見文末「七、2026-11-25 拍照解題（MaaS 視覺模型）」。

- 日期：2026-11-18
- 環境：Windows 11、Python 3.13.7、Edge 157（Playwright）
- OCR：PaddleOCR 3.7.0 + PaddlePaddle 3.3.1（CPU，`OCR_ENABLE_MKLDNN=0`）
- 相似題：FlagEmbedding 1.4.2 + `BAAI/bge-small-zh-v1.5`（512 維，索引 2,074 題）
- 對話：DeepSeek `deepseek-chat`（真實 API）
- 啟動：`EMBEDDING_ENABLED=1 python app.py`；公開網址 `https://ict.qunqiao.stream/student`

## 一、後端驗收（8／8 通過）

執行：`python 圖像識別/tests/run_acceptance.py`（`--with-ai` 版本另存
`tests/results/acceptance-embeddings.json`）

| # | 驗收 | 實測結果 |
|---|---|---|
| 1 | 題庫內原題可找到並取得解析 | 實圖 `q1_linear.png` OCR 27.6s → 搜尋 1.0s → `found`，題庫 id=3，含答案與解析 |
| 2 | OCR 誤讀後修正，使用修正文字 | `2x+8=11` → `not_found`；修正為 `2x+3=11` → `found` id=3 |
| 3 | 數字／正負號／選項不同不算原題 | `2x+5`、`2x-3` 皆 `not_found`；同題幹同選項 `found`；改一個選項 `ambiguous`（原題 None） |
| 4 | 題庫外未命中＋AI 講解＋同題追問 | 真實 DeepSeek：首次 269 字、追問 379 字，`notice=qbank_miss`，回覆開頭為「題庫未命中，以下由 AI 講解。」 |
| 5 | 一張圖兩道題，可指定第二題 | 切出 2 題；第二題（圓面積）`ambiguous`，候選 id=4 |
| 6 | 模糊／失敗／修正後可重試或手動輸入 | 模糊圖 warnings=`low_confidence, math_symbols, no_numbering`；修正後 id=3；壞檔 HTTP 400 `image_empty` |
| 7 | FlagEmbedding 相似題（可選） | 啟用：`not_found` 時回 5 題相似題（0.70–0.79）；停用：第一階段仍全部通過（`acceptance-core.json`） |
| 8 | 確認上傳端點與 EXIF 方向 | `upload_id` → OCR → 原題 id=3；刪除成功；Orientation=6 圖片上傳回報 800×1200 且 OCR 成功 |

## 二、前端驗收（27／27 通過）

執行：`python 圖像識別/tests/test_ui_playwright.py`

| 類別 | 實測 |
|---|---|
| 桌面入口 | 只顯示「選擇圖片」；選圖後聊天輸入框文字保留；確認上傳前 `upload` 請求數 0 |
| 上傳狀態 | 點「確認上傳」立即顯示「Uploading…」；完成後 `upload=1`、`ocr=1`；可編輯欄位取得 OCR 文字 |
| 搜尋與聊天 | 找到原題、結果卡片進入聊天紀錄、搜尋後可移除附件回到聊天 |
| 手機入口 | 顯示「拍照」與「從相簿選取」；`#camera-input` 具 `capture="environment"`、`accept="image/*"` |
| 更換／移除 | 確認前更換圖片成功；移除後預覽消失，未產生上傳 |
| 上傳失敗 | 第一次上傳 500 → 保留預覽＋「Retry upload」；重試後成功進入辨識結果 |
| OCR 未啟用 | 上傳成功後顯示「Uploaded — OCR not enabled」＋手動輸入；手動輸入仍能找到原題 |
| EXIF 方向 | 旋轉 JPEG 在瀏覽器預覽為 800×1200（方向正確） |
| 取消選圖 | 開啟檔案選擇器但不選檔 → 無預覽、無上傳，留在聊天畫面 |
| 舊回應防護 | 上傳途中按「移除」，10 秒後舊回應不會開啟辨識結果 |

截圖：`previews/upload-desktop-preview.png`、`upload-desktop-result.png`、
`upload-mobile-preview.png`、`upload-mobile-result.png`、`upload-mobile-rotated.png`、
`upload-upload-failed.png`。

## 三、已用真實圖片／真實 API 跑通的路徑

| 路徑 | 方式 | 結果 |
|---|---|---|
| `q1_linear.png` | 真實 PaddleOCR | 原題 id=3 |
| `q2_circle.png` | 真實 PaddleOCR | 題庫近似題，`ambiguous`（OCR 漏掉 `≈`，不誤判原題） |
| `q3_two_questions.png` | 真實 PaddleOCR | 自動切出 2 題 |
| `q4_offbank.png` | 真實 PaddleOCR + 真實 DeepSeek | 未命中 → AI 講解 → 同題追問 |
| `q7_choice.png` | 真實 PaddleOCR | 選項 A–D 保留，題庫外 `not_found` |
| `q8_blurry.png` | 真實 PaddleOCR | 低信心警告；修正文字後找到原題 |
| `q10_photo_like.jpg` | 真實 PaddleOCR（紙張、陰影、輕微旋轉的模擬照片） | 辨識成功 → 找到原題 |
| `q11_rotated_orientation6.jpg` | 真實 PaddleOCR + EXIF | 800×1200 方向正確，OCR 成功 |

> 本環境沒有實體手機鏡頭，因此「拍照」按鈕以手機模擬（`capture="environment"`、
> 觸控／粗指標）與檔案選擇器驗證；真正鏡頭拍攝需在實機上再確認。
> `q10`／`q11` 是程式產生的實拍風格與 EXIF 測試圖，不是相機原始照片。

## 四、需要設定的部分

1. **PaddleOCR 模型**：首次 OCR 會下載 `PP-OCRv6_medium_det/rec` 與
   `PP-LCNet_x1_0_textline_ori` 到 `~/.paddlex/official_models/`；離線部署需預先下載。
2. **FlagEmbedding**：需 `EMBEDDING_ENABLED=1` 才會載入模型與查相似題；索引以
   `python scripts/build_question_vectors.py` 建立。關閉時第一階段完全正常。
3. **DeepSeek**：沿用 `config.py` 的 `AI_API_KEY`／`AI_BASE_URL`；未設定金鑰時，
   題庫搜尋仍可使用，AI 講解會回錯誤訊息。
4. **Windows + Paddle 3.3.1**：必須 `OCR_ENABLE_MKLDNN=0`，否則 oneDNN/PIR 會拋
   `ConvertPirAttribute2RuntimeAttribute`。
5. **實機相機**：iOS／Android 的 `capture` 行為與權限需在真機瀏覽器再測一輪。

## 五、本次修改的檔案

- `app.py`：上傳／刪除／OCR／搜尋端點；`/api/chat` 接收 `question_context`；題庫異動同步索引
- `config.py`：OCR、上傳、FlagEmbedding 環境變數
- `schema.sql`：`question_vectors` 表
- `templates/student.html`：圖片選單（拍照／相簿）、輸入框上方附件預覽、題目編輯 modal
- `static/js/app.js`：圖片選單、相機能力判斷、聊天上下文、tab ARIA、練習跳轉
- `static/js/snap.js`：上傳狀態機、預覽／換圖／移除、OCR、切題、搜尋、聊天卡片
- `static/js/i18n-snap.js`、`static/js/i18n.js`：拍照上傳與題目流程的中／英／葡文字
- `static/css/app.css`：附件預覽、上傳狀態、題目卡片、方向與窄螢幕樣式
- `圖像識別/`：`ocr.py`、`parser.py`、`normalize.py`、`matcher.py`、`embeddings.py`、`service.py`、
  `README.md`、`SOURCES.md`、`requirements-ocr.txt`、`requirements-embeddings.txt`
- `scripts/build_question_vectors.py`
- `圖像識別/tests/`：圖片產生器、後端驗收、前端 Playwright 驗收

## 六、尚未完成／限制

- 實體手機鏡頭拍攝（本環境無相機硬體）。
- PP-FormulaNet 未啟用；公式辨識仍以文字行＋學生核對為主（見 `SOURCES.md`）。
- 葡萄牙文為巴西葡文用語；若面向澳門，可另做 pt-PT 用詞校對。
- 題庫中部分題目含 LaTeX，進入聊天／結果卡片前已轉成純文字；極複雜公式仍可能顯示不完整。

## 七、2026-11-25 拍照解題（MaaS 視覺模型）

- 環境：Windows 11、Python 3.13.7、Edge（Playwright）、Flask test client。
- **2026-11-28 更新**：已接入真實華為雲 MaaS key 與視覺模型
  `deepseek-v4.1-flash-1017`（OpenAI 相容端點）。以下保留假模型的自動化測試，
  並新增真實模型實測；金鑰只寫在後端 `.env` 的 `MAAS_API_KEY`，未進前端。

### 後端測試（22／22 通過）

執行：`python -m unittest 圖像識別.tests.test_solve_vision -v`

- 以真正的 `requests.post` 打到本機假 MaaS，確認：
  - `Authorization: Bearer <MAAS_API_KEY>`、模型名稱與 endpoint 拼接正確；
  - user message 含 `image_url` data URL，且 base64 解碼後與上傳的原圖 bytes 完全相同；
  - system prompt 要求繁體中文、先答案後步驟、選擇題說明選項、圖表／幾何指出數值、
    模糊要補拍、多題要先選題。
- 兩張題幹相同、只有圖中數據不同的圖：兩次請求各自帶自己的原圖，假模型回不同答案，
  呼叫端收到 17／23 兩個不同結果（驗證 B 的原圖傳遞與答案隨圖改變管線）。
- 多題回 `need_selection`；帶 `question_index=2` 時 prompt 明確指定第 2 題。
- 模糊圖回 `need_retake` 並保留 `missing_info`。
- HTTP 401／逾時／未設定憑證都拋出明確錯誤；未設定時完全不發 HTTP 請求。
- Flask `/api/snap/solve`：上傳後以 `upload_id` 解題，服務層收到的是原圖 bytes；
  也接受 data URL；壞題號 400、過期 upload 404；MaaS 失敗回 502 且**沒有 answer 欄位**。
- 非字串的 `upload_id`／`image`／`question` 會回 JSON 4xx（不再出現 HTML 500）。
- 原有 `/api/chat` 文字聊天（以假 RAG 回覆）與 `/api/snap/search` 題庫搜尋仍正常。
- 上傳驗證需要 Pillow（尺寸／EXIF 轉正），已列入主要 `requirements.txt`，
  即使不安裝 PaddleOCR 也能上傳原圖給視覺模型。

### 前端端到端（36／36 通過）

執行：`python 圖像識別/tests/test_solve_ui_playwright.py`
（結果：`tests/results/solve_ui_acceptance.json`）

- 選一張英文選擇題 → 自動上傳與解題，原圖下方顯示「答案：C (29)」、
  「所選選項：C」與英文解題步驟；不需複製文字或切到聊天。
- 同一題幹、不同圖表數據的兩張圖 → 各自送出自己的原圖（假 MaaS 記錄 digest），
  畫面先顯示 17、再顯示 23。
- 模糊圖 → 顯示「缺少的資訊」與需補拍的座標平面，沒有 AI 答案卡。
- 多題 → 先顯示兩題選單；選第 2 題後以**同一張原圖**加 `question_index=2` 重送。
- MaaS 401 → 畫面明確顯示驗證失敗，且不顯示任何答案卡；按重試會顯示處理中，
  連按兩次只送出一次新請求，成功後顯示真實看圖答案。
- 題庫命中 → 「題庫原有答案（資料庫紀錄）」與 AI 看圖結果分開顯示；
  假 MaaS 刻意回不同答案（x = 4（AI 看圖）），分別斷言兩個容器。
- 手動輸入期間，晚到的 OCR 不會覆蓋學生正在打的字；可再按「改用辨識文字」切回。
- 關閉再重開 modal 後，修正過的 OCR 文字與題庫搜尋結果都會保留。
- 題庫比對失敗時顯示「題庫比對失敗」，不會誤報成「題庫未命中」。
- 「查看辨識文字」可展開 OCR 文字與題庫工具。
- 原有文字聊天仍可收發訊息；流程無 JavaScript 錯誤。

### 原有後端驗收（8／8 通過）

執行：`JUNQIAO_BASE=http://127.0.0.1:8011 python 圖像識別/tests/run_acceptance.py`

- 真實 PaddleOCR：原題 id=3、誤讀修正、數字／符號／選項不誤判、兩題切題、
  模糊警告、壞檔 400、上傳端點與 EXIF 方向全部通過。
- 結果：`tests/results/acceptance.json`。

### 原有 OCR／上傳流程回歸（29／29 通過）

執行：`JUNQIAO_BASE=http://127.0.0.1:8010 python 圖像識別/tests/test_ui_playwright.py`
（使用真實 PaddleOCR、未設定 MaaS）

- 桌面／手機入口、自動上傳、真實 OCR、題庫原題搜尋、結果卡片進聊天。
- 上傳失敗保留預覽＋重試；OCR 停用時明確提示且手動輸入仍可搜尋。
- EXIF Orientation=6 在瀏覽器預覽為 800×1200；取消選圖不上傳；
  上傳途中移除後舊回應不會開啟結果。
- MaaS 未設定時，解題卡明確顯示 `vision_not_configured`，沒有假答案。

### 獨立審查後補強

- Pillow 已移到主要 `requirements.txt`：`/api/snap/upload` 需要它做尺寸／EXIF 驗證；
  原本只在選用 OCR 依賴裡，會讓「只裝主要套件＋MaaS」的新環境完全無法上傳。
- `upload_id`／`image`／`question` 非字串時回 JSON 4xx，不再拋 HTML 500。
- 手動輸入不會被晚到的 OCR 覆蓋；關閉再重開 modal 會保留修正文字與搜尋結果；
  題庫比對失敗顯示「比對失敗」而不是「題庫未命中」。
- 新增重試／連按／處理中狀態、AI 答案與題庫答案分容器、圖表用值、
  手動輸入保留等斷言（前端 36 項）。

### 真實華為 MaaS 實測（2026-11-28）

設定：

```dotenv
MAAS_BASE_URL=https://api.modelarts-maas.com/openai/v1/chat/completions
MAAS_VISION_MODEL=deepseek-v4.1-flash-1017
MAAS_API_KEY=（在後端 .env）
MAAS_TIMEOUT=120
```

| 驗收 | 真實模型結果 |
|---|---|
| A. 英文選擇題 | `Which number is prime?` → 答案 **C. 29**，4 步解題，模型自行讀出選項 |
| B. 同題幹、不同圖表數據 | 圖 A（2、4、6、8）→ **20 平方公分**；圖 B（3、6、9、12）→ **30 平方公分**；兩次各自讀自己的原圖 |
| C. 關鍵符號被遮住 | 回 `need_retake`，指出「2x 與 11 之間的黑色方塊遮住關鍵符號」，要求補拍完整方程式 |
| 多題 | `q3_two_questions.png` → `need_selection`，列出兩題摘要 |
| 公開站 API | `POST /api/snap/upload` → `POST /api/snap/solve`：HTTP 200、7.8 秒、`vision_used=true`、答案 `x = 4`、3 步 |
| 公開站 UI | `https://ict.qunqiao.stream/student` 選 `q1_linear.png` → 原圖下方顯示 `x = 4` 與 3 步，無 JavaScript 錯誤（截圖 `previews/real-vision-public.png`） |

這證明「原圖真的送到視覺模型」且答案會隨圖片改變，不只是文字 fallback。

### 教學式解題 prompt（2026-11-28）

`圖像識別/vision.py` 的 system prompt 已改為要求：

1. 先給答案；steps 第一步以「已知條件：」整理圖片中看得到的條件，不在第一步計算。
2. 每一步只講一個重點，不把「觀察規律」和「選方法」或多個推論塞在同一項。
3. 抽象規律先做「簡單例子」：實際檢查至少三個連續差值／小例子／代入小數字，確認規律穩定後才下結論。
4. 用「線索：」寫出具體觀察（例如差值 3、5、7、9 每次多 2，或 1、4、9、16、25 像平方數），再說明因此想到什麼方法。
5. 引入公式、定理、輔助變數，或切換表示法前，先加一步「原因：」用白話說明為什麼。
6. 最後一步以「驗證：」使用產生答案的同一個方法／公式代回題目條件；不要用中途放棄的方法驗證。
7. 沒有抽象規律時可省略簡單例子／線索／原因，但不可省略驗證。

真實模型測試（用戶訊息中沒有附上指定數列，以下用三題代表）：

| 數列 | 答案 | 實際 steps 結構 |
|---|---|---|
| 2, 5, 10, 17, 26, ? | **37** | 已知條件 → 簡單例子（先算 3 個差）→ 線索（差值 3、5、7、9 每次多 2）→ 下一個差 11、26+11=37 → 驗證 |
| 1, 4, 9, 16, 25, ? | **36** | 已知條件 → 簡單例子（4 個差）→ 線索（差值 +2、且是平方數）→ 原因（用平方數較快）→ 6²=36 → 驗證（6² 與差值都檢查） |
| 1, 4, 9, 16, 25, … 求第 20 項 | **400** | 已知條件 → 簡單例子 → 線索（n²）→ 原因（用公式比逐項加快）→ 設 aₙ=n²（輔助變數）→ n=20、20²=400 → 驗證（用同一公式檢查前五項） |

- 公開站 API 實測（第 20 項公式題）：`/api/snap/upload` → `/api/snap/solve` HTTP 200、19.0 秒、答案「第 20 項是 400」、7 步。
- 公開站 UI（第 20 項公式題）：答案 400，7 步，包含「已知條件」「簡單例子」「線索」「原因」「驗證」與輔助變數 aₙ，無 JavaScript 錯誤；
  截圖 `previews/sequence-formula-pedagogy-public.png`。
- 非規律題（一元一次方程 `2x + 3 = 11`）仍為「已知條件 → 解方程 → 驗證」，沒有被硬套簡單例子／線索。
- 回歸測試 `圖像識別/tests/test_solve_vision.py` 已加入上述 prompt 關鍵要求斷言。

如果你要指定某一題數列，貼上題目或上傳圖片即可再跑一次。

### 看不出是題目時的「繼續追問」原圖（2026-11-28）

- 當 `/api/snap/solve` 回 `status=not_question`，前端結果卡仍有「在聊天中繼續追問」。
- 點擊後，原圖會暫存在聊天，**只附在下一則文字訊息**：
  - 聊天框中，圖片顯示在該則文字的上方。
  - 同一則訊息會帶 `image` 給 `/api/chat`，使用已設定的 MaaS 視覺模型看圖回答。
  - 送出一則後自動清除，不會每則訊息都重送圖片。
- 實測（真實公開站、`not_question_red.png` 紅色方塊）：
  - 解題卡顯示「看不到可解的題目」。
  - 點「在聊天中繼續追問」→ 輸入「這張圖的主要顏色是什麼？」→ 下一則使用者訊息上方顯示原圖，
    圖片是 `data:image/png;base64,...` 的原始圖片。
  - AI 使用 MaaS 視覺模型回覆「主要顏色是紅色……」，且為繁體中文。
  - 再送一則「謝謝」時，該訊息不再附圖。
  - 無 JavaScript 錯誤；截圖 `previews/followup-image-above-text.png`。
- 後端單元測試：`文字聊天/tests/test_text_chat.py` 的
  `test_image_followup_uses_maas_vision_and_keeps_image` 已驗證 `/api/chat`
  會保留原圖 data URL 並走 MaaS 視覺模型。
- 靜態檔快取：`base.html`／`student.html` 的 JS/CSS 已加上 `?v=20261128-2`，
  Flask 也設定 `SEND_FILE_MAX_AGE_DEFAULT=0`；若使用者仍看到舊版，請硬重新整理
  （重新載入 `/student` 取得新的版本號）。

### 文字聊天的結構化回覆（2026-11-28）

- `文字聊天/persona.py` 新增 `RESPONSE_STYLE`，套用到學生／教師文字聊天與看圖追問：
  - 先給結論／答案，再分段或用「1. 2. 3.」列步驟。
  - 不要 Markdown 程式碼圍欄（```）、HTML、JSON 或未解釋的大段程式碼。
  - 除非使用者明確要求程式碼，否則先用白話說明；真的需要時，程式碼放最後且保持簡短。
- 真實公開站測試：
  - 「請解釋什麼是光合作用」→ 以「答案：」開頭，分成三個重點，無 code fence。
  - 「請解釋 Python 的 for 迴圈」→ 先白話說明，再給簡短程式範例，沒有 Markdown code fence。
  - 「請解釋什麼是直角三角形」→ 以白話段落與「重點一／重點二」分段，無 code fence。
- 回歸測試 `文字聊天/tests/test_text_chat.py` 已加入 `RESPONSE_STYLE` 斷言。
- `圖像識別/vision.py` 的解題 prompt 也要求 `steps` 內不要放程式碼、JSON 或 Markdown 圍欄。

### 目前限制／後續

1. 目前實測的模型是 `deepseek-v4.1-flash-1017`；若你改用其他視覺模型或區域端點，
   請重跑 A/B/C，確認它也接受 OpenAI 相容 `image_url` data URL。
2. 實拍手機照片、手寫字、複雜幾何圖仍未在本環境用實體鏡頭驗證；目前用的是程式產生的
   清楚題目圖、圖表與遮擋測試。
3. 若模型沒有依 JSON 格式回覆，`vision.py` 會退回 `raw` 顯示原文，不會偽裝成結構化答案。
4. 金鑰只放在 `.env`；若曾貼到公開地方，建議在華為雲 MaaS 控制台輪換。
