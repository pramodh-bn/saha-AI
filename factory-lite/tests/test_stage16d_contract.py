"""Stage 16d regression contract — demo disconnect + practice allocation.

Task: LITE-S16d-DEMO-DISCONNECT-01. Static checks + one behavior-level server test.

Verifies:
1. take-my-seat sends DELETE /napster-session to backend before advancing.
2. take-my-seat does not advance when DELETE fails (early return on catch).
3. Demo avatar iframes receive {type:"disconnect"} postMessage before DELETE.
4. AVATAR_FRAME_PAGE disconnect handler calls avatar.disconnect() and nulls avatar.
5. Demo loop staggers Alex -> Dana with a gap (no simultaneous sends).
6. coach suggestion extraction handles text-completion format (choices[0].text).
7. coach suggestion extraction handles chat-completion format (choices[0].message.content).
8. coach error logging does not log "message" key (may echo user content).
9. Behavior: demo allocation -> DELETE -> practice allocation succeeds (not already_connected).
10. Behavior: failed vendor DELETE returns 502 and leaves handle retained.
"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

REPO = Path(__file__).resolve().parents[2]
UI_SRC = (REPO / "app" / "ui.py").read_text(encoding="utf-8")
COACH_SRC = (REPO / "app" / "coach.py").read_text(encoding="utf-8")


def _take_my_seat_handler(src):
    """Return the source of the take-my-seat click handler (up to next top-level listener)."""
    start = src.find('$("take-my-seat").addEventListener')
    # Next top-level handler starts with $(" at column 0
    next_handler = src.find('\n$("', start + 1)
    return src[start:next_handler] if next_handler > 0 else src[start:start + 2000]


class TakeMySeaten(unittest.TestCase):
    def test_calls_backend_delete_before_advance(self):
        """DELETE /napster-session must appear before the first /advance call."""
        handler = _take_my_seat_handler(UI_SRC)
        delete_pos = handler.find('api("DELETE"')
        advance_pos = handler.find('api("POST"', delete_pos)
        self.assertGreater(delete_pos, 0, "DELETE call not found in take-my-seat handler")
        self.assertGreater(advance_pos, delete_pos, "advance POST must come after DELETE")

    def test_returns_on_delete_failure(self):
        """Handler must return early when DELETE throws (not advance)."""
        handler = _take_my_seat_handler(UI_SRC)
        self.assertIn("return;", handler, "take-my-seat handler must early-return on DELETE failure")

    def test_disconnect_sent_to_both_iframes_before_delete(self):
        """Both demo iframes should receive disconnect before the backend DELETE."""
        handler = _take_my_seat_handler(UI_SRC)
        delete_pos = handler.find('api("DELETE"')
        dana_pos = handler.find('"dana-avatar-frame"', 0)
        alex_pos = handler.find('"alex-avatar-frame"', 0)
        self.assertGreater(dana_pos, 0, "dana-avatar-frame not found in take-my-seat handler")
        self.assertGreater(alex_pos, 0, "alex-avatar-frame not found in take-my-seat handler")
        self.assertLess(dana_pos, delete_pos, "dana disconnect must come before DELETE")
        self.assertLess(alex_pos, delete_pos, "alex disconnect must come before DELETE")


class AvatarFrameDisconnect(unittest.TestCase):
    def test_disconnect_handler_calls_avatar_disconnect(self):
        """AVATAR_FRAME_PAGE must call avatar.disconnect() on {type:'disconnect'}."""
        frame_start = UI_SRC.find("AVATAR_FRAME_PAGE")
        self.assertGreater(frame_start, 0)
        frame_src = UI_SRC[frame_start:]
        self.assertIn("avatar.disconnect()", frame_src, "disconnect handler must call avatar.disconnect()")

    def test_disconnect_handler_nulls_avatar(self):
        """AVATAR_FRAME_PAGE must set avatar = null after disconnect."""
        frame_start = UI_SRC.find("AVATAR_FRAME_PAGE")
        frame_src = UI_SRC[frame_start:]
        self.assertIn("avatar = null", frame_src, "disconnect handler must null avatar reference")


class DemoLoopTiming(unittest.TestCase):
    def test_demo_loop_has_intra_turn_gap(self):
        """Demo loop must wait between Alex speak and Dana speak within a turn."""
        loop_start = UI_SRC.find("for (let i = 0; i < DEMO_TURNS.length")
        loop_end = UI_SRC.find("\n    }", loop_start)
        loop_src = UI_SRC[loop_start:loop_end + 10]
        # Must have a setTimeout after sending to alex-avatar-frame
        alex_send = loop_src.find('"alex-avatar-frame", { type: "speak"')
        gap = loop_src.find("setTimeout", alex_send)
        dana_send = loop_src.find('"dana-avatar-frame", { type: "speak"', alex_send)
        self.assertGreater(alex_send, 0, "demo loop must send to alex-avatar-frame")
        self.assertGreater(gap, alex_send, "demo loop must have a setTimeout after Alex speak")
        self.assertGreater(dana_send, gap, "demo loop must send to dana-avatar-frame after the gap")


class CoachSuggestionExtraction(unittest.TestCase):
    def test_handles_chat_completion_format(self):
        """_suggestion_from source must handle choices[0].message.content path."""
        # Static: function must check for message.content
        self.assertIn('message.get("content")', COACH_SRC)

    def test_handles_text_completion_format(self):
        """_suggestion_from source must handle choices[0].text fallback (muse-spark-open)."""
        # Static: function must check for .get("text") after message path
        func_start = COACH_SRC.find("def _suggestion_from")
        func_end = COACH_SRC.find("\ndef ", func_start + 1)
        func_src = COACH_SRC[func_start:func_end]
        self.assertIn('.get("text")', func_src, "_suggestion_from must check choices[0].text")

    def test_returns_empty_guard_present(self):
        """_suggestion_from must have an empty-string return guard."""
        func_start = COACH_SRC.find("def _suggestion_from")
        func_end = COACH_SRC.find("\ndef ", func_start + 1)
        func_src = COACH_SRC[func_start:func_end]
        self.assertIn('return ""', func_src)

    def test_error_logging_excludes_message_key(self):
        """coach.py must not log the 'message' key from upstream errors."""
        # The 'message' field can echo user content; only code/type/status/error safe
        err_log_line = next(
            (line for line in COACH_SRC.splitlines() if '"message"' in line and "err_info" in line),
            None,
        )
        self.assertIsNone(err_log_line, "coach.py must not include 'message' in err_info logging")


APP_DIR = REPO / "app"
_flask_app = None
_flask_available = None


def _check_flask():
    global _flask_available
    if _flask_available is None:
        try:
            import flask  # noqa: F401
            _flask_available = True
        except ImportError:
            _flask_available = False
    return _flask_available


def _get_app():
    global _flask_app
    if _flask_app is None:
        if str(APP_DIR) not in sys.path:
            sys.path.insert(0, str(APP_DIR))
        import main as _main
        _main.app.config["TESTING"] = True
        _flask_app = _main.app
    return _flask_app


MOCK_TOKEN = "tok_test_abc"
MOCK_CONN_ID = "conn_test_123"
MOCK_VENDOR_OK = (200, {"token": MOCK_TOKEN, "connection": {"id": MOCK_CONN_ID}})
MOCK_VENDOR_DELETE_OK = (204, None)
MOCK_VENDOR_DELETE_FAIL = (500, None)


@unittest.skipUnless(_check_flask(), "Flask not installed in this interpreter; run with py -3.12")
class NapsterAllocationCycle(unittest.TestCase):
    """Behavior-level: allocation -> DELETE -> re-allocation uses Flask test client."""

    def setUp(self):
        _get_app()  # ensures APP_DIR is on sys.path
        import state as _state
        import napster as _napster
        _state._sessions.clear()
        _napster._state.clear()

    def _create_session(self):
        import state as _state
        sess = _state.create_session()
        return sess["session_id"]

    def test_delete_then_reallocate_succeeds(self):
        """POST -> DELETE -> POST must return 200 (not 409 already_connected)."""
        app = _get_app()
        sid = self._create_session()
        with app.test_client() as c:
            os.environ["NAPSTER_API_KEY"] = "test_key"
            os.environ["NAPSTER_AGENT_ID"] = "test_agent"
            os.environ["NAPSTER_BASE_URL"] = "https://test.napster.invalid"
            try:
                with patch("napster._send") as mock_send:
                    mock_send.return_value = MOCK_VENDOR_OK
                    r1 = c.post(
                        f"/api/rehearsal/sessions/{sid}/napster-session",
                        json={"channel_type": "webrtc", "avatar": "dana"},
                    )
                    self.assertEqual(r1.status_code, 200, "first allocation failed: %s" % r1.get_json())

                    mock_send.return_value = MOCK_VENDOR_DELETE_OK
                    r2 = c.delete(f"/api/rehearsal/sessions/{sid}/napster-session")
                    self.assertEqual(r2.status_code, 200, "DELETE failed: %s" % r2.get_json())
                    self.assertEqual(r2.get_json().get("status"), "destroyed")

                    mock_send.return_value = MOCK_VENDOR_OK
                    r3 = c.post(
                        f"/api/rehearsal/sessions/{sid}/napster-session",
                        json={"channel_type": "webrtc", "avatar": "dana"},
                    )
                    self.assertEqual(r3.status_code, 200,
                        "re-allocation after DELETE returned %d (expected 200, got %s)" % (
                            r3.status_code, r3.get_json()))
            finally:
                for k in ("NAPSTER_API_KEY", "NAPSTER_AGENT_ID", "NAPSTER_BASE_URL"):
                    os.environ.pop(k, None)

    def test_failed_delete_returns_502_retains_handle(self):
        """When vendor DELETE fails, endpoint returns 502 and handle is retained."""
        app = _get_app()
        sid = self._create_session()
        with app.test_client() as c:
            os.environ["NAPSTER_API_KEY"] = "test_key"
            os.environ["NAPSTER_AGENT_ID"] = "test_agent"
            os.environ["NAPSTER_BASE_URL"] = "https://test.napster.invalid"
            try:
                with patch("napster._send") as mock_send:
                    mock_send.return_value = MOCK_VENDOR_OK
                    c.post(
                        f"/api/rehearsal/sessions/{sid}/napster-session",
                        json={"channel_type": "webrtc", "avatar": "dana"},
                    )
                    mock_send.return_value = MOCK_VENDOR_DELETE_FAIL
                    r2 = c.delete(f"/api/rehearsal/sessions/{sid}/napster-session")
                    self.assertEqual(r2.status_code, 502,
                        "failed vendor DELETE should return 502, got %d" % r2.status_code)
                    data = r2.get_json()
                    self.assertEqual(data.get("connection_retained"), True,
                        "failed teardown must retain handle for retry")
            finally:
                for k in ("NAPSTER_API_KEY", "NAPSTER_AGENT_ID", "NAPSTER_BASE_URL"):
                    os.environ.pop(k, None)


if __name__ == "__main__":
    unittest.main()
