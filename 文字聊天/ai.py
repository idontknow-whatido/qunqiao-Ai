"""AI 服務客戶端（OpenAI 相容 chat/completions 介面）。"""
import requests

import config


class AIError(RuntimeError):
    """AI 服務相關錯誤，訊息可直接顯示給使用者。"""


def chat(messages, temperature=None, max_tokens=None, model=None):
    """呼叫對話模型，回傳模型文字。model=None 時使用 config.AI_MODEL。"""
    selected_model = model or config.AI_MODEL
    if not config.AI_API_KEY:
        raise AIError("尚未設定 AI_API_KEY，請在 .env 填入華為雲 MaaS API Key。")
    if not selected_model:
        raise AIError("尚未設定 AI_MODEL，請在 .env 填入華為雲 MaaS 模型 ID。")

    payload = {
        "model": selected_model,
        "messages": messages,
        "stream": False,
        "temperature": config.AI_TEMPERATURE if temperature is None else temperature,
        "max_tokens": config.AI_MAX_TOKENS if max_tokens is None else max_tokens,
    }
    # GLM reasoning 模型用 low 可避免先產生大量 reasoning，回應會快很多。
    if config.AI_REASONING_EFFORT:
        payload["reasoning_effort"] = config.AI_REASONING_EFFORT
    headers = {
        "Authorization": "Bearer " + config.AI_API_KEY,
        "Content-Type": "application/json",
    }

    try:
        resp = requests.post(config.AI_BASE_URL, json=payload, headers=headers, timeout=config.AI_TIMEOUT)
    except requests.exceptions.Timeout:
        raise AIError("AI 服務回應逾時，請稍後再試。")
    except requests.exceptions.RequestException as exc:
        raise AIError("無法連線到 AI 服務：" + str(exc))

    if resp.status_code != 200:
        detail = resp.text[:200].replace("\n", " ")
        raise AIError("AI 服務錯誤（HTTP %s）：%s" % (resp.status_code, detail))

    try:
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise AIError("AI 服務回傳格式異常。")

    if isinstance(content, list):
        content = "".join(
            part.get("text", "") for part in content if isinstance(part, dict)
        )
    if not (content or "").strip():
        raise AIError("AI 回覆為空（可能是 reasoning token 用盡），請重試或調整 AI_MAX_TOKENS。")
    return content
