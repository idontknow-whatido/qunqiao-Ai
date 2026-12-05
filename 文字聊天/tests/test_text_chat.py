"""文字聊天套件的結構與路由測試。"""
import base64
import io
import os
import sys
import unittest
from unittest import mock

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

import app as flask_app  # noqa: E402
import seed_data  # noqa: E402
from 文字聊天 import persona, query  # noqa: E402
from 文字聊天 import function_calling, routes as chat_routes  # noqa: E402
from 文字聊天.context import chat_context_block  # noqa: E402


class TextChatPackageTests(unittest.TestCase):
    def setUp(self):
        self.client = flask_app.app.test_client()

    def test_chat_route_lives_in_package_blueprint(self):
        rules = {str(r) for r in flask_app.app.url_map.iter_rules()}
        self.assertIn("/api/chat", rules)
        self.assertEqual(flask_app.app.blueprints.get("text_chat").name, "text_chat")

    def test_chat_route_uses_packaged_function_calling(self):
        def fake_answer(*args, **kwargs):
            return {
                "reply": "套件路由回覆",
                "sources": [],
                "used_knowledge": False,
                "knowledge_count": 0,
                "used_web_search": False,
                "tool_trace": [],
            }

        with mock.patch.object(function_calling, "answer", fake_answer):
            res = self.client.post("/api/chat", json={"message": "你好", "role": "student"})
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["data"]["reply"], "套件路由回覆")

    def test_query_and_persona_are_importable(self):
        self.assertTrue(query.normalize_input("老師，請問圓的面積要怎麼算啊？"))
        self.assertTrue(persona.STUDENT_PERSONA)
        self.assertIs(seed_data.STUDENT_PERSONA, persona.STUDENT_PERSONA)

    def test_image_followup_uses_maas_vision_and_keeps_image(self):
        buf = io.BytesIO()
        Image.new("RGB", (32, 32), "red").save(buf, "PNG")
        data_url = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
        seen = {}

        def fake_chat(messages, model=None, **kwargs):
            seen["messages"] = messages
            seen["model"] = model
            return "圖片主要顏色是紅色。"

        with mock.patch.object(chat_routes.maas_vision, "configured", return_value=True), \
                mock.patch.object(chat_routes.maas_vision, "chat", fake_chat):
            res = self.client.post("/api/chat", json={
                "message": "這張圖的主要顏色是什麼？",
                "image": data_url,
                "role": "student",
                "history": [],
            })
        self.assertEqual(res.status_code, 200)
        body = res.get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["data"]["used"], "image")
        self.assertEqual(body["data"]["reply"], "圖片主要顏色是紅色。")
        system_text = seen["messages"][0]["content"]
        self.assertIn("結構化純文字", system_text)
        self.assertIn("Markdown 程式碼圍欄", system_text)
        user_msg = seen["messages"][-1]
        self.assertEqual(user_msg["content"][0]["text"], "這張圖的主要顏色是什麼？")
        self.assertEqual(user_msg["content"][1]["image_url"]["url"], data_url)

    def test_text_chat_system_prompt_requires_structured_reply(self):
        seen = {}

        def fake_answer(*args, **kwargs):
            seen["system_base"] = kwargs.get("system_base", "")
            return {
                "reply": "結構化回覆",
                "sources": [],
                "used_knowledge": False,
                "knowledge_count": 0,
                "used_web_search": False,
                "tool_trace": [],
            }

        with mock.patch.object(function_calling, "answer", fake_answer):
            res = self.client.post("/api/chat", json={"message": "解釋光合作用", "role": "student"})
        self.assertEqual(res.status_code, 200)
        self.assertIn("結構化純文字", seen["system_base"])
        self.assertIn("不要使用 Markdown 程式碼圍欄", seen["system_base"])
        self.assertIn("先用白話說明思路", seen["system_base"])

    def test_chat_context_block_moved_into_package(self):
        block, notice = chat_context_block({
            "text": "下列哪一個數是質數？",
            "options": [{"label": "A", "text": "21"}, {"label": "B", "text": "27"}],
            "source": "ocr",
        })
        self.assertIn("【學生目前確認的題目】", block)
        self.assertIn("選項：A. 21", block)
        self.assertIn("題庫未命中", block)
        self.assertEqual(notice, "qbank_miss")


if __name__ == "__main__":
    unittest.main(verbosity=2)
