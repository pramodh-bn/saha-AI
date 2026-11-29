"""Stage 8 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S8-CONTRACT-01. Base: ``b0d47ce`` (``dev-v3`` head after the Stage 8
spec merge). This file is a *deliberately red* contract: every behavioural test
below asserts observable Stage 8 behaviour that does not exist at the base SHA
(``app/ui.py`` has no ``sendCommand`` call, no ``trigger_response`` flag, no
"Skip demo" button, and no scripted 6-turn Alex arc matching the spec). The
module fails before implementation and must pass after it. Only this new test
module is added — no application, helper, docs, spec or status file is touched.

Run with::

    python -m pytest factory-lite/tests/test_stage8_contract.py -v

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **Dana speaks her Fireworks reply.** After ``POST /api/rehearsal/sessions/<id>/practice``
   returns, the UI JavaScript calls ``sendCommand`` with ``trigger_response: true``
   and the ``counterpart_reply`` text. Verified by static source inspection of
   ``app/ui.py``.

2. **Demo loop — 6 Alex utterances.** The demo screen plays 6 scripted Alex turns
   in sequence. The exact utterance strings defined in the Stage 8 spec must all
   appear in ``app/ui.py``. A loop or sequential-dispatch mechanism must also be
   present.

3. **Skip demo.** A "Skip demo" affordance (button or link) must exist in the demo
   screen HTML within ``app/ui.py``.

4. **Dana's avatar speaks in demo.** The ``sendCommand`` call that triggers avatar
   speech is reachable from the demo path, not only the practice path.

5. **No regression.** The certified Stage 5, Stage 6, and Stage 7 contract modules
   still exit 0 on the same tree.

All tests in this file are static — they read ``app/ui.py`` directly and do not
start a live server.
"""
import re
import socket
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UI_PY = REPO_ROOT / "app" / "ui.py"

STAGE5_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage5_contract.py"
STAGE6_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage6_contract.py"
STAGE7_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage7_contract.py"

DOCUMENTED_PORT = 8000

# The exact Alex utterances from the Stage 8 spec (turn order 1-6).
ALEX_UTTERANCES = [
    "Hi Dana, I'm really excited about this role. I was expecting something in the range of $145,000 — does that work for the team?",
    "I appreciate you saying that. Can I ask what's most important to you in reaching an agreement today?",
    "That's helpful context. I want to make sure this works for both of us — what does the budget look like on your end?",
    "I understand there's a ceiling. Given that, I'm flexible on structure — would a sign-on bonus help bridge the gap?",
    "That sounds like it could work. If we landed at $138,000 base plus a $10,000 sign-on, would that clear the threshold for you?",
    "Great — I think we have a deal. Thanks for working through this with me, Dana.",
]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _ui_source():
    """Return the full text of app/ui.py."""
    return UI_PY.read_text(encoding="utf-8")


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


# ---------------------------------------------------------------------------
# Requirement 1: sendCommand with trigger_response in practice reply handler
# ---------------------------------------------------------------------------

class TestSendCommandOnPracticeReply(unittest.TestCase):
    """Verify that app/ui.py calls sendCommand when the practice route returns a counterpart_reply.

    Stage 7 delivers Dana's reply as a text string; Stage 8 bridges that text
    to Dana's Napster avatar. The frontend must call the Napster Companion SDK's
    sendCommand after receiving counterpart_reply with trigger_response: false
    (P0 ruling 2026-11-29) so the avatar speaks the text without generating
    an extra LLM follow-up turn.
    """

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()

    def test_ui_py_exists(self):
        """app/ui.py must exist — static tests depend on reading it."""
        self.assertTrue(UI_PY.is_file(), "app/ui.py not found at %s" % UI_PY)

    def test_send_command_call_present(self):
        """app/ui.py must contain a sendCommand call (Napster Companion SDK)."""
        self.assertIn(
            "sendCommand",
            self.source,
            "app/ui.py has no sendCommand call; Stage 8 requires wiring "
            "counterpart_reply to the Napster avatar via sendCommand",
        )

    def test_trigger_response_false_present(self):
        """The sendCommand call must use trigger_response: false.

        P0 architectural ruling (2026-11-29): trigger_response:true caused the
        Napster agent to generate its own LLM turn after speaking each committed
        line, making the audio diverge from the Sah transcript. The flag is now
        false so the avatar speaks the text and stops without improvising.
        """
        self.assertIn(
            "trigger_response: false",
            self.source,
            "app/ui.py does not set trigger_response: false in the sendCommand call; "
            "the avatar must speak committed text only and must not generate an extra LLM turn",
        )
        self.assertNotIn(
            "trigger_response: true",
            self.source,
            "app/ui.py still contains trigger_response: true; the P0 fix must have been reverted",
        )

    def test_send_message_type_present(self):
        """The sendCommand call must use type: 'send_message'."""
        self.assertIn(
            "send_message",
            self.source,
            "app/ui.py does not set type: 'send_message' for sendCommand; "
            "the Napster SDK requires this type to route text to the avatar",
        )

    def test_counterpart_reply_wired_to_send_command(self):
        """The practice reply handler must pass counterpart_reply (or its local
        variable) to sendCommand.  We accept any JS identifier that carries the
        reply text — the most natural names are counterpartReply, counterpart_reply,
        or reply.  At minimum, sendCommand and trigger_response must appear in the
        same script block so they form a coherent call.
        """
        # Both sendCommand and trigger_response must be in the same <script> block.
        # Split on <script and check each block.
        blocks = re.split(r"<script[\s>]", self.source, flags=re.IGNORECASE)
        paired = any(
            "sendCommand" in block and "trigger_response" in block
            for block in blocks
        )
        self.assertTrue(
            paired,
            "sendCommand and trigger_response: true do not appear in the same "
            "<script> block; they must be co-located so the avatar receives the reply",
        )


# ---------------------------------------------------------------------------
# Requirement 2: 6 scripted Alex utterances in the demo loop
# ---------------------------------------------------------------------------

class TestDemoLoopAlexUtterances(unittest.TestCase):
    """Verify that all 6 scripted Alex utterances from the spec appear in
    app/ui.py, and that a loop or sequential dispatch mechanism is present.

    The demo loop plays back Alex's 6-turn scripted negotiation arc.  Each
    utterance is sent to POST /practice as if the user typed it; both Alex's
    avatar and Dana's avatar speak.  The exact strings are fixed by the spec.
    """

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()

    def test_alex_utterance_1(self):
        """Turn 1: Alex's opening offer ($145,000) must appear in app/ui.py."""
        self.assertIn(
            ALEX_UTTERANCES[0],
            self.source,
            "Alex turn-1 utterance not found in app/ui.py",
        )

    def test_alex_utterance_2(self):
        """Turn 2: Alex asks what's most important to Dana."""
        self.assertIn(
            ALEX_UTTERANCES[1],
            self.source,
            "Alex turn-2 utterance not found in app/ui.py",
        )

    def test_alex_utterance_3(self):
        """Turn 3: Alex asks about the budget."""
        self.assertIn(
            ALEX_UTTERANCES[2],
            self.source,
            "Alex turn-3 utterance not found in app/ui.py",
        )

    def test_alex_utterance_4(self):
        """Turn 4: Alex proposes a sign-on bonus structure."""
        self.assertIn(
            ALEX_UTTERANCES[3],
            self.source,
            "Alex turn-4 utterance not found in app/ui.py",
        )

    def test_alex_utterance_5(self):
        """Turn 5: Alex proposes $138k base + $10k sign-on."""
        self.assertIn(
            ALEX_UTTERANCES[4],
            self.source,
            "Alex turn-5 utterance not found in app/ui.py",
        )

    def test_alex_utterance_6(self):
        """Turn 6: Alex closes the deal."""
        self.assertIn(
            ALEX_UTTERANCES[5],
            self.source,
            "Alex turn-6 utterance not found in app/ui.py",
        )

    def test_all_six_utterances_present(self):
        """All 6 scripted Alex utterances must appear in app/ui.py."""
        missing = [u for u in ALEX_UTTERANCES if u not in self.source]
        self.assertEqual(
            missing,
            [],
            "The following Alex utterances are missing from app/ui.py:\n"
            + "\n".join("  - %r" % u for u in missing),
        )

    def test_demo_loop_mechanism_present(self):
        """A loop or sequential-dispatch mechanism for the 6 demo turns must
        exist in app/ui.py.  Accept forEach, for loop, recursive step function,
        or an array of turns iterated by index.
        """
        has_loop = any(
            token in self.source
            for token in (
                "forEach",
                "for (let",
                "for (var",
                "for(let",
                "for(var",
                "demoTurns",
                "demoSteps",
                "DEMO_TURNS",
                "alexTurns",
                "runDemoTurn",
                "nextTurn",
                "demoStep",
            )
        )
        self.assertTrue(
            has_loop,
            "No demo loop mechanism found in app/ui.py; Stage 8 requires "
            "sequential dispatch of Alex's 6 turns",
        )

    def test_start_demo_trigger_present(self):
        """A 'Start demo' button or equivalent trigger must appear in app/ui.py."""
        self.assertRegex(
            self.source,
            r"[Ss]tart\s+[Dd]emo|startDemo|start-demo",
            "No 'Start demo' trigger found in app/ui.py",
        )


# ---------------------------------------------------------------------------
# Requirement 3: Skip demo button
# ---------------------------------------------------------------------------

class TestSkipDemoButton(unittest.TestCase):
    """Verify that a 'Skip demo' affordance exists in the demo screen HTML.

    The user must be able to bypass the 6-turn loop at any time and jump
    straight to the 'Take my seat' button.
    """

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()

    def test_skip_demo_present(self):
        """A 'Skip demo' button or link must appear in app/ui.py."""
        self.assertRegex(
            self.source,
            r"[Ss]kip\s+[Dd]emo|skipDemo|skip-demo",
            "No 'Skip demo' affordance found in app/ui.py; Stage 8 requires "
            "the user to be able to skip the demo loop",
        )


# ---------------------------------------------------------------------------
# Requirement 4: Dana's avatar speaks in demo (sendCommand reachable from demo)
# ---------------------------------------------------------------------------

class TestDanaAvatarSpeaksInDemo(unittest.TestCase):
    """Verify that Dana's sendCommand call is reachable from the demo path.

    The demo loop calls POST /practice for each Alex turn; Dana's AI reply
    must then be passed to sendCommand so her avatar speaks.  Since this is
    the same sendCommand mechanism as the practice screen, the simplest
    implementation shares a helper function.  We verify that sendCommand and
    the demo loop are both present — co-existence is the minimum static
    signal.
    """

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()

    def test_send_command_and_demo_loop_coexist(self):
        """sendCommand and demo utterances must both be present in app/ui.py."""
        has_send_command = "sendCommand" in self.source
        has_demo_utterance = ALEX_UTTERANCES[0] in self.source
        self.assertTrue(
            has_send_command and has_demo_utterance,
            "Either sendCommand (%s) or the first demo utterance (%s) is missing; "
            "both must be present for Dana's avatar to speak during the demo"
            % (has_send_command, has_demo_utterance),
        )


# ---------------------------------------------------------------------------
# Requirement 5: cumulative Stage 5, 6, 7 guards
# ---------------------------------------------------------------------------

class TestStage8CumulativeGuards(unittest.TestCase):
    """Runs the certified Stage 5, 6, and 7 contracts on the same tree.

    Stage 8 is additive (UI-only changes); prior backend contracts must
    continue to pass unchanged.
    """

    def _run_contract(self, path):
        self.assertTrue(path.is_file(), "%s is missing" % path.name)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", str(path), "-q"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=1800,
        )
        tail = (result.stdout or "")[-6000:] + (result.stderr or "")[-2000:]
        self.assertEqual(result.returncode, 0, "%s regressed:\n%s" % (path.name, tail))

    def test_stage5_stage6_stage7_contracts_still_pass(self):
        """Stage 5, 6, and 7 contract modules must all exit 0 on this tree."""
        if _port_in_use(DOCUMENTED_PORT):
            self.skipTest(
                "documented port %d is already served by another process; the "
                "cumulative guards need the port free to start their own apps"
                % DOCUMENTED_PORT
            )
        self._run_contract(STAGE5_CONTRACT)
        self._run_contract(STAGE6_CONTRACT)
        self._run_contract(STAGE7_CONTRACT)
