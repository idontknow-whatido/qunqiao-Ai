# 文字聊天（AI）

所有文字聊天／文字 AI 的核心都在這個資料夾。

```
文字聊天/
├── __init__.py       套件說明
├── ai.py             OpenAI 相容文字模型客戶端（預設華為雲 MaaS）
├── rag.py            本地知識庫優先 → 聯網搜尋的 RAG 流程
├── query.py          輸入正規化＋知識點／題目對映
├── websearch.py      聯網搜尋（DuckDuckGo／Wikipedia／Tavily）
├── persona.py        學生端 AI 人設與回答規範
├── context.py        拍照題追問的「目前題目」上下文與 prompt
├── localization.py   本地化設定與語言指令
├── message_store.py  已完成 AI 回答的訊息註冊（session＋對話歸屬）
├── export_docx.py    回答 → Word（標題／粗體／步驟／清單／表格／OMML 公式）
├── routes.py         Flask Blueprint：POST /api/chat、GET /api/export/message/<id>
└── assistant/        可選的 Vite/React 聊天前端（不由 Flask 提供）
```

## API

`POST /api/chat`

```json
{
  "message": "解 2x + 3 = 11",
  "role": "student",
  "history": [],
  "lang": "zh-TW",
  "question_context": null
}
```

回傳 `{"ok": true, "data": {"reply": "...", "sources": [...], "used": "knowledge_base", "message_id": "msg_..."}}`。
`used` 可能是 `knowledge_base`、`web`、`none`、`image` 或 `document`。

`message_id` 代表這則已完成的回答；前端在聊天泡泡與拍照解題結果下方顯示
「匯出為 Word」。`GET /api/export/message/<message_id>?conversation_id=...`
只會讀取已儲存的回答，**不會重新呼叫 AI**。
若訊息不屬於目前 session／對話，會回 403。

若請求帶 `image`（data URL），會走視覺模型（已設定的 `MAAS_*` 優先，
回覆會轉成繁體中文）並回 `used: "image"`。前端在「看不出是題目」的
「在聊天中繼續追問」後，只會把原圖附在**下一則**文字訊息，並顯示在文字上方。

文字聊天與看圖追問共用 `persona.RESPONSE_STYLE`：先給結論，再分段或用
「1. 2. 3.」列步驟；不要 Markdown 程式碼圍欄、HTML、JSON 或未解釋的大段程式碼。
除非使用者明確要求，否則先用白話說明，程式碼只在最後簡短補充。

Flask 在 `app.py` 初始化時註冊：

```python
from 文字聊天.routes import bp as text_chat_bp
app.register_blueprint(text_chat_bp)
```

## 匯出 Word

- 檔案儲存在 `data/chat_messages/`（由 `config.CHAT_MESSAGE_DIR` 指定，預設保留 168 小時）。
- 支援 Markdown 標題、粗體、編號步驟、項目清單、pipe 表格。
- 公式 `$...$`／`\(...\)`／`$$...$$` 會轉成 Word OMML（可編輯）；
  轉換失敗時用 matplotlib 產生公式圖片。
- 文件回答會保留原檔名，並在「來源」段落列出 PDF 頁碼／Word 段號／
  投影片張號／Excel 工作表與儲存格。
- 文件分析結果本身也可以在文件視窗按「匯出分析 Word」。

## 設定

文字 AI 的設定在專案根目錄 `.env` 或系統環境變數：

```dotenv
AI_BASE_URL=https://api.modelarts-maas.com/openai/v1/chat/completions
AI_MODEL=glm-5.3
AI_API_KEY=你的華為雲 MaaS API Key
AI_REASONING_EFFORT=low
AI_MAX_TOKENS=2000
AI_TIMEOUT=120
```

- `AI_REASONING_EFFORT=low`：GLM reasoning 模型加速用；改用非 reasoning 模型時可留空。
- 金鑰只放後端，不要提交 `.env`。

## 共用模組（留在根目錄）

以下模組不是文字聊天專屬，其他功能也會用，所以沒有搬進來：

- `config.py`、`db.py`、`knowledge.py`、`zh.py`、`i18n.py`
- `kb.py`：舊題庫／AI 檢索舊介面，仍由 `app.py` 初始化
- `seed_data.py`：種子題庫；只保留 `STUDENT_PERSONA` 的舊匯入相容
- `圖像識別/`：拍照解題；`文字聊天/context.py` 只借用它的 `normalize.clean_display`

`assistant/` 是舊的 Vite/React 聊天原型，沒有被 Flask 服務引用；保留在
`文字聊天/` 內只為集中文字聊天相關程式，啟動方式仍是 `npm install && npm run dev`
（`vite.config.js` 會把 `/api` 代理到 127.0.0.1:8000）。

## 測試

```powershell
# 文字聊天套件結構與 /api/chat 路由
python -m unittest 文字聊天.tests.test_text_chat -v

# 既有後端測試（含 /api/chat 文字路由）
python -m unittest 圖像識別.tests.test_solve_vision -v

# 前端端到端（會一起驗證聊天與拍照解題橋接）
python 圖像識別\tests\test_solve_ui_playwright.py
```
