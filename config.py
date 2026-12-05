"""全域設定檔（金鑰只在後端，不會送進瀏覽器）。

所有數值皆可用環境變數覆寫，方便部署；若專案根目錄有 .env 也會自動讀取
（需安裝 python-dotenv；沒有安裝時仍可直接用系統環境變數）。
"""
import os

try:  # 可選：讓本機開發可以直接用 .env，不影響沒有安裝套件的部署環境
    from dotenv import load_dotenv

    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except Exception:
    pass

# ---- AI 服務（文字聊天，華為雲 MaaS，OpenAI 相容介面）----
# 端點與模型請依你的華為雲 MaaS「呼叫說明」填寫；金鑰只放後端。
# 端點已驗證可用：https://api.modelarts-maas.com/openai/v1/chat/completions
# 注意：API Key 需要在華為雲 MaaS 主控台設定「模型白名單／允許的模型」，
# 否則 chat 端點會回 ModelArts.81015（api key model allowlist）。
AI_API_KEY = os.getenv("AI_API_KEY", "")
AI_BASE_URL = os.getenv(
    "AI_BASE_URL",
    "https://api.modelarts-maas.com/openai/v1/chat/completions",
)
AI_MODEL = os.getenv("AI_MODEL", "glm-5.3")
# Function Calling 可指定另一個支援 tools 的模型；留空則沿用 AI_MODEL。
AI_TOOL_MODEL = os.getenv("AI_TOOL_MODEL", "").strip()
# 聊天「詢問 AI 這張圖／繼續追問」用的視覺模型。若下方 MAAS_* 已設定，
# /api/chat 的圖片訊息會優先使用 MAAS_VISION_MODEL；留空且未設定 MaaS 時，
# 才退回 AI_MODEL（若它支援視覺）。拍照解題固定使用 MAAS_*。
AI_VISION_MODEL = os.getenv("AI_VISION_MODEL", "")

# 華為 MaaS 首次呼叫可能冷啟動較慢；預設給 120 秒，可用環境變數覆寫。
AI_TIMEOUT = int(os.getenv("AI_TIMEOUT", "120"))
AI_MAX_TOKENS = int(os.getenv("AI_MAX_TOKENS", "2000"))
AI_TEMPERATURE = 0.7
# GLM 等 reasoning 模型：low 可大幅減少思考時間；留空則不送此參數。
AI_REASONING_EFFORT = os.getenv("AI_REASONING_EFFORT", "low").strip()

# ---- 華為雲 MaaS：拍照解題專用視覺模型 ----
# 端點與模型名稱依你在華為雲帳戶實際開通的服務填寫；程式不猜測模型，
# 未設定齊全時 /api/snap/solve 會明確回報 vision_not_configured。
# MAAS_BASE_URL 可填完整 chat/completions 網址，或只填服務根網址，
# 後者會自動接上 MAAS_API_PATH。
MAAS_BASE_URL = os.getenv("MAAS_BASE_URL", "").strip()
MAAS_API_PATH = os.getenv("MAAS_API_PATH", "/v1/chat/completions").strip() or "/v1/chat/completions"
MAAS_API_KEY = os.getenv("MAAS_API_KEY", "").strip()
MAAS_VISION_MODEL = os.getenv("MAAS_VISION_MODEL", "").strip()
MAAS_TIMEOUT = int(os.getenv("MAAS_TIMEOUT", "120"))
MAAS_MAX_TOKENS = int(os.getenv("MAAS_MAX_TOKENS", "2000"))
MAAS_TEMPERATURE = float(os.getenv("MAAS_TEMPERATURE", "0.2"))

# ---- 聯網搜尋（知識庫找不到資料時使用）----
# 預設使用 DuckDuckGo（免金鑰）。若要更穩定的搜尋品質，可填入 Tavily API key，
# 系統會自動改用 Tavily。
WEB_SEARCH_PROVIDER = os.getenv("WEB_SEARCH_PROVIDER", "duckduckgo")
TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "")
WEB_SEARCH_TIMEOUT = 12
WEB_SEARCH_LIMIT = 5

# ---- 知識庫（SQLite 單檔）----
DB_PATH = os.getenv(
    "DB_PATH",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "knowledge.db"),
)

# ---- 教材資料（開源項目 ChinaTextbookStudyFree 的 output 資料夾）----
_ROOT = os.path.dirname(os.path.abspath(__file__))
_OTS = os.path.join(_ROOT, "ChinaTextbookStudyFree-main")

TEXTBOOK_DATA_DIR = os.getenv("TEXTBOOK_DATA_DIR", os.path.join(_OTS, "output"))

# 課文與故事文字（data-source.zip 解壓後的 data/ 資料夾）
PASSAGES_DIR = os.getenv("PASSAGES_DIR", os.path.join(_OTS, "data", "passages"))
STORIES_DIR = os.getenv("STORIES_DIR", os.path.join(_OTS, "data", "stories"))

# 課本原頁掃描圖與故事插圖（textbook-pages.zip / story-images.zip）
TEXTBOOK_PAGES_DIR = os.getenv("TEXTBOOK_PAGES_DIR", os.path.join(_OTS, "apps", "web", "public", "textbook-pages"))
STORY_IMAGES_DIR = os.getenv("STORY_IMAGES_DIR", os.path.join(_OTS, "apps", "web", "public", "story-images"))

# 預錄語音（audio.tar.gz，依文字雜湊分桶存放）
AUDIO_DIR = os.getenv("AUDIO_DIR", os.path.join(_OTS, "apps", "web", "public", "audio"))

# K12 知識點資料集（k12-knowledge-points-main）
K12_DIR = os.getenv("K12_DIR", os.path.join(_OTS, "k12-knowledge-points-main"))
K12_SPLIT_DIR = os.path.join(K12_DIR, "split")

# 統一知識點索引（build_knowledge.py 彙整課本 + K12 後的精簡檔）
KNOWLEDGE_SUMMARY_PATH = os.getenv("KNOWLEDGE_SUMMARY_PATH", os.path.join(_ROOT, "data", "knowledge_summary.json"))

# ---- 文件閱讀（PDF／Word／PowerPoint／Excel）----
# 上傳檔案、分析結果與標註檔都放在這個資料夾，依 doc_id 分目錄。
DOC_READING_DIR = os.getenv(
    "DOC_READING_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "文件閱讀"),
)
DOC_UPLOAD_DIR = os.getenv("DOC_UPLOAD_DIR", os.path.join(DOC_READING_DIR, "uploads"))
DOC_MODEL_PATH = os.getenv(
    "DOC_MODEL_PATH",
    os.path.join(DOC_READING_DIR, "models", "paper_classifier.joblib"),
)
DOC_METRICS_PATH = os.getenv(
    "DOC_METRICS_PATH",
    os.path.join(DOC_READING_DIR, "models", "model_metrics.json"),
)
DOC_MAX_FILE_MB = float(os.getenv("DOC_MAX_FILE_MB", "30"))
DOC_MAX_PDF_PAGES = int(os.getenv("DOC_MAX_PDF_PAGES", "80"))
DOC_MAX_DOCX_PARAGRAPHS = int(os.getenv("DOC_MAX_DOCX_PARAGRAPHS", "4000"))
DOC_MAX_PPTX_SLIDES = int(os.getenv("DOC_MAX_PPTX_SLIDES", "150"))
DOC_MAX_XLSX_ROWS = int(os.getenv("DOC_MAX_XLSX_ROWS", "5000"))
DOC_MAX_XLSX_COLS = int(os.getenv("DOC_MAX_XLSX_COLS", "80"))
DOC_MAX_TEXT_CHARS = int(os.getenv("DOC_MAX_TEXT_CHARS", "600000"))
DOC_SESSION_HOURS = int(os.getenv("DOC_SESSION_HOURS", "24"))

# ---- AI 回答匯出 Word：訊息註冊與暫存 ----
# 每則完成的 AI 回答存成獨立 JSON；匯出時只讀這份內容，不重新呼叫 AI。
CHAT_MESSAGE_DIR = os.getenv(
    "CHAT_MESSAGE_DIR",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "chat_messages"),
)
CHAT_MESSAGE_RETENTION_HOURS = int(os.getenv("CHAT_MESSAGE_RETENTION_HOURS", "168"))

# ---- 拍照搜題／OCR（第一階段：PaddleOCR）----
OCR_ENABLED = os.getenv("OCR_ENABLED", "1").lower() not in ("0", "false", "no", "off")
OCR_LANG = os.getenv("OCR_LANG", "ch")          # ch（中英）／chinese_cht（繁中）／en
OCR_DEVICE = os.getenv("OCR_DEVICE", "cpu")     # cpu／gpu
# Paddle 3.3 + Windows CPU 的 oneDNN(PIR) 有已知錯誤，預設關閉；Linux 可設 1 加速
OCR_ENABLE_MKLDNN = os.getenv("OCR_ENABLE_MKLDNN", "0").lower() in ("1", "true", "yes", "on")
OCR_MAX_IMAGE_MB = float(os.getenv("OCR_MAX_IMAGE_MB", "8"))
OCR_MAX_SIDE = int(os.getenv("OCR_MAX_SIDE", "2200"))
OCR_TIMEOUT_SEC = int(os.getenv("OCR_TIMEOUT_SEC", "90"))
OCR_MIN_SCORE = float(os.getenv("OCR_MIN_SCORE", "0.55"))

# ---- 手寫數字辨識（MindSpore checkpoint，NumPy 推論）----
# 權重檔放在 手寫數字/models；預設由 evaluate_models.py 產生的
# model_report.json 的 selected 欄位決定部署版本，也可用環境變數強制指定。
DIGIT_DIR = os.getenv("DIGIT_DIR", os.path.join(_ROOT, "手寫數字"))
DIGIT_MODEL_DIR = os.getenv("DIGIT_MODEL_DIR", os.path.join(DIGIT_DIR, "models"))
DIGIT_MODEL_PATH = os.getenv("DIGIT_MODEL_PATH", "").strip()
DIGIT_REPORT_PATH = os.getenv(
    "DIGIT_REPORT_PATH",
    os.path.join(DIGIT_MODEL_DIR, "model_report.json"),
)
DIGIT_MAX_IMAGE_MB = float(os.getenv("DIGIT_MAX_IMAGE_MB", "8"))

# ---- 題庫比對／相似題（第二階段：FlagEmbedding）----
QMATCH_FUZZY_MIN = float(os.getenv("QMATCH_FUZZY_MIN", "0.55"))
QMATCH_AMBIGUOUS_MIN = float(os.getenv("QMATCH_AMBIGUOUS_MIN", "0.90"))
EMBEDDING_ENABLED = os.getenv("EMBEDDING_ENABLED", "0").lower() in ("1", "true", "yes", "on")
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "BAAI/bge-small-zh-v1.5")
EMBEDDING_MIN_SCORE = float(os.getenv("EMBEDDING_MIN_SCORE", "0.62"))
EMBEDDING_TOP_K = int(os.getenv("EMBEDDING_TOP_K", "5"))
EMBEDDING_BATCH_SIZE = int(os.getenv("EMBEDDING_BATCH_SIZE", "32"))
EMBEDDING_DEVICE = os.getenv("EMBEDDING_DEVICE", "cpu")

# ---- 服務 ----
HOST = "127.0.0.1"
PORT = 8000
DEBUG = os.getenv("DEBUG", "0").strip().lower() in ("1", "true", "yes", "on")

# Flask session 簽章金鑰只從環境變數／.env 讀取，程式碼不保留預設秘密。
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()

# 示範帳號密碼只從環境變數／.env 讀取；沒有設定時不自動建立新示範帳號。
DEMO_STUDENT_PASSWORD = os.getenv("DEMO_STUDENT_PASSWORD", "").strip()
DEMO_TEACHER_PASSWORD = os.getenv("DEMO_TEACHER_PASSWORD", "").strip()
