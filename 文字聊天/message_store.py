"""已生成 AI 回答的伺服器端訊息註冊。

只儲存「完成的 AI 回答」，不儲存使用者訊息。每則回答有不可猜測的
message_id，匯出 Word 時依 id 取回原文，不重新呼叫模型。

資料只屬於目前的 Flask session（chat_sid）與 conversation_id；
跨學生或跨對話匯出會回 403。
"""
import json
import os
import re
import time
import uuid
from datetime import datetime, timezone

from flask import session

import config


class MessageError(RuntimeError):
    def __init__(self, code, message, http_status=403):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def _root():
    return config.CHAT_MESSAGE_DIR


def ensure_session_id():
    sid = session.get("chat_sid")
    if not sid:
        sid = uuid.uuid4().hex
        session["chat_sid"] = sid
    return sid


def normalize_conversation_id(value):
    text = str(value or "").strip()
    if not text:
        return ""
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", text):
        return ""
    return text


def _message_path(message_id):
    if not re.fullmatch(r"msg_[0-9a-f]{32}", str(message_id or "")):
        raise MessageError("invalid_message", "訊息識別碼不正確。", 400)
    return os.path.join(_root(), message_id + ".json")


def _cleanup():
    hours = config.CHAT_MESSAGE_RETENTION_HOURS
    if hours <= 0 or not os.path.isdir(_root()):
        return
    cutoff = time.time() - hours * 3600
    for name in os.listdir(_root()):
        if not name.endswith(".json"):
            continue
        path = os.path.join(_root(), name)
        try:
            if os.path.getmtime(path) < cutoff:
                os.remove(path)
        except OSError:
            pass


def save_message(kind, content, title="", question="", metadata=None, conversation_id=""):
    os.makedirs(_root(), exist_ok=True)
    _cleanup()
    message_id = "msg_" + uuid.uuid4().hex
    payload = {
        "id": message_id,
        "kind": str(kind or "chat"),
        "content": str(content or ""),
        "title": str(title or "")[:200],
        "question": str(question or "")[:4000],
        "metadata": metadata if isinstance(metadata, dict) else {},
        "owner_sid": ensure_session_id(),
        "conversation_id": normalize_conversation_id(conversation_id),
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "role": "assistant",
    }
    path = _message_path(message_id)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False)
    os.replace(tmp, path)
    return payload


def get_message(message_id, conversation_id=""):
    path = _message_path(message_id)
    if not os.path.isfile(path):
        raise MessageError("message_not_found", "找不到這則回答，可能已過期。", 404)
    try:
        with open(path, encoding="utf-8") as fh:
            message = json.load(fh)
    except (OSError, ValueError):
        raise MessageError("message_broken", "回答資料損壞，請重新產生。", 500)
    if not isinstance(message, dict):
        raise MessageError("message_broken", "回答資料損壞，請重新產生。", 500)
    if message.get("owner_sid") != ensure_session_id():
        raise MessageError("message_forbidden", "這則回答不屬於目前的學生。", 403)
    cid = normalize_conversation_id(conversation_id)
    if cid and message.get("conversation_id") and cid != message.get("conversation_id"):
        raise MessageError("message_forbidden", "這則回答不屬於目前的對話。", 403)
    return message


def delete_message(message_id):
    path = _message_path(message_id)
    if os.path.isfile(path):
        os.remove(path)
