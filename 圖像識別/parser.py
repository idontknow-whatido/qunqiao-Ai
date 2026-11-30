"""把 OCR 的逐行結果整理成可編輯的題目文字，並嘗試可靠地切題。

重點：
  - 保留題幹、選項、換行；數學符號原樣保留給學生核對；
  - 只有在「行首有明確題號」且出現兩次以上時才自動切題，
    其餘情況維持單題，讓學生自行選取／編輯（規格要求：切題不明確時不要亂切）；
  - 回傳 warnings 代碼，前端可翻譯成提示。
"""
import re

from . import normalize

_NUM_START_RE = re.compile(
    r"^\s*(?:第\s*[0-9一二三四五六七八九十]+\s*題"
    r"|[（(]\s*\d{1,2}\s*[）)]"
    r"|\d{1,2}\s*[.．、)]\s*(?!\d))"
)


def _box_stats(box):
    """回傳 (x, y, w, h)；box 可能是四點多邊形或 [x1,y1,x2,y2]。"""
    try:
        pts = [(float(p[0]), float(p[1])) for p in box]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    except Exception:
        try:
            x1, y1, x2, y2 = [float(v) for v in box[:4]]
            return x1, y1, abs(x2 - x1), abs(y2 - y1)
        except Exception:
            return 0.0, 0.0, 0.0, 0.0


def order_lines(lines):
    """依版面排序 OCR 行：先按 y 分列，同列再按 x。

    以手機拍攝的單欄題目為主；雙欄版面無法可靠還原時，保留原順序並警告。
    """
    if not lines:
        return []
    if not all(line.get("box") for line in lines):
        return lines

    items = []
    for line in lines:
        x, y, w, h = _box_stats(line["box"])
        items.append({"line": line, "x": x, "y": y, "w": w, "h": h})
    heights = sorted(i["h"] for i in items if i["h"] > 0) or [20.0]
    tol = max(8.0, heights[len(heights) // 2] * 0.6)

    items.sort(key=lambda i: (i["y"], i["x"]))
    rows = []
    for item in items:
        placed = False
        for row in rows:
            if abs(item["y"] - row["y"]) <= tol:
                row["items"].append(item)
                row["y"] = sum(i["y"] for i in row["items"]) / len(row["items"])
                placed = True
                break
        if not placed:
            rows.append({"y": item["y"], "items": [item]})

    # 兩欄偵測：若絕大多數行可分成左右兩群，且兩群垂直範圍重疊，改用左欄→右欄。
    xs = sorted(i["x"] for i in items)
    if len(xs) >= 8:
        gaps = [(xs[j + 1] - xs[j], j) for j in range(len(xs) - 1)]
        gap, idx = max(gaps)
        if gap > max(60.0, (xs[-1] - xs[0]) * 0.25) and idx >= 2 and len(xs) - idx - 1 >= 2:
            split = (xs[idx] + xs[idx + 1]) / 2
            left = [i for i in items if i["x"] < split]
            right = [i for i in items if i["x"] >= split]
            ly = [i["y"] for i in left]
            ry = [i["y"] for i in right]
            if min(max(ly), max(ry)) > max(min(ly), min(ry)):
                left.sort(key=lambda i: (i["y"], i["x"]))
                right.sort(key=lambda i: (i["y"], i["x"]))
                return [i["line"] for i in left + right]

    ordered = []
    for row in sorted(rows, key=lambda r: r["y"]):
        row["items"].sort(key=lambda i: i["x"])
        ordered.extend(i["line"] for i in row["items"])
    return ordered


def lines_to_text(lines):
    """把 OCR 行接成文字；同一列的多個片段用空格分隔。"""
    return "\n".join((line.get("text") or "").strip() for line in lines if (line.get("text") or "").strip())


def _is_number_start(line):
    return bool(_NUM_START_RE.match(line or ""))


def split_questions(text):
    """依明確題號切題；沒有可靠題號時回傳單題。"""
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return []
    lines = raw.split("\n")
    starts = [i for i, line in enumerate(lines) if _is_number_start(line)]

    chunks = []
    if len(starts) >= 2:
        # 題號若出現在選項之後（例如選項也用 1. 2.），只保留彼此間隔足夠遠的
        useful = []
        for pos_i, idx in enumerate(starts):
            next_idx = starts[pos_i + 1] if pos_i + 1 < len(starts) else len(lines)
            body = "\n".join(lines[idx:next_idx])
            if len(body.strip()) >= 8:
                useful.append(idx)
        if len(useful) >= 2:
            for pos_i, idx in enumerate(useful):
                end = useful[pos_i + 1] if pos_i + 1 < len(useful) else len(lines)
                chunks.append("\n".join(lines[idx:end]).strip())
    if not chunks:
        chunks = [raw]

    out = []
    for i, chunk in enumerate(chunks, 1):
        display = normalize.clean_display(chunk)
        stem, options = normalize.parse_options(display)
        out.append({
            "index": i,
            "label": "Q%d" % i,
            "text": display,
            "stem": normalize.clean_display(stem),
            "options": options,
            "preview": re.sub(r"\s+", " ", display)[:90],
        })
    return out


def build_result(lines):
    """組裝 OCR → 題目的完整結果。"""
    ordered = order_lines(lines)
    text = lines_to_text(ordered)
    questions = split_questions(text)
    scores = [float(line.get("score") or 0) for line in ordered if line.get("score") is not None]
    confidence = round(sum(scores) / len(scores), 4) if scores else 0.0

    warnings = []
    if not text.strip():
        warnings.append("no_text")
    if confidence and confidence < 0.80:
        warnings.append("low_confidence")
    if normalize.has_math_symbols(text):
        warnings.append("math_symbols")
    if len(questions) >= 2:
        warnings.append("multiple_questions")
    if len(questions) == 1 and not _is_number_start(text.split("\n")[0] if text else ""):
        warnings.append("no_numbering")

    return {
        "text": text,
        "lines": [{"text": line.get("text") or "", "score": line.get("score")}
                  for line in ordered],
        "questions": questions,
        "confidence": confidence,
        "warnings": warnings,
        "line_count": len(ordered),
    }
