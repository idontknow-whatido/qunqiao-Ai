"""手寫數字辨識的 Flask Blueprint。"""
from flask import Blueprint, jsonify, request

from .service import DigitError, digit_service

bp = Blueprint("digits", __name__)


def _ok(data=None):
    return jsonify({"ok": True, "data": data})


def _err(message, status=400, code=""):
    payload = {"ok": False, "error": message}
    if code:
        payload["code"] = code
    return jsonify(payload), status


@bp.route("/api/digits/status", methods=["GET"])
def api_digits_status():
    return _ok(digit_service.status())


@bp.route("/api/digits/predict", methods=["POST"])
def api_digits_predict():
    data = request.get_json(silent=True) or {}
    try:
        result = digit_service.predict(data.get("image"))
    except DigitError as exc:
        return _err(exc.message, exc.http_status, exc.code)
    return _ok(result)
