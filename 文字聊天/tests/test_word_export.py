"""AI 回答匯出 Word 的後端測試。"""
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock

from docx import Document
from docx.oxml.ns import qn

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
sys.path.insert(0, ROOT)

import app as flask_app  # noqa: E402
import config  # noqa: E402
from 文字聊天 import message_store, routes as chat_routes  # noqa: E402
from 圖像識別 import service as snap_service  # noqa: E402

FORMULA_REPLY = """## 答案
答案：$a_n = n^2$

## 解題步驟
1. 觀察數列 1, 4, 9, 16, 25，都是平方數。
2. 因此第 n 項可寫成 $a_n = n^2$。
3. **驗證**：$a_5 = 5^2 = 25$，符合題目。

| 項數 n | 數值 |
|---|---|
| 1 | 1 |
| 5 | 25 |
"""

TABLE_REPLY = """## 銷售資料分析

| 月份 | 銷售額（萬元） | 成本（萬元） | 毛利（萬元） |
|---|---|---|---|
| 1月 | 120.5 | 80.0 | 40.5 |
| 2月 | 98.0 | 75.5 | 22.5 |
| 3月 | 150.2 | 90.0 | 60.2 |

**結論**：3 月銷售額最高。

1. 銷售額合計為 669.5 萬元。
2. 平均每月銷售額約 133.9 萬元。
"""


def _upload(client, path, conversation_id):
    with open(path, "rb") as fh:
        return client.post(
            "/api/doc/upload",
            data={"file": (io.BytesIO(fh.read()), os.path.basename(path)),
                  "conversation_id": conversation_id},
            content_type="multipart/form-data",
        )


class WordExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_message_dir = config.CHAT_MESSAGE_DIR
        cls.old_upload_dir = config.DOC_UPLOAD_DIR
        cls.tmp = tempfile.mkdtemp(prefix="word-export-test-")
        config.CHAT_MESSAGE_DIR = os.path.join(cls.tmp, "messages")
        config.DOC_UPLOAD_DIR = os.path.join(cls.tmp, "uploads")
        cls.client = flask_app.app.test_client()

    @classmethod
    def tearDownClass(cls):
        config.CHAT_MESSAGE_DIR = cls.old_message_dir
        config.DOC_UPLOAD_DIR = cls.old_upload_dir
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _chat_with_reply(self, reply, message, conversation):
        def fake_ask(*args, **kwargs):
            return {"reply": reply, "sources": [], "used_knowledge": False,
                    "knowledge_count": 0, "used_web_search": False}
        with mock.patch.object(chat_routes.rag, "ask", fake_ask):
            return self.client.post("/api/chat", json={
                "message": message, "role": "student",
                "conversation_id": conversation, "lang": "zh-TW",
            }).get_json()

    def _download(self, message_id, conversation):
        return self.client.get(
            "/api/export/message/" + message_id,
            query_string={"conversation_id": conversation},
        )

    def test_formula_answer_export_and_no_ai_recall(self):
        reply = self._chat_with_reply(FORMULA_REPLY, "數列通項公式 1,4,9,16,25", "conv_formula_export")
        self.assertTrue(reply["ok"])
        message_id = reply["data"]["message_id"]
        self.assertTrue(message_id.startswith("msg_"))

        # 匯出時把 AI 全部關掉：仍必須成功，證明是使用已生成回答。
        with mock.patch.object(chat_routes.rag, "ask", side_effect=RuntimeError("no AI")), \
                mock.patch.object(chat_routes.ai, "chat", side_effect=RuntimeError("no AI")):
            response = self._download(message_id, "conv_formula_export")
        self.assertEqual(response.status_code, 200)
        self.assertIn("wordprocessingml", response.headers["Content-Type"])
        self.assertIn("%E6%95%B8%E5%88%97%E9%80%9A%E9%A0%85%E5%85%AC%E5%BC%8F", response.headers["Content-Disposition"])
        self.assertIn("_%E8%A7%A3%E9%A1%8C%E8%AC%9B%E8%A7%A3.docx", response.headers["Content-Disposition"])

        path = os.path.join(self.tmp, "formula.docx")
        with open(path, "wb") as fh:
            fh.write(response.data)
        doc = Document(path)
        self.assertEqual(len(doc.tables), 1)
        self.assertEqual([[c.text for c in row.cells] for row in doc.tables[0].rows],
                         [["項數 n", "數值"], ["1", "1"], ["5", "25"]])
        math = doc.element.body.findall(".//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath")
        self.assertEqual(len(math), 3)
        math_text = "".join(
            t.text or "" for t in doc.element.body.findall(
                ".//{http://schemas.openxmlformats.org/officeDocument/2006/math}t")
        )
        self.assertIn("a", math_text)
        self.assertIn("=", math_text)
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("解題步驟", text)
        self.assertIn("驗證", text)
        self.assertIn("不重新呼叫 AI", text)

        with open(os.path.join(config.CHAT_MESSAGE_DIR, message_id + ".json"), encoding="utf-8") as fh:
            stored = json.load(fh)
        self.assertEqual(stored["content"], FORMULA_REPLY)

    def test_doc_analysis_table_export(self):
        upload = _upload(self.client, os.path.join(ROOT, "文件閱讀", "tests", "fixtures", "spreadsheet.xlsx"),
                         "conv_table_export")
        body = upload.get_json()
        doc = body["data"]["doc"]
        self.assertTrue(body["ok"])
        with mock.patch.object(chat_routes.ai, "chat", return_value=TABLE_REPLY):
            reply = self.client.post("/api/chat", json={
                "message": "請用表格整理這份銷售資料，並說明結論。",
                "role": "student", "doc_id": doc["doc_id"],
                "conversation_id": "conv_table_export", "lang": "zh-TW",
            }).get_json()
        self.assertTrue(reply["ok"])
        message_id = reply["data"]["message_id"]
        response = self._download(message_id, "conv_table_export")
        self.assertEqual(response.status_code, 200)
        path = os.path.join(self.tmp, "table.docx")
        with open(path, "wb") as fh:
            fh.write(response.data)
        exported = Document(path)
        self.assertEqual(len(exported.tables), 1)
        rows = [[c.text for c in row.cells] for row in exported.tables[0].rows]
        self.assertEqual(rows[0], ["月份", "銷售額（萬元）", "成本（萬元）", "毛利（萬元）"])
        self.assertEqual(rows[2][1], "98.0")
        text = "\n".join(p.text for p in exported.paragraphs)
        self.assertIn("銷售額合計為 669.5 萬元", text)
        self.assertIn("原始檔案：spreadsheet.xlsx", text)
        self.assertIn("spreadsheet_%E6%96%87%E4%BB%B6%E5%88%86%E6%9E%90.docx",
                      response.headers["Content-Disposition"])

    def test_solve_answer_export(self):
        result = {
            "status": "answered",
            "question_text": "數列 1, 4, 9, 16, 25 的下一項是多少？",
            "answer": "$a_n = n^2$，所以第 6 項是 36。",
            "steps": ["已知條件：此數列為 1, 4, 9, 16, 25。",
                      "簡單例子：$1^2=1$、$2^2=4$、$3^2=9$。",
                      "驗證：$6^2=36$，符合規律。"],
            "used_values": "項數 n、平方數",
            "model": "test-vision", "structured": True, "vision_used": True,
        }
        with mock.patch.object(snap_service, "solve", return_value=dict(result)):
            response = self.client.post("/api/snap/solve", json={
                "upload_id": "dummy", "conversation_id": "conv_solve_export",
            })
        body = response.get_json()
        self.assertTrue(body["ok"])
        self.assertTrue(body["data"]["message_id"])
        export = self._download(body["data"]["message_id"], "conv_solve_export")
        self.assertEqual(export.status_code, 200)
        path = os.path.join(self.tmp, "solve.docx")
        with open(path, "wb") as fh:
            fh.write(export.data)
        doc = Document(path)
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("拍照解題", text)
        self.assertIn("第 6 項是 36", text)
        self.assertIn("已知條件", text)
        math = doc.element.body.findall(".//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath")
        self.assertGreaterEqual(len(math), 2)

    def test_document_analysis_result_export(self):
        upload = _upload(self.client, os.path.join(ROOT, "文件閱讀", "tests", "fixtures", "spreadsheet.xlsx"),
                         "conv_analysis_export")
        body = upload.get_json()
        analysis = body["data"]["analysis"]
        self.assertTrue(analysis.get("message_id"))
        response = self._download(analysis["message_id"], "conv_analysis_export")
        self.assertEqual(response.status_code, 200)
        path = os.path.join(self.tmp, "analysis.docx")
        with open(path, "wb") as fh:
            fh.write(response.data)
        doc = Document(path)
        text = "\n".join(p.text for p in doc.paragraphs)
        self.assertIn("文件資訊", text)
        self.assertIn("分析摘要", text)
        self.assertIn("spreadsheet.xlsx", text)
        self.assertGreaterEqual(len(doc.tables), 1)

    def test_export_ownership_and_missing(self):
        reply = self._chat_with_reply(FORMULA_REPLY, "數列", "conv_owner_export")
        message_id = reply["data"]["message_id"]
        wrong = self.client.get(
            "/api/export/message/" + message_id,
            query_string={"conversation_id": "another_conv"},
        )
        self.assertEqual(wrong.status_code, 403)
        other = flask_app.app.test_client()
        other_response = other.get(
            "/api/export/message/" + message_id,
            query_string={"conversation_id": "conv_owner_export"},
        )
        self.assertEqual(other_response.status_code, 403)
        missing = self.client.get("/api/export/message/msg_" + "0" * 32)
        self.assertEqual(missing.status_code, 404)

    def test_formula_fallback_image(self):
        reply = self._chat_with_reply(r"公式：$\frac{1}{$", "公式測試", "conv_fallback_export")
        message_id = reply["data"]["message_id"]
        response = self._download(message_id, "conv_fallback_export")
        self.assertEqual(response.status_code, 200)
        path = os.path.join(self.tmp, "fallback.docx")
        with open(path, "wb") as fh:
            fh.write(response.data)
        doc = Document(path)
        self.assertGreaterEqual(len(doc.inline_shapes), 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
