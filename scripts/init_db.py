"""建立／升級均穚 AI 的資料庫。執行方式：

    python scripts/init_db.py

做四件事：
  1. 執行 schema.sql 建出六張表（已存在就跳過，可重複執行）
  2. 把舊的 problems 表資料搬進新的 questions 表（只搬一次）
  3. 把 seed_data.py 的種子題庫補進 questions（不重複）
  4. 建立示範帳號 student / teacher（密碼由 .env 的 DEMO_* 提供）

可重複執行，不會產生重複資料。
"""
import hashlib
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import db
import seed_data


def seed_questions():
    """把 seed_data.PROBLEMS 寫進 questions（委派給 seed_data.seed_if_needed）。"""
    return seed_data.seed_if_needed()


def main():
    print("資料庫位置：%s" % config.DB_PATH)

    db.init_db()
    print("[1/4] 已建立資料表（users / questions / student_answers / "
          "learning_progress / generated_materials / chat_history）")

    moved = db.migrate_from_problems()
    print("[2/4] 自舊 problems 表搬移 %d 題" % moved)

    added = seed_questions()
    print("[3/4] 自 seed_data 補充 %d 題" % added)

    fixed = db.backfill_knowledge_points()
    if fixed:
        print("      補上 %d 題的知識點（取第一個標籤）" % fixed)

    users = db.ensure_default_users()
    print("[4/4] 建立示範帳號：%s" % ("、".join(users) if users else "已存在，略過"))

    s = db.stats()
    print("\n目前資料庫狀態")
    print("  使用者 %d（學生 %d）" % (s["users"], s["students"]))
    print("  題庫   %d 題" % s["questions"])
    print("  作答   %d 筆（正確率 %.1f%%）" % (s["answers"], s["accuracy"] * 100))
    print("  教材   %d 份" % s["materials"])
    print("  對話   %d 筆" % s["chats"])
    print("\n完成。示範帳號 student / teacher；密碼由 .env 的 DEMO_STUDENT_PASSWORD／DEMO_TEACHER_PASSWORD 提供。")


if __name__ == "__main__":
    main()
