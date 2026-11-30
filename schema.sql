-- ============================================================
-- 均穚 AI｜中學生 AI 學習平台 — 資料庫建表語句（SQLite）
-- ============================================================
-- 用法：
--   sqlite3 knowledge.db < schema.sql
--   或執行 python scripts/init_db.py（推薦，會一併處理舊資料搬移）
--
-- 設計原則：
--   1. 一個 .db 檔就是整個資料庫，免安裝、易攜帶（比賽現場可直接複製）。
--   2. 七張核心表對應七個業務動作，彼此用 FOREIGN KEY 串成一個閉環：
--        users              誰在用
--        questions          題目從哪來
--        student_answers    學生答了什麼、AI 判對錯與錯因
--        learning_progress  一個學生 × 一個知識點的累計表現（給進度頁與學情分析）
--        generated_materials 教師用 AI 生成的教材（可重複取用）
--        chat_history       AI 對話紀錄（同時是 RAG 的上下文來源）
--        ai_learning_records 學生端 AI 學習記錄（一問一答一列，供學習記錄面板回顧）
--   3. 所有時間欄位存 ISO8601 字串（TEXT），SQLite 原生支援排序與比較。
--   4. 需要列舉值的地方用 CHECK 約束，避免寫入錯的 role／狀態。
-- ============================================================

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------
-- 1. users：使用者（學生／教師）
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,              -- 登入帳號
    password_hash TEXT NOT NULL,                     -- 只存雜湊，永不存明碼
    display_name  TEXT,                              -- 畫面上顯示的名字
    role          TEXT NOT NULL DEFAULT 'student'
                  CHECK (role IN ('student', 'teacher')),
    grade         TEXT,                              -- 學生年級（如「中二」）
    school        TEXT,                              -- 學校（低資源地區常用來分群）
    language      TEXT DEFAULT '繁體中文',            -- 慣用語言（粵語／英文／西班牙文…）
    created_at    TEXT NOT NULL,
    last_login    TEXT
);

CREATE INDEX IF NOT EXISTS idx_users_role ON users(role);


-- ------------------------------------------------------------
-- 2. questions：題庫題目
--    說明：這是舊表 problems 的正規化版本（欄位是 superset），
--          init_db.py 會自動把舊 problems 的資料搬過來，不會遺失。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS questions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    subject         TEXT NOT NULL,                   -- 科目：數學／語文／英語／科學…
    grade           TEXT,                            -- 年級（小五／中二…）
    type            TEXT,                            -- 題型：選擇題／填充題／計算題
    difficulty      TEXT,                            -- 難易度：easy／medium／hard
    question        TEXT NOT NULL,                   -- 題目本文
    answer          TEXT,                            -- 標準答案
    explanation     TEXT,                            -- 詳解
    knowledge_point TEXT,                            -- 對應知識點（串 learning_progress 用）
    tags            TEXT,                            -- 逗號分隔標籤，供關鍵字搜尋
    source          TEXT DEFAULT 'manual',           -- manual／seed／ai_generated
    created_by      INTEGER,                         -- 出題教師（NULL = 系統內建）
    created_at      TEXT NOT NULL,
    FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_questions_subject ON questions(subject);
CREATE INDEX IF NOT EXISTS idx_questions_kp      ON questions(knowledge_point);

-- 拍照搜題第二階段：題目向量索引（FlagEmbedding；未啟用時此表可為空）
CREATE TABLE IF NOT EXISTS question_vectors (
    question_id INTEGER PRIMARY KEY,
    model       TEXT NOT NULL,
    dim         INTEGER NOT NULL,
    vector      BLOB NOT NULL,
    text_hash   TEXT,
    updated_at  TEXT NOT NULL,
    FOREIGN KEY (question_id) REFERENCES questions(id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS idx_question_vectors_model ON question_vectors(model);


-- ------------------------------------------------------------
-- knowledge_points：知識點（課本 + K12 統一索引）
--   資料來源：scripts/build_knowledge.py 彙整「課本大綱」與「K12 知識點資料集」，
--   再由 scripts/migrate_knowledge.py 寫入本表。AI 檢索（RAG）與
--   初中／高中知識點瀏覽都讀這張表。
--   aliases／misconceptions／objectives 是「JSON 陣列字串」（Python 端讀取時轉回 list）。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_points (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    name           TEXT NOT NULL,          -- 知識點名稱
    subject        TEXT,                   -- 科目（語文／數學／英語…）
    subject_key    TEXT,                   -- 科目英文鍵（chinese/math/english/science）
    grade_band     TEXT,                   -- 學段（小学／初中／高中）
    aliases        TEXT,                   -- 別名（JSON 陣列字串）
    summary        TEXT,                   -- 說明
    misconceptions TEXT,                   -- 常見迷思（JSON 陣列字串）
    objectives     TEXT,                   -- 學習目標（JSON 陣列字串）
    difficulty     TEXT,                   -- 難度
    kind           TEXT,                   -- 知識點類型
    book_id        TEXT,                   -- 來源課本編號（課本知識點才有）
    unit           TEXT,                   -- 來源單元
    source         TEXT                    -- textbook / k12
);
CREATE INDEX IF NOT EXISTS idx_kp_name         ON knowledge_points(name);
CREATE INDEX IF NOT EXISTS idx_kp_band_subject ON knowledge_points(grade_band, subject);


-- ------------------------------------------------------------
-- 3. student_answers：學生每一次作答（一筆 = 一次練習）
--    這張表是整個閉環的心臟：批改結果、AI 錯因分析、AI 生成的類似題都存這裡。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS student_answers (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id            INTEGER NOT NULL,
    question_id        INTEGER NOT NULL,
    student_answer     TEXT,                         -- 學生實際寫的答案
    is_correct         INTEGER NOT NULL DEFAULT 0
                       CHECK (is_correct IN (0, 1)), -- SQLite 沒有 BOOLEAN，用 0/1
    score              REAL,                         -- 分數（非客觀題可用）
    ai_feedback        TEXT,                         -- AI 的簡短回饋
    error_analysis     TEXT,                         -- AI 的錯因分析（答錯時才生成）
    similar_questions  TEXT,                         -- AI 出的類似題（JSON 字串存陣列）
    duration_sec       INTEGER,                      -- 作答秒數（可算學習投入度）
    created_at         TEXT NOT NULL,
    FOREIGN KEY (user_id)     REFERENCES users(id)     ON DELETE CASCADE,
    FOREIGN KEY (question_id) REFERENCES questions(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_answers_user      ON student_answers(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_answers_question  ON student_answers(question_id);
CREATE INDEX IF NOT EXISTS idx_answers_wrong     ON student_answers(user_id, is_correct);


-- ------------------------------------------------------------
-- 4. learning_progress：學習進度（一個學生 × 一個知識點 = 一列）
--    每次作答後由後端 UPSERT（有就累加、沒有就新增）。
--    進度頁的「完成度／正確率」與教師端「弱點知識點」都從這裡算。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS learning_progress (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id          INTEGER NOT NULL,
    subject          TEXT NOT NULL,
    knowledge_point  TEXT NOT NULL,
    total_attempts   INTEGER NOT NULL DEFAULT 0,     -- 做過幾題
    correct_attempts INTEGER NOT NULL DEFAULT 0,     -- 對幾題
    mastery          REAL    NOT NULL DEFAULT 0.0,   -- 精熟度 0~1（= 正確率，可加權）
    last_practiced_at TEXT,
    UNIQUE (user_id, subject, knowledge_point),      -- 同一知識點只留一列，靠 UPSERT 累加
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_progress_user    ON learning_progress(user_id);
CREATE INDEX IF NOT EXISTS idx_progress_weak    ON learning_progress(user_id, mastery);  -- 撈弱點用


-- ------------------------------------------------------------
-- 5. generated_materials：教師端 AI 生成的教材
--    教師按一次「生成」就存一列，可重複取用／比較不同 prompt 的結果。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS generated_materials (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id       INTEGER,                           -- 生成者（教師）
    material_type TEXT NOT NULL DEFAULT 'lesson_plan'
                  CHECK (material_type IN
                        ('lesson_plan','worksheet','quiz','explanation','summary','translation')),
    subject       TEXT,
    grade         TEXT,
    topic         TEXT,                              -- 主題／知識點
    prompt        TEXT,                              -- 實際送給 AI 的 prompt（可解釋性：可回溯）
    content       TEXT,                              -- AI 回傳的教材全文
    model         TEXT,                              -- 用了哪個模型（deepseek-chat）
    tokens        INTEGER,                           -- 用量（成本追蹤）
    created_at    TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_materials_user ON generated_materials(user_id, created_at DESC);


-- ------------------------------------------------------------
-- 6. chat_history：AI 對話紀錄
--    session_id 把同一輪對話串起來；sources 記錄 RAG 檢索來源，
--    讓「AI 為什麼這樣答」可被檢視（比賽評分很吃這點）。
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS chat_history (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER,
    session_id TEXT NOT NULL,                        -- 同一輪對話共用一個 UUID
    role       TEXT NOT NULL
               CHECK (role IN ('user', 'assistant', 'system')),
    content    TEXT NOT NULL,
    image_path TEXT,                                 -- 有上傳圖片時存相對路徑（不存 base64，省空間）
    sources    TEXT,                                 -- RAG 來源（JSON 字串）
    lang       TEXT,                                 -- 這句用什麼語言（粵語／英文…）
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_chat_session ON chat_history(session_id, id);
CREATE INDEX IF NOT EXISTS idx_chat_user    ON chat_history(user_id, created_at DESC);

-- ------------------------------------------------------------
-- 7. ai_learning_records：學生端 AI 學習記錄
--    一問一答一列；只保存學生自己的對話摘要，供「學習記錄」面板回顧。
--    kind：chat / image / document / photo；source：知識庫／聯網／文件／視覺…
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS ai_learning_records (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id    INTEGER NOT NULL,
    session_id TEXT NOT NULL DEFAULT '',
    kind       TEXT NOT NULL DEFAULT 'chat',
    question   TEXT NOT NULL DEFAULT '',
    answer     TEXT NOT NULL DEFAULT '',
    source     TEXT,
    message_id TEXT,
    lang       TEXT,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_ai_learning_user ON ai_learning_records(user_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_ai_learning_kind ON ai_learning_records(user_id, kind, created_at DESC);
