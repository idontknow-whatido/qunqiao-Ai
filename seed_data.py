"""模擬題庫（種子資料）—— 這就是你要「放置數據庫內容」的地方。

日後增加資料：直接在 PROBLEMS 清單後新增字典即可，重新啟動會自動補入新題、
不會重複插入。欄位說明：
  subject    科目（數學 / 科學 / 語文 / 英文 / 社會）
  grade      年級（小學 / 初中 / 高中）
  type       題型（選擇題 / 填充題 / 計算題 / 問答題）
  difficulty 難度（簡單 / 中等 / 較難）
  question   題目
  answer     答案
  explanation 解析
  tags       標籤（用逗號分隔，會被拿來比對 AI 提問，盡量寫完整）
"""
import db
import knowledge


# 學生端 AI 人設已搬到 文字聊天/persona.py；保留舊匯入路徑的相容性。
from 文字聊天.persona import STUDENT_PERSONA

PROBLEMS = [
    # ---- 數學 ----
    {"subject": "數學", "grade": "小學", "type": "計算題", "difficulty": "簡單",
     "question": "計算：7 × 8 = ?", "answer": "56",
     "explanation": "乘法口訣「七八五十六」，所以 7 × 8 = 56。", "tags": "乘法,基礎運算,九九乘法"},
    {"subject": "數學", "grade": "小學", "type": "計算題", "difficulty": "簡單",
     "question": "計算：1/2 + 1/3 = ?", "answer": "5/6",
     "explanation": "先通分：1/2 = 3/6，1/3 = 2/6，相加得 5/6。", "tags": "分數,通分,加法"},
    {"subject": "數學", "grade": "初中", "type": "計算題", "difficulty": "簡單",
     "question": "解一元一次方程式：2x + 3 = 11，求 x。", "answer": "x = 4",
     "explanation": "兩邊先減 3 得 2x = 8，再除以 2 得 x = 4。", "tags": "方程式,一元一次,代數"},
    {"subject": "數學", "grade": "初中", "type": "計算題", "difficulty": "中等",
     "question": "圓的半徑 r = 3（π ≈ 3.14），求圓面積。", "answer": "28.26",
     "explanation": "圓面積 = πr² = 3.14 × 3² = 3.14 × 9 = 28.26。", "tags": "幾何,圓面積,圓"},
    {"subject": "數學", "grade": "高中", "type": "計算題", "difficulty": "中等",
     "question": "解二次方程式：x² − 5x + 6 = 0。", "answer": "x = 2 或 x = 3",
     "explanation": "因式分解為 (x − 2)(x − 3) = 0，所以 x = 2 或 x = 3。", "tags": "二次方程式,因式分解,拋物線"},
    {"subject": "數學", "grade": "高中", "type": "計算題", "difficulty": "中等",
     "question": "等差數列 2, 5, 8, 11, … 的第 10 項是多少？", "answer": "29",
     "explanation": "首項 a1=2，公差 d=3，a10 = 2 + (10−1)×3 = 2 + 27 = 29。", "tags": "數列,等差,等差數列"},
    {"subject": "數學", "grade": "初中", "type": "問答題", "difficulty": "中等",
     "question": "什麼是比例？", "answer": "兩個比相等時，稱為比例，例如 2:3 = 4:6。",
     "explanation": "比例式 a:b = c:d，表示 a/b = c/d，內項乘積等於外項乘積（ad = bc）。", "tags": "比例,比,比例式"},

    # ---- 科學 ----
    {"subject": "科學", "grade": "初中", "type": "問答題", "difficulty": "簡單",
     "question": "植物進行光合作用需要哪三樣東西？", "answer": "陽光、水、二氧化碳",
     "explanation": "葉綠素吸收陽光，加上根部吸收的水與葉片吸收的二氧化碳，製造養分並釋放氧氣。", "tags": "光合作用,植物"},
    {"subject": "科學", "grade": "初中", "type": "填充題", "difficulty": "簡單",
     "question": "水的化學式是 ______。", "answer": "H₂O",
     "explanation": "每個水分子由兩個氫原子（H）與一個氧原子（O）組成。", "tags": "化學式,水,分子"},
    {"subject": "科學", "grade": "初中", "type": "問答題", "difficulty": "簡單",
     "question": "聲音能在真空中傳播嗎？", "answer": "不能",
     "explanation": "聲音需要介質（如空氣、水）傳遞，真空中沒有介質，所以無法傳播。", "tags": "聲音,波,真空"},
    {"subject": "科學", "grade": "初中", "type": "填充題", "difficulty": "簡單",
     "question": "光合作用會釋放出哪一種氣體？", "answer": "氧氣",
     "explanation": "植物吸收二氧化碳，在光合作用中釋放氧氣。", "tags": "光合作用,氧氣"},
    {"subject": "科學", "grade": "高中", "type": "填充題", "difficulty": "中等",
     "question": "牛頓第二運動定律：力 = ______ × 加速度。", "answer": "質量",
     "explanation": "F = ma，力等於質量乘以加速度。", "tags": "牛頓,運動定律,力"},
    {"subject": "科學", "grade": "小學", "type": "問答題", "difficulty": "簡單",
     "question": "水有哪三態？", "answer": "固態（冰）、液態（水）、氣態（水蒸氣）",
     "explanation": "水在低溫結冰、常溫為液態、加熱變成水蒸氣。", "tags": "三態,水,狀態變化"},

    # ---- 語文 ----
    {"subject": "語文", "grade": "小學", "type": "填充題", "difficulty": "簡單",
     "question": "「春眠不覺曉」的下一句是 ______。", "answer": "處處聞啼鳥",
     "explanation": "出自孟浩然〈春曉〉：春眠不覺曉，處處聞啼鳥。", "tags": "詩詞,春曉,孟浩然"},
    {"subject": "語文", "grade": "初中", "type": "問答題", "difficulty": "簡單",
     "question": "成語「守株待兔」比喻什麼？", "answer": "不主動努力，心存僥倖等待收穫",
     "explanation": "比喻人妄想不勞而獲，坐等機會自己送上門。", "tags": "成語,守株待兔"},
    {"subject": "語文", "grade": "小學", "type": "填充題", "difficulty": "簡單",
     "question": "成語填空：畫蛇（　）足。", "answer": "添",
     "explanation": "「畫蛇添足」比喻做多餘的事，反而弄巧成拙。", "tags": "成語,畫蛇添足"},
    {"subject": "語文", "grade": "初中", "type": "問答題", "difficulty": "簡單",
     "question": "「床前明月光，疑是地上霜」的作者是誰？", "answer": "李白",
     "explanation": "出自李白〈靜夜思〉。", "tags": "詩詞,李白,靜夜思"},

    # ---- 英文 ----
    {"subject": "英文", "grade": "小學", "type": "填充題", "difficulty": "簡單",
     "question": "「apple」的中文意思是 ______。", "answer": "蘋果",
     "explanation": "apple = 蘋果。", "tags": "單字,apple"},
    {"subject": "英文", "grade": "初中", "type": "填充題", "difficulty": "簡單",
     "question": "填空：I ____ a student.", "answer": "am",
     "explanation": "主詞 I 搭配 be 動詞 am。", "tags": "文法,be動詞"},
    {"subject": "英文", "grade": "初中", "type": "填充題", "difficulty": "簡單",
     "question": "動詞 go 的過去式是 ______。", "answer": "went",
     "explanation": "go 是不規則動詞，過去式為 went。", "tags": "動詞,過去式,時態"},
    {"subject": "英文", "grade": "小學", "type": "問答題", "difficulty": "簡單",
     "question": "How are you? 常見的回答是？", "answer": "I'm fine, thank you.",
     "explanation": "回應問候時常用「I'm fine, thank you.（我很好，謝謝。）」。", "tags": "會話,問候"},

    # ---- 社會 ----
    {"subject": "社會", "grade": "小學", "type": "問答題", "difficulty": "簡單",
     "question": "地球上有幾個大洲？", "answer": "七個",
     "explanation": "亞洲、非洲、北美洲、南美洲、南極洲、歐洲、大洋洲。", "tags": "地理,大洲"},
    {"subject": "社會", "grade": "小學", "type": "問答題", "difficulty": "簡單",
     "question": "一年分為幾個季節？", "answer": "四個",
     "explanation": "春、夏、秋、冬四季。", "tags": "季節"},
    {"subject": "社會", "grade": "初中", "type": "問答題", "difficulty": "簡單",
     "question": "地球上最大的海洋是？", "answer": "太平洋",
     "explanation": "太平洋是面積最大的海洋，約占地球表面三分之一。", "tags": "地理,海洋,太平洋"},
    {"subject": "社會", "grade": "初中", "type": "問答題", "difficulty": "中等",
     "question": "全球公認最長的河流是？", "answer": "尼羅河",
     "explanation": "尼羅河全長約 6,650 公里，一般被認為是世界上最長的河流。", "tags": "地理,河流,尼羅河"},

    # ---- 進階／演示用題目（涵蓋不同難度與知識點，附明確 knowledge_point） ----
    {"subject": "數學", "grade": "初中", "type": "計算題", "difficulty": "中等",
     "question": "等比數列 2, 6, 18, 54, … 的公比是多少？", "answer": "3",
     "explanation": "公比 = 後項 ÷ 前項，例如 6 ÷ 2 = 3。", "tags": "等比數列,公比,數列", "knowledge_point": "等比數列"},
    {"subject": "數學", "grade": "初中", "type": "計算題", "difficulty": "中等",
     "question": "已知函數 f(x) = 2x + 1，求 f(3)。", "answer": "7",
     "explanation": "把 x = 3 代入：f(3) = 2×3 + 1 = 7。", "tags": "函數,代數", "knowledge_point": "函數"},
    {"subject": "數學", "grade": "初中", "type": "計算題", "difficulty": "中等",
     "question": "直角三角形兩股長分別為 3 與 4，求斜邊長。", "answer": "5",
     "explanation": "畢氏定理：斜邊² = 3² + 4² = 25，所以斜邊 = 5。", "tags": "畢氏定理,直角三角形,幾何", "knowledge_point": "畢氏定理"},
    {"subject": "數學", "grade": "初中", "type": "計算題", "difficulty": "較難",
     "question": "擲一顆公正骰子，出現偶數的機率是多少？", "answer": "1/2",
     "explanation": "六個面中偶數有 2、4、6 共三個，機率 = 3/6 = 1/2。", "tags": "機率,骰子", "knowledge_point": "機率"},

    {"subject": "科學", "grade": "初中", "type": "問答題", "difficulty": "簡單",
     "question": "人體呼吸時主要吸入哪一種氣體？", "answer": "氧氣",
     "explanation": "肺部吸入空氣中的氧氣，供應細胞進行呼吸作用。", "tags": "呼吸,氧氣,人體", "knowledge_point": "呼吸系統"},
    {"subject": "科學", "grade": "初中", "type": "計算題", "difficulty": "中等",
     "question": "質量 2 公斤的物體，所受重力約為多少牛頓？（g ≈ 10 m/s²）", "answer": "20 牛頓",
     "explanation": "重力 W = mg = 2 × 10 = 20 牛頓。", "tags": "重力,力學", "knowledge_point": "重力"},
    {"subject": "科學", "grade": "高中", "type": "填充題", "difficulty": "中等",
     "question": "歐姆定律：電壓 = ______ × 電阻。", "answer": "電流",
     "explanation": "V = I × R，電壓等於電流乘以電阻。", "tags": "歐姆定律,電學", "knowledge_point": "歐姆定律"},
    {"subject": "科學", "grade": "高中", "type": "問答題", "difficulty": "中等",
     "question": "酸與鹼中和時，通常會生成哪兩樣物質？", "answer": "鹽和水",
     "explanation": "酸 + 鹼 → 鹽 + 水，例如鹽酸加氫氧化鈉生成氯化鈉和水。", "tags": "酸鹼中和,化學", "knowledge_point": "酸鹼中和"},

    {"subject": "語文", "grade": "初中", "type": "問答題", "difficulty": "中等",
     "question": "「學而時習之，不亦說乎」出自哪一本書？", "answer": "《論語》",
     "explanation": "出自《論語．學而》，是孔子的話。", "tags": "論語,文言文", "knowledge_point": "論語"},
    {"subject": "語文", "grade": "初中", "type": "問答題", "difficulty": "中等",
     "question": "「白髮三千丈」使用了哪一種修辭手法？", "answer": "誇飾",
     "explanation": "把白髮誇大說成三千丈，屬於誇飾（誇張）。", "tags": "修辭,誇飾", "knowledge_point": "修辭"},

    {"subject": "英文", "grade": "初中", "type": "填充題", "difficulty": "中等",
     "question": "填空：She ____ to school every day.（go 的正確形式）", "answer": "goes",
     "explanation": "主詞 She 是第三人稱單數，現在簡單式動詞要加 s。", "tags": "文法,現在式", "knowledge_point": "現在簡單式"},
    {"subject": "英文", "grade": "高中", "type": "填充題", "difficulty": "中等",
     "question": "填空：I am interested ____ science.", "answer": "in",
     "explanation": "be interested in 為固定用法，介系詞用 in。", "tags": "介系詞,片語", "knowledge_point": "介系詞"},

    {"subject": "社會", "grade": "初中", "type": "問答題", "difficulty": "中等",
     "question": "東漢時期改良造紙術的人是誰？", "answer": "蔡倫",
     "explanation": "蔡倫改良造紙術，使紙張便於書寫與普及。", "tags": "歷史,四大發明", "knowledge_point": "造紙術"},
    {"subject": "社會", "grade": "初中", "type": "問答題", "difficulty": "中等",
     "question": "澳門在哪一年回歸中國？", "answer": "1999 年",
     "explanation": "澳門於 1999 年 12 月 20 日回歸中國。", "tags": "澳門,歷史", "knowledge_point": "澳門回歸"},
    {"subject": "社會", "grade": "初中", "type": "問答題", "difficulty": "簡單",
     "question": "地球繞太陽公轉一周大約需要多久？", "answer": "一年（約 365 天）",
     "explanation": "地球公轉一周約 365 天，形成一年四季。", "tags": "天文,公轉", "knowledge_point": "公轉"},
]


def seed_if_needed():
    """把 PROBLEMS 中尚未存在的題目補入 questions 表（依題目文字去重）。

    直接寫進新表（而非舊 problems），才能保留題目明確的 knowledge_point；
    沒有寫 knowledge_point 的舊題，則取第一個標籤當知識點。
    """
    existing = {q["question"].strip() for q in db.list_questions(limit=100000)}
    added = 0
    for p in PROBLEMS:
        if p["question"].strip() in existing:
            continue
        kp = (p.get("knowledge_point") or "").strip()
        if not kp and p.get("tags"):
            kp = p["tags"].split(",")[0].strip()
        db.add_question(
            subject=p["subject"],
            question=p["question"],
            answer=p.get("answer", ""),
            explanation=p.get("explanation", ""),
            grade=p.get("grade", ""),
            qtype=p.get("type", ""),
            difficulty=p.get("difficulty", ""),
            knowledge_point=kp,
            tags=p.get("tags", ""),
            source="seed",
        )
        added += 1
    return added


def search_knowledge_points(query, subject=None, limit=5):
    """搜尋統一知識點索引（課本知識點 + K12 知識點），供 AI 檢索使用。"""
    return knowledge.search(query, subject=subject, limit=limit)
