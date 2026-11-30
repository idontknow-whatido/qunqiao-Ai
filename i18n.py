"""多語言支援（後端）：語言清單、驗證與給 AI 的「回應語言」指令。

前端另有一份語言清單（static/js/i18n.js 的 LANGS），兩者需保持一致：
  code   BCP-47 語言碼
  en     英文名稱（給 AI 看、也當人看得懂的代稱）
  native 該語言的母語名稱（下拉選單顯示用）
  rtl    是否為右到左（阿拉伯文、希伯來文、烏爾都文）
"""

SUPPORTED_LANGUAGES = {
    "en":    ("English", "English", False),
    "zh":    ("Simplified Chinese", "简体中文", False),
    "zh-TW": ("Traditional Chinese", "繁體中文", False),
    "es":    ("Spanish", "Español", False),
    "fr":    ("French", "Français", False),
    "ar":    ("Arabic", "العربية", True),
    "ru":    ("Russian", "Русский", False),
    "de":    ("German", "Deutsch", False),
    "ja":    ("Japanese", "日本語", False),
    "pt":    ("Portuguese", "Português", False),
    "ko":    ("Korean", "한국어", False),
    "it":    ("Italian", "Italiano", False),
    "hi":    ("Hindi", "हिन्दी", False),
    "id":    ("Indonesian", "Bahasa Indonesia", False),
    "vi":    ("Vietnamese", "Tiếng Việt", False),
    "th":    ("Thai", "ไทย", False),
    "tr":    ("Turkish", "Türkçe", False),
    "pl":    ("Polish", "Polski", False),
    "nl":    ("Dutch", "Nederlands", False),
    "sv":    ("Swedish", "Svenska", False),
    "da":    ("Danish", "Dansk", False),
    "no":    ("Norwegian", "Norsk", False),
    "fi":    ("Finnish", "Suomi", False),
    "cs":    ("Czech", "Čeština", False),
    "el":    ("Greek", "Ελληνικά", False),
    "ro":    ("Romanian", "Română", False),
    "hu":    ("Hungarian", "Magyar", False),
    "he":    ("Hebrew", "עברית", True),
    "bn":    ("Bengali", "বাংলা", False),
    "ur":    ("Urdu", "اردو", True),
    "ms":    ("Malay", "Bahasa Melayu", False),
    "tl":    ("Tagalog", "Tagalog", False),
}

DEFAULT_LANG = "en"
RTL_LANGS = {code for code, (_e, _n, rtl) in SUPPORTED_LANGUAGES.items() if rtl}

# 舊「本地化設定」modal 裡的中文語言名稱 → 語言碼（向後相容）。
# 全球語言選擇器會直接送 `lang` 碼；這個對照只給舊前端欄位用。
LEGACY_LANG_MAP = {
    "普通話": "zh", "普通话": "zh", "简体中文": "zh", "繁體中文": "zh-TW",
    "英文": "en", "English": "en", "法語": "fr", "法文": "fr", "French": "fr",
    "西班牙文": "es", "Spanish": "es", "斯瓦希里語": "sw", "Swahili": "sw",
    "印地語": "hi", "Hindi": "hi",
}


def is_supported(lang):
    return lang in SUPPORTED_LANGUAGES


def resolve_lang(data):
    """從請求中取出有效的語言碼；無效／缺漏時退回預設語言。

    優先取 data["lang"]（全球語言選擇器送的 BCP-47 碼）；
    若沒有，才退回舊的 data["loc"]["language"]（本地化 modal 的中文語言名）。
    """
    d = data or {}
    lang = d.get("lang")
    if is_supported(lang):
        return lang

    legacy = ((d.get("loc") or {}).get("language") or "").strip()
    mapped = LEGACY_LANG_MAP.get(legacy)
    if is_supported(mapped):
        return mapped

    return DEFAULT_LANG


def lang_directive(lang):
    """給 AI 的「回應語言」指令；會附在所有 AI prompt 之後。

    用「母語名（英文名）」雙重標示，讓模型明確知道要輸出哪種語言，
    並要求連標題、說明、範例、解析、題目內容都一致使用該語言。
    """
    eng, native, _rtl = SUPPORTED_LANGUAGES.get(lang, SUPPORTED_LANGUAGES[DEFAULT_LANG])
    return (
        "【回應語言】你必須全程使用「%s（%s）」回答使用者，"
        "包括所有標題、說明、範例、解析與題目內容，不要混用其他語言。"
        % (native, eng)
    )


def lang_label(lang):
    """回傳「母語名（英文名）」字串，供提示詞或介面使用。"""
    eng, native, _rtl = SUPPORTED_LANGUAGES.get(lang, SUPPORTED_LANGUAGES[DEFAULT_LANG])
    return "%s（%s）" % (native, eng)


def language_options():
    """回傳給前端建下拉選單用的語言清單（code + native + english + rtl）。"""
    return [
        {"code": code, "native": native, "english": eng, "rtl": rtl}
        for code, (eng, native, rtl) in SUPPORTED_LANGUAGES.items()
    ]
