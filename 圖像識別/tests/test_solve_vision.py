"""拍照解題（華為雲 MaaS 視覺模型）後端測試。

這些測試不需要真實 MaaS 憑證：
  - 以假的 HTTP 回應檢查送出的 payload 確實包含「各自的原圖」、模型、Bearer 金鑰
    與繁體中文／先答案後步驟／選題／補拍等指令；
  - 以假的 vision.solve 檢查 Flask 端點把上傳的原圖 bytes 傳給服務層；
  - 未設定憑證、HTTP 失敗時必須明確報錯，不能回傳假答案。

真實 MaaS 模型調用仍需要你的 MAAS_BASE_URL／MAAS_API_KEY／MAAS_VISION_MODEL。

執行：
    python -m unittest 圖像識別.tests.test_solve_vision -v
"""
import base64
import io
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

import config  # noqa: E402
from 圖像識別 import vision  # noqa: E402
from 圖像識別 import service  # noqa: E402

import app as flask_app  # noqa: E402


def make_png(color=(255, 255, 255), size=(96, 72)):
    img = Image.new("RGB", size, color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def data_url(raw, mime="image/png"):
    return "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))


class FakeResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


def chat_response(content):
    return {
        "choices": [
            {"message": {"role": "assistant", "content": content}}
        ]
    }


class VisionClientTests(unittest.TestCase):
    def setUp(self):
        self._saved = (
            config.MAAS_BASE_URL, config.MAAS_API_PATH, config.MAAS_API_KEY,
            config.MAAS_VISION_MODEL, config.MAAS_TIMEOUT,
        )
        config.MAAS_BASE_URL = "https://maas.example.test"
        config.MAAS_API_PATH = "/v1/chat/completions"
        config.MAAS_API_KEY = "test-maas-key"
        config.MAAS_VISION_MODEL = "test-vision-model"
        config.MAAS_TIMEOUT = 5

    def tearDown(self):
        (config.MAAS_BASE_URL, config.MAAS_API_PATH, config.MAAS_API_KEY,
         config.MAAS_VISION_MODEL, config.MAAS_TIMEOUT) = self._saved

    def _patch_post(self, payload_or_factory):
        calls = []

        def fake_post(url, **kwargs):
            request_payload = kwargs.get("json")
            calls.append({
                "url": url, "json": request_payload,
                "headers": kwargs.get("headers"), "timeout": kwargs.get("timeout"),
            })
            if callable(payload_or_factory):
                content = payload_or_factory(request_payload)
            else:
                content = json.dumps(payload_or_factory, ensure_ascii=False)
            return FakeResponse(200, chat_response(content))

        patcher = mock.patch.object(vision.requests, "post", fake_post)
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls

    def test_endpoint_joining_accepts_root_v1_or_full_url(self):
        cases = [
            ("https://maas.example.test", "/v1/chat/completions",
             "https://maas.example.test/v1/chat/completions"),
            ("https://maas.example.test/", "/v1/chat/completions",
             "https://maas.example.test/v1/chat/completions"),
            ("https://maas.example.test/v1", "/v1/chat/completions",
             "https://maas.example.test/v1/chat/completions"),
            ("https://maas.example.test/v1/chat/completions", "/v1/chat/completions",
             "https://maas.example.test/v1/chat/completions"),
        ]
        for base, path, expected in cases:
            config.MAAS_BASE_URL = base
            config.MAAS_API_PATH = path
            self.assertEqual(vision.endpoint(), expected, base)

    def test_payload_carries_original_image_and_required_prompt(self):
        raw = make_png((240, 10, 10))
        expected_data_url = data_url(raw)
        calls = self._patch_post({
            "status": "answered",
            "question_count": 1,
            "question_text": "What is 2x + 3 = 11?",
            "answer": "x = 4",
            "selected_option": "",
            "steps": ["Subtract 3 from both sides: 2x = 8.", "Divide by 2: x = 4."],
            "used_values": "2x + 3 = 11",
            "missing_info": "",
            "message": "",
        })

        result = vision.solve(raw, "image/png", question_index=1)

        self.assertEqual(len(calls), 1)
        call = calls[0]
        self.assertEqual(call["url"], "https://maas.example.test/v1/chat/completions")
        self.assertEqual(call["headers"]["Authorization"], "Bearer test-maas-key")
        self.assertEqual(call["headers"]["Content-Type"], "application/json")
        payload = call["json"]
        self.assertEqual(payload["model"], "test-vision-model")
        self.assertFalse(payload["stream"])

        user_parts = payload["messages"][1]["content"]
        prompt_text = user_parts[0]["text"]
        image_url = user_parts[1]["image_url"]["url"]
        self.assertEqual(image_url, expected_data_url)
        self.assertEqual(base64.b64decode(image_url.split(",", 1)[1]), raw)
        system_text = payload["messages"][0]["content"]
        self.assertIn("繁體中文", system_text)
        self.assertIn("先給出明確答案", system_text)
        self.assertIn("解題步驟", system_text)
        self.assertLess(system_text.index("先給出明確答案"),
                        system_text.index("再列出簡明解題步驟"),
                        "prompt 必須先答案、後步驟")
        self.assertIn("選擇題", system_text)
        self.assertIn("選項", system_text)
        self.assertIn("圖表題", system_text)
        self.assertIn("座標", system_text)
        self.assertIn("刻度", system_text)
        self.assertIn("圖形標記", system_text)
        # 教學式解題：已知條件 → 簡單例子／線索 → 公式原因 → 每步一重點 → 驗證
        self.assertIn("已知條件", system_text)
        self.assertIn("簡單例子", system_text)
        self.assertIn("至少三個", system_text)
        self.assertIn("線索", system_text)
        self.assertIn("為什麼要這樣做", system_text)
        self.assertIn("每一步只講一個重點", system_text)
        self.assertIn("驗證", system_text)
        self.assertIn("補拍", prompt_text)
        self.assertIn("missing_info", prompt_text)
        self.assertIn("第 1 題", prompt_text)
        self.assertIn("need_selection", prompt_text)
        self.assertEqual(result["answer"], "x = 4")
        self.assertEqual(result["steps"][0], "Subtract 3 from both sides: 2x = 8.")
        self.assertTrue(result["vision_used"])
        self.assertTrue(result["structured"])

    def test_two_photos_send_their_own_image_and_get_different_answers(self):
        raw_a = make_png((10, 200, 10))
        raw_b = make_png((10, 10, 200))

        def answer_for(payload):
            url = payload["messages"][1]["content"][1]["image_url"]["url"]
            image = base64.b64decode(url.split(",", 1)[1])
            value = "17" if image == raw_a else "23"
            return json.dumps({
                "status": "answered",
                "question_count": 1,
                "answer": value,
                "steps": ["Read the chart: %s." % value],
                "used_values": "chart value %s" % value,
            }, ensure_ascii=False)

        calls = self._patch_post(answer_for)

        first = vision.solve(raw_a, "image/png")
        second = vision.solve(raw_b, "image/png")

        self.assertEqual(first["answer"], "17")
        self.assertEqual(second["answer"], "23")
        self.assertEqual(len(calls), 2)
        for call, raw in zip(calls, (raw_a, raw_b)):
            sent = call["json"]["messages"][1]["content"][1]["image_url"]["url"]
            self.assertEqual(base64.b64decode(sent.split(",", 1)[1]), raw)

    def test_multiple_questions_returns_selection_payload(self):
        raw = make_png()
        self._patch_post({
            "status": "need_selection",
            "question_count": 2,
            "question_summaries": ["第1題：求 x。", "第2題：求 y。"],
            "message": "請先選擇題目。",
        })

        result = vision.solve(raw, "image/png")
        self.assertEqual(result["status"], "need_selection")
        self.assertEqual(len(result["question_summaries"]), 2)

    def test_blurry_photo_reports_missing_information(self):
        raw = make_png()
        self._patch_post({
            "status": "need_retake",
            "question_count": 1,
            "missing_info": "圖片左下角的二次函數頂點座標被裁切，請補拍完整座標平面。",
            "message": "關鍵座標看不清楚。",
        })

        result = vision.solve(raw, "image/png")
        self.assertEqual(result["status"], "need_retake")
        self.assertIn("頂點座標", result["missing_info"])

    def test_chinese_status_values_are_normalized(self):
        raw = make_png()
        self._patch_post({
            "status": "需要選題",
            "question_count": 2,
            "question_summaries": ["第一題", "第二題"],
        })
        result = vision.solve(raw, "image/png")
        self.assertEqual(result["status"], "need_selection")
        self.assertEqual(len(result["question_summaries"]), 2)

    def test_step_numbering_is_removed_but_decimal_values_are_kept(self):
        raw = make_png()
        self._patch_post({
            "status": "answered",
            "answer": "6",
            "steps": ["1. 先乘 2.5 倍。", "2) 再四捨五入。", "2.5 本身不是序號。"],
        })

        result = vision.solve(raw, "image/png")
        self.assertEqual(result["steps"][0], "先乘 2.5 倍。")
        self.assertEqual(result["steps"][1], "再四捨五入。")
        self.assertEqual(result["steps"][2], "2.5 本身不是序號。")

    def test_unstructured_reply_is_labelled_raw_not_faked_as_answer(self):
        raw = make_png()
        self._patch_post("這張圖的答案是 42，步驟如下：…")

        result = vision.solve(raw, "image/png")
        self.assertEqual(result["status"], "raw")
        self.assertEqual(result["answer"], "")
        self.assertIn("42", result["raw_text"])
        self.assertTrue(result["vision_used"])

    def test_http_auth_error_is_explicit(self):
        raw = make_png()

        def fake_post(*args, **kwargs):
            return FakeResponse(401, None, "unauthorized")

        with mock.patch.object(vision.requests, "post", fake_post):
            with self.assertRaises(vision.VisionError) as ctx:
                vision.solve(raw, "image/png")
        self.assertEqual(ctx.exception.code, "vision_auth_failed")
        self.assertEqual(ctx.exception.http_status, 502)

    def test_timeout_is_explicit(self):
        raw = make_png()

        def fake_post(*args, **kwargs):
            import requests
            raise requests.exceptions.Timeout()

        with mock.patch.object(vision.requests, "post", fake_post):
            with self.assertRaises(vision.VisionError) as ctx:
                vision.solve(raw, "image/png")
        self.assertEqual(ctx.exception.code, "vision_timeout")

    def test_not_configured_does_not_call_http(self):
        config.MAAS_API_KEY = ""
        raw = make_png()
        with mock.patch.object(vision.requests, "post", side_effect=AssertionError("must not call")):
            with self.assertRaises(vision.VisionNotConfigured):
                vision.solve(raw, "image/png")


class LiveHttpTests(unittest.TestCase):
    """用本機 HTTP 伺服器跑真正的 requests.post，確認端點拼接與 JSON 編碼。"""

    def setUp(self):
        self._saved = (
            config.MAAS_BASE_URL, config.MAAS_API_PATH, config.MAAS_API_KEY,
            config.MAAS_VISION_MODEL, config.MAAS_TIMEOUT,
        )
        self.captured = {}

        captured = self.captured

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                captured["path"] = self.path
                captured["auth"] = self.headers.get("Authorization")
                captured["payload"] = json.loads(body.decode("utf-8"))
                content = json.dumps({
                    "status": "answered",
                    "answer": "選 C",
                    "selected_option": "C",
                    "steps": ["由圖表讀出 C 的數值。"],
                    "used_values": "y 軸刻度 0、5、10",
                }, ensure_ascii=False)
                response = json.dumps({
                    "choices": [{"message": {"role": "assistant", "content": content}}]
                }, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(response)))
                self.end_headers()
                self.wfile.write(response)

            def log_message(self, fmt, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        config.MAAS_BASE_URL = "http://127.0.0.1:%d" % self.server.server_address[1]
        config.MAAS_API_PATH = "/v1/chat/completions"
        config.MAAS_API_KEY = "live-test-key"
        config.MAAS_VISION_MODEL = "live-test-vision-model"
        config.MAAS_TIMEOUT = 5

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        (config.MAAS_BASE_URL, config.MAAS_API_PATH, config.MAAS_API_KEY,
         config.MAAS_VISION_MODEL, config.MAAS_TIMEOUT) = self._saved

    def test_real_http_round_trip(self):
        raw = make_png((90, 120, 30))
        result = vision.solve(raw, "image/png", question_index=3)

        self.assertEqual(self.captured["path"], "/v1/chat/completions")
        self.assertEqual(self.captured["auth"], "Bearer live-test-key")
        payload = self.captured["payload"]
        self.assertEqual(payload["model"], "live-test-vision-model")
        user_parts = payload["messages"][1]["content"]
        self.assertEqual(
            user_parts[1]["image_url"]["url"],
            data_url(raw),
        )
        self.assertIn("第 3 題", user_parts[0]["text"])
        self.assertEqual(result["answer"], "選 C")
        self.assertEqual(result["selected_option"], "C")
        self.assertEqual(result["used_values"], "y 軸刻度 0、5、10")


class FlaskSolveEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = flask_app.app.test_client()
        self._saved = (
            config.MAAS_BASE_URL, config.MAAS_API_PATH, config.MAAS_API_KEY,
            config.MAAS_VISION_MODEL,
        )
        self._uploads = []

    def tearDown(self):
        (config.MAAS_BASE_URL, config.MAAS_API_PATH, config.MAAS_API_KEY,
         config.MAAS_VISION_MODEL) = self._saved
        for uid in self._uploads:
            self.client.post("/api/snap/upload/delete", json={"upload_id": uid})

    def _upload(self, raw=None):
        raw = raw or make_png()
        res = self.client.post("/api/snap/upload", json={"image": data_url(raw)})
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        uid = res.get_json()["data"]["upload_id"]
        self._uploads.append(uid)
        return uid, raw

    def test_student_page_exposes_solve_ui(self):
        html = self.client.get("/student").get_data(as_text=True)
        for element_id in ("snap-solve", "snap-solve-result", "snap-view-text",
                           "snap-tools", "snap-retry-solve", "snap-solve-error"):
            self.assertIn('id="%s"' % element_id, html)

    def test_solve_not_configured_is_explicit(self):
        config.MAAS_BASE_URL = ""
        config.MAAS_API_KEY = ""
        config.MAAS_VISION_MODEL = ""
        uid, _raw = self._upload()
        res = self.client.post("/api/snap/solve", json={"upload_id": uid})
        self.assertEqual(res.status_code, 503)
        body = res.get_json()
        self.assertFalse(body["ok"])
        self.assertEqual(body["code"], "vision_not_configured")
        self.assertNotIn("answer", body)

    def test_solve_passes_uploaded_original_bytes_and_question_index(self):
        uid, raw = self._upload()
        seen = []

        def fake_solve(image_bytes, mime, question_index=None, question_hint=None, ocr_text=None):
            seen.append({
                "bytes": image_bytes, "mime": mime,
                "question_index": question_index, "ocr_text": ocr_text,
            })
            return {
                "status": "answered", "answer": "x = 4",
                "steps": ["2x = 8", "x = 4"], "vision_used": True,
            }

        with mock.patch.object(service.vision, "solve", fake_solve):
            res = self.client.post("/api/snap/solve", json={"upload_id": uid})
            self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
            self.assertEqual(res.get_json()["data"]["answer"], "x = 4")

            res2 = self.client.post("/api/snap/solve", json={
                "upload_id": uid, "question_index": 2,
            })
            self.assertEqual(res2.status_code, 200, res2.get_data(as_text=True))

        self.assertEqual(seen[0]["bytes"], raw)
        self.assertEqual(seen[0]["mime"], "image/png")
        self.assertIsNone(seen[0]["question_index"])
        self.assertEqual(seen[1]["question_index"], 2)

    def test_solve_accepts_data_url_directly(self):
        raw = make_png((1, 2, 3))
        seen = {}

        def fake_solve(image_bytes, mime, **kwargs):
            seen["bytes"] = image_bytes
            seen["mime"] = mime
            return {"status": "answered", "answer": "ok", "steps": ["one"]}

        with mock.patch.object(service.vision, "solve", fake_solve):
            res = self.client.post("/api/snap/solve", json={"image": data_url(raw)})
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        self.assertEqual(seen["bytes"], raw)
        self.assertEqual(seen["mime"], "image/png")

    def test_invalid_question_index_is_rejected(self):
        uid, _raw = self._upload()
        with mock.patch.object(service.vision, "solve", side_effect=AssertionError("must not call")):
            res = self.client.post("/api/snap/solve", json={"upload_id": uid, "question_index": 0})
        self.assertEqual(res.status_code, 400)
        self.assertEqual(res.get_json()["code"], "invalid_question_index")

    def test_expired_upload_is_rejected(self):
        res = self.client.post("/api/snap/solve", json={"upload_id": "0" * 32})
        self.assertEqual(res.status_code, 404)
        self.assertEqual(res.get_json()["code"], "upload_not_found")

    def test_non_string_inputs_return_json_4xx_not_html_500(self):
        cases = [
            ("/api/snap/solve", {"upload_id": 123}, 404, "upload_not_found"),
            ("/api/snap/solve", {"image": 123}, 400, "invalid_image"),
            ("/api/snap/upload", {"image": 123}, 400, "empty_image"),
            ("/api/snap/search", {"question": 123}, 400, "empty_query"),
        ]
        for path, payload, status, code in cases:
            res = self.client.post(path, json=payload)
            self.assertEqual(res.status_code, status, "%s %s" % (path, payload))
            self.assertEqual(res.content_type, "application/json", path)
            self.assertEqual(res.get_json()["code"], code, path)

        res = self.client.post("/api/snap/upload/delete", json={"upload_id": 7})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json()["ok"])

    def test_vision_failure_does_not_return_a_fake_answer(self):
        uid, _raw = self._upload()

        def fail(*args, **kwargs):
            raise vision.VisionError("vision_unreachable", "cannot reach MaaS", 502)

        with mock.patch.object(service.vision, "solve", fail):
            res = self.client.post("/api/snap/solve", json={"upload_id": uid})
        self.assertEqual(res.status_code, 502)
        body = res.get_json()
        self.assertFalse(body["ok"])
        self.assertEqual(body["code"], "vision_unreachable")
        self.assertNotIn("answer", body)

    def test_existing_text_chat_route_still_works(self):
        def fake_ask(*args, **kwargs):
            return {
                "reply": "這是原有的文字聊天回覆。",
                "sources": [], "used_knowledge": False, "knowledge_count": 0,
                "used_web_search": False,
            }

        with mock.patch.object(flask_app.rag, "ask", fake_ask):
            res = self.client.post("/api/chat", json={"message": "你好", "role": "student"})
        self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
        self.assertEqual(res.get_json()["data"]["reply"], "這是原有的文字聊天回覆。")

    def test_question_bank_search_still_works(self):
        import uuid
        import db
        from 圖像識別 import matcher
        marker = uuid.uuid4().hex[:8]
        question = "拍照解題回歸測試 %s：3x + 2 = 14，求 x。" % marker
        qid = db.add_question(
            subject="數學",
            question=question,
            answer="x = 4",
            explanation="兩邊減 2，再除以 3。",
            knowledge_point="一元一次方程",
        )
        try:
            matcher.invalidate()
            res = self.client.post("/api/snap/search", json={"question": question})
            self.assertEqual(res.status_code, 200, res.get_data(as_text=True))
            data = res.get_json()["data"]
            self.assertEqual(data["status"], "found")
            self.assertEqual(data["original"]["answer"], "x = 4")
        finally:
            db.delete_question(qid)
            matcher.invalidate()


if __name__ == "__main__":
    unittest.main(verbosity=2)
