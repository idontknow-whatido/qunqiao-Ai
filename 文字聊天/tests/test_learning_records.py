"""學生端 AI 學習記錄的資料層、聊天 hook 與 API 測試。"""
import os
import sqlite3
import sys
import unittest
import uuid
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

import app as flask_app  # noqa: E402
import config  # noqa: E402
import db  # noqa: E402
from flask import session  # noqa: E402
from 文字聊天 import routes as chat_routes  # noqa: E402


class LearningRecordTests(unittest.TestCase):
    def setUp(self):
        db.init_db()
        self.username = "test_learning_" + uuid.uuid4().hex[:10]
        self.uid = db.create_user(
            self.username, db.hash_password("test1234"),
            role="student", display_name="Test Learner",
        )
        self.client = flask_app.app.test_client()

    def tearDown(self):
        conn = sqlite3.connect(config.DB_PATH)
        conn.execute("DELETE FROM ai_learning_records WHERE user_id=?", (self.uid,))
        conn.execute("DELETE FROM users WHERE id=?", (self.uid,))
        conn.commit()
        conn.close()

    def test_db_roundtrip_and_stats(self):
        rid = db.save_ai_record(
            self.uid, "sess-1", "chat", "Why is the sky blue?",
            "Sunlight scatters in the atmosphere.", "knowledge_base", "msg_test", "en",
        )
        self.assertIsNotNone(rid)
        rows = db.list_ai_records(self.uid, limit=10)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["question"], "Why is the sky blue?")
        self.assertEqual(db.count_ai_records(self.uid, kind="chat"), 1)
        stats = db.ai_learning_stats(self.uid)
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["active_days"], 1)
        self.assertEqual(stats["by_kind"][0]["kind"], "chat")

    def test_chat_helper_writes_for_student_session(self):
        with flask_app.app.test_request_context("/api/chat"):
            session["user_id"] = self.uid
            session["role"] = "student"
            chat_routes._record_learning(
                {"conversation_id": "conversation-001"},
                "student", "document", "Explain this PDF page.",
                "The page explains water expansion.", "document", "msg_doc", "en",
            )
        rows = db.list_ai_records(self.uid, limit=5)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["kind"], "document")
        self.assertEqual(rows[0]["session_id"], "conversation-001")

    def test_api_returns_only_current_student(self):
        db.save_ai_record(
            self.uid, "sess-1", "photo", "Solve 3/4 + 1/4.",
            "The answer is 1.", "vision", "", "en",
        )
        with mock.patch.object(flask_app, "resolve_user_id", return_value=self.uid):
            res = self.client.get("/api/learning-records?limit=5&kind=photo")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()["data"]
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["records"][0]["kind"], "photo")
        self.assertEqual(data["stats"]["total"], 1)

    def test_api_rejects_other_user_id_parameter(self):
        # 學習記錄 API 不接受 ?user_id=，只使用目前 session／示範學生；
        # 這裡用 patch 確認即使帶參數，view 仍使用 resolve_user_id 的結果。
        db.save_ai_record(
            self.uid, "sess-1", "chat", "Private question", "Private answer", "knowledge_base", "", "en",
        )
        with mock.patch.object(flask_app, "resolve_user_id", return_value=999999):
            res = self.client.get("/api/learning-records?user_id=%d" % self.uid)
        data = res.get_json()["data"]
        self.assertEqual(data["total"], 0)
        self.assertFalse(data["has_more"])


if __name__ == "__main__":
    unittest.main()
