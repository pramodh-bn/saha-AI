"""Stage 2 rehearsal engine: deterministic Alex/Dana negotiation rehearsal.

Offline mode only. The counterpart is a deterministic stand-in: no network,
no model, no paid calls. Sessions live in process memory.

Stage 4A extends each session with up to two compiled synthetic personas and
server-authoritative turns (see ``core.py``); the Stage 1-3 endpoints keep
their original shape and behaviour for bodyless sessions.

Hidden need (composite): a budget constraint and sign-on flexibility. It is
revealed only when a user utterance probes either side, and stays revealed
for the rest of that attempt. Retry starts a fresh attempt at the practice
pivot; earlier attempts are kept unchanged.
"""
import copy
import http.client
import json
import os
import re
import urllib.parse
import uuid

from flask import Blueprint, jsonify, request

import persona
import state

MODE = state.MODE
SCENARIO = state.SCENARIO
VALID_TRANSITIONS = {("demo", "take_my_seat"), ("take_my_seat", "practice")}
BUDGET_TRIGGERS = ("budget", "cost", "price", "afford")
SIGN_ON_TRIGGERS = ("sign-on", "sign on", "signing bonus", "flexible on sign-on", "contract", "terms")

DEFAULT_BASE_URL = "https://api.fireworks.ai"
CHAT_COMPLETIONS_PATH = "/inference/v1/chat/completions"
UPSTREAM_TIMEOUT_S = 15
DEFAULT_FIREWORKS_MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1017"
DANA_SYSTEM_PROMPT = (
    "You are Dana, a hiring manager interviewing a job candidate during a salary "
    "negotiation. You have a hard budget ceiling that you have not disclosed upfront, "
    "and you are flexible on the sign-on bonus if the base salary works for both sides. "
    "Be professional and concise. Reply in 1 to 3 sentences. Ask at most one question per turn."
)

# Stage 15: offline coach hints and scripted debrief so the coaching layer always
# works without credentials or a paid call.
COACH_HINTS_FALLBACK = [
    "Could you share how you arrived at that base range?",
    "What flexibility do you have on the base?",
    "Could we explore a sign-on bonus to bridge the gap?",
]

DEBRIEF_FALLBACK = {
    "summary": (
        "You held your position well in the early turns but conceded the final number "
        "without exploring alternatives. With a small tweak you can close at a higher base."
    ),
    "strengths": [
        "Strong opening anchor — you started above target.",
        "Good use of non-salary levers (sign-on bonus).",
    ],
    "improvements": [
        "Responded to the first counter too quickly; pause before replying.",
        "Missed an opportunity to ask about the comp structure before naming a number.",
    ],
    "scripts": [
        "\"I appreciate the offer — before I respond I'd like to understand the full comp picture. Can you walk me through the bonus and equity?\"",
        "\"I hear $138k is the ceiling. Would you have any flexibility on a performance review at 6 months?\"",
        "\"I want to make this work. If we can get to $142k base I'm ready to sign today.\"",
    ],
}

COACH_SYSTEM_PROMPT = (
    "You are a negotiation coach for a job candidate in a live salary call. "
    "Reply with only the exact words the candidate should say next, in the "
    "first person, to the employer. No introduction, no quotation marks, "
    "no advice"
)

DEBRIEF_SYSTEM_PROMPT = (
    "You are Alex Chen's negotiation coach. Alex just completed a practice session. "
    "Review the transcript and respond with a JSON object with exactly these keys:\n"
    "\"summary\" (2–3 sentence overall assessment),\n"
    "\"strengths\" (array of 2 specific strengths),\n"
    "\"improvements\" (array of 2 areas to work on),\n"
    "\"scripts\" (array of 2–3 exact alternative lines Alex could say).\n"
    "Respond with valid JSON only, no markdown fences."
)

bp = Blueprint("rehearsal", __name__, url_prefix="/api/rehearsal")

# Backwards-compatible accessor used by the Stage 3 Napster adapter.
_get_session = state.get_session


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
    conn_cls = (http.client.HTTPSConnection if parts.scheme == "https"
                else http.client.HTTPConnection)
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


def _dana_reply_from(data):
    if not isinstance(data, dict):
        return ""
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    message = choices[0].get("message") if isinstance(choices[0], dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    return content.strip() if isinstance(content, str) else ""


def _finish_reason(data):
    if not isinstance(data, dict):
        return ""
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return ""
    reason = choices[0].get("finish_reason")
    return reason if isinstance(reason, str) else ""


def _final_text_from(data):
    """Return final-answer text from string or structured text blocks only."""
    if not isinstance(data, dict):
        return ""
    choices = data.get("choices")
    if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
        return ""
    message = choices[0].get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") not in ("text", "output_text"):
                continue
            text = block.get("text")
            if isinstance(text, str) and text.strip():
                parts.append(text.strip())
        return "\n".join(parts).strip()
    return ""


def _build_messages(attempt, probe, was_revealed):
    """Build the messages list for the Fireworks call with persona and history."""
    system_content = DANA_SYSTEM_PROMPT
    if probe and not was_revealed:
        system_content += (
            " The user has just asked about budget or signing bonus. "
            "Disclose that budget is your hard constraint and you are flexible on "
            "sign-on if the base number works for both sides."
        )
    messages = [{"role": "system", "content": system_content}]
    # Append the conversation history from the transcript (prior turns only)
    transcript = attempt.get("transcript") or []
    for entry in transcript:
        role = "user" if entry.get("speaker") == "user" else "assistant"
        messages.append({"role": role, "content": entry.get("utterance", "")})
    # Add the current user utterance (already appended to user_turns)
    user_turns = attempt.get("user_turns") or []
    if user_turns:
        messages.append({"role": "user", "content": user_turns[-1].get("utterance", "")})
    return messages


def _is_probe(utterance):
    text = utterance.lower()
    return any(k in text for k in BUDGET_TRIGGERS) or any(k in text for k in SIGN_ON_TRIGGERS)


def _counterpart_reply(attempt, probe, was_revealed):
    turns = len(attempt["user_turns"])
    if probe and not was_revealed:
        return ("Honestly, budget is my hard constraint, and I'm flexible on sign-on "
                "if the number works for both of us.")
    if attempt["hidden_need_revealed"]:
        return (f"We've already covered the budget and sign-on point (turn {turns}). "
                "What structure would work for you?")
    return "Thanks. What would you need to see to move this forward?"


def _ai_counterpart_reply(attempt, probe, was_revealed):
    """Return (reply_text, ai_reply_bool). Falls back to scripted reply on any failure."""
    key = _env("FIREWORKS_API_KEY")
    if not key:
        return _counterpart_reply(attempt, probe, was_revealed), False
    base = _base_url()
    if not _base_is_acceptable(base):
        return _counterpart_reply(attempt, probe, was_revealed), False
    messages = _build_messages(attempt, probe, was_revealed)
    payload = {
        "model": _model(),
        "messages": messages,
        "max_tokens": 512,
        "temperature": 0.4,
        "reasoning_effort": "low",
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
    reply = _final_text_from(data)
    if status not in (200, 201) or not reply or _finish_reason(data) == "length":
        return _counterpart_reply(attempt, probe, was_revealed), False
    return reply, True


def _fireworks_text(system_prompt, user_content, max_tokens=160, temperature=0.5,
                    reasoning_effort=""):
    """Return one Fireworks completion's final text, or "" when offline/failed."""
    key = _env("FIREWORKS_API_KEY")
    if not key:
        return ""
    base = _base_url()
    if not _base_is_acceptable(base):
        return ""
    payload = {
        "model": _model(),
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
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
        return ""
    return _final_text_from(data)


def _parse_debrief(raw):
    """Parse a debrief JSON object, tolerating markdown fences; None on failure."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1] if "\n" in text else text
        if text.endswith("```"):
            text = text[:-3]
        text = text.strip()
        if text.lower().startswith("json"):
            text = text[4:].strip()
    try:
        parsed = json.loads(text)
    except ValueError:
        return None
    if not isinstance(parsed, dict):
        return None
    required = ("summary", "strengths", "improvements", "scripts")
    if any(key not in parsed for key in required):
        return None
    if not isinstance(parsed["summary"], str) or not parsed["summary"].strip():
        return None
    for key in ("strengths", "improvements", "scripts"):
        value = parsed[key]
        if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
            return None
    return parsed


def _direct_utterance(text):
    """Return only candidate words, stripping common coach meta labels."""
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


def _not_found():
    return jsonify({"error": "not_found"}), 404


def _requested_personas(body):
    """Return (personas, error_response). ``personas`` maps role -> entry."""
    requested = body.get("personas") if isinstance(body, dict) else None
    if requested is None:
        return {}, None
    if not isinstance(requested, dict):
        return None, (jsonify({"error": "persona_unavailable"}), 400)
    bound = {}
    for role in ("body_double", "counterpart"):
        ref = requested.get(role)
        entry = persona.get_persona(ref) if isinstance(ref, str) else None
        if entry is None:
            return None, (jsonify({"error": "persona_unavailable"}), 400)
        if entry["profile"].get("role") != role:
            return None, (jsonify({"error": "persona_role_mismatch"}), 400)
        bound[role] = entry
    return bound, None


@bp.route("/sessions", methods=["POST"])
def create_session():
    body = request.get_json(silent=True)
    if body is None:
        body = {}
    if not isinstance(body, dict):
        body = {}
    personas, error = _requested_personas(body)
    if error is not None:
        return error
    session = state.create_session(personas)
    response = {
        "session_id": session["session_id"],
        "state": "demo",
        "scenario": SCENARIO,
        "mode": MODE,
        "attempt": 1,
    }
    if personas:
        response.update({
            "profile_hashes": state.profile_hashes(session),
            "instruction_hashes": state.instruction_hashes(session),
            "authority_tier": persona.AUTHORITY_TIER,
            "policy_version": state.POLICY_VERSION,
            "next_seq": 1,
        })
    return jsonify(response), 201


@bp.route("/sessions/<session_id>/advance", methods=["POST"])
def advance(session_id):
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    body = request.get_json(silent=True) or {}
    target = body.get("to")
    action = body.get("action")
    with session["lock"]:
        if action == "practice" and session["state"] == "practice":
            # Stage 15 "Practice again" resets the attempt without leaving practice.
            new_attempt = state.new_attempt(session["current"]["attempt"] + 1)
            new_attempt["state"] = "practice"
            session["attempts"].append(new_attempt)
            session["current"] = new_attempt
            session["state"] = "practice"
            return jsonify({"state": "practice", "attempt": new_attempt["attempt"]}), 200
        if not isinstance(target, str) or (session["state"], target) not in VALID_TRANSITIONS:
            return jsonify({"error": "invalid_transition", "from": session["state"], "to": target}), 409
        session["state"] = target
        session["current"]["state"] = target
    return jsonify({"state": target}), 200


@bp.route("/sessions/<session_id>/transcript-record", methods=["POST"])
def transcript_record(session_id):
    """Record one already-final live transcript item without generating a reply.

    Only the browser-owned live transcript may call this. Text is control-cleaned
    and bounded, item ids are idempotent, and no counterpart model is invoked.
    The response never echoes the recorded text.
    """
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        return jsonify({"error": "invalid_record"}), 400
    speaker = body.get("speaker")
    text = body.get("text")
    item_id = body.get("item_id")
    if speaker not in ("user", "assistant"):
        return jsonify({"error": "invalid_speaker"}), 400
    if not isinstance(item_id, str) or not item_id.strip():
        return jsonify({"error": "invalid_item_id"}), 400
    if not isinstance(text, str):
        return jsonify({"error": "invalid_text"}), 400
    cleaned = _clean_recorded_text(text)
    if not cleaned:
        return jsonify({"error": "invalid_text"}), 400
    item_id = item_id.strip()[:200]

    with session["lock"]:
        if session["state"] != "practice":
            return jsonify({"error": "invalid_state", "state": session["state"]}), 409
        attempt = session["current"]
        recorded = attempt.setdefault("recorded_item_ids", [])
        if item_id in recorded:
            return jsonify({"status": "duplicate"}), 200
        if speaker == "user":
            probe = _is_probe(cleaned)
            if probe and not attempt["hidden_need_revealed"]:
                attempt["hidden_need_revealed"] = True
                attempt["revealed_at_seq"] = len(attempt["user_turns"]) + 1
            attempt["user_turns"].append({"utterance": cleaned, "probe": probe})
            attempt["transcript"].append({"speaker": "user", "utterance": cleaned})
            attempt["next_seq"] = len([
                turn for turn in attempt["transcript"] if turn["speaker"] == "user"
            ]) + 1
        else:
            attempt["transcript"].append({
                "speaker": "counterpart", "utterance": cleaned,
            })
        recorded.append(item_id)
    return jsonify({"status": "recorded"}), 200


def _clean_recorded_text(text):
    """Remove control bytes, trim, and bound one transcript utterance."""
    kept = []
    for char in text:
        code = ord(char)
        if code < 32 and char not in ("\n", "\t"):
            continue
        kept.append(char)
    cleaned = "".join(kept).replace("\r", " ").strip()
    return cleaned[:2000].strip()


@bp.route("/sessions/<session_id>/practice", methods=["POST"])
def practice(session_id):
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    body = request.get_json(silent=True) or {}
    utterance = body.get("utterance")
    with session["lock"]:
        if session["state"] != "practice":
            return jsonify({"error": "invalid_state", "state": session["state"]}), 409
        if not isinstance(utterance, str) or not utterance.strip():
            return jsonify({"error": "invalid_utterance"}), 400
        utterance = utterance.strip()
        attempt = session["current"]
        was_revealed = attempt["hidden_need_revealed"]
        probe = _is_probe(utterance)
        if probe and not was_revealed:
            attempt["hidden_need_revealed"] = True
            attempt["revealed_at_seq"] = len(attempt["user_turns"]) + 1
        attempt["user_turns"].append({"utterance": utterance, "probe": probe})
        reply, ai_reply = _ai_counterpart_reply(attempt, probe, was_revealed)
        attempt["transcript"].append({"speaker": "user", "utterance": utterance})
        attempt["transcript"].append({"speaker": "counterpart", "utterance": reply})
        attempt["next_seq"] = len([
            turn for turn in attempt["transcript"] if turn["speaker"] == "user"
        ]) + 1
        return jsonify({
            "counterpart_reply": reply,
            "hidden_need_revealed": attempt["hidden_need_revealed"],
            "ai_reply": ai_reply,
        }), 200


@bp.route("/sessions/<session_id>/coach-hint", methods=["GET"])
def coach_hint(session_id):
    """Stage 15: one coaching tip for Alex after the latest exchange."""
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    with session["lock"]:
        if session["state"] != "practice":
            return jsonify({"error": "invalid_state", "state": session["state"]}), 409
        attempt = session["current"]
        transcript = attempt["transcript"]
        last_user = ""
        last_counterpart = ""
        for entry in reversed(transcript):
            if entry.get("speaker") == "user" and not last_user:
                last_user = entry.get("utterance", "")
            elif entry.get("speaker") == "counterpart" and not last_counterpart:
                last_counterpart = entry.get("utterance", "")
            if last_user and last_counterpart:
                break
        turn_number = max(1, len(attempt["user_turns"]))
        user_content = (
            'Alex said: "%s"\nDana replied: "%s"\n\nWhat is your coaching tip for Alex?'
            % (last_user, last_counterpart)
        )
        hint = _direct_utterance(_fireworks_text(
            COACH_SYSTEM_PROMPT, user_content,
            max_tokens=512, temperature=0.2, reasoning_effort="low",
        ))
        if not hint:
            hint = COACH_HINTS_FALLBACK[(turn_number - 1) % len(COACH_HINTS_FALLBACK)]
        return jsonify({"hint": hint}), 200


@bp.route("/sessions/<session_id>/debrief", methods=["GET"])
def debrief(session_id):
    """Stage 15: end-of-practice debrief after at least six user turns."""
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    with session["lock"]:
        if session["state"] != "practice":
            return jsonify({"error": "invalid_state", "state": session["state"]}), 409
        attempt = session["current"]
        if len(attempt["user_turns"]) < 6:
            return jsonify({"error": "not enough turns"}), 400
        lines = []
        for entry in attempt["transcript"]:
            who = "Alex" if entry.get("speaker") == "user" else "Dana"
            lines.append("%s: %s" % (who, entry.get("utterance", "")))
        user_content = "\n".join(lines)
        parsed = _parse_debrief(
            _fireworks_text(
                DEBRIEF_SYSTEM_PROMPT, user_content,
                max_tokens=600, temperature=0.3, reasoning_effort="low",
            )
        )
        if parsed is None:
            parsed = copy.deepcopy(DEBRIEF_FALLBACK)
        return jsonify(parsed), 200


@bp.route("/sessions/<session_id>/webcam-token", methods=["POST"])
def webcam_token(session_id):
    """Record a browser camera/microphone decision.

    Denial is a normal outcome: text practice stays available either way. A
    token is only minted when the camera is granted; it is a local, synthetic
    placeholder and is never a vendor credential.
    """
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        body = {}
    camera = body.get("camera", "denied")
    microphone = body.get("microphone", "denied")
    if camera not in ("granted", "denied") or microphone not in ("granted", "denied"):
        return jsonify({"error": "invalid_permission"}), 400
    with session["lock"]:
        attempt = session["current"]
        attempt["webcam"] = {
            "camera": camera,
            "microphone": microphone,
            "text_practice_available": True,
        }
    response = {
        "camera": camera,
        "microphone": microphone,
        "text_practice_available": True,
    }
    if camera == "granted":
        response["token"] = "webcam_" + uuid.uuid4().hex
    return jsonify(response), 200


@bp.route("/sessions/<session_id>/feedback", methods=["POST"])
def feedback(session_id):
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    with session["lock"]:
        if session["state"] not in ("practice", "feedback"):
            return jsonify({"error": "invalid_state", "state": session["state"]}), 409
        attempt = session["current"]
        if attempt["evidence_score"] is None:
            turns = attempt["user_turns"]
            probes = sum(1 for turn in turns if turn["probe"])
            attempt["evidence"] = [
                {
                    "utterance": turn["utterance"],
                    "note": ("probed the hidden need (budget and/or sign-on)" if turn["probe"]
                             else "exploratory turn, no probe of the hidden need"),
                }
                for turn in turns
            ]
            attempt["evidence_score"] = min(100, 15 * len(turns) + 30 * probes)
        if not attempt["feedback_recorded"]:
            for turn in attempt["user_turns"]:
                state.append_evidence(session, {
                    "record_type": "feedback_quote",
                    "attempt": attempt["attempt"],
                    "attempt_id": attempt["attempt_id"],
                    "quote": turn["utterance"],
                })
            attempt["feedback_recorded"] = True
        session["state"] = "feedback"
        attempt["state"] = "feedback"
        return jsonify({
            "state": "feedback",
            "attempt": attempt["attempt"],
            "evidence_score": attempt["evidence_score"],
            "evidence": copy.deepcopy(attempt["evidence"]),
        }), 200


@bp.route("/sessions/<session_id>/retry", methods=["POST"])
def retry(session_id):
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    with session["lock"]:
        if session["state"] != "feedback":
            return jsonify({"error": "invalid_state", "state": session["state"]}), 409
        new_attempt = state.new_attempt(session["current"]["attempt"] + 1)
        new_attempt["state"] = "practice"
        session["attempts"].append(new_attempt)
        session["current"] = new_attempt
        session["state"] = "practice"
        return jsonify({
            "state": "practice",
            "attempt": new_attempt["attempt"],
            "pivot_restored": True,
            "pivot": copy.deepcopy(session["pivot"]),
        }), 200


@bp.route("/sessions/<session_id>", methods=["GET"])
def get_session(session_id):
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    with session["lock"]:
        return jsonify(state.snapshot(session)), 200


@bp.route("/sessions/<session_id>/attempts", methods=["GET"])
def list_attempts(session_id):
    session = state.get_session(session_id)
    if session is None:
        return _not_found()
    with session["lock"]:
        return jsonify(state.attempts_view(session)), 200
