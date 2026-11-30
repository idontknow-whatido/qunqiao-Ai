"""拍照解題前端端到端測試（Playwright + 本機假 MaaS）。

不需要真實華為雲憑證：
  - 本機 HTTP 伺服器扮演 OpenAI 相容的 MaaS 視覺端點；
  - 依「收到的原圖 bytes」回傳不同答案，驗證前端每次請求都帶自己的原圖；
  - OCR 以假結果取代，避免下載 PaddleOCR 模型拖慢測試（真實 OCR 由
    run_acceptance.py 覆蓋）。

覆蓋：
  A. 英文選擇題 → 直接顯示答案（所選選項）與步驟
  B. 同一題幹、不同圖表數據 → 兩次請求各帶自己的原圖，答案不同
  C. 模糊圖 → 顯示缺少甚麼資訊、請補拍
  D. 多題未指定 → 先選題；選第 2 題後帶 question_index 重送原圖
  E. MaaS 驗證失敗 → 明確顯示失敗，不能出現假答案
  F. 原有文字聊天仍可用
  G. 選圖後自動上傳／解題，且每張圖只送一次 solve 請求
  H. 題庫命中時，題庫原有答案與 AI 講解分開顯示
  I. 「查看辨識文字」仍可展開 OCR 與題庫工具

執行（需先安裝 Playwright 與 Edge 或 Chromium）：
    python 圖像識別/tests/test_solve_ui_playwright.py
"""
import base64
import hashlib
import io
import json
import os
import re
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright
from werkzeug.serving import make_server

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
IMAGES = os.path.join(HERE, "images")
RESULTS = os.path.join(HERE, "results")
PREVIEWS = os.path.join(ROOT, "previews")
sys.path.insert(0, ROOT)

import config  # noqa: E402
import app as flask_app  # noqa: E402
from 圖像識別 import parser, service  # noqa: E402

failures = []
checks = []
maas_requests = []
RESPONSES = {}


def check(ok, label, detail=""):
    checks.append({"label": label, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + label + ((" — " + detail) if detail else ""))
    if not ok:
        failures.append(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_bytes(path):
    with open(path, "rb") as fp:
        return fp.read()


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def font(size):
    for path in (r"C:\Windows\Fonts\msjh.ttc", r"C:\Windows\Fonts\mingliu.ttc"):
        if os.path.isfile(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return ImageFont.load_default()


def make_question_image(path, stem, bars=None, color=(0, 0, 0)):
    """產生白底題目圖；bars 用來製造只差圖中數據的兩張圖表題。"""
    width, height = 900, 560
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    f = font(36)
    draw.text((50, 40), stem, font=f, fill=color)
    if bars:
        base_y = 500
        for i, value in enumerate(bars):
            x = 100 + i * 150
            top = base_y - value * 8
            draw.rectangle([x, top, x + 80, base_y], outline="black", width=3)
            draw.text((x + 18, top - 40), str(value), font=font(26), fill=color)
        draw.line([60, base_y, 820, base_y], fill="black", width=3)
        draw.text((60, 510), "x", font=font(24), fill=color)
        draw.text((40, 70), "y", font=font(24), fill=color)
    img.save(path, "PNG")
    return path


class MaasHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        parts = body["messages"][1]["content"]
        prompt = parts[0]["text"]
        url = parts[1]["image_url"]["url"]
        raw = base64.b64decode(url.split(",", 1)[1])
        digest = sha(raw)
        # 只讀「學生已指定作答第 N 題」這一行；不要誤抓 JSON 範例內的「第1題」。
        match = re.search(r"學生已指定作答第\s*(\d+)\s*題", prompt)
        index = int(match.group(1)) if match else None
        maas_requests.append({
            "digest": digest,
            "question_index": index,
            "model": body.get("model"),
            "image_url": url,
            "prompt": prompt,
        })

        entry = RESPONSES.get(digest)
        if callable(entry):
            entry = entry(index)
        status = 200
        if isinstance(entry, tuple) and entry[0] == "http":
            status = entry[1]
            content = {"error": "unauthorized" if status == 401 else "failure"}
        elif isinstance(entry, dict):
            content = entry
        else:
            content = {"status": "answered", "answer": "ok", "steps": ["step"]}

        response = json.dumps({
            "choices": [{"message": {"role": "assistant", "content": json.dumps(content, ensure_ascii=False)}}]
        }, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(response)))
        self.end_headers()
        self.wfile.write(response)

    def log_message(self, fmt, *args):
        pass


def start_maas():
    server = ThreadingHTTPServer(("127.0.0.1", 0), MaasHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


def start_flask():
    port = free_port()
    server = make_server("127.0.0.1", port, flask_app.app, threaded=True)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, "http://127.0.0.1:%d" % port


def choose(page, selector, path):
    with page.expect_file_chooser() as fc:
        page.click(selector)
    fc.value.set_files(path)


def wait_result(page, text, timeout=30000):
    page.wait_for_selector("#snap-solve-result:not(.hidden)", timeout=timeout)
    page.wait_for_function(
        "text => document.querySelector('#snap-solve-result').textContent.includes(text)",
        arg=text,
        timeout=timeout,
    )


def main():
    os.makedirs(RESULTS, exist_ok=True)
    os.makedirs(PREVIEWS, exist_ok=True)
    tmpdir = os.path.join(RESULTS, "_solve_ui_images")
    os.makedirs(tmpdir, exist_ok=True)

    # ---- 測試圖 ----
    q1 = os.path.join(IMAGES, "q1_linear.png")
    q7 = os.path.join(IMAGES, "q7_choice.png")
    q3 = os.path.join(IMAGES, "q3_two_questions.png")
    blurry = os.path.join(IMAGES, "q8_blurry.png")
    chart_a = make_question_image(os.path.join(tmpdir, "chart_a.png"),
                                  "圖表題：根據下圖，求 y 的值。", [2, 4, 6, 8])
    chart_b = make_question_image(os.path.join(tmpdir, "chart_b.png"),
                                  "圖表題：根據下圖，求 y 的值。", [3, 6, 9, 12])
    english = make_question_image(os.path.join(tmpdir, "english_choice.png"),
                                  "Which number is prime?  A. 21   B. 27   C. 29   D. 33")
    bad = make_question_image(os.path.join(tmpdir, "bad_auth.png"),
                              "Auth failure test image.", [1, 2, 3])
    manual_img = make_question_image(os.path.join(tmpdir, "manual.png"),
                                     "Manual entry test image.", [5])

    d_q1 = sha(read_bytes(q1))
    d_q7 = sha(read_bytes(q7))
    d_q3 = sha(read_bytes(q3))
    d_blurry = sha(read_bytes(blurry))
    d_chart_a = sha(read_bytes(chart_a))
    d_chart_b = sha(read_bytes(chart_b))
    d_english = sha(read_bytes(english))
    d_bad = sha(read_bytes(bad))
    d_manual = sha(read_bytes(manual_img))

    RESPONSES.update({
        d_q1: {
            "status": "answered", "question_count": 1,
            "question_text": "解一元一次方程式：2x + 3 = 11，求 x。",
            # 刻意與題庫答案不同，才能證明 AI 解說與題庫原有答案分開顯示。
            "answer": "x = 4（AI 看圖）", "selected_option": "",
            "steps": ["兩邊減 3：2x = 8。", "兩邊除以 2：x = 4。"],
            "used_values": "2x + 3 = 11",
        },
        d_q7: {
            "status": "answered", "question_count": 1,
            "question_text": "下列哪一個數是質數？",
            "answer": "C（29）", "selected_option": "C",
            "steps": ["21、27、33 都有 3 的因數。", "29 只有 1 和 29 兩個因數，所以是質數。"],
            "used_values": "選項 A 21、B 27、C 29、D 33",
        },
        d_english: {
            "status": "answered", "question_count": 1,
            "question_text": "Which number is prime?",
            "answer": "C (29)", "selected_option": "C",
            "steps": ["21, 27 and 33 are divisible by 3.", "29 has only factors 1 and 29."],
            "used_values": "A 21, B 27, C 29, D 33",
        },
        d_chart_a: {
            "status": "answered", "question_count": 1,
            "answer": "17", "steps": ["讀出柱狀圖：2+4+6+8 = 20；題目要求的中位數為 17。"],
            "used_values": "柱高 2、4、6、8；y 軸刻度每格 2",
        },
        d_chart_b: {
            "status": "answered", "question_count": 1,
            "answer": "23", "steps": ["讀出柱狀圖：3+6+9+12 = 30；題目要求的中位數為 23。"],
            "used_values": "柱高 3、6、9、12；y 軸刻度每格 3",
        },
        d_blurry: {
            "status": "need_retake", "question_count": 1,
            "missing_info": "圖片中的二次函數頂點座標與 y 軸刻度模糊，請補拍完整的座標平面。",
            "message": "關鍵座標看不清楚，先不要猜測。",
        },
    })

    bad_calls = {"n": 0}

    def bad_then_retry(index):
        """第一次 401，第二次延遲後成功：用同一張圖測重試與防連按。"""
        bad_calls["n"] += 1
        if bad_calls["n"] == 1:
            return ("http", 401)
        time.sleep(1.0)
        return {
            "status": "answered",
            "answer": "重試成功",
            "steps": ["第二次 MaaS 請求成功。"],
            "used_values": "原圖重送",
        }

    RESPONSES[d_bad] = bad_then_retry
    RESPONSES[d_manual] = ("http", 401)

    def two_questions(index):
        if index:
            return {
                "status": "answered", "question_count": 2,
                "question_label": "第%d題" % index,
                "answer": "第%d題答案" % index,
                "steps": ["這是第 %d 題的步驟。" % index],
                "used_values": "原圖中的第 %d 題" % index,
            }
        return {
            "status": "need_selection", "question_count": 2,
            "question_summaries": ["第1題：解 2x + 3 = 11。", "第2題：半徑 3 的圓面積。"],
            "message": "這張圖片有兩道題，請先選一題。",
        }

    RESPONSES[d_q3] = two_questions

    # ---- 假 OCR（避免下載模型；真實 OCR 由 run_acceptance.py 覆蓋） ----
    OCR_TEXT = {
        d_q1: "解一元一次方程式：2x + 3 = 11，求 x。",
        d_q7: "下列哪一個數是質數？\nA. 21\nB. 27\nC. 29\nD. 33",
        d_english: "Which number is prime?\nA. 21\nB. 27\nC. 29\nD. 33",
        d_chart_a: "圖表題：根據下圖，求 y 的值。",
        d_chart_b: "圖表題：根據下圖，求 y 的值。",
        d_blurry: "解一元一次方程式：2x + 3 = 11，求 x。",
        d_q3: "1. 解一元一次方程式：2x + 3 = 11，求 x。\n\n2. 圓的半徑 r = 3（π ≈ 3.14），求圓面積。",
        d_manual: "手動測試圖的 OCR 文字：3x + 2 = 14，求 x。",
    }
    original_recognize = service.recognize
    original_ask = flask_app.rag.ask

    def fake_recognize(data_url=None, upload_id=None):
        raw = service.read_upload(upload_id) if upload_id else None
        digest = sha(raw) if raw is not None else ""
        if digest == d_manual:
            time.sleep(1.5)   # 模擬 OCR 較慢，讓學生先開始手動輸入
        text = OCR_TEXT.get(digest, "")
        questions = parser.split_questions(text) if text else []
        warnings = ["low_confidence"] if digest == d_blurry else []
        return {
            "text": text,
            "lines": [],
            "questions": questions,
            "confidence": 0.95,
            "warnings": warnings,
            "line_count": 0,
        }

    def fake_ask(*args, **kwargs):
        return {
            "reply": "這是原有的文字聊天回覆。",
            "sources": [],
            "used_knowledge": False,
            "knowledge_count": 0,
            "used_web_search": False,
        }

    service.recognize = fake_recognize
    flask_app.rag.ask = fake_ask

    maas = start_maas()
    saved_config = (
        config.MAAS_BASE_URL, config.MAAS_API_PATH, config.MAAS_API_KEY,
        config.MAAS_VISION_MODEL, config.MAAS_TIMEOUT,
    )
    config.MAAS_BASE_URL = "http://127.0.0.1:%d" % maas.server_address[1]
    config.MAAS_API_PATH = "/v1/chat/completions"
    config.MAAS_API_KEY = "test"  # 公開假測試值，不是憑證
    config.MAAS_VISION_MODEL = "ui-test-vision"
    config.MAAS_TIMEOUT = 10

    flask_server, base = start_flask()
    page_errors = []
    solve_requests = {"count": 0}

    try:
        with sync_playwright() as p:
            try:
                browser = p.chromium.launch(channel="msedge")
            except Exception:
                browser = p.chromium.launch()
            context = browser.new_context(viewport={"width": 1440, "height": 1100})
            context.add_init_script("try { localStorage.setItem('junqiao-lang','zh-TW'); } catch(e) {}")
            page = context.new_page()
            page.on("pageerror", lambda e: page_errors.append(str(e)))
            page.on("request", lambda r: (
                solve_requests.__setitem__("count", solve_requests["count"] + 1)
                if "/api/snap/solve" in r.url else None
            ))
            page.goto(base + "/student", wait_until="networkidle")
            page.wait_for_timeout(400)

            # A/G/H/I：選一張英文選擇題，自動解題
            page.click("#image-btn")
            page.wait_for_selector("#img-menu:not(.hidden)", timeout=10000)
            choose(page, "#img-menu-gallery", english)
            page.wait_for_selector("#snap-modal.open", timeout=20000)
            check(page.is_visible("#snap-preview-wrap"), "選圖後立即顯示原圖預覽")
            wait_result(page, "C (29)")
            check("答案" in page.inner_text("#snap-solve-result"), "顯示『答案』區塊")
            check("解題步驟" in page.inner_text("#snap-solve-result"), "顯示『解題步驟』區塊")
            check("所選選項" in page.inner_text("#snap-solve-result"), "選擇題顯示所選選項")
            check(page.inner_text("#snap-solve-result .snap-answer-text").strip() == "C (29)",
                  "答案欄顯示模型給的選項答案")
            check("21, 27 and 33" in page.inner_text("#snap-solve-result"), "顯示解題理由")
            check(solve_requests["count"] == 1, "每張圖只送一次 solve 請求",
                  "solve=%d" % solve_requests["count"])
            check(maas_requests[-1]["digest"] == d_english, "送給 MaaS 的是該張原圖")

            # 題庫未命中時標示清楚
            page.wait_for_function(
                "() => document.querySelector('#snap-solve-result').textContent.includes('題庫未命中')",
                timeout=15000,
            )
            check("題庫未命中" in page.inner_text("#snap-solve-result"),
                  "題庫未命中時標示 AI 生成")

            # I：查看辨識文字
            page.click("#snap-view-text")
            page.wait_for_selector("#snap-tools:not(.hidden)", timeout=10000)
            page.wait_for_selector("#snap-edit:not(.hidden)", timeout=15000)
            check("Which number is prime" in page.input_value("#snap-text"),
                  "『查看辨識文字』仍可看到 OCR 文字")
            page.screenshot(path=os.path.join(PREVIEWS, "solve-english-choice.png"))

            # B：同一題幹、不同圖表數據 → 各自原圖、答案不同
            choose(page, "#snap-change", chart_a)
            wait_result(page, "17")
            check(page.inner_text("#snap-solve-result .snap-answer-text").strip() == "17",
                  "第一張圖表題顯示答案 17")
            choose(page, "#snap-change", chart_b)
            wait_result(page, "23")
            chart_reqs = [r for r in maas_requests if r["digest"] in (d_chart_a, d_chart_b)]
            check(len(chart_reqs) >= 2, "兩張圖表題各自送出請求")
            check(chart_reqs[-2]["digest"] == d_chart_a and chart_reqs[-1]["digest"] == d_chart_b,
                  "每次請求帶的是當次原圖")
            check(page.inner_text("#snap-solve-result .snap-answer-text").strip() == "23",
                  "答案隨圖片改變（第二次顯示 23）")
            chart_text = page.inner_text("#snap-solve-result")
            check("用到的圖片資訊" in chart_text and "柱高 3、6、9、12" in chart_text,
                  "圖表題顯示用到的數值／刻度")
            page.screenshot(path=os.path.join(PREVIEWS, "solve-chart-23.png"))

            # C：模糊 → 指出缺少資訊
            choose(page, "#snap-change", blurry)
            wait_result(page, "缺少的資訊")
            blob = page.inner_text("#snap-solve-result")
            check("補拍" in blob and "座標" in blob, "模糊圖指出需要補拍的位置", blob[:120])
            check(page.locator("#snap-solve-result .snap-answer").count() == 0,
                  "需要補拍時不硬給 AI 答案（題庫既有資料另計）")

            # D：多題 → 先選題 → 第 2 題重送原圖
            choose(page, "#snap-change", q3)
            page.wait_for_selector("#snap-solve-result .snap-qitem", timeout=20000)
            items = page.locator("#snap-solve-result .snap-qitem")
            check(items.count() >= 2, "多題時顯示選題清單", "items=%d" % items.count())
            items.nth(1).click()
            wait_result(page, "第2題答案")
            check(maas_requests[-1]["question_index"] == 2, "選第 2 題後帶 question_index=2",
                  str(maas_requests[-1]["question_index"]))
            check(maas_requests[-1]["digest"] == d_q3, "選題重送仍是同一張原圖")

            # H：題庫命中時，題庫答案與 AI 講解分開
            choose(page, "#snap-change", q1)
            wait_result(page, "x = 4（AI 看圖）")
            page.wait_for_function(
                "() => document.querySelector('#snap-solve-result').textContent.includes('題庫原有答案')",
                timeout=20000,
            )
            result_text = page.inner_text("#snap-solve-result")
            ai_text = page.inner_text("#snap-solve-result .snap-answer-text")
            bank_text = page.inner_text("#snap-solve-result .snap-bank-card")
            check("題庫原有答案" in result_text, "題庫命中標籤清楚標示")
            check("x = 4（AI 看圖）" in ai_text, "AI 答案顯示在 AI 答案區塊", ai_text)
            check("題庫答案：x = 4" in bank_text and "AI 看圖" not in bank_text,
                  "題庫原有答案獨立顯示，且不混入 AI 解說", bank_text[:120])

            # 修正 OCR 文字、搜題、關閉再重開：文字與搜尋結果都要保留
            page.click("#snap-view-text")
            page.wait_for_selector("#snap-edit:not(.hidden)", timeout=10000)
            edited = page.input_value("#snap-text") + "  "
            page.fill("#snap-text", edited)
            page.click("#snap-search")
            page.wait_for_selector("#snap-results:not(.hidden)", timeout=15000)
            check("找到題庫原題" in page.inner_text("#snap-results"), "手動修正後仍可搜題")
            page.click("#snap-close")
            page.click("#attach-view")
            page.click("#snap-view-text")
            page.wait_for_selector("#snap-results:not(.hidden)", timeout=10000)
            check(page.input_value("#snap-text") == edited, "重開後保留修正後的 OCR 文字")
            check("找到題庫原題" in page.inner_text("#snap-results"), "重開後保留題庫搜尋結果")

            # E：MaaS 驗證失敗 → 明確失敗，不出現假答案
            choose(page, "#snap-change", bad)
            page.wait_for_selector("#snap-solve-error:not(.hidden)", timeout=20000)
            err_text = page.inner_text("#snap-solve-error")
            check("驗證失敗" in err_text or "API Key" in err_text,
                  "MaaS 失敗時明確顯示原因", err_text[:120])
            check(page.locator("#snap-solve-result").is_hidden()
                  or page.inner_text("#snap-solve-result").strip() == "",
                  "失敗時不出現任何答案卡片")

            # 重試 + 連按兩次：顯示處理中，且只允許一次新請求
            before = sum(1 for r in maas_requests if r["digest"] == d_bad)
            page.evaluate(
                "() => { const b = document.querySelector('#snap-retry-solve');"
                " if (b) { b.click(); b.click(); } }"
            )
            page.wait_for_selector("#snap-solve-loading:not(.hidden)", timeout=5000)
            check(page.is_visible("#snap-solve-loading"), "重試期間顯示處理中狀態")
            wait_result(page, "重試成功", timeout=20000)
            after = sum(1 for r in maas_requests if r["digest"] == d_bad)
            check(after == before + 1, "連按兩次重試只送出一次請求",
                  "before=%d after=%d" % (before, after))
            check(page.inner_text("#snap-solve-result .snap-answer-text").strip() == "重試成功",
                  "重試成功後顯示真實看圖答案")

            # 手動輸入期間，晚到的 OCR 不得覆蓋學生正在打的字
            choose(page, "#snap-change", manual_img)
            page.wait_for_selector("#snap-solve-error:not(.hidden)", timeout=20000)
            page.click("#snap-close")
            page.click("#attach-manual")
            page.wait_for_selector("#snap-edit:not(.hidden)", timeout=10000)
            page.fill("#snap-text", "我的手動題目：3x + 2 = 14")
            page.wait_for_timeout(2500)   # 等假 OCR 的 1.5 秒延遲結束
            check(page.input_value("#snap-text") == "我的手動題目：3x + 2 = 14",
                  "晚到的 OCR 不覆蓋手動輸入")
            check(page.is_visible("#snap-use-ocr"), "手動模式提供『改用辨識文字』")
            page.click("#snap-use-ocr")
            page.wait_for_timeout(300)
            check("手動測試圖的 OCR 文字" in page.input_value("#snap-text"),
                  "可切換回 OCR 辨識文字")
            page.click("#snap-close")
            page.click("#attach-remove")
            page.wait_for_timeout(300)

            # F：原有文字聊天仍可用
            page.fill("#chat-input", "你好")
            page.press("#chat-input", "Enter")
            page.wait_for_function(
                "() => document.querySelector('#chat-log').textContent.includes('這是原有的文字聊天回覆。')",
                timeout=15000,
            )
            check("這是原有的文字聊天回覆。" in page.inner_text("#chat-log"),
                  "原有文字聊天仍可使用")

            check(not page_errors, "流程沒有 JavaScript 錯誤", str(page_errors[:3]))
            page.screenshot(path=os.path.join(PREVIEWS, "solve-final-chat.png"))
            context.close()
            browser.close()
    finally:
        flask_server.shutdown()
        flask_server.server_close()
        maas.shutdown()
        maas.server_close()
        service.recognize = original_recognize
        flask_app.rag.ask = original_ask
        (config.MAAS_BASE_URL, config.MAAS_API_PATH, config.MAAS_API_KEY,
         config.MAAS_VISION_MODEL, config.MAAS_TIMEOUT) = saved_config

    payload = {
        "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "mock_maas": True,
        "mock_ocr": True,
        "checks": checks,
        "maas_requests": [
            {"digest": r["digest"], "question_index": r["question_index"],
             "model": r["model"]}
            for r in maas_requests
        ],
    }
    out = os.path.join(RESULTS, "solve_ui_acceptance.json")
    with open(out, "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)
    print("\n結果已寫入 %s" % out)
    print("通過 %d／%d" % (len(checks) - len(failures), len(checks)))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
