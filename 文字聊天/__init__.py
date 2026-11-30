"""文字聊天／RAG 套件。

包含：
  - ai.py           OpenAI 相容文字模型客戶端（華為雲 MaaS）
  - rag.py          本地知識庫優先 → 聯網搜尋的 RAG 流程
  - query.py        輸入正規化與資料庫對映
  - websearch.py    聯網搜尋（DuckDuckGo／Wikipedia／Tavily）
  - persona.py      學生端 AI 人設
  - context.py      拍照題追問的「目前題目」上下文與 prompt
  - localization.py 本地化與語言指令
  - message_store.py 已完成回答的訊息註冊（供匯出 Word）
  - export_docx.py  回答 → Word（含 OMML 公式）
  - routes.py       Flask /api/chat 與 /api/export/message 路由
  - assistant/      可選的 Vite/React 聊天前端（不由 Flask 提供）
"""
