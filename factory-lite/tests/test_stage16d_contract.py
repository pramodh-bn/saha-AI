"""Stage 16d regression contract — demo disconnect + practice allocation.

Task: LITE-S16d-DEMO-DISCONNECT-01. Focused static checks only; no server.

Verifies:
1. take-my-seat sends DELETE /napster-session to backend before advancing.
2. take-my-seat does not advance when DELETE fails (early return on catch).
3. Demo avatar iframes receive {type:"disconnect"} postMessage before DELETE.
4. AVATAR_FRAME_PAGE disconnect handler calls avatar.disconnect() and nulls avatar.
5. Demo loop staggers Alex → Dana with a gap (no simultaneous sends).
6. coach suggestion extraction handles text-completion format (choices[0].text).
7. coach suggestion extraction handles chat-completion format (choices[0].message.content).
8. coach error logging does not log "message" key (may echo user content).
"""
import sys
import unittest
from pathlib import Path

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


if __name__ == "__main__":
    unittest.main()
