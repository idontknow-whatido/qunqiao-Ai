"""文件閱讀後端測試：模型、P05 標註、DOCX/PPTX/XLSX、對話與權限。"""
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(BASE))
FIXTURES = os.path.join(BASE, "fixtures")
P05 = os.path.join(ROOT, "文件閱讀", "data", "real_chinese_papers", "test", "P05")
sys.path.insert(0, ROOT)

import app as flask_app  # noqa: E402
import config  # noqa: E402
from 文件閱讀 import classify, evaluate_annotations, extract, paper  # noqa: E402
from 文件閱讀 import spreadsheet  # noqa: E402
from 文字聊天 import routes as chat_routes  # noqa: E402


def upload(client, path, conversation_id):
    with open(path, "rb") as fh:
        return client.post(
            "/api/doc/upload",
            data={"file": (io.BytesIO(fh.read()), os.path.basename(path)),
                  "conversation_id": conversation_id},
            content_type="multipart/form-data",
        )


class DocReadingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._old_upload_dir = config.DOC_UPLOAD_DIR
        cls.tmp = tempfile.mkdtemp(prefix="docreading-test-")
        config.DOC_UPLOAD_DIR = cls.tmp
        cls.client = flask_app.app.test_client()

    @classmethod
    def tearDownClass(cls):
        config.DOC_UPLOAD_DIR = cls._old_upload_dir
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_model_metrics_and_pipeline(self):
        metrics = classify.read_metrics()
        self.assertTrue(metrics)
        self.assertEqual(metrics["splits"]["train"]["samples"], 31)
        self.assertEqual(metrics["splits"]["validation"]["samples"], 10)
        self.assertEqual(metrics["splits"]["test"]["samples"], 9)
        self.assertIn("研究限制", metrics["test_report"]["missing_classes"])
        self.assertEqual(metrics["selected"]["analyzer"], "char_wb")
        model = classify.load_model()
        self.assertIsNotNone(model)
        label, confidence, scores = classify.predict(
            "结果表明，检验期纳什效率系数为0.78，较传统方法提高0.15。", "results")
        self.assertTrue(label)
        self.assertGreater(confidence, 0)
        self.assertTrue(scores)

    def test_p05_upload_annotated_pdf_and_page(self):
        response = upload(self.client, os.path.join(P05, "original.pdf"), "conv_p05_unit")
        self.assertEqual(response.status_code, 200)
        body = response.get_json()
        self.assertTrue(body["ok"])
        doc = body["data"]["doc"]
        analysis = body["data"]["analysis"]
        self.assertEqual(doc["status"], "ready")
        self.assertEqual(doc["mode"], "paper")
        self.assertTrue(doc["downloads"]["pdf"])
        self.assertEqual(analysis["stats"]["figures"], 3)
        self.assertIn("研究目的", analysis["label_counts"])
        self.assertIn("研究方法", analysis["label_counts"])
        self.assertIn("主要發現", analysis["label_counts"])
        self.assertIn("摘要", analysis["label_counts"])
        self.assertIn("圖說", analysis["label_counts"])
        self.assertTrue(any(s["kind"] == "abstract" for s in analysis["sections"]))
        figures = [f for f in analysis["figures"] if f["kind"] == "figure"]
        self.assertEqual(len(figures), 3)
        for fig in figures:
            self.assertTrue(fig["paired"])
            self.assertEqual(len(fig["bbox"]), 4)
            self.assertGreater(fig["bbox"][3], fig["bbox"][1])

        page = self.client.get(
            "/api/doc/%s/page/2.png" % doc["doc_id"],
            query_string={"conversation_id": "conv_p05_unit"})
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.mimetype, "image/png")
        self.assertGreater(len(page.data), 1000)

        download = self.client.get(
            "/api/doc/%s/download/pdf" % doc["doc_id"],
            query_string={"conversation_id": "conv_p05_unit"})
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.mimetype, "application/pdf")
        self.assertIn("%E5%B7%B2%E6%A8%99%E8%A8%BB", download.headers["Content-Disposition"])
        import pymupdf as fitz
        pdf = fitz.open(stream=download.data, filetype="pdf")
        try:
            self.assertEqual(pdf.page_count, 7)
            count = 0
            squares = 0
            contents = []
            for page in pdf:
                for annot in page.annots() or []:
                    count += 1
                    contents.append((annot.info or {}).get("content", ""))
                    if annot.type[0] == 4:
                        squares += 1
            self.assertGreater(count, 20)
            joined = " ".join(contents)
            self.assertIn("摘要", joined)
            self.assertIn("主要發現", joined)
            self.assertIn("圖說", joined)
            self.assertGreaterEqual(squares, 3)
        finally:
            pdf.close()

    def test_p05_ground_truth_position_coverage(self):
        ground = json.load(open(os.path.join(P05, "annotations.json"), encoding="utf-8"))
        extracted = extract.extract_pdf(os.path.join(P05, "original.pdf"))
        analysis = paper.analyze(extracted)
        units = analysis["units"]
        label_ok = 0
        pos_05 = 0
        for gt in ground:
            candidates = []
            for unit in units:
                score = evaluate_annotations.text_score(gt.get("text"), unit.get("text"))
                if score >= 0.35:
                    candidates.append((score, unit))
            candidates.sort(key=lambda x: -x[0])
            best = candidates[0][1] if candidates else None
            if best and gt.get("label") in (best.get("labels") or []):
                label_ok += 1
            same = [u for s, u in candidates if s >= 0.35] or ([best] if best else [])
            if evaluate_annotations.best_position(gt, same) >= 0.5:
                pos_05 += 1
        self.assertGreaterEqual(label_ok, 14, "label matches")
        self.assertGreaterEqual(pos_05, 13, "position IoU matches")

    def test_docx_upload_preserves_tables_formula_image(self):
        response = upload(self.client, os.path.join(FIXTURES, "paper_with_formula.docx"), "conv_docx_unit")
        body = response.get_json()
        self.assertTrue(body["ok"])
        doc = body["data"]["doc"]
        analysis = body["data"]["analysis"]
        self.assertEqual(doc["status"], "ready")
        self.assertEqual(doc["mode"], "paper")
        self.assertTrue(doc["downloads"]["docx"])
        self.assertIn("研究限制", analysis["label_counts"])
        download = self.client.get(
            "/api/doc/%s/download/docx" % doc["doc_id"],
            query_string={"conversation_id": "conv_docx_unit"})
        self.assertEqual(download.status_code, 200)
        out = os.path.join(self.tmp, "checked.docx")
        with open(out, "wb") as fh:
            fh.write(download.data)
        from docx import Document
        reopened = Document(out)
        self.assertEqual(len(reopened.tables), 1)
        self.assertEqual(len(reopened.inline_shapes), 1)
        self.assertEqual(
            len(reopened.element.body.findall(
                ".//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath")), 1)
        shades = reopened.element.body.findall(
            ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}shd")
        self.assertGreaterEqual(len(shades), 5)
        texts = "\n".join(p.text for p in reopened.paragraphs)
        self.assertIn("研究限制", texts)
        self.assertIn("水量平衡公式", texts)

    def test_pptx_and_xlsx_modes(self):
        pptx = upload(self.client, os.path.join(FIXTURES, "slides.pptx"), "conv_pptx_unit")
        body = pptx.get_json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["data"]["doc"]["mode"], "slides")
        self.assertGreaterEqual(body["data"]["analysis"]["stats"]["slides"], 3)
        self.assertGreaterEqual(body["data"]["analysis"]["stats"]["formulas"], 1)
        self.assertGreaterEqual(body["data"]["analysis"]["stats"]["examples"], 1)
        ppt_doc = body["data"]["doc"]
        with mock.patch.object(chat_routes.ai, "chat", lambda messages, **kw: "投影片第2張在講線性迴歸。"):
            slide_reply = self.client.post("/api/chat", json={
                "message": "第2張投影片的公式是什麼？",
                "role": "student",
                "doc_id": ppt_doc["doc_id"],
                "conversation_id": "conv_pptx_unit",
                "lang": "zh-TW",
            }).get_json()
        self.assertTrue(any(c.get("slide") == 2 for c in slide_reply["data"]["doc_citations"]))

        xlsx = upload(self.client, os.path.join(FIXTURES, "spreadsheet.xlsx"), "conv_xlsx_unit")
        body = xlsx.get_json()
        self.assertTrue(body["ok"])
        doc = body["data"]["doc"]
        self.assertEqual(doc["mode"], "spreadsheet")
        self.assertEqual(body["data"]["analysis"]["stats"]["sheets"], 2)
        reply = self.client.post("/api/chat", json={
            "message": "銷售額的總和是多少",
            "role": "student",
            "doc_id": doc["doc_id"],
            "conversation_id": "conv_xlsx_unit",
        }).get_json()
        self.assertTrue(reply["ok"])
        self.assertIn("669.5", reply["data"]["reply"])
        self.assertEqual(reply["data"]["used"], "document")
        self.assertTrue(reply["data"]["doc_citations"])
        preview = body["data"]["analysis"]["sheets"][0]["preview_rows"]
        self.assertEqual(preview[-1]["cells"][1], "669.5")

    def test_cross_page_sentence_highlight(self):
        import pymupdf as fitz
        from 文件閱讀 import annotate_pdf
        src = os.path.join(self.tmp, "cross-page.pdf")
        doc = fitz.open()
        page1 = doc.new_page()
        page1.insert_text((72, 700), "This sentence begins on page one and continues", fontsize=12)
        page2 = doc.new_page()
        page2.insert_text((72, 100), "on page two, then ends here.", fontsize=12)
        doc.save(src)
        doc.close()

        extracted = extract.extract_pdf(src)
        analysis = paper.analyze(extracted)
        units = analysis["units"]
        self.assertTrue(units)
        cross = units[0]
        self.assertIn(cross["text"], "This sentence begins on page one and continues on page two, then ends here.")
        self.assertEqual(sorted(cross["location"]["rect_pages"]), [1, 2])

        # 指定一個顏色標籤，確認跨頁矩形分別寫到兩頁。
        cross["label"] = "研究方法"
        cross["labels"] = ["研究方法"]
        out = os.path.join(self.tmp, "cross-page-annotated.pdf")
        annotate_pdf.annotate(src, out, analysis)
        annotated = fitz.open(out)
        try:
            counts = [len(list(page.annots() or [])) for page in annotated]
            self.assertGreaterEqual(counts[0], 1)
            self.assertGreaterEqual(counts[1], 1)
        finally:
            annotated.close()

    def test_classifier_distinguishes_own_limitation_and_review(self):
        own = classify.classify(
            "本文方法仍存在研究限制：模型對訓練期資料品質較敏感，且未考慮融雪與地下水補給。",
            "discussion",
        )
        self.assertEqual(own["label"], "研究限制")
        other = classify.classify(
            "已有研究表明，传统统计方法在资料稀缺地区存在明显局限。",
            "intro",
        )
        self.assertEqual(other["label"], "其他")
        abstract_finding = classify.classify(
            "结果表明，檢驗期納什效率係數達到 0.78，較傳統方法提高 0.15。",
            "abstract",
        )
        self.assertIn("摘要", abstract_finding["labels"])
        self.assertIn("主要發現", abstract_finding["labels"])

    def test_excel_rank_across_sheets(self):
        extracted = extract.extract_xlsx(os.path.join(FIXTURES, "spreadsheet.xlsx"))
        analysis = spreadsheet.analyze(extracted)
        result = spreadsheet.answer_query(analysis, "小明的數學排名")
        self.assertIn("第 2 名", result["direct_reply"])
        self.assertEqual(result["citations"][0]["sheet"], "成績")

    def test_document_is_bound_to_session_and_conversation(self):
        response = upload(self.client, os.path.join(P05, "original.pdf"), "conv_owner_unit")
        doc_id = response.get_json()["data"]["doc"]["doc_id"]
        wrong_conv = self.client.get(
            "/api/doc/%s" % doc_id, query_string={"conversation_id": "another_conv"})
        self.assertEqual(wrong_conv.status_code, 403)
        other = flask_app.app.test_client()
        other_session = other.get(
            "/api/doc/%s" % doc_id, query_string={"conversation_id": "conv_owner_unit"})
        self.assertEqual(other_session.status_code, 403)

    def test_chat_uses_document_context_and_citations(self):
        response = upload(self.client, os.path.join(P05, "original.pdf"), "conv_chat_unit")
        doc_id = response.get_json()["data"]["doc"]["doc_id"]
        seen = {}

        def fake_chat(messages, **kwargs):
            seen["system"] = messages[0]["content"]
            seen["messages"] = messages
            return "這篇論文的主要發現是預報方案達到甲級。\n位置：PDF 第5頁。"

        with mock.patch.object(chat_routes.ai, "chat", fake_chat):
            reply = self.client.post("/api/chat", json={
                "message": "這篇論文的主要發現是什麼？",
                "role": "student",
                "doc_id": doc_id,
                "conversation_id": "conv_chat_unit",
                "lang": "zh-TW",
                "history": [],
            }).get_json()
        self.assertTrue(reply["ok"])
        self.assertEqual(reply["data"]["used"], "document")
        self.assertIn("目前對話中的文件", seen["system"])
        self.assertIn("PDF 第5頁", seen["system"])
        self.assertIn("引用規則", seen["system"])
        self.assertTrue(reply["data"]["doc_citations"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
