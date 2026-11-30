"""文字聊天的本地化／語言指令。

原本位於 app.py 的 LOC_FIELDS、LANG_DIRECTIVE、loc_context；
教材生成、出題與翻譯也會共用這裡的 loc_context。
"""
import i18n


# 本地化設定欄位
LOC_FIELDS = [
    ("region", "地區"), ("language", "語言"), ("grade", "年級"),
    ("system", "教育制度"), ("content", "教材內容"), ("context", "地方生活情境"),
    ("network", "電力／網路條件"),
]


# 特定語言的強制回覆指令（語言名 → 給 AI 的明確要求）
LANG_DIRECTIVE = {
    "粵語": "請全程用粵語（廣東話）白話文回答，使用「嘅、咁、喺、哋、唔、係」等粵語用字。",
    "粵語（廣東話）": "請全程用粵語（廣東話）白話文回答，使用「嘅、咁、喺、哋、唔、係」等粵語用字。",
    "廣東話": "請全程用粵語（廣東話）白話文回答，使用「嘅、咁、喺、哋、唔、係」等粵語用字。",
    "普通話": "請用普通話回答。",
    "英文": "請用英文回答。",
    "法語": "請用法語回答。",
    "西班牙文": "請用西班牙文回答。",
}


def loc_context(data):
    loc = (data or {}).get("loc") or {}
    parts = ["%s：%s" % (label, loc.get(key).strip()) for key, label in LOC_FIELDS if (loc.get(key) or "").strip()]
    text = ("（本地化設定——" + "；".join(parts) + "。請依此調整用語與生活案例。）\n") if parts else ""
    # 若前端已送全域語言碼（lang），回應語言由 i18n.lang_directive 統一處理，
    # 這裡就不再套用舊 modal 的「語言」欄位指令，避免兩個指令互相打架。
    if i18n.is_supported(data.get("lang")):
        return text
    lang = (loc.get("language") or "").strip()
    directive = LANG_DIRECTIVE.get(lang)
    if not directive and ("粵" in lang or "廣東" in lang or "广东" in lang):
        directive = LANG_DIRECTIVE["粵語"]
    if directive:
        text += directive + "\n"
    return text
