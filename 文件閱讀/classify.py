"""論文句子的功能分類。

模型：TfidfVectorizer（中文字元 n-gram）＋ LinearSVC 的 Pipeline，
由 train_paper_model.py 依 train.csv 訓練、validation.csv 調參，
最後以 test.csv 做一次測試。模型檔位置由 config.DOC_MODEL_PATH 指定。

推論時除了模型分數，還加入章節與線索規則：
- 摘要整段先標淺黃，若句子有明確發現再疊加淺綠。
- 「研究限制」只標本文／本研究／本模型等自身限制；
  作者回顧前人研究不足時標「其他」，避免把文獻回顧當成自己的限制。
- 圖說由版面規則直接標記。
"""
import json
import math
import os
import re
import threading

import config
from . import labels

_MODEL = None
_MODEL_LOCK = threading.Lock()
_MODEL_ERROR = ""

_PURPOSE_FOR = re.compile(r"為了|为了|旨在|目的在於|目的在于|以.{1,40}為例|以.{1,40}为例")
_PURPOSE_SELF = re.compile(r"(?:本文|本研究|本论文|本論文).{0,30}(?:研究|分析|探討|探讨|研制|研製|构建|構建|提出|建立)")
_PURPOSE_REPRESENT = re.compile(r"以.{1,30}(?:為代表|为代表|作為代表|作为代表).{0,40}(?:研究|分析|探討|探讨|檢驗|检验)")
_METHOD_CUES = re.compile(
    r"採用|采用|使用|利用|基於|基于|構建|构建|建立|選取|选取|資料|资料|數據|数据|算法|模型|"
    r"實驗|实验|檢驗|检验|評定|评定|計算|计算|相關分析|相关分析|改進|改进|加入|設置|设置|"
    r"步驟|步骤|方法|方案|方程|公式|參數|参数|輸入|输入"
)
_FINDING_CUES = re.compile(
    r"結果表明|结果表明|結果顯示|结果显示|研究表明|研究發現|研究发现|說明|说明|可見|可见|"
    r"精度|合格率|誤差|误差|確定性係數|确定性系数|相關係數|相关系数|納什效率係數|纳什效率系数|"
    r"提高|優於|优于|高於|高于|低於|低于|達到|达到|取得.{0,12}精度|為甲級|为甲级|"
    r"相似|偏差|較好|较好|較差|较差|吻合"
)
_FINDING_DATA = re.compile(
    r"\d+(?:\.\d+)?\s*%|(?:為|为|達|达|是)\s*\d+(?:\.\d+)?|"
    r"\d+(?:\.\d+)?\s*(?:m|mm|天|倍|km|萬|万)"
)
_LIMIT_CUES = re.compile(
    r"限制|局限|不足|過擬合|过拟合|誤差|误差|偏差|不能|無法|无法|難以|难以|未考慮|未考虑|"
    r"有待|進一步|进一步|影響.{0,8}精度|影响.{0,8}精度|精度.{0,8}下降|差異|差异"
)
_OWN_SUBJECT = re.compile(
    r"本文|本研究|本論文|本论文|本模型|本方法|該方法|该方法|本方案|該方案|该方案|"
    r"模型|方案|數據|数据|資料|资料|輸入|输入|預報|预报"
)
_OTHER_SUBJECT = re.compile(
    r"前人|學者|学者|文獻|文献|已有研究|已有方法|傳統方法|传统方法|已有成果|"
    r"等指出|等提出|等發現|等发现|等認為|等认为"
)
_OTHER_RESEARCH_LIMIT = re.compile(
    r"(?:前人|學者|学者|文獻|文献|已有研究|已有方法|傳統方法|传统方法|已有成果)"
    r".{0,50}(?:不足|局限|限制|偏差|誤差|误差|未考慮|未考虑|難以|难以)"
)
_BACKGROUND_CUES = re.compile(r"近年來|近年来|隨著|随着|長期以來|长期以来|眾所周知|众所周知|定義|定义|概念|背景")
_RESULT_STRONG = re.compile(
    r"合格率|確定性係數|确定性系数|相關係數|相关系数|平均誤差|平均误差|均方誤差|均方误差|"
    r"預報精度|预报精度|誤差\s*[≤<]|误差\s*[≤<]|\d+(?:\.\d+)?\s*%|為甲級|为甲级"
)
_CITATION_RE = re.compile(r"\[\d+\]")
_INTRO_METHOD = re.compile(r"見表|见表|如表|見下表|见下表|如下表|進行預報檢驗|进行预报检验")
_METHOD_STRONG = re.compile(
    r"採用|采用|使用|選取|选取|構建|构建|建立|實驗|实验|檢驗|检验|計算|计算|演算法|算法|"
    r"模型|方程|公式|參數|参数|改進|改进|加入|設置|设置|"
    r"(?:進行|进行|根據|根据).{0,20}(?:分析|計算|计算|檢驗|检验|評定|评定)"
)


def model_path():
    return config.DOC_MODEL_PATH


def model_available():
    return bool(os.path.isfile(model_path()))


def load_model():
    global _MODEL, _MODEL_ERROR
    if _MODEL is not None:
        return _MODEL
    with _MODEL_LOCK:
        if _MODEL is not None:
            return _MODEL
        if not model_available():
            _MODEL_ERROR = "找不到論文分類模型，請先執行 python 文件閱讀/train_paper_model.py"
            return None
        try:
            import joblib
            _MODEL = joblib.load(model_path())
            _MODEL_ERROR = ""
        except Exception as exc:  # 模型損壞不應讓整個網站掛掉
            _MODEL = None
            _MODEL_ERROR = "論文分類模型載入失敗：%s" % exc
        return _MODEL


def model_status():
    load_model()
    return {
        "loaded": _MODEL is not None,
        "path": model_path(),
        "error": _MODEL_ERROR,
        "metrics": read_metrics(),
    }


def read_metrics():
    path = config.DOC_METRICS_PATH
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _model_input(text, section_kind):
    section = "摘要" if section_kind == "abstract" else "正文"
    return "[%s] %s" % (section, text or "")


def predict(text, section_kind):
    """回傳模型標籤、信心與各類分數；模型不存在時回 (None, 0, {})。"""
    model = load_model()
    if model is None or not (text or "").strip():
        return None, 0.0, {}
    try:
        scores = model.decision_function([_model_input(text, section_kind)])[0]
        classes = list(getattr(model, "classes_", []))
        if not classes:
            classifier = model.named_steps.get("svc") if hasattr(model, "named_steps") else None
            classes = list(getattr(classifier, "classes_", []))
        # decision_function 不是機率；用 softmax 當相對信心，僅供顯示與門檻。
        if hasattr(scores, "__len__"):
            values = [float(v) for v in scores]
            top = max(values)
            exps = [math.exp(min(50.0, v - top)) for v in values]
            total = sum(exps) or 1.0
            probs = {classes[i]: exps[i] / total for i in range(min(len(classes), len(values)))}
            best = max(probs, key=probs.get) if probs else None
            return best, probs.get(best, 0.0), probs
        value = float(scores)
        label = classes[0] if classes and value >= 0 else (classes[-1] if classes else None)
        return label, 0.5 + min(0.49, abs(value) / 10.0), {label: 0.5} if label else {}
    except Exception:
        return None, 0.0, {}


def _rule(text, section_kind):
    """回傳 (label, strength, reason)。strength 0～1。"""
    t = text or ""
    if _OTHER_RESEARCH_LIMIT.search(t) and not re.search(r"本文|本研究|本模型|本方法", t):
        return "其他", 0.75, "文獻回顧中的他人研究限制"

    purpose = bool(_PURPOSE_FOR.search(t) or _PURPOSE_SELF.search(t) or _PURPOSE_REPRESENT.search(t))
    method = len(_METHOD_CUES.findall(t))
    finding = len(_FINDING_CUES.findall(t))
    data = bool(_FINDING_DATA.search(t))
    limit = len(_LIMIT_CUES.findall(t))
    existing_work = bool(re.search(r"現有|现有|已有|傳統|传统|前人|文獻|文献", t))
    own = bool(re.search(r"本文|本研究|本論文|本论文|本模型|本方法|該方法|该方法|本方案|該方案|该方案", t))
    own = own or (bool(_OWN_SUBJECT.search(t)) and not existing_work)
    background = len(_BACKGROUND_CUES.findall(t))

    # 文獻回顧：有引用編號、主語是他人，且不是本文做法。
    if (_CITATION_RE.search(t) and not re.search(r"本文|本研究|本論文|本论文", t)
            and re.search(r"學者|学者|前人|文獻|文献|等指出|等提出|等發現|等发现|研究|分析", t)):
        return "其他", 0.7, "文獻回顧"

    # 先判斷結果，避免「預報誤差 ≤ …、合格率 …」這類結果句被「誤差」二字誤判成限制。
    if _INTRO_METHOD.search(t) and section_kind in ("method", "results") and not _FINDING_DATA.search(t):
        return "研究方法", 0.72, "說明資料或檢驗方式"
    if _RESULT_STRONG.search(t) and finding:
        return "主要發現", 0.88, "結果數值或精度指標"

    strong_limit = re.search(
        r"限制|局限|不足|過擬合|过拟合|不能|無法|无法|難以|难以|未考慮|未考虑|差異|差异", t)
    if _LIMIT_CUES.search(t) and (
            (own and (limit >= 2 or strong_limit))
            or (section_kind in ("results", "discussion", "conclusion") and strong_limit)
    ):
        return "研究限制", 0.82 if limit >= 2 else 0.68, "本文方法的限制線索"

    if _PURPOSE_REPRESENT.search(t) and not _FINDING_DATA.search(t):
        return "研究目的", 0.82, "本文以某對象為代表站進行研究"
    if _PURPOSE_FOR.search(t) and method <= 1 and not data:
        return "研究目的", 0.78, "目的／為了／以…為例"
    if _PURPOSE_FOR.search(t) and section_kind == "intro" and method <= 5 and not data:
        return "研究目的", 0.72, "緒論中的研究對象與目的"
    if purpose and section_kind in ("abstract", "intro") and method <= 2 and not data and not _FINDING_CUES.search(t):
        return "研究目的", 0.62, "緒論中的研究目的"

    result_phrase = bool(re.search(
        r"結果表明|结果表明|結果顯示|结果显示|研究表明|研究發現|研究发现|說明|说明|可見|可见|"
        r"相似|較好|较好|較差|较差|吻合|取得了|取得較高|取得较高", t))
    if finding and ((data and section_kind in ("abstract", "results", "conclusion", "discussion"))
                    or result_phrase):
        return "主要發現", 0.86, "結果數值或結果用語"

    if method >= 2:
        return "研究方法", 0.78, "方法步驟線索"
    if method == 1 and section_kind == "method":
        return "研究方法", 0.64, "方法章節中的做法"
    if finding and data and section_kind in ("results", "conclusion", "discussion"):
        return "主要發現", 0.66, "結果章節中的發現"
    if background >= 2 and method == 0 and finding == 0:
        return "其他", 0.58, "背景或文獻回顧"
    if data and section_kind in ("results", "conclusion", "abstract"):
        return "主要發現", 0.58, "含結果數值"
    return "其他", 0.3, "沒有明確功能線索"


def classify(text, section_kind="other", is_caption=False):
    """回傳單一句子的標註決策。"""
    text = (text or "").strip()
    if is_caption:
        return {
            "label": "圖說",
            "labels": ["圖說"],
            "confidence": 1.0,
            "model_label": "",
            "model_confidence": 0.0,
            "label_source": "caption",
            "reason": "圖表標題",
            "uncertain": False,
            "highlight": True,
        }

    model_label, model_conf, scores = predict(text, section_kind)
    rule_label, rule_strength, reason = _rule(text, section_kind)

    # 摘要：底色一律是摘要黃；若句子有明確目的／方法／發現，再疊加對應顏色。
    if section_kind == "abstract":
        specific = None
        source = "section"
        confidence = 0.55
        if rule_label in ("研究目的", "研究方法", "主要發現", "研究限制") and rule_strength >= 0.6:
            specific = rule_label
            source = "rule"
            confidence = rule_strength
        elif model_label in ("研究目的", "研究方法", "主要發現") and model_conf >= 0.34:
            specific = model_label
            source = "model"
            confidence = model_conf
        if specific:
            return {
                "label": specific,
                "labels": ["摘要", specific],
                "confidence": round(confidence, 3),
                "model_label": model_label or "",
                "model_confidence": round(model_conf, 3),
                "label_source": source,
                "reason": reason if source == "rule" else "模型在摘要中偵測到功能句",
                "uncertain": confidence < 0.5,
                "highlight": True,
            }
        return {
            "label": "摘要",
            "labels": ["摘要"],
            "confidence": 0.55,
            "model_label": model_label or "",
            "model_confidence": round(model_conf, 3),
            "label_source": "section",
            "reason": "位於摘要章節",
            "uncertain": False,
            "highlight": True,
        }

    # 非摘要：規則明確時優先；否則用模型，但低信心標成其他（不著色）。
    if rule_label != "其他" and rule_strength >= 0.6:
        label = rule_label
        confidence = rule_strength
        source = "rule"
    elif model_label and model_conf >= 0.30:
        label = model_label
        confidence = model_conf
        source = "model"
        reason = "模型預測"
    else:
        label = "其他"
        confidence = max(rule_strength, model_conf * 0.5)
        source = "rule"
    # 模型說限制、但句子主體是他人研究時，不當成本文限制。
    if label == "研究限制" and _OTHER_SUBJECT.search(text) and not re.search(r"本文|本研究|本模型|本方法", text):
        label = "其他"
        source = "rule"
        confidence = 0.55
        reason = "他人研究的限制"
    # 背景／文獻段落常出現「採用、資料、分析」等字，但不是在講本文方法；
    # 沒有明確方法動作時，不要整段誤標成研究方法。
    if section_kind == "other" and label == "研究方法" and not _METHOD_STRONG.search(text):
        label = "其他"
        source = "rule"
        confidence = 0.45
        reason = "背景段落，沒有明確方法動作"
    if (section_kind == "intro" and label == "研究方法"
            and not _METHOD_STRONG.search(text)
            and not re.search(r"本文|本研究|本論文|本论文", text)):
        label = "其他"
        source = "rule"
        confidence = 0.45
        reason = "緒論背景，沒有明確方法動作"
    return {
        "label": label,
        "labels": [label],
        "confidence": round(float(confidence), 3),
        "model_label": model_label or "",
        "model_confidence": round(model_conf, 3),
        "label_source": source,
        "reason": reason,
        "uncertain": label != "其他" and confidence < 0.45,
        "highlight": label != "其他",
    }


def color(label):
    return labels.color_of(label)
