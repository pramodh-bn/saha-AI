"""Stage 5 console coach: synchronous whisper suggestions and a summary.

Server-only. Configuration is read at request time:
  FIREWORKS_API_KEY   required; when absent the coach is honestly unavailable
  FIREWORKS_BASE_URL  optional origin override (default api.fireworks.ai);
                      a loopback http origin is accepted for test fakes

Routes (under /api/rehearsal):
  POST /sessions/<id>/coach-whisper  one synchronous suggestion
  GET  /sessions/<id>/coach-summary  counts for the current attempt

No key -> typed 503 ``coach_not_configured`` and no upstream call. The key is
never returned to the browser and never logged.
"""
import copy
import http.client
import json
import logging
import os
import re
import urllib.parse

from flask import Blueprint, jsonify, request

from rehearsal import COACH_HINTS_FALLBACK
import state

DEFAULT_BASE_URL = "https://api.fireworks.ai"
CHAT_COMPLETIONS_PATH = "/inference/v1/chat/completions"
UPSTREAM_TIMEOUT_S = 15
DEFAULT_FIREWORKS_MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1017"
COACH_MAX_TOKENS = 512
COACH_TEMPERATURE = 0.2
COACH_REASONING_EFFORT = "low"
COACH_SYSTEM_PROMPT = (
    "You are a negotiation coach for a job candidate in a live salary call. "
    "Reply with only the exact words the candidate should say next, in the "
    "first person, to the employer. No introduction, no quotation marks, "
    "no advice"
)

LOGGER = logging.getLogger("sahai.coach")

bp = Blueprint("coach", __name__, url_prefix="/api/rehearsal")


def _env(name):
    return os.environ.get(name, "").strip()


def _model():
    return _env("FIREWORKS_MODEL") or DEFAULT_FIREWORKS_MODEL


def _base_url():
    return (_env("FIREWORKS_BASE_URL") or DEFAULT_BASE_URL).rstrip("/")


def _base_is_acceptable(base):
    parts = urllib.parse.urlsplit(base)
    if parts.scheme == "https" and parts.hostname:
        return True
    return parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost")


def _send(url, headers, body):
    """POST JSON and return (status, parsed_json_or_None)."""
    parts = urllib.parse.urlsplit(url)
    conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    path = parts.path or "/"
    if parts.query:
        path = "%s?%s" % (path, parts.query)
    conn = conn_cls(parts.hostname, parts.port, timeout=UPSTREAM_TIMEOUT_S)
    try:
        conn.request("POST", path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        status = resp.status
    except (OSError, http.client.HTTPException):
        return 0, None
    finally:
        conn.close()
    try:
        data = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        data = None
    return status, data


def _latest_turn(attempt):
    turns = attempt.get("user_turns") or []
    if not turns:
        return ""
    latest = turns[-1].get("utterance", "")
    return latest if isinstance(latest, str) else ""


def _context(attempt, turn_number):
    revealed = "revealed" if attempt.get("hidden_need_revealed") else "not yet revealed"
    return (
        "Attempt %s, practice turn %d; hidden need %s."
        % (attempt.get("attempt"), turn_number, revealed)
    )


def _message_and_choice(data):
    """Return (message, choice) from a chat-completions response, or (None, None)."""
    if not isinstance(data, dict):
        return None, None
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return None, None
    choice = choices[0] if isinstance(choices[0], dict) else None
    message = choice.get("message") if choice else None
    return (message if isinstance(message, dict) else None), choice


def _text_from_content(content):
    """Extract final-answer text from a string or structured text blocks."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, dict):
        text = content.get("text")
        return text.strip() if isinstance(text, str) else ""
    if isinstance(content, list):
        parts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            block_type = block.get("type")
            if block_type not in ("text", "output_text"):
                continue
            text = block.get("text")
            if isinstance(text, str) and text.strip():
                parts.append(text.strip())
        return "\n".join(parts).strip()
    return ""


def _suggestion_from(data):
    """Return only the final answer text; never reasoning_content."""
    message, _choice = _message_and_choice(data)
    if message is None:
        return ""
    return _text_from_content(message.get("content"))


def _finish_reason(data):
    _message, choice = _message_and_choice(data)
    reason = choice.get("finish_reason") if choice else None
    return reason if isinstance(reason, str) else ""


def _scalar(value):
    """Return a bounded scalar string for safe diagnostics, else ''."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (str, int, float)):
        return str(value)[:40]
    return ""


def _log_metadata(status, data, note):
    """Log bounded metadata only; never prompts, content, reasoning or secrets."""
    message, choice = _message_and_choice(data)
    content = message.get("content") if message else None
    if isinstance(content, str):
        content_type = "str"
        content_length = len(content)
    elif isinstance(content, list):
        content_type = "list"
        content_length = len(content)
    elif content is None:
        content_type = "none"
        content_length = 0
    else:
        content_type = type(content).__name__
        content_length = 0
    reasoning = message.get("reasoning_content") if message else None
    reasoning_length = len(reasoning) if isinstance(reasoning, str) else 0
    # Only known message field names, never arbitrary provider-controlled keys.
    allowed_keys = ("role", "content", "reasoning_content", "tool_calls")
    message_keys = ",".join(key for key in allowed_keys if message and key in message)
    finish_reason = _scalar(choice.get("finish_reason")) if choice else ""
    code = _scalar(data.get("code")) if isinstance(data, dict) else ""
    provider_status = _scalar(data.get("status")) if isinstance(data, dict) else ""
    error_type = _scalar(data.get("type")) if isinstance(data, dict) else ""
    LOGGER.info(
        "%s status=%s code=%s provider_status=%s type=%s finish_reason=%s "
        "message_keys=%s content_type=%s content_length=%d reasoning_length=%d",
        note, status, code, provider_status, error_type, finish_reason,
        message_keys, content_type, content_length, reasoning_length,
    )


def _direct_utterance(text):
    """Return only the candidate words, stripping common coach meta labels."""
    if not isinstance(text, str):
        return ""
    value = " ".join(text.strip().split())
    prefix = re.compile(
        r"^\s*(?:suggestion|try saying|try responding|if they deflect,?\s*say|"
        r"alex should|consider|good start|here(?:'s| is) what you could say|"
        r"you (?:could|might|should) say|say|reply|answer)"
        r"\b[\s:,\-\u2013\u2014]*",
        re.IGNORECASE,
    )
    for _ in range(5):
        stripped = prefix.sub("", value).strip()
        if stripped == value:
            break
        value = stripped
    pairs = {'"': '"', "'": "'", "\u201c": "\u201d", "\u2018": "\u2019"}
    for _ in range(3):
        if len(value) >= 2 and value[0] in pairs:
            end = value.find(pairs[value[0]], 1)
            if end > 1:
                value = value[1:end].strip()
                continue
        break
    value = re.sub(
        r"\s+(?:also|and|then)\s*,?\s*(?:you|we)\s+"
        r"(?:should|could|might|need to).*$",
        "", value, flags=re.IGNORECASE,
    ).strip()
    value = re.sub(
        r"\s+(?:also|and)\s*,?\s*(?:pause|wait|consider).*$",
        "", value, flags=re.IGNORECASE,
    ).strip()
    while len(value) >= 2 and value[0] in pairs and value[-1] == pairs[value[0]]:
        value = value[1:-1].strip()
    return value


def _local_fallback(turn_number):
    index = (max(1, turn_number) - 1) % len(COACH_HINTS_FALLBACK)
    return _direct_utterance(COACH_HINTS_FALLBACK[index])


@bp.route("/sessions/<session_id>/coach-whisper", methods=["POST"])
def coach_whisper(session_id):
    session = state.get_session(session_id)
    if session is None:
        return jsonify({"error": "not_found"}), 404
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        body = {}

    key = _env("FIREWORKS_API_KEY")
    if not key:
        return jsonify({
            "status": "unavailable",
            "error": "coach_not_configured",
            "text_practice_available": True,
        }), 503
    base = _base_url()
    if not _base_is_acceptable(base):
        return jsonify({"status": "unavailable", "error": "coach_not_configured"}), 503

    with session["lock"]:
        attempt = session["current"]
        utterance = body.get("utterance")
        if not isinstance(utterance, str) or not utterance.strip():
            utterance = _latest_turn(attempt)
        else:
            utterance = utterance.strip()
        turn_number = len(attempt.get("user_turns") or []) or 1

    payload = {
        "model": _model(),
        "messages": [
            {"role": "system", "content": COACH_SYSTEM_PROMPT},
            {"role": "user", "content": utterance},
        ],
        "max_tokens": COACH_MAX_TOKENS,
        "temperature": COACH_TEMPERATURE,
        "reasoning_effort": COACH_REASONING_EFFORT,
    }
    headers = {
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "User-Agent": "sahai-lite/1.0",
    }
    status, data = _send(
        base + CHAT_COMPLETIONS_PATH, headers,
        json.dumps(payload).encode("utf-8"),
    )
    if status not in (200, 201):
        _log_metadata(status, data, "coach_upstream_unavailable")
        return jsonify({"status": "unavailable", "error": "coach_unavailable"}), 502

    suggestion = _direct_utterance(_suggestion_from(data))
    if not suggestion or _finish_reason(data) == "length":
        # HTTP success with no usable final answer (reasoning-only, empty, or
        # truncated). Keep text practice alive with the deterministic fallback.
        _log_metadata(status, data, "coach_final_answer_missing")
        suggestion = _local_fallback(turn_number)

    accepted = body.get("accepted") is True
    context = _context(attempt, turn_number)
    with session["lock"]:
        coach = attempt.setdefault("coach", {
            "turns_shown": 0, "turns_accepted": 0, "corrections": [],
        })
        coach["turns_shown"] += 1
        coach["turns_accepted"] += 1 if accepted else 0
        if not accepted:
            coach["corrections"].append({
                "turn": coach["turns_shown"],
                "note": suggestion,
            })
    return jsonify({"suggestion": suggestion, "context": context}), 200


@bp.route("/sessions/<session_id>/coach-summary", methods=["GET"])
def coach_summary(session_id):
    session = state.get_session(session_id)
    if session is None:
        return jsonify({"error": "not_found"}), 404
    with session["lock"]:
        attempt = session["current"]
        if session.get("state") not in ("feedback", "ended"):
            return jsonify({
                "error": "summary_not_available",
                "state": session.get("state"),
            }), 409
        coach = attempt.setdefault("coach", {
            "turns_shown": 0, "turns_accepted": 0, "corrections": [],
        })
        return jsonify({
            "turns_shown": coach["turns_shown"],
            "turns_accepted": coach["turns_accepted"],
            "corrections": copy.deepcopy(coach["corrections"]),
        }), 200
