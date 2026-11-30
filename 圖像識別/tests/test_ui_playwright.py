"""拍照上傳題目前端驗收（Playwright / Edge）。

新版流程：選圖後立即本機預覽並自動上傳、自動看圖解題（華為雲 MaaS）。
本檔保留原本的「真實 OCR／題庫搜尋／上傳失敗重試／EXIF 方向／移除」覆蓋；
MaaS 憑證未設定時，會驗證畫面明確顯示失敗而不是假答案。
若已在環境變數設定 MaaS，則會驗證答案卡出現。

前置：python app.py（另一個終端機）
執行：python 圖像識別/tests/test_ui_playwright.py

覆蓋：
  A. 桌面：選圖自動上傳、預覽、保留輸入文字、MaaS 成敗狀態、真實 OCR、題庫搜尋
  B. 手機：拍照／相簿入口、換圖、實拍照片完整流程
  C. 上傳失敗保留預覽＋重試
  D. OCR 停用：明確提示＋手動輸入仍可搜尋
  E. EXIF Orientation=6 的橫拍照片方向正確；取消選圖不上傳
  F. 上傳途中移除，舊回應不得覆蓋
"""
import json
import os
import sys
import time

from playwright.sync_api import sync_playwright

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
IMAGES = os.path.join(HERE, "images")
PREVIEWS = os.path.join(ROOT, "previews")
BASE = os.getenv("JUNQIAO_BASE", "http://127.0.0.1:8000") + "/student"

failures = []


def check(ok, label, detail=""):
    print(("PASS " if ok else "FAIL ") + label + ((" — " + detail) if detail else ""))
    if not ok:
        failures.append(label)


def img(name):
    return os.path.join(IMAGES, name)


def open_menu(page):
    page.click("#image-btn")
    page.wait_for_selector("#img-menu:not(.hidden)")


def choose(page, selector, name):
    with page.expect_file_chooser() as fc:
        page.click(selector)
    fc.value.set_files(img(name))


def wait_solve(page, timeout=30000):
    """等自動解題結束：有結果或明確錯誤都算結束。"""
    page.wait_for_selector("#snap-modal.open", timeout=timeout)
    page.wait_for_selector(
        "#snap-solve-result:not(.hidden), #snap-solve-error:not(.hidden)",
        timeout=timeout,
    )


def open_tools(page, timeout=240000):
    page.click("#snap-view-text")
    page.wait_for_selector("#snap-tools:not(.hidden)", timeout=timeout)
    page.wait_for_selector(
        "#snap-edit:not(.hidden), #snap-ocr-error:not(.hidden)",
        timeout=timeout,
    )


def run_search(page):
    page.click("#snap-search")
    page.wait_for_selector("#snap-results:not(.hidden)", timeout=60000)


def main():
    os.makedirs(PREVIEWS, exist_ok=True)
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="msedge")
        except Exception:
            browser = p.chromium.launch()

        # ---------- A. 桌面 ----------
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        counts = {"upload": 0, "ocr": 0, "solve": 0}
        page.on("request", lambda r: (
            counts.__setitem__("upload", counts["upload"] + 1)
            if "/api/snap/upload" in r.url and "delete" not in r.url else
            (counts.__setitem__("ocr", counts["ocr"] + 1) if "/api/snap/ocr" in r.url else
             (counts.__setitem__("solve", counts["solve"] + 1) if "/api/snap/solve" in r.url else None))
        ))
        page.goto(BASE, wait_until="networkidle")
        page.wait_for_timeout(500)
        page.fill("#chat-input", "保留我輸入的文字")
        open_menu(page)
        camera_visible = page.is_visible("#img-menu-camera")
        gallery_text = page.inner_text("#img-menu-gallery-label")
        check(not camera_visible and gallery_text == "Choose image",
              "桌面入口只顯示『選擇圖片』", "camera=%s gallery=%r" % (camera_visible, gallery_text))
        choose(page, "#img-menu-gallery", "q1_linear.png")
        page.wait_for_selector("#attach-panel:not(.hidden)", timeout=20000)
        check(page.input_value("#chat-input") == "保留我輸入的文字",
              "選圖後保留已輸入文字")
        check(counts["upload"] == 1, "選圖後自動上傳（不需再按確認）", "uploads=%d" % counts["upload"])
        page.screenshot(path=os.path.join(PREVIEWS, "upload-desktop-preview.png"))
        wait_solve(page, timeout=30000)
        page.wait_for_timeout(300)
        if page.is_visible("#snap-solve-error"):
            err = page.inner_text("#snap-solve-error")
            check("MaaS" in err or "視覺模型" in err or "API Key" in err,
                  "MaaS 未設定／失敗時明確顯示原因", err[:100])
            check(not page.is_visible("#snap-solve-result"), "失敗時不出現假答案卡")
        else:
            check(page.is_visible("#snap-solve-result"), "MaaS 已設定時顯示看圖結果")
        check(counts["solve"] == 1, "每張圖只送一次看圖解題請求", "solve=%d" % counts["solve"])
        open_tools(page)
        text = page.input_value("#snap-text")
        check("2x" in text and "11" in text, "OCR 結果進入可編輯欄位", text[:60])
        run_search(page)
        check("Original question found" in page.inner_text("#snap-results"),
              "題庫原題搜尋成功")
        check(page.locator(".chat-log .snap-card").count() >= 1, "結果卡片進入聊天紀錄")
        page.screenshot(path=os.path.join(PREVIEWS, "upload-desktop-result.png"))
        page.click("#snap-close")
        page.click("#attach-remove")
        page.wait_for_timeout(300)
        check(not page.is_visible("#attach-panel"), "移除後回到聊天畫面")
        check(not errors, "桌面流程無 JavaScript 錯誤", str(errors[:3]))
        page.close()
        ctx.close()

        # ---------- B. 手機：兩個入口、換圖、移除 ----------
        mctx = browser.new_context(
            viewport={"width": 390, "height": 844},
            is_mobile=True, has_touch=True, device_scale_factor=2,
        )
        m = mctx.new_page()
        m.goto(BASE, wait_until="networkidle")
        m.wait_for_timeout(500)
        open_menu(m)
        check(m.is_visible("#img-menu-camera") and m.inner_text("#img-menu-camera").strip() == "Take photo",
              "手機顯示『拍照』入口")
        check(m.inner_text("#img-menu-gallery-label").strip() == "Choose from gallery",
              "手機顯示『從相簿選取』入口")
        check(m.get_attribute("#camera-input", "capture") == "environment",
              "拍照 input 使用後置鏡頭")
        check(m.get_attribute("#camera-input", "accept") == "image/*", "拍照 input 接受圖片")
        choose(m, "#img-menu-gallery", "q1_linear.png")
        wait_solve(m, timeout=30000)
        check("q1_linear.png" in m.inner_text("#attach-name"), "選圖後顯示檔名")
        with m.expect_file_chooser() as fc:
            m.click("#snap-change")
        fc.value.set_files(img("q10_photo_like.jpg"))
        m.wait_for_timeout(800)
        check("q10_photo_like.jpg" in m.inner_text("#attach-name"), "解題畫面可更換圖片")
        m.click("#snap-close")
        m.click("#attach-remove")
        m.wait_for_timeout(300)
        check(not m.is_visible("#attach-panel"), "手機可移除預覽")

        # 實拍風格照片走完整流程（OCR）
        open_menu(m)
        choose(m, "#img-menu-camera", "q10_photo_like.jpg")
        wait_solve(m, timeout=30000)
        open_tools(m)
        check("解一元" in m.input_value("#snap-text"), "實拍風格照片 OCR 成功")
        m.screenshot(path=os.path.join(PREVIEWS, "upload-mobile-result.png"))
        run_search(m)
        check("Original question found" in m.inner_text("#snap-results"),
              "實拍風格照片找到題庫原題")
        m.click("#snap-close")
        m.click("#attach-remove")
        mctx.close()

        # ---------- C. 上傳失敗 → 保留預覽 → 重試 ----------
        cctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        c = cctx.new_page()
        state = {"failed": False}

        def fail_once(route):
            if not state["failed"]:
                state["failed"] = True
                route.fulfill(status=500, content_type="application/json",
                              body=json.dumps({"ok": False, "code": "upload_failed", "error": "boom"}))
            else:
                route.continue_()

        c.route("**/api/snap/upload", fail_once)
        c.goto(BASE, wait_until="networkidle")
        c.wait_for_timeout(400)
        open_menu(c)
        choose(c, "#img-menu-gallery", "q1_linear.png")
        c.wait_for_selector("#attach-status.error", timeout=30000)
        check(c.is_visible("#attach-img") and c.is_visible("#attach-retry"),
              "上傳失敗保留預覽與重試按鈕")
        check(c.is_visible("#snap-solve-error"), "上傳失敗時解題卡也明確顯示錯誤")
        c.screenshot(path=os.path.join(PREVIEWS, "upload-upload-failed.png"))
        c.click("#snap-retry-solve")
        wait_solve(c, timeout=30000)
        check(c.is_visible("#snap-solve-result") or c.is_visible("#snap-solve-error"),
              "重試上傳後進入看圖解題狀態")
        cctx.close()

        # ---------- D. OCR 停用：明確提示＋手動輸入 ----------
        dctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        d = dctx.new_page()
        d.route("**/api/snap/status", lambda route: route.fulfill(
            status=200, content_type="application/json",
            body=json.dumps({"ok": True, "data": {
                "ocr": {"enabled": False, "installed": True, "ready": False},
                "vision": {"configured": False, "model": "", "timeout": 90},
                "embedding": {"enabled": False, "indexed": 0},
                "limits": {"max_image_mb": 8},
            }})))
        d.route("**/api/snap/ocr", lambda route: route.fulfill(
            status=503, content_type="application/json",
            body=json.dumps({"ok": False, "code": "ocr_unavailable", "error": "OCR disabled"})))
        d.goto(BASE, wait_until="networkidle")
        d.wait_for_timeout(400)
        open_menu(d)
        choose(d, "#img-menu-gallery", "q1_linear.png")
        wait_solve(d, timeout=30000)
        d.click("#snap-solve-view-text")
        d.wait_for_selector("#snap-ocr-error:not(.hidden)", timeout=20000)
        check("OCR" in d.inner_text("#snap-ocr-error"), "OCR 未啟用時明確提示",
              d.inner_text("#snap-ocr-error")[:80])
        d.click("#snap-manual")
        d.wait_for_timeout(200)
        d.fill("#snap-text", "解一元一次方程式：2x + 3 = 11，求 x。")
        run_search(d)
        check("Original question found" in d.inner_text("#snap-results"),
              "OCR 停用時手動輸入仍可搜尋")
        dctx.close()

        # ---------- E. EXIF 方向 + 取消選圖 ----------
        ectx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        e = ectx.new_page()
        e.goto(BASE, wait_until="networkidle")
        e.wait_for_timeout(400)
        uploads = {"n": 0}
        e.on("request", lambda r: uploads.__setitem__("n", uploads["n"] + 1)
             if "/api/snap/upload" in r.url and "delete" not in r.url else None)
        open_menu(e)
        choose(e, "#img-menu-gallery", "q11_rotated_orientation6.jpg")
        e.wait_for_selector("#snap-modal.open", timeout=30000)
        e.wait_for_timeout(500)
        dims = e.evaluate("() => { const i=document.querySelector('#snap-preview'); return [i.naturalWidth, i.naturalHeight]; }")
        check(dims[0] == 800 and dims[1] == 1200, "EXIF 橫拍照片在預覽中轉正", str(dims))
        check(uploads["n"] == 1, "選圖後自動上傳一次", "uploads=%d" % uploads["n"])
        e.screenshot(path=os.path.join(PREVIEWS, "upload-mobile-rotated.png"))
        e.click("#snap-close")
        e.click("#attach-remove")
        e.wait_for_timeout(200)
        before = uploads["n"]
        open_menu(e)
        with e.expect_file_chooser() as fc:
            e.click("#img-menu-gallery")
        fc.value.set_files([])
        e.wait_for_timeout(500)
        check(not e.is_visible("#attach-panel") and uploads["n"] == before,
              "取消選圖不再上傳，回到聊天畫面")
        ectx.close()

        # ---------- F. 上傳途中移除，舊回應不得覆蓋 ----------
        gctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        g = gctx.new_page()
        g.goto(BASE, wait_until="networkidle")
        g.wait_for_timeout(400)
        open_menu(g)
        choose(g, "#img-menu-gallery", "q1_linear.png")
        g.wait_for_selector("#snap-modal.open", timeout=30000)
        g.click("#snap-close")
        g.click("#attach-remove")
        g.wait_for_timeout(5000)
        check(not g.is_visible("#attach-panel") and "open" not in (g.get_attribute("#snap-modal", "class") or ""),
              "上傳途中移除後，舊回應不開啟解題結果")
        gctx.close()

        browser.close()

    print()
    if failures:
        print("FAILURES:", "; ".join(failures))
        return 1
    print("All upload UI checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
