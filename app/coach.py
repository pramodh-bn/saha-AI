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
import urllib.parse

logger = logging.getLogger(__name__)

from flask import Blueprint, jsonify, request

import state

DEFAULT_BASE_URL = "https://api.fireworks.ai"
CHAT_COMPLETIONS_PATH = "/inference/v1/chat/completions"
UPSTREAM_TIMEOUT_S = 15
DEFAULT_MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1017"
COACH_SYSTEM_PROMPT = (
    "You are a discreet negotiation coach whispering to a job candidate during "
    "a live practice call. Suggest one concrete thing they can say or ask next. "
    "Be brief and specific."
)

bp = Blueprint("coach", __name__, url_prefix="/api/rehearsal")


def _env(name):
    return os.environ.get(name, "").strip()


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
    except (OSError, http.client.HTTPException) as exc:
        logger.warning("[coach] connection error posting to %s://%s%s: %s", parts.scheme, parts.hostname, path, exc)
        return 0, None
    finally:
        conn.close()
    try:
        data = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        data = None
    if status not in (200, 201):
        # Log status and safe fields from the response body (never the Authorization header)
        err_info = {}
        if isinstance(data, dict):
            # Log only bounded scalar values; never the raw 'error' object
            # (may contain 'message' that echoes user/request content)
            for k in ("code", "status", "type"):
                v = data.get(k)
                if isinstance(v, (str, int, float)):
                    err_info[k] = v
            error_obj = data.get("error")
            if isinstance(error_obj, dict):
                for k in ("code", "type"):
                    v = error_obj.get(k)
                    if isinstance(v, (str, int, float)):
                        err_info["error." + k] = v
            elif isinstance(error_obj, (str, int)):
                err_info["error"] = error_obj
        logger.warning("[coach] upstream %s://%s returned HTTP %d — %s", parts.scheme, parts.hostname, status, err_info or "(no json body)")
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


def _suggestion_from(data):
    if not isinstance(data, dict):
        return ""
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    choice = choices[0] if isinstance(choices[0], dict) else {}
    # Chat-completions format (message.content)
    message = choice.get("message")
    if isinstance(message, dict):
        content = message.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
    # Text-completions format (text)
    text = choice.get("text")
    if isinstance(text, str) and text.strip():
        return text.strip()
    if choice:
        logger.warning("[coach] unexpected choices[0] keys: %s", list(choice.keys()))
    return ""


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

    model = _env("FIREWORKS_MODEL") or DEFAULT_MODEL
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": COACH_SYSTEM_PROMPT},
            {"role": "user", "content": utterance},
        ],
        "max_tokens": 160,
        "temperature": 0.4,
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
    suggestion = _suggestion_from(data)
    if status not in (200, 201) or not suggestion:
        if status in (200, 201) and not suggestion:
            logger.warning("[coach] HTTP 200 but no suggestion extracted; response keys: %s", list(data.keys()) if isinstance(data, dict) else type(data).__name__)
        return jsonify({"status": "unavailable", "error": "coach_unavailable"}), 502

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
