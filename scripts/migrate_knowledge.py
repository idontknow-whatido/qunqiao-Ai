"""把知識點索引搬進資料庫（knowledge_points 表）。

執行方式：
    python scripts/migrate_knowledge.py

資料來源：data/knowledge_summary.json（由 scripts/build_knowledge.py 彙整
「課本大綱」與「K12 知識點資料集」產生）。本腳本把這份索引整批寫入 SQLite，
之後 knowledge.py 與 AI 檢索（RAG）就直接查資料庫。

可重複執行（會先清空 knowledge_points 再整批重寫，冪等）。
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import db


def main():
    db.init_db()  # 確保 knowledge_points 表已存在

    src = config.KNOWLEDGE_SUMMARY_PATH
    if not os.path.isfile(src):
        print("找不到 %s" % src)
        print("請先執行：python scripts/build_knowledge.py 產生知識點索引")
        return

    with open(src, encoding="utf-8") as fp:
        points = json.load(fp)

    n = db.bulk_load_knowledge(points)
    print("已將 %d 個知識點寫入資料庫（knowledge_points 表）" % n)

    # 簡單驗證：統計學段與來源
    tb = sum(1 for p in points if p.get("source") == "textbook")
    k12 = sum(1 for p in points if p.get("source") == "k12")
    print("其中課本知識點 %d 個、K12 知識點 %d 個" % (tb, k12))


if __name__ == "__main__":
    main()
