"""探測 PaddleOCR 3.7 的實際 API 與輸出結構（開發用）。"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, ROOT)

from paddleocr import PaddleOCR  # noqa: E402

IMAGE = os.path.join(HERE, "images", "q1_linear.png")

print("creating engine...", flush=True)
ocr = PaddleOCR(
    lang="ch",
    use_doc_orientation_classify=False,
    use_doc_unwarping=False,
    use_textline_orientation=True,
    device="cpu",
)
print("engine ready", flush=True)
out = ocr.predict(input=IMAGE)
print("result type", type(out), "len", len(out), flush=True)
for i, res in enumerate(out):
    print("item", i, type(res), flush=True)
    print("dict-like:", hasattr(res, "keys"), flush=True)
    try:
        print("json type", type(res.json), flush=True)
        data = res.json if isinstance(res.json, dict) else res.json()
        print("json keys", list(data.keys())[:20], flush=True)
        print(json.dumps(data, ensure_ascii=False)[:3000], flush=True)
    except Exception as exc:
        print("json err", type(exc).__name__, exc, flush=True)
    try:
        print("to_dict", res.to_dict(), flush=True)
    except Exception as exc:
        print("to_dict err", type(exc).__name__, exc, flush=True)
