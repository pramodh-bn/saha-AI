"""Focused offline tests for LITE-S16i/S16k/S16m bounded delete cleanup.

These tests exercise only in-process parsing, retry and pacing. They make no
network calls, read no credentials, and never sleep for real.
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import napster  # noqa: E402
import vendor_store  # noqa: E402


@pytest.mark.parametrize("body", [
    {"statusCode": 400, "error": "Bad Request", "message": "ConnectionNotFound"},
    {"error": {"message": "ConnectionNotFound"}},
    {"detail": {"message": "ConnectionNotFound"}},
    {"details": {"message": "ConnectionNotFound"}},
    {"data": {"message": "ConnectionNotFound"}},
])
def test_exact_message_envelope_is_connection_not_found(body):
    assert napster._is_connection_not_found(body) is True


@pytest.mark.parametrize("body", [
    {"message": "ConnectionNotFound: already gone"},
    {"message": "connectionnotfound"},
    {"message": "Connection not found"},
    {"error": {"message": "ConnectionNotFound: x"}},
    {"error": {"message": "Not ConnectionNotFound"}},
    {"statusCode": 400, "error": "Bad Request", "message": "bad request"},
    {"code": "ConnectionNotFoundExtra"},
    {"message": 123},
    None,
])
def test_message_substrings_and_other_shapes_are_rejected(body):
    assert napster._is_connection_not_found(body) is False


def test_upstream_delete_requires_400_and_exact_message(monkeypatch):
    monkeypatch.setattr(
        napster, "_send",
        lambda *args, **kwargs: (400, {"message": "ConnectionNotFound"}),
    )
    assert napster._upstream_delete("http://loopback", "key", "conn") is True

    monkeypatch.setattr(
        napster, "_send",
        lambda *args, **kwargs: (400, {"message": "ConnectionNotFound: gone"}),
    )
    assert napster._upstream_delete("http://loopback", "key", "conn") is False

    monkeypatch.setattr(
        napster, "_send",
        lambda *args, **kwargs: (500, {"message": "ConnectionNotFound"}),
    )
    assert napster._upstream_delete("http://loopback", "key", "conn") is False


@pytest.mark.parametrize("body,expected", [
    ({"client_destroyed": True}, True),
    ({"client_destroyed": False}, False),
    ({"client_destroyed": "true"}, False),
    ({"client_destroyed": 1}, False),
    ({"client_destroyed": None}, False),
    ({}, False),
    (None, False),
])
def test_cleanup_attestation_is_strict_boolean(body, expected):
    assert napster._cleanup_attested(body) is expected


def test_attested_unknown_400_succeeds(monkeypatch):
    calls = _patch_send_sequence(monkeypatch, [(400, {"statusCode": 400})])
    assert napster._upstream_delete(
        "http://loopback", "key", "conn", allow_unmarked_closed_400=True
    ) is True
    assert len(calls) == 1


def test_unattested_unknown_400_fails_and_retains(monkeypatch):
    session_id = "s16m-attested"
    _seed(session_id, {"dana": "demo"})
    saved, cleared = _patch_handles(monkeypatch)
    _fake_clock(monkeypatch)
    monkeypatch.setattr(napster, "_key_for_purpose", lambda purpose: "same-key")
    monkeypatch.setattr(
        napster, "_send", lambda *args, **kwargs: (400, {"statusCode": 400})
    )

    assert napster.destroy_connection(session_id) == (False, True)
    assert cleared == []
    assert len(saved) == 1
    assert napster._state[session_id]["dana"]["connection"] is not None

    monkeypatch.setattr(napster, "_send", lambda *args, **kwargs: (400, {"statusCode": 400}))
    assert napster.destroy_connection(
        session_id, allow_unmarked_closed_400=True
    ) == (True, False)


def _patch_send_sequence(monkeypatch, responses):
    calls = []

    def fake_send(*args, **kwargs):
        calls.append(args)
        index = min(len(calls) - 1, len(responses) - 1)
        return responses[index]

    monkeypatch.setattr(napster, "_send", fake_send)
    return calls


def test_429_then_200_retries_once_and_succeeds(monkeypatch):
    _, sleeps, _ = _fake_clock(monkeypatch)
    calls = _patch_send_sequence(monkeypatch, [(429, None), (200, None)])
    assert napster._upstream_delete("http://loopback", "key", "conn") is True
    assert len(calls) == 2
    assert sleeps == [pytest.approx(2.10)]


def test_429_then_exact_400_connection_not_found_succeeds(monkeypatch):
    _, sleeps, _ = _fake_clock(monkeypatch)
    calls = _patch_send_sequence(
        monkeypatch,
        [(429, None), (400, {"message": "ConnectionNotFound"})],
    )
    assert napster._upstream_delete("http://loopback", "key", "conn") is True
    assert len(calls) == 2
    assert sleeps == [pytest.approx(2.10)]


def test_429_then_429_stops_after_two_calls(monkeypatch):
    _, sleeps, _ = _fake_clock(monkeypatch)
    calls = _patch_send_sequence(
        monkeypatch,
        [(429, None), (429, None), (200, None)],
    )
    assert napster._upstream_delete("http://loopback", "key", "conn") is False
    assert len(calls) == 2
    assert sleeps == [pytest.approx(2.10)]


def test_non_429_failure_never_retries(monkeypatch):
    _, sleeps, _ = _fake_clock(monkeypatch)
    calls = _patch_send_sequence(monkeypatch, [(500, None)])
    assert napster._upstream_delete("http://loopback", "key", "conn") is False
    assert len(calls) == 1
    assert sleeps == []


def _fake_clock(monkeypatch):
    clock = [100.0]
    sleeps = []
    attempts = []

    monkeypatch.setattr(napster.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(
        napster.time, "sleep",
        lambda seconds: (sleeps.append(seconds), clock.__setitem__(0, clock[0] + seconds)),
    )
    return clock, sleeps, attempts


def _seed(session_id, entries):
    napster._state.clear()
    napster._state[session_id] = {
        avatar: {"connection": {
            "connection_id": "conn-" + avatar,
            "base_url": "http://loopback",
            "purpose": purpose,
        }}
        for avatar, purpose in entries.items()
    }


def _patch_handles(monkeypatch, delete_result=True):
    saved = []
    cleared = []
    monkeypatch.setattr(vendor_store, "load", lambda key: None)
    monkeypatch.setattr(
        vendor_store, "save",
        lambda key, value: saved.append((key, dict(value))),
    )
    monkeypatch.setattr(vendor_store, "clear", lambda key: cleared.append(key))
    return saved, cleared


def test_same_key_two_handles_are_paced(monkeypatch):
    session_id = "s16i-paced"
    _seed(session_id, {"dana": "demo", "alex": "demo"})
    _patch_handles(monkeypatch)
    clock, sleeps, attempts = _fake_clock(monkeypatch)
    monkeypatch.setattr(napster, "_key_for_purpose", lambda purpose: "same-key")

    def fake_delete(base, key, connection_id, allow_unmarked_closed_400=False):
        attempts.append((key, connection_id, clock[0]))
        clock[0] += 0.2
        return True

    monkeypatch.setattr(napster, "_upstream_delete", fake_delete)

    assert napster.destroy_connection(session_id) == (True, False)
    assert len(attempts) == 2
    assert attempts[0][2] == pytest.approx(100.0)
    assert sleeps == [pytest.approx(2.1)]
    assert attempts[1][2] - attempts[0][2] >= 2.0 - 1e-9


def test_different_keys_are_not_delayed(monkeypatch):
    session_id = "s16i-keys"
    _seed(session_id, {"dana": "demo", "alex": "practice"})
    _patch_handles(monkeypatch)
    clock, sleeps, attempts = _fake_clock(monkeypatch)
    keys = {"demo": "demo-key", "practice": "practice-key"}
    monkeypatch.setattr(napster, "_key_for_purpose", lambda purpose: keys[purpose])

    def fake_delete(base, key, connection_id, allow_unmarked_closed_400=False):
        attempts.append((key, connection_id, clock[0]))
        clock[0] += 0.2
        return True

    monkeypatch.setattr(napster, "_upstream_delete", fake_delete)

    assert napster.destroy_connection(session_id) == (True, False)
    assert sleeps == []
    assert sorted(key for key, _, _ in attempts) == ["demo-key", "practice-key"]


def test_pacing_timestamp_starts_after_completed_retry(monkeypatch):
    session_id = "s16m-after-retry"
    _seed(session_id, {"dana": "demo", "alex": "demo"})
    _patch_handles(monkeypatch)
    clock, sleeps, attempts = _fake_clock(monkeypatch)
    monkeypatch.setattr(napster, "_key_for_purpose", lambda purpose: "same-key")

    def slow_delete(base, key, connection_id, allow_unmarked_closed_400=False):
        attempts.append((key, connection_id, clock[0]))
        clock[0] += 2.5  # simulate first request plus bounded 429 retry
        return True

    monkeypatch.setattr(napster, "_upstream_delete", slow_delete)

    assert napster.destroy_connection(
        session_id, allow_unmarked_closed_400=True
    ) == (True, False)
    assert sleeps == [pytest.approx(2.1)]
    first_completed = attempts[0][2] + 2.5
    assert attempts[1][2] - first_completed >= 2.0 - 1e-9


def test_ui_attests_only_after_both_teardown_acks():
    source = (REPO_ROOT / "app" / "ui.py").read_text(encoding="utf-8")
    start = source.index("async function finishTakeMySeatCleanup")
    end = source.index('$("take-my-seat")', start)
    cleanup = source[start:end]
    assert "client_destroyed: true" in cleanup
    ack_index = cleanup.index("waitForDemoDisconnects")
    guard_index = cleanup.index("if (!confirmed)")
    attest_index = cleanup.index("client_destroyed: true")
    assert ack_index < guard_index < attest_index


def test_failure_retains_the_handle(monkeypatch):
    session_id = "s16i-retain"
    _seed(session_id, {"dana": "demo"})
    saved, cleared = _patch_handles(monkeypatch)
    _fake_clock(monkeypatch)
    monkeypatch.setattr(napster, "_key_for_purpose", lambda purpose: "same-key")
    monkeypatch.setattr(napster, "_upstream_delete", lambda *args, **kwargs: False)

    assert napster.destroy_connection(session_id) == (False, True)
    assert cleared == []
    assert len(saved) == 1
    assert saved[0][0] == session_id
    assert saved[0][1]["connection_id"] == "conn-dana"
    assert napster._state[session_id]["dana"]["connection"] is not None
