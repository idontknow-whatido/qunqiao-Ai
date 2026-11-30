"""題目文字正規化：LaTeX／全半形／繁簡／標點，並保留會改變題意的符號。

設計原則（對應規格「保留數字、負號、不等號、指數及其他會改變題意的符號」）：
  - 只移除空白、句讀、引號等不影響語意的字元；
  - 保留 + - * / = < > ≤ ≥ ≠ ± ^ _ ( ) [ ] { } . , : | % √ π 等；
  - 數字、負號、比較符、指數一律保留，並另外抽成 signature，
    讓「2x+3」與「2x+5」、「3」與「-3」永遠不會被當成同一題；
  - LaTeX 先轉成一般文字，讓題庫的 $...$ 能與 OCR 的純文字比對。
"""
import re
import unicodedata

# 上標字元必須在 NFKC 之前處理，否則 ² 會被拆成 2，指數資訊就消失。
_SUPERSCRIPTS = {
    "⁰": "^0", "¹": "^1", "²": "^2", "³": "^3", "⁴": "^4",
    "⁵": "^5", "⁶": "^6", "⁷": "^7", "⁸": "^8", "⁹": "^9",
    "⁻": "^-", "⁺": "^+",
}

_LATEX_SYMBOLS = {
    r"\times": "×", r"\div": "÷", r"\cdot": "·", r"\pm": "±", r"\mp": "∓",
    r"\le": "≤", r"\leq": "≤", r"\ge": "≥", r"\geq": "≥",
    r"\neq": "≠", r"\ne": "≠", r"\approx": "≈", r"\equiv": "≡",
    r"\infty": "∞", r"\pi": "π", r"\alpha": "α", r"\beta": "β",
    r"\gamma": "γ", r"\delta": "δ", r"\theta": "θ", r"\lambda": "λ",
    r"\mu": "μ", r"\sigma": "σ", r"\phi": "φ", r"\omega": "ω",
    r"\triangle": "△", r"\angle": "∠", r"\perp": "⊥", r"\parallel": "∥",
    r"\subset": "⊂", r"\subseteq": "⊆", r"\cup": "∪", r"\cap": "∩",
    r"\in": "∈", r"\notin": "∉", r"\rightarrow": "→", r"\to": "→",
    r"\Rightarrow": "⇒", r"\Leftrightarrow": "⇔", r"\degree": "°",
    r"\circ": "°", r"\prime": "'", r"\ldots": "…", r"\cdots": "…",
    r"\quad": " ", r"\qquad": " ",
}

# 這些符號不會因為正規化而消失（數字與英文字母另外處理）
_KEEP_SYMBOLS = set("+-*/=<>!^_()[]{}.,:|%√π△∠⊥∥⊂⊆∪∩∈∉→⇒⇔±∓∞≈≡°'")
_GREEK = "".join(chr(i) for i in range(0x0370, 0x0400))

_OPTION_RE = re.compile(r"^\s*[（(]?\s*([A-Ha-h])\s*[）).、．:：]\s*(.*)$")
_INLINE_OPTION_RE = re.compile(r"(?:^|\s)[（(]?([A-H])\s*[）).、．]\s*")
_LEADING_NUM_RE = re.compile(
    r"^\s*(?:第\s*[0-9一二三四五六七八九十]+\s*題[：:.、)]?"
    r"|[（(]\s*\d{1,2}\s*[）)]"
    r"|\d{1,2}\s*[.．、)]\s*(?!\d))"
)


def _greek_and_cjk(ch):
    return (
        ch in _GREEK
        or "\u3400" <= ch <= "\u9fff"
        or "\uf900" <= ch <= "\ufaff"
        or "\u3040" <= ch <= "\u30ff"
        or "\u00c0" <= ch <= "\u024f"
    )


def latex_to_plain(text):
    """把常見 LaTeX 轉成純文字（不做正規化，保留可讀性）。"""
    s = text or ""
    for sup, repl in _SUPERSCRIPTS.items():
        s = s.replace(sup, repl)

    # \frac{a}{b} -> (a)/(b)；允許 2～3 層巢狀
    frac_re = re.compile(r"\\frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}")
    for _ in range(3):
        new = frac_re.sub(r"(\1)/(\2)", s)
        if new == s:
            break
        s = new

    # \sqrt{x} / \sqrt[n]{x}
    s = re.sub(r"\\sqrt\s*\[([^{}]*)\]\s*\{([^{}]*)\}", r"root(\1)(\2)", s)
    s = re.sub(r"\\sqrt\s*\{([^{}]*)\}", r"√(\1)", s)

    # 向量、線段、帽子、文字盒子：只保留內容
    for cmd in ("overrightarrow", "overleftarrow", "overline", "underline",
                "vec", "hat", "bar", "mathbb", "mathrm", "mathbf", "text",
                "operatorname"):
        s = re.sub(r"\\%s\s*\{([^{}]*)\}" % cmd, r"\1", s)

    for cmd, repl in sorted(_LATEX_SYMBOLS.items(), key=lambda kv: -len(kv[0])):
        s = s.replace(cmd, repl)

    # 上標／下標：^{2} -> ^(2)、_{1} -> _(1)
    s = re.sub(r"\^\s*\{([^{}]*)\}", r"^(\1)", s)
    s = re.sub(r"_\s*\{([^{}]*)\}", r"_(\1)", s)

    # 剩下的排版指令與反斜線命令
    s = re.sub(r"\\(left|right|big|Big|bigg|Bigg|displaystyle|textstyle)\b", "", s)
    s = s.replace(r"\,", " ").replace(r"\;", " ").replace(r"\!", "")
    s = s.replace(r"\ ", " ").replace(r"\\", "\n")
    s = re.sub(r"\\([a-zA-Z]+)", r"\1", s)
    s = s.replace("$", "").replace("{", "").replace("}", "")
    return s


def canonicalize(text):
    """產生比對用字串：去空白與句讀，保留數字、負號、比較符、指數等。"""
    s = text or ""
    for sup, repl in _SUPERSCRIPTS.items():
        s = s.replace(sup, repl)
    s = latex_to_plain(s)
    s = unicodedata.normalize("NFKC", s)
    s = s.lower()

    # 統一等價符號（OCR 與題庫可能用不同字形）
    s = (s.replace("−", "-").replace("–", "-").replace("—", "-")
         .replace("－", "-").replace("×", "*").replace("·", "*").replace("⋅", "*")
         .replace("÷", "/").replace("／", "/").replace("＋", "+")
         .replace("＝", "=").replace("＜", "<").replace("＞", ">")
         .replace("≤", "<=").replace("≥", ">=").replace("≠", "!=")
         .replace("±", "+-"))

    out = []
    for ch in s:
        if ch.isalnum() or _greek_and_cjk(ch) or ch in _KEEP_SYMBOLS:
            out.append(ch)
    text = "".join(out)
    # 句末句號不影響題意；但小數點與運算中的點要保留
    text = re.sub(r"(?<!\d)\.|\.(?!\d)", "", text)
    return text


def strip_leading_number(text):
    """移除題號（1.、第1題、(1)），但不會把 3.14 的小數點誤刪。"""
    return _LEADING_NUM_RE.sub("", (text or "").strip(), count=1).strip()


def parse_options(text):
    """從題目文字拆出選項。

    回傳 (stem, options)；options = [{"label": "A", "text": "..."}]。
    只有偵測到至少兩個選項時才視為選擇題，避免把普通句子誤判。
    """
    raw = (text or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = raw.split("\n")
    found = []          # (line_index, label, option_text)

    for i, line in enumerate(lines):
        m = _OPTION_RE.match(line)
        if not m:
            continue
        label, rest = m.group(1).upper(), (m.group(2) or "").strip()
        # 同一行可能塞了多個選項：A. 1  B. 2  C. 3
        marks = list(_INLINE_OPTION_RE.finditer(line))
        if len(marks) >= 2:
            for j, mk in enumerate(marks):
                end = marks[j + 1].start() if j + 1 < len(marks) else len(line)
                found.append((i, mk.group(1).upper(), line[mk.end():end].strip()))
        else:
            found.append((i, label, rest))

    # 去除重複標籤（同一行重複匹配）
    dedup = []
    seen = set()
    for item in found:
        if item[1] in seen:
            continue
        seen.add(item[1])
        dedup.append(item)
    found = dedup

    if len(found) < 2:
        return raw.strip(), []

    first_line = found[0][0]
    stem = "\n".join(lines[:first_line]).strip()
    # 若選項都集中在同一行，stem 可能含該行前半段；沿用第一個標記前的文字
    if found[0][0] == found[-1][0]:
        line = lines[first_line]
        first_mark = _INLINE_OPTION_RE.search(line)
        if first_mark:
            stem = (stem + "\n" + line[:first_mark.start()]).strip()
    options = [{"label": label, "text": body} for _i, label, body in found]
    return stem, options


def normalize_question(text):
    """題目比對用：LaTeX 轉純文字 → 正規化 → 去題號。"""
    return canonicalize(strip_leading_number(text or ""))


def option_signature(options):
    """把選項轉成可比較的 tuple（標籤 + 正規化內文，依標籤排序）。"""
    if not options:
        return ()
    pairs = []
    for o in options:
        label = (o.get("label") or "").strip().upper()
        body = normalize_question(o.get("text") or "")
        if label or body:
            pairs.append((label, body))
    return tuple(sorted(pairs, key=lambda p: p[0]))


def numeric_signature(text):
    """抽出數字（含正負號）與比較符，避免「3 變 8」「+ 變 -」被當成原題。

    先去掉題號（第 2 題、2.），否則題號會被當成題目裡的數字而誤判。
    """
    s = canonicalize(strip_leading_number(text or ""))
    nums = re.findall(r"[+-]?\d+(?:\.\d+)?", s)
    comps = re.findall(r"<=|>=|!=|=|<|>", s)
    return tuple(nums), tuple(comps)


def has_math_symbols(text):
    s = canonicalize(text or "")
    return bool(re.search(r"[=<>!^√π±*/]|\(|\)", s))


def question_signature(text):
    """完整 signature：題幹 + 選項（若文字中已含選項，先用 parse_options）。"""
    stem, options = parse_options(text or "")
    if options:
        body = normalize_question(stem) + "|" + repr(option_signature(options))
    else:
        body = normalize_question(stem)
    nums, comps = numeric_signature(stem)
    if options:
        opt_nums, opt_comps = numeric_signature(" ".join(o["text"] for o in options))
        nums = nums + opt_nums
        comps = comps + opt_comps
    return body, (nums, comps)


def clean_display(text):
    """顯示用：LaTeX 轉純文字、收斂空白，但保留換行與可讀標點。"""
    s = latex_to_plain(text or "")
    s = unicodedata.normalize("NFKC", s)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()
