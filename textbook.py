"""教材資料存取（讀取開源項目 ChinaTextbookStudyFree 的資料）。

四份資料互相對應，靠 `book_id`（例如 chinese-g1up）串起來：

  output/<subject>/outlines/*.json      課本大綱（units → knowledge_points）
  output/<subject>/quizzes/*_unitN.json 單元小測（unit_test → questions）
  data/passages/<subject>/<book_id>.json  課文（sentences → 逐句）
  data/stories/<subject>/<book_id>.json   課外故事（sentences + questions）
  apps/web/public/textbook-pages/<book_id>/p<頁碼>.jpg  課本原頁掃描圖

`book_id` 由課本名稱推得：語文一年級上冊 → chinese-g1up。
數學、科學只有大綱與題庫，沒有課文與掃描頁（原專案即如此）。
"""
import hashlib
import json
import os
import re

import config

SUBJECTS = [
    "chinese", "english", "math", "science",
    # 中學科目（資料包若補上對應 outlines 就會自動出現；目前沒有這些資料夾）
    "physics", "chemistry", "biology", "history", "geography", "politics",
]
SUBJECT_NAMES = {
    "chinese": "語文", "english": "英語", "math": "數學", "science": "科學",
    "physics": "物理", "chemistry": "化學", "biology": "生物",
    "history": "歷史", "geography": "地理", "politics": "政治",
}

GRADE_CN = {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六", 7: "七", 8: "八", 9: "九"}
VOLUME_NAMES = {"up": "上冊", "down": "下冊"}

# 課本名稱裡用來判斷年級與上下冊（「义务教育教科书·语文一年级上册」）
_NAME_RE = re.compile(r"([一二三四五六七八九])年级\s*(上|下)册")


def _safe(subject, textbook):
    """基本參數校驗，避免路徑穿越。"""
    if subject not in SUBJECTS:
        return False
    if not textbook or any(c in textbook for c in ("/", "\\", "..")):
        return False
    return True


def _safe_id(book_id):
    """book_id 只允許小寫英數與連字號。"""
    return bool(book_id) and bool(re.fullmatch(r"[a-z0-9-]+", book_id))


def _load(path):
    try:
        with open(path, encoding="utf-8") as fp:
            return json.load(fp)
    except (OSError, ValueError):
        return None


def parse_book_name(name):
    """從課本名稱取出 (grade, volume)；無法解析時回傳 (None, None)。"""
    m = _NAME_RE.search(name or "")
    if not m:
        return None, None
    grade = next((k for k, v in GRADE_CN.items() if v == m.group(1)), None)
    return grade, ("up" if m.group(2) == "上" else "down")


def book_id(subject, name):
    """語文一年級上冊 → chinese-g1up（無法解析時回傳空字串）。"""
    grade, volume = parse_book_name(name)
    if grade is None:
        return ""
    return "%s-g%d%s" % (subject, grade, volume)


def _has_outline(subject, name):
    return os.path.isfile(os.path.join(config.TEXTBOOK_DATA_DIR, subject, "outlines", name + ".json"))


def list_catalog():
    """回傳各科目與其課本清單（含 book_id，供前端對應課文與掃描頁）。"""
    subjects = []
    for sid in SUBJECTS:
        odir = os.path.join(config.TEXTBOOK_DATA_DIR, sid, "outlines")
        if not os.path.isdir(odir):
            continue
        textbooks = []
        for f in sorted(os.listdir(odir)):
            if not f.endswith(".json"):
                continue
            name = f[:-5]
            textbooks.append({"name": name, "book_id": book_id(sid, name)})
        subjects.append({"id": sid, "name": SUBJECT_NAMES.get(sid, sid), "textbooks": textbooks})
    return subjects


def list_books():
    """年級 → 科目的完整清單，供年級優先的瀏覽介面使用。

    每本書附帶：年級、上下冊、以及是否有課文／掃描頁／測驗。
    """
    books = []
    for subj in list_catalog():
        sid = subj["id"]
        for t in subj["textbooks"]:
            grade, volume = parse_book_name(t["name"])
            bid = t["book_id"]
            data = get_passages(bid)
            books.append({
                "subject": sid,
                "subject_name": subj["name"],
                "textbook": t["name"],
                "book_id": bid,
                "grade": grade,
                "grade_name": ("%s年級" % GRADE_CN[grade]) if grade else "",
                "volume": volume,
                "volume_name": VOLUME_NAMES.get(volume, ""),
                "has_passages": bool(data),
                "passage_count": len(data),
                "has_pages": has_pages(bid),
                "has_quiz": os.path.isdir(os.path.join(config.TEXTBOOK_DATA_DIR, sid, "quizzes")),
            })
    return books


# ---------------------------------------------------------------- 課文
def get_passages(book_id_str):
    """回傳某本書的課文清單；沒有課文時回傳 []。"""
    if not _safe_id(book_id_str):
        return []
    subject = book_id_str.split("-")[0]
    data = _load(os.path.join(config.PASSAGES_DIR, subject, book_id_str + ".json"))
    if not data:
        return []
    return data.get("passages") or []


def has_pages(book_id_str):
    """這本書是否有課本原頁掃描圖。"""
    if not _safe_id(book_id_str):
        return False
    d = os.path.join(config.TEXTBOOK_PAGES_DIR, book_id_str)
    return os.path.isdir(d) and any(f.lower().endswith(".jpg") for f in os.listdir(d))


def page_url(book_id_str, page_hint):
    """組出課本原頁的網址；沒有對應圖檔時回傳空字串。"""
    if not _safe_id(book_id_str) or not page_hint:
        return ""
    fname = "p%s.jpg" % int(page_hint)
    path = os.path.join(config.TEXTBOOK_PAGES_DIR, book_id_str, fname)
    return "/media/pages/%s/%s" % (book_id_str, fname) if os.path.isfile(path) else ""


# ---------------------------------------------------------------- 故事
def get_stories(book_id_str):
    """回傳某本書的課外故事清單；沒有故事時回傳 []。"""
    if not _safe_id(book_id_str):
        return []
    subject = book_id_str.split("-")[0]
    data = _load(os.path.join(config.STORIES_DIR, subject, book_id_str + ".json"))
    if not data:
        return []
    return data.get("stories") or []


def story_image_url(book_id_str, story_id):
    """故事插圖網址（story-images.zip 未下載時回傳空字串）。

    開源專案的規則：story-images/<book_id>/<故事id>.jpg
    """
    if not _safe_id(book_id_str) or not story_id:
        return ""
    if any(c in story_id for c in ("/", "\\", "..")):
        return ""
    for ext in (".jpg", ".jpeg", ".png", ".webp"):
        fname = story_id + ext
        if os.path.isfile(os.path.join(config.STORY_IMAGES_DIR, book_id_str, fname)):
            return "/media/story-images/%s/%s" % (book_id_str, fname)
    return ""


# ---------------------------------------------------------------- 語音
def audio_url(text):
    """預錄語音網址；沒有對應音檔時回傳空字串（前端改用瀏覽器 TTS）。

    開源專案的規則：audio/<sha1(text)[:2]>/<sha1(text)>.opus
    其中 text 先做 trim 與空白壓縮，與原專案 scripts/tts 的雜湊規則一致。
    """
    if not text:
        return ""
    norm = " ".join(text.split())
    if not norm:
        return ""
    h = hashlib.sha1(norm.encode("utf-8")).hexdigest()
    bucket = h[:2]
    if os.path.isfile(os.path.join(config.AUDIO_DIR, bucket, h + ".opus")):
        return "/media/audio/%s/%s.opus" % (bucket, h)
    return ""


# ---------------------------------------------------------------- 大綱 / 測驗
def get_outline(subject, textbook):
    if not _safe(subject, textbook):
        return None
    return _load(os.path.join(config.TEXTBOOK_DATA_DIR, subject, "outlines", textbook + ".json"))


def get_quiz(subject, textbook, unit):
    if not _safe(subject, textbook):
        return None
    return _load(os.path.join(config.TEXTBOOK_DATA_DIR, subject, "quizzes", textbook + "_unit%d.json" % int(unit)))
