"""文件分析使用的固定標籤、顏色與顯示名稱。

顏色依題目要求統一：
摘要淺黃、研究目的淺紫、研究方法淺藍、主要發現淺綠、
研究限制淺粉、圖說淺青；「其他」不著色。
"""

LABELS = {
    "摘要": {"name": "摘要", "color": "#FFE66B", "en": "Abstract"},
    "研究目的": {"name": "研究目的", "color": "#DCC2F2", "en": "Research aim"},
    "研究方法": {"name": "研究方法", "color": "#B4D7F7", "en": "Method"},
    "主要發現": {"name": "主要發現", "color": "#A9E3BC", "en": "Key finding"},
    "研究限制": {"name": "研究限制", "color": "#F3BED3", "en": "Limitation"},
    "圖說": {"name": "圖說", "color": "#AEEBEB", "en": "Figure caption"},
    "其他": {"name": "其他", "color": "", "en": "Other"},
}

PAPER_LABELS = ["研究目的", "研究方法", "主要發現", "研究限制", "其他"]
ANNOTATED_LABELS = ["摘要", "研究目的", "研究方法", "主要發現", "研究限制", "圖說"]

# 供模型／規則使用的章節大類。
SECTION_KINDS = {
    "abstract": "摘要",
    "intro": "引言",
    "method": "方法",
    "results": "結果",
    "discussion": "討論",
    "conclusion": "結論",
    "references": "參考文獻",
    "other": "正文",
}

MODE_NAMES = {
    "paper": "論文",
    "slides": "課件",
    "article": "一般文章",
    "spreadsheet": "數據表",
}

MODE_ORDER = ["paper", "slides", "article", "spreadsheet"]


def color_of(label):
    return (LABELS.get(label) or {}).get("color", "")


def name_of(label):
    return (LABELS.get(label) or {}).get("name", label or "其他")


def legend_payload(counts=None):
    """回傳前端圖例；沒有出現的標籤也保留，方便解釋顏色。"""
    out = []
    for label in ANNOTATED_LABELS:
        out.append({
            "label": label,
            "name": name_of(label),
            "color": color_of(label),
            "count": int((counts or {}).get(label, 0)),
        })
    out.append({
        "label": "其他",
        "name": name_of("其他"),
        "color": "",
        "count": int((counts or {}).get("其他", 0)),
    })
    return out


def hex_to_rgb01(hex_color):
    """#C8EBD4 → (0.784, 0.922, 0.831)，供 PyMuPDF 使用。"""
    value = (hex_color or "").lstrip("#")
    if len(value) != 6:
        return None
    return tuple(int(value[i:i + 2], 16) / 255.0 for i in (0, 2, 4))
