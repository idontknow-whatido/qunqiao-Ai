"""Function Calling 的工具定義與兩段式流程測試。"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from 文字聊天 import function_calling  # noqa: E402


class _FakeFunction:
    def __init__(self, name, arguments):
        self.name = name
        self.arguments = arguments


class _FakeToolCall:
    def __init__(self, call_id, name, arguments):
        self.id = call_id
        self.function = _FakeFunction(name, arguments)

    def model_dump(self):
        return {
            "id": self.id,
            "type": "function",
            "function": {"name": self.function.name, "arguments": self.function.arguments},
        }


class _FakeMessage:
    def __init__(self, content=None, tool_calls=None):
        self.content = content
        self.tool_calls = tool_calls or []


class _FakeResponse:
    def __init__(self, message):
        self.choices = [mock.Mock(message=message)]


class FunctionCallingTests(unittest.TestCase):
    def test_tools_are_defined(self):
        names = {t["function"]["name"] for t in function_calling.TOOLS}
        self.assertEqual(names, {"search_knowledge_base", "web_search"})

    def test_two_step_tool_flow_uses_local_knowledge(self):
        first = _FakeResponse(_FakeMessage(tool_calls=[
            _FakeToolCall("call_1", "search_knowledge_base", '{"query": "光合作用"}')
        ]))
        second = _FakeResponse(_FakeMessage(content="光合作用是植物把光能轉成化學能的過程。"))
        items = [{
            "type": "knowledge_point", "subject": "科學",
            "text": "【知識點】光合作用\n【說明】植物利用光能製造養分。",
        }]
        with mock.patch.object(function_calling, "_client", return_value=object()), \
                mock.patch.object(function_calling, "_create", side_effect=[first, second]), \
                mock.patch.object(function_calling.rag, "search_knowledge_base", return_value=items), \
                mock.patch("config.AI_API_KEY", "test"), \
                mock.patch("config.AI_MODEL", "test-model"), \
                mock.patch("config.AI_TOOL_MODEL", ""):
            result = function_calling.answer(
                "你是學習助手。", "什麼是光合作用？", history=[], lang="zh-TW"
            )
        self.assertNotIn("error", result)
        self.assertIn("光合作用", result["reply"])
        self.assertTrue(result["used_knowledge"])
        self.assertFalse(result["used_web_search"])
        self.assertEqual(result["knowledge_count"], 1)
        self.assertEqual(result["tool_trace"][0]["name"], "search_knowledge_base")

    def test_web_tool_is_used_when_model_chooses_it(self):
        first = _FakeResponse(_FakeMessage(tool_calls=[
            _FakeToolCall("call_2", "web_search", '{"query": "今天天氣"}')
        ]))
        second = _FakeResponse(_FakeMessage(content="以下是即時天氣資訊。"))
        web = [{"title": "天氣", "url": "https://example.test", "snippet": "晴"}]
        with mock.patch.object(function_calling, "_client", return_value=object()), \
                mock.patch.object(function_calling, "_create", side_effect=[first, second]), \
                mock.patch.object(function_calling.rag, "web_search", return_value=web), \
                mock.patch("config.AI_API_KEY", "test"), \
                mock.patch("config.AI_MODEL", "test-model"), \
                mock.patch("config.AI_TOOL_MODEL", ""):
            result = function_calling.answer("你是助手。", "今天天氣如何？", lang="zh-TW")
        self.assertNotIn("error", result)
        self.assertTrue(result["used_web_search"])
        self.assertFalse(result["used_knowledge"])
        self.assertEqual(result["sources"][0]["url"], "https://example.test")


    def test_search_modes_limit_tools(self):
        local = {t["function"]["name"] for t in function_calling.tools_for_mode("local")}
        web = {t["function"]["name"] for t in function_calling.tools_for_mode("web")}
        auto = {t["function"]["name"] for t in function_calling.tools_for_mode("auto")}
        self.assertEqual(local, {"search_knowledge_base"})
        self.assertEqual(web, {"web_search"})
        self.assertEqual(auto, {"search_knowledge_base", "web_search"})
        self.assertIn("本地知識庫", function_calling.mode_rule("local"))
        self.assertIn("聯網搜尋", function_calling.mode_rule("web"))

    def test_local_mode_passes_only_knowledge_tool_to_model(self):
        response = _FakeResponse(_FakeMessage(content="本地沒有資料。"))
        seen = {}
        def fake_create(client, messages, model, temperature, max_tokens, tools=None):
            seen["tools"] = [t["function"]["name"] for t in (tools or [])]
            return response
        with mock.patch.object(function_calling, "_client", return_value=object()),                 mock.patch.object(function_calling, "_create", side_effect=fake_create),                 mock.patch("config.AI_API_KEY", "test"),                 mock.patch("config.AI_MODEL", "test-model"),                 mock.patch("config.AI_TOOL_MODEL", ""):
            result = function_calling.answer("你是助手。", "今天天氣", search_mode="local", lang="zh-TW")
        self.assertNotIn("error", result)
        self.assertEqual(seen["tools"], ["search_knowledge_base"])
        self.assertEqual(result["search_mode"], "local")

    def test_no_tool_call_returns_text(self):
        response = _FakeResponse(_FakeMessage(content="這是一般性回答。"))
        with mock.patch.object(function_calling, "_client", return_value=object()), \
                mock.patch.object(function_calling, "_create", return_value=response), \
                mock.patch("config.AI_API_KEY", "test"), \
                mock.patch("config.AI_MODEL", "test-model"), \
                mock.patch("config.AI_TOOL_MODEL", ""):
            result = function_calling.answer("你是助手。", "你好", lang="zh-TW")
        self.assertEqual(result["reply"], "這是一般性回答。")
        self.assertEqual(result["tool_trace"], [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
