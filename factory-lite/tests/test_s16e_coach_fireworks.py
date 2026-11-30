"""Focused behavior tests for LITE-S16e-COACH-FIREWORKS-01.

Covers the Fireworks coach model configuration and response handling:
- default model and FIREWORKS_MODEL override in the request payload;
- low reasoning effort, 512-token bound, conservative temperature;
- ordinary string content and structured text blocks;
- reasoning-only and length-exhausted responses fall back locally (HTTP 200);
- diagnostics contain metadata only, never prompts/content/reasoning;
- existing coach and debrief behavior still works.

No network: ``_send`` is replaced with a local fake. No live or paid calls.
"""
import json
import logging
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import coach  # noqa: E402
import main  # noqa: E402
import rehearsal  # noqa: E402

main.app.config.update(TESTING=True)
CLIENT = main.app.test_client()

DEFAULT_MODEL = "accounts/fireworks/models/deepseek-v4p1-flash-1017"


def _new_session():
    response = CLIENT.post("/api/rehearsal/sessions", json={})
    assert response.status_code == 201
    return response.get_json()["session_id"]


def _practice_session(user_turns=0):
    session_id = _new_session()
    for target in ("take_my_seat", "practice"):
        advanced = CLIENT.post(
            "/api/rehearsal/sessions/%s/advance" % session_id,
            json={"to": target},
        )
        assert advanced.status_code == 200
    for index in range(user_turns):
        practiced = CLIENT.post(
            "/api/rehearsal/sessions/%s/practice" % session_id,
            json={"utterance": "turn %d budget and sign-on?" % (index + 1)},
        )
        assert practiced.status_code == 200
    return session_id


def _completion(content=None, finish_reason="stop", reasoning=None):
    message = {"role": "assistant"}
    if content is not None:
        message["content"] = content
    if reasoning is not None:
        message["reasoning_content"] = reasoning
    return 200, {
        "choices": [{"index": 0, "message": message, "finish_reason": finish_reason}]
    }


def _capture_send(monkeypatch, response):
    captured = {}

    def fake_send(url, headers, body):
        captured["url"] = url
        captured["headers"] = headers
        captured["payload"] = json.loads(body)
        return response

    monkeypatch.setattr(coach, "_send", fake_send)
    return captured


def _whisper(session_id, utterance="What budget range is workable?"):
    return CLIENT.post(
        "/api/rehearsal/sessions/%s/coach-whisper" % session_id,
        json={"utterance": utterance},
    )


def test_default_model_and_bounded_reasoning_payload(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    monkeypatch.delenv("FIREWORKS_MODEL", raising=False)
    captured = _capture_send(monkeypatch, _completion("Ask for the full comp picture."))
    session_id = _new_session()

    response = _whisper(session_id)

    assert response.status_code == 200
    payload = captured["payload"]
    assert payload["model"] == DEFAULT_MODEL
    assert payload["reasoning_effort"] == "low"
    assert payload["max_tokens"] == 512
    assert 0 <= payload["temperature"] <= 0.3
    assert captured["headers"]["Authorization"] == "Bearer unit-test-key"


def test_fireworks_model_env_override(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    monkeypatch.setenv("FIREWORKS_MODEL", "accounts/fireworks/models/override-coach")
    captured = _capture_send(monkeypatch, _completion("Try a question."))
    session_id = _new_session()

    response = _whisper(session_id)

    assert response.status_code == 200
    assert captured["payload"]["model"] == "accounts/fireworks/models/override-coach"


def test_string_content_is_the_suggestion(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    _capture_send(monkeypatch, _completion("Pause, then ask about the bonus structure."))
    session_id = _new_session()

    response = _whisper(session_id)
    body = response.get_json()

    assert response.status_code == 200
    assert body["suggestion"] == "Pause, then ask about the bonus structure."
    assert body["context"]


def test_structured_text_blocks_are_extracted_without_reasoning(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    content = [
        {"type": "reasoning", "text": "SECRET_REASONING_BLOCK"},
        {"type": "text", "text": "Anchor above target before conceding."},
        {"type": "output_text", "text": "Then pivot to sign-on."},
    ]
    _capture_send(monkeypatch, _completion(content))
    session_id = _new_session()

    response = _whisper(session_id)
    suggestion = response.get_json()["suggestion"]

    assert response.status_code == 200
    assert "Anchor above target before conceding." in suggestion
    assert "Then pivot to sign-on." in suggestion
    assert "SECRET_REASONING_BLOCK" not in suggestion


def test_reasoning_only_response_returns_local_fallback(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    _capture_send(
        monkeypatch,
        _completion(content=[], finish_reason="length", reasoning="SECRET_THINKING"),
    )
    session_id = _new_session()

    response = _whisper(session_id)
    body = response.get_json()

    assert response.status_code == 200
    assert body["suggestion"] == rehearsal.COACH_HINTS_FALLBACK[0]
    assert "SECRET_THINKING" not in body["suggestion"]


def test_length_exhaustion_with_partial_content_returns_local_fallback(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    _capture_send(
        monkeypatch,
        _completion("This sentence is cut off before the", finish_reason="length"),
    )
    session_id = _new_session()

    response = _whisper(session_id)
    body = response.get_json()

    assert response.status_code == 200
    assert body["suggestion"] == rehearsal.COACH_HINTS_FALLBACK[0]


def test_diagnostics_log_metadata_only(monkeypatch, caplog):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    response_data = _completion(
        content=[],
        finish_reason="length",
        reasoning="SECRET_REASONING_TEXT",
    )
    response_data[1]["choices"][0]["message"]["provider_private_key_name"] = "SECRET_KEY_NAME"
    _capture_send(monkeypatch, response_data)
    session_id = _new_session()

    with caplog.at_level(logging.INFO, logger="sahai.coach"):
        response = _whisper(session_id, utterance="SECRET_UTTERANCE_TEXT")

    assert response.status_code == 200
    logged = caplog.text
    assert "finish_reason=length" in logged
    assert "content_type=list" in logged
    assert "message_keys=role,content,reasoning_content" in logged
    assert "SECRET_UTTERANCE_TEXT" not in logged
    assert "SECRET_REASONING_TEXT" not in logged
    assert "SECRET_ANSWER_TEXT" not in logged
    assert "SECRET_KEY_NAME" not in logged
    assert "unit-test-key" not in logged


def test_upstream_error_is_typed_without_raw_error_leak(monkeypatch, caplog):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    _capture_send(monkeypatch, (500, {"error": {"message": "SECRET_PROVIDER_DETAIL"}}))
    session_id = _new_session()

    with caplog.at_level(logging.INFO, logger="sahai.coach"):
        response = _whisper(session_id)

    assert response.status_code == 502
    assert response.get_json()["error"] == "coach_unavailable"
    assert "SECRET_PROVIDER_DETAIL" not in caplog.text


def test_rehearsal_fireworks_text_uses_default_model_and_override(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    monkeypatch.delenv("FIREWORKS_MODEL", raising=False)
    captured = {}

    def fake_send(url, headers, body):
        captured["payload"] = json.loads(body)
        return 200, {
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "Hint text."},
                    "finish_reason": "stop",
                }
            ]
        }

    monkeypatch.setattr(rehearsal, "_send", fake_send)

    text = rehearsal._fireworks_text(
        rehearsal.COACH_SYSTEM_PROMPT,
        "Alex said: hi",
        max_tokens=512,
        temperature=0.2,
        reasoning_effort="low",
    )

    assert text == "Hint text."
    assert captured["payload"]["model"] == DEFAULT_MODEL
    assert captured["payload"]["reasoning_effort"] == "low"
    assert captured["payload"]["max_tokens"] == 512

    monkeypatch.setenv("FIREWORKS_MODEL", "accounts/fireworks/models/rehearsal-override")
    rehearsal._fireworks_text(rehearsal.COACH_SYSTEM_PROMPT, "Alex said: hi")
    assert captured["payload"]["model"] == "accounts/fireworks/models/rehearsal-override"


def test_debrief_still_falls_back_offline(monkeypatch):
    monkeypatch.setattr(rehearsal, "_fireworks_text", lambda *args, **kwargs: "")
    session_id = _practice_session(user_turns=6)

    response = CLIENT.get("/api/rehearsal/sessions/%s/debrief" % session_id)
    body = response.get_json()

    assert response.status_code == 200
    assert sorted(body) == ["improvements", "scripts", "strengths", "summary"]
    assert body["scripts"]


# ---------------------------------------------------------------------------
# Counterpart (Dana) Fireworks path on the same model contract
# ---------------------------------------------------------------------------

def _capture_rehearsal_send(monkeypatch, response):
    captured = {}

    def fake_send(url, headers, body):
        captured["payload"] = json.loads(body)
        return response

    monkeypatch.setattr(rehearsal, "_send", fake_send)
    return captured


def _practice_reply(session_id, utterance="What is the budget?"):
    return CLIENT.post(
        "/api/rehearsal/sessions/%s/practice" % session_id,
        json={"utterance": utterance},
    )


def test_counterpart_default_payload_and_low_reasoning(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    monkeypatch.delenv("FIREWORKS_MODEL", raising=False)
    captured = _capture_rehearsal_send(
        monkeypatch, _completion("Dana's live reply.")
    )
    session_id = _practice_session()

    response = _practice_reply(session_id)
    body = response.get_json()

    assert response.status_code == 200
    assert body["counterpart_reply"] == "Dana's live reply."
    assert body["ai_reply"] is True
    payload = captured["payload"]
    assert payload["model"] == DEFAULT_MODEL
    assert payload["reasoning_effort"] == "low"
    assert payload["max_tokens"] == 512


def test_counterpart_model_env_override(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    monkeypatch.setenv("FIREWORKS_MODEL", "accounts/fireworks/models/counterpart-override")
    captured = _capture_rehearsal_send(monkeypatch, _completion("Override reply."))
    session_id = _practice_session()

    response = _practice_reply(session_id)

    assert response.status_code == 200
    assert captured["payload"]["model"] == "accounts/fireworks/models/counterpart-override"


def test_counterpart_structured_final_content_is_used(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    content = [
        {"type": "reasoning", "text": "SECRET_COUNTERPART_REASONING"},
        {"type": "text", "text": "Structured Dana reply."},
    ]
    _capture_rehearsal_send(monkeypatch, _completion(content))
    session_id = _practice_session()

    response = _practice_reply(session_id)
    body = response.get_json()

    assert response.status_code == 200
    assert body["counterpart_reply"] == "Structured Dana reply."
    assert body["ai_reply"] is True
    assert "SECRET_COUNTERPART_REASONING" not in body["counterpart_reply"]


def test_counterpart_reasoning_only_falls_back_without_live(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    _capture_rehearsal_send(
        monkeypatch,
        _completion(content=[], finish_reason="length", reasoning="SECRET_DANA_THINKING"),
    )
    session_id = _practice_session()

    response = _practice_reply(session_id)
    body = response.get_json()

    assert response.status_code == 200
    assert body["ai_reply"] is False
    assert body["counterpart_reply"] == (
        "Honestly, budget is my hard constraint, and I'm flexible on sign-on "
        "if the number works for both of us."
    )
    assert "SECRET_DANA_THINKING" not in body["counterpart_reply"]


def test_counterpart_length_exhaustion_falls_back_without_live(monkeypatch):
    monkeypatch.setenv("FIREWORKS_API_KEY", "unit-test-key")
    _capture_rehearsal_send(
        monkeypatch,
        _completion("cut off mid-sentence", finish_reason="length"),
    )
    session_id = _practice_session()

    response = _practice_reply(session_id, utterance="Tell me about the salary.")
    body = response.get_json()

    assert response.status_code == 200
    assert body["ai_reply"] is False
    assert body["counterpart_reply"] == "Thanks. What would you need to see to move this forward?"

