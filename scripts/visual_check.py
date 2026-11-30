"""學生端視覺驗收：截圖 + 分頁／聊天／語言／深色模式自動檢查。

用法（Flask 已在 127.0.0.1:8000 執行）：
    python scripts/visual_check.py

產出：
    previews/*.png         桌面／手機、淺色／深色、繁中／英文／葡文截圖
    終端機輸出              分頁、聊天、水平溢出、文字對比檢查結果
"""
import json
import os
import sys
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "previews")
BASE = "http://127.0.0.1:8000/student"

MOCK_CHAT = {
    "ok": True,
    "data": {
        "reply": "這是一個示範回覆：光合作用把光能轉成化學能，過程會釋放氧氣。",
        "sources": [{"type": "knowledge_base", "subject": "科學", "title": "光合作用"}],
        "used": "knowledge_base",
        "used_knowledge": True,
        "knowledge_count": 1,
        "used_web_search": False,
    },
}

# 要檢查對比的元素（selector, 說明）
CONTRAST_TARGETS = [
    (".page-head p", "page subtitle"),
    (".tab:not(.active)", "inactive tab"),
    (".tab.active", "active tab"),
    (".chat-status", "chat status"),
    (".msg-ai .bubble", "AI bubble"),
    (".msg-user .bubble", "user bubble"),
    (".site-footer", "footer"),
    (".muted", "muted text"),
]

JS_CONTRAST = """
(args) => {
  const [sel, label] = args;
  const el = document.querySelector(sel);
  if (!el) return {label, missing: true};
  const cs = getComputedStyle(el);
  function parse(c) {
    const m = c.match(/rgba?\\(([^)]+)\\)/);
    if (!m) return null;
    const p = m[1].split(',').map(x => parseFloat(x.trim()));
    return {r:p[0], g:p[1], b:p[2], a:p.length > 3 ? p[3] : 1};
  }
  function lum(c) {
    const s = [c.r, c.g, c.b].map(v => {
      v /= 255;
      return v <= 0.03928 ? v/12.92 : Math.pow((v+0.055)/1.055, 2.4);
    });
    return 0.2126*s[0] + 0.7152*s[1] + 0.0722*s[2];
  }
  // 往上找第一個不透明背景
  let bg = null, node = el;
  while (node && node !== document.documentElement) {
    const b = parse(getComputedStyle(node).backgroundColor);
    if (b && b.a > 0.95) { bg = b; break; }
    node = node.parentElement;
  }
  if (!bg) bg = parse(getComputedStyle(document.body).backgroundColor) || {r:255,g:255,b:255,a:1};
  const fg = parse(cs.color);
  if (!fg) return {label, missing: true};
  const l1 = lum(fg), l2 = lum(bg);
  const ratio = (Math.max(l1,l2) + 0.05) / (Math.min(l1,l2) + 0.05);
  return {label, ratio: Math.round(ratio*100)/100, fg: cs.color, bg: `rgb(${bg.r},${bg.g},${bg.b})`};
}
"""


def wait_ready(page):
    page.goto(BASE, wait_until="networkidle")
    page.wait_for_selector(".chat-box")
    page.wait_for_timeout(250)


def check_tabs(page):
    errors = []
    for tab in page.query_selector_all(".tab"):
        key = tab.get_attribute("data-tab")
        tab.click()
        page.wait_for_timeout(150)
        active = page.evaluate(
            "(k) => { const p = document.querySelector('.panel.active'); return p && p.dataset.panel === k; }",
            key,
        )
        if not active:
            errors.append("tab %s did not activate its panel" % key)
    # 回到聊天分頁，方便後續截圖
    page.click('.tab[data-tab="assistant"]')
    page.wait_for_timeout(150)
    return errors


def check_chat(page):
    errors = []
    page.route("**/api/chat", lambda route: route.fulfill(
        status=200,
        content_type="application/json",
        body=json.dumps(MOCK_CHAT, ensure_ascii=False),
    ))
    page.fill("#chat-input", "光合作用是什麼？")
    page.click(".btn-send")
    try:
        page.wait_for_selector(".msg-user .bubble", timeout=5000)
        page.wait_for_selector(".msg-ai .bubble", timeout=5000)
        text = page.evaluate(
            "() => { const n = document.querySelectorAll('.msg-ai .bubble'); return n.length ? n[n.length-1].textContent : ''; }"
        )
        if "光合作用" not in text:
            errors.append("mock AI reply did not render")
    except Exception as exc:
        errors.append("chat round-trip failed: %s" % exc)
    return errors


def check_overflow(page):
    return page.evaluate(
        "() => document.documentElement.scrollWidth - window.innerWidth"
    )


def contrast_report(page):
    out = []
    for sel, label in CONTRAST_TARGETS:
        try:
            out.append(page.evaluate(JS_CONTRAST, [sel, label]))
        except Exception:
            pass
    return out


def capture(page, name, full=True):
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(250)
    path = os.path.join(OUT, name + ".png")
    page.screenshot(path=path, full_page=full)
    print("  saved %s" % os.path.relpath(path, ROOT))


def main():
    try:
        urllib.request.urlopen(BASE, timeout=5)
    except Exception as exc:
        sys.exit("Flask 未啟動（%s）。請先執行 python app.py" % exc)

    os.makedirs(OUT, exist_ok=True)
    failures = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")

        # ---------- 桌面 1440×900 ----------
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        page = ctx.new_page()
        wait_ready(page)
        print("Desktop 1440x900")
        failures += check_tabs(page)
        failures += check_chat(page)
        print("  horizontal overflow: %spx" % check_overflow(page))
        print("  light contrast:", json.dumps(contrast_report(page), ensure_ascii=False))
        capture(page, "desktop-light")

        page.click("#theme-toggle")
        page.wait_for_timeout(400)
        print("  dark contrast:", json.dumps(contrast_report(page), ensure_ascii=False))
        capture(page, "desktop-dark")
        page.click("#theme-toggle")
        page.wait_for_timeout(300)

        # 葡文 + 繁體中文
        for lang, fname in (("pt", "desktop-pt"), ("zh-TW", "desktop-zh-TW")):
            page.select_option("#lang-select", lang)
            page.wait_for_timeout(500)
            print("  %s overflow: %spx" % (lang, check_overflow(page)))
            capture(page, fname)
        page.select_option("#lang-select", "en")
        page.wait_for_timeout(400)
        ctx.close()

        # ---------- 手機 390×844 ----------
        mctx = browser.new_context(
            viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True
        )
        mpage = mctx.new_page()
        wait_ready(mpage)
        print("Mobile 390x844")
        failures += check_tabs(mpage)
        failures += check_chat(mpage)
        print("  horizontal overflow: %spx" % check_overflow(mpage))
        print("  light contrast:", json.dumps(contrast_report(mpage), ensure_ascii=False))
        capture(mpage, "mobile-light", full=False)

        mpage.click("#theme-toggle")
        mpage.wait_for_timeout(400)
        print("  dark contrast:", json.dumps(contrast_report(mpage), ensure_ascii=False))
        capture(mpage, "mobile-dark", full=False)
        mpage.click("#theme-toggle")
        mpage.wait_for_timeout(300)

        mpage.select_option("#lang-select", "pt")
        mpage.wait_for_timeout(500)
        print("  pt overflow: %spx" % check_overflow(mpage))
        capture(mpage, "mobile-pt", full=False)
        mctx.close()

        browser.close()

    print()
    if failures:
        print("FAILURES:")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("All functional checks passed.")


if __name__ == "__main__":
    main()
