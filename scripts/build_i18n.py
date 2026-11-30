"""把 static/js/i18n/<code>.js 合成單一 static/js/i18n-data.js。

每個語言檔格式為：
    window.I18N_DICT = window.I18N_DICT || {};
    window.I18N_DICT["<code>"] = { ... };

本腳本把這些檔全部串接（跳過 keys.json），前端 base.html 只需載入
i18n-data.js 與 i18n.js 兩個檔。英文（en）已內嵌在 i18n.js，不在此合成。
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "static", "js", "i18n")
OUT = os.path.join(ROOT, "static", "js", "i18n-data.js")

HEADER = (
    "/* 由 scripts/build_i18n.py 自動產生，請勿手動編輯。\n"
    "   收錄所有非英語語言；英文內嵌於 i18n.js。*/\n"
    "window.I18N_DICT = window.I18N_DICT || {};\n"
)


def main():
    files = sorted(
        f for f in os.listdir(SRC_DIR)
        if f.endswith(".js")
    )
    if not files:
        print("警告：static/js/i18n/ 沒有語言檔（*.js），i18n-data.js 會是空的。")
    parts = [HEADER]
    for f in files:
        with open(os.path.join(SRC_DIR, f), encoding="utf-8") as fh:
            parts.append(fh.read().rstrip() + "\n")
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write("\n".join(parts))
    print("已產生 %s（%d 個語言檔）" % (OUT, len(files)))


if __name__ == "__main__":
    sys.exit(main())
