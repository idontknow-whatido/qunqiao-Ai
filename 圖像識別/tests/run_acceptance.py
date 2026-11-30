"""拍照搜題驗收腳本（第一階段＋可選第二階段＋可選真實 DeepSeek）。

前置：
    python app.py                     # 另一個終端機
    python 圖像識別/tests/make_images.py

執行：
    python 圖像識別/tests/run_acceptance.py            # 不呼叫 DeepSeek
    python 圖像識別/tests/run_acceptance.py --with-ai  # 含真實 DeepSeek 講解與追問

結果：圖像識別/tests/results/acceptance.json
"""
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

import db  # noqa: E402
from 圖像識別 import matcher  # noqa: E402

BASE = os.getenv("JUNQIAO_BASE", "http://127.0.0.1:8000")
IMAGES = os.path.join(HERE, "images")
RESULTS = os.path.join(HERE, "results")
WITH_AI = "--with-ai" in sys.argv

results = []


def record(item, passed, detail, data=None):
    results.append({
        "item": item,
        "passed": bool(passed),
        "detail": detail,
        "data": data,
    })
    print(("[PASS] " if passed else "[FAIL] ") + item + " — " + detail)


def api(path, payload=None, method=None, timeout=240):
    url = BASE + path
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            body = json.loads(exc.read().decode("utf-8"))
        except Exception:
            body = {"error": str(exc)}
        return exc.code, body


def data_url(name):
    with open(os.path.join(IMAGES, name), "rb") as fp:
        return "data:image/png;base64," + base64.b64encode(fp.read()).decode("ascii")


def ocr(name):
    t = time.time()
    code, body = api("/api/snap/ocr", {"image": data_url(name)})
    return code, body, round(time.time() - t, 1)


def search(text, options=None):
    t = time.time()
    code, body = api("/api/snap/search", {"question": text, "options": options})
    return code, body, round(time.time() - t, 1)


def main():
    os.makedirs(RESULTS, exist_ok=True)
    code, status = api("/api/snap/status", method="GET", timeout=30)
    if code != 200 or not status.get("ok"):
        print("Flask 未啟動或 /api/snap/status 失敗：", code, status)
        return 2

    # 1) 題庫內原題：照片 → 原題 + 題庫解析
    ocr_code, ocr_body, ocr_sec = ocr("q1_linear.png")
    q1_text = ""
    if ocr_body.get("ok"):
        q1_text = ocr_body["data"]["questions"][0]["text"]
    code, body, sec = search(q1_text)
    d = body.get("data") or {}
    orig = d.get("original") or {}
    record(
        "1. 題庫內原題可找到並取得解析",
        code == 200 and d.get("status") == "found" and orig.get("id") == 3 and bool(orig.get("explanation")),
        "OCR %.1fs，搜尋 %.1fs，status=%s，id=%s" % (ocr_sec, sec, d.get("status"), orig.get("id")),
        {"ocr_text": q1_text, "original": orig},
    )

    # 2) OCR 把 3 認成 8 → 學生修正 → 使用修正後文字
    misread = q1_text.replace("3", "8", 1)
    _, body_bad, _ = search(misread)
    bad = body_bad.get("data") or {}
    _, body_good, _ = search(misread.replace("8", "3", 1))
    good = body_good.get("data") or {}
    record(
        "2. OCR 誤讀後修正，使用修正文字搜尋",
        bad.get("original") is None and (good.get("original") or {}).get("id") == 3,
        "誤讀版 status=%s／原題=%s；修正版 status=%s／原題=%s" % (
            bad.get("status"), (bad.get("original") or {}).get("id"),
            good.get("status"), (good.get("original") or {}).get("id")),
        {"misread": misread, "misread_status": bad.get("status")},
    )

    # 3) 題幹相近但數字／正負號／選項不同 → 不可標為原題
    _, b_num, _ = search("解一元一次方程式：2x + 5 = 11，求 x。")
    _, b_sign, _ = search("解一元一次方程式：2x - 3 = 11，求 x。")
    d_num = b_num.get("data") or {}
    d_sign = b_sign.get("data") or {}
    qid = db.add_question(
        subject="數學",
        question="下列哪一個數是質數？\nA. 21\nB. 27\nC. 29\nD. 33",
        answer="C", explanation="29 只有 1 和 29 兩個因數。",
        knowledge_point="質數", tags="質數",
    )
    try:
        matcher.invalidate()
        same = matcher.search("下列哪一個數是質數？\nA. 21\nB. 27\nC. 29\nD. 33")
        diff = matcher.search("下列哪一個數是質數？\nA. 21\nB. 27\nC. 29\nD. 35")
    finally:
        db.delete_question(qid)
        matcher.invalidate()
    record(
        "3. 數字／正負號／選項不同不算原題",
        d_num.get("original") is None and d_sign.get("original") is None
        and same.get("original", {}).get("id") == qid and diff.get("original") is None,
        "2x+5=%s、2x-3=%s、同選項=%s、改選項=%s" % (
            d_num.get("status"), d_sign.get("status"),
            same.get("status"), diff.get("status")),
        {"diff_option_status": diff.get("status"), "diff_option_warnings": diff.get("warnings")},
    )

    # 4) 題庫外題目：未命中 + DeepSeek 講解 + 同題追問（可選）
    ocr_code, ocr4, ocr4_sec = ocr("q4_offbank.png")
    q4_text = ocr4["data"]["questions"][0]["text"] if ocr4.get("ok") else ""
    _, b4, _ = search(q4_text)
    d4 = b4.get("data") or {}
    ai_ok = True
    ai_detail = "未呼叫（加 --with-ai 啟用）"
    if WITH_AI and d4.get("status") != "found" and q4_text:
        ctx = {
            "text": q4_text, "options": [], "question_id": None, "subject": "",
            "source": "ocr", "bank_answer": "", "bank_explanation": "", "is_original": False,
        }
        c1, r1 = api("/api/chat", {
            "message": "請分步講解這道題。", "history": [], "role": "student",
            "lang": "zh-TW", "question_context": ctx,
        }, timeout=180)
        reply1 = ((r1.get("data") or {}).get("reply") or "")
        c2, r2 = api("/api/chat", {
            "message": "第二步為甚麼要先把乘法做完？",
            "history": [{"role": "user", "content": "請分步講解這道題。"}],
            "role": "student", "lang": "zh-TW", "question_context": ctx,
        }, timeout=180)
        reply2 = ((r2.get("data") or {}).get("reply") or "")
        ai_ok = (c1 == 200 and c2 == 200 and bool(reply1) and bool(reply2)
                 and (r1.get("data") or {}).get("notice") == "qbank_miss")
        ai_detail = "第一次 %d 字、追問 %d 字，notice=%s" % (
            len(reply1), len(reply2), (r1.get("data") or {}).get("notice"))
        ai_payload = {"reply1": reply1[:700], "reply2": reply2[:700]}
    else:
        ai_payload = None
    record(
        "4. 題庫外未命中、AI 講解、同題追問",
        d4.get("status") != "found" and (ai_ok if WITH_AI else True),
        "status=%s；%s" % (d4.get("status"), ai_detail),
        {"ocr_text": q4_text, "ai": ai_payload},
    )

    # 5) 一張圖兩道題 → 學生可指定哪一題
    _, ocr3, _ = ocr("q3_two_questions.png")
    questions = ocr3.get("data", {}).get("questions", [])
    second = questions[1]["text"] if len(questions) > 1 else ""
    _, b3, _ = search(second)
    d3 = b3.get("data") or {}
    cand_ids = [c.get("id") for c in d3.get("candidates", [])]
    record(
        "5. 一張圖兩道題，可指定第二題",
        len(questions) >= 2 and bool(second) and (d3.get("status") in ("ambiguous", "not_found")),
        "切出 %d 題；第二題搜尋 status=%s，候選=%s" % (len(questions), d3.get("status"), cand_ids),
        {"questions": [q.get("preview") for q in questions]},
    )

    # 6) 模糊圖 → 低信心警告；修正後可搜尋；非圖片 → 明確錯誤
    _, ocr8, _ = ocr("q8_blurry.png")
    warns8 = ocr8.get("data", {}).get("warnings", [])
    _, b8, _ = search("解一元一次方程式：2x + 3 = 11，求 x。")
    d8 = b8.get("data") or {}
    code9, body9 = api("/api/snap/ocr", {"image": data_url("q9_not_image.png")})
    record(
        "6. 模糊／失敗／修正後可重試或手動輸入",
        "low_confidence" in warns8 and (d8.get("original") or {}).get("id") == 3
        and code9 == 400 and (body9.get("code") in ("invalid_image", "image_empty")),
        "模糊 warnings=%s；修正後 id=%s；壞檔 HTTP %s code=%s" % (
            warns8, (d8.get("original") or {}).get("id"), code9, body9.get("code")),
        {"blurry_text": ocr8.get("data", {}).get("text")},
    )

    # 7) 第二階段：啟用／停用
    emb = status.get("data", {}).get("embedding", {})
    emb_enabled = bool(emb.get("enabled"))
    emb_indexed = bool(emb.get("indexed"))
    similar_count = 0
    similar_detail = "EMBEDDING_ENABLED=0（第一階段仍正常）"
    if emb_enabled and emb_indexed:
        _, bs, _ = search("請解出 5x - 7 = 18 的 x 值。")
        ds = bs.get("data") or {}
        similar_count = len(ds.get("similar") or [])
        similar_detail = "status=%s，相似題 %d 題" % (ds.get("status"), similar_count)
    record(
        "7. FlagEmbedding 相似題（可選）",
        (similar_count > 0) if (emb_enabled and emb_indexed) else (not emb_enabled),
        similar_detail,
        {"embedding": emb},
    )

    # 8) 新上傳端點：先上傳、再以 upload_id 辨識；EXIF 方向在後端轉正
    up1_code, up1 = api("/api/snap/upload", {"image": data_url("q1_linear.png")})
    up1_id = ((up1.get("data") or {}).get("upload_id"))
    ocr_code, ocr_by_id = api("/api/snap/ocr", {"upload_id": up1_id})
    ocr_text = ((ocr_by_id.get("data") or {}).get("questions") or [{}])[0].get("text", "")
    _, by_id_search, _ = search(ocr_text)
    by_id_found = ((by_id_search.get("data") or {}).get("original") or {}).get("id")
    delete_ok = False
    if up1_id:
        _, del_body = api("/api/snap/upload/delete", {"upload_id": up1_id})
        delete_ok = bool(del_body.get("ok"))
    up2_code, up2 = api("/api/snap/upload", {"image": data_url("q11_rotated_orientation6.jpg")})
    up2_data = up2.get("data") or {}
    up2_id = up2_data.get("upload_id")
    ocr2_code, ocr2 = api("/api/snap/ocr", {"upload_id": up2_id}) if up2_id else (0, {})
    rotated_ok = (up2_code == 200 and up2_data.get("width") == 800
                  and up2_data.get("height") == 1200
                  and "2x" in ((ocr2.get("data") or {}).get("text") or ""))
    if up2_id:
        api("/api/snap/upload/delete", {"upload_id": up2_id})
    record(
        "8. 確認上傳端點與 EXIF 方向",
        up1_code == 200 and ocr_code == 200 and by_id_found == 3 and delete_ok and rotated_ok,
        "upload_id OCR 原題=%s；刪除=%s；旋轉圖 %s×%s → OCR=%s" % (
            by_id_found, delete_ok, up2_data.get("width"), up2_data.get("height"),
            "ok" if rotated_ok else "fail"),
        {"rotated": up2_data, "text": ocr_text},
    )

    payload = {
        "ran_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "base": BASE,
        "with_ai": WITH_AI,
        "ocr_status": status.get("data", {}).get("ocr"),
        "results": results,
    }
    out = os.path.join(RESULTS, "acceptance.json")
    with open(out, "w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)
    print("\n結果已寫入 %s" % out)
    failed = [r for r in results if not r["passed"]]
    print("通過 %d／%d" % (len(results) - len(failed), len(results)))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
