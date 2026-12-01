"""Stage 12 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S12-DEMO-FIX-01. Base: ``e3afa5d`` (``dev-v3`` head at assignment
time). This file is a *deliberately red* contract for the P1 demo fix: the
Stage 11 demo loop asks ``POST /api/rehearsal/sessions/<id>/practice`` for
Dana's line while the session is still in ``demo`` state. The backend answers
``409 invalid_state``, Dana's reply is empty, and the Dana iframe never speaks.
The base SHA still contains that call and has no ``DANA_DEMO_REPLIES`` array, so
the Stage 12 assertions below fail before implementation and must pass after it.
Only this new test module is added -- no application, helper, docs, spec or
status file is touched.

Run with::

    python -m pytest factory-lite/tests/test_stage12_contract.py -v

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **Scripted Dana replies.** ``app/ui.py`` declares ``DANA_DEMO_REPLIES`` as an
   array literal with exactly 6 entries, paired one-to-one with the 6
   ``DEMO_TURNS`` Alex lines and in the same order. The six strings are the
   Stage 12 scripted replies (currency symbols and thousands separators are
   normalised for comparison so ``$138,000`` and ``138,000`` are equivalent).

2. **No practice call in the demo loop.** The ``start-demo`` click handler no
   longer calls ``/practice`` to obtain Dana's line. The demo path is fully
   deterministic and cannot hit the ``409 invalid_state`` failure again.

3. **Dana's iframe speaks every scripted line.** The demo handler posts
   ``{type: "speak", text: <DANA_DEMO_REPLIES[i]>}`` to
   ``dana-avatar-frame`` for the current turn.

4. **No regression.** The certified Stage 5, 6, 7, 8 and 11 contract modules
   still exit 0 on the same tree (skipped when the documented port 8000 is
   already in use, exactly as the earlier cumulative guards do).

All tests are static source inspection of ``app/ui.py``; no server or live SDK
is used except by the cumulative guard's subprocesses.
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
STAGE8_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage8_contract.py"
STAGE11_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage11_contract.py"

DOCUMENTED_PORT = 8000

# The six scripted Dana replies, paired to the six Alex DEMO_TURNS in order.
DANA_DEMO_REPLIES = [
    "Thanks, I appreciate your enthusiasm. We were thinking closer to $138,000 — would that work for you?",
    "What matters most to me is finding someone who can contribute quickly and stay long-term.",
    "Our budget ceiling is $138,000 base. I do have some flexibility on the structure if that helps.",
    "A sign-on bonus is something I could explore. What figure were you thinking?",
    "That structure — $138,000 base plus a $10,000 sign-on — works for me. Let me confirm with HR.",
    "Likewise. I think this will be a great fit. Welcome aboard, Alex.",
]


# ---------------------------------------------------------------------------
# Source helpers
# ---------------------------------------------------------------------------

def _ui_source():
    return UI_PY.read_text(encoding="utf-8")


def _normalize(text):
    """Canonicalise punctuation and currency formatting for comparison.

    The contract fixes wording and turn order, not the exact typographic dash
    or whether a currency symbol is present, so ``$138,000``, ``138,000`` and a
    curly or straight apostrophe all compare equal. Digits and word order are
    preserved.
    """
    replacements = {
        "\u2014": "-",  # em dash
        "\u2013": "-",  # en dash
        "\u2018": "'",
        "\u2019": "'",
        "\u201c": '"',
        "\u201d": '"',
        "\u00a0": " ",
    }
    for old, new in replacements.items():
        text = text.replace(old, new)
    text = text.replace("$", "").replace(",", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _js_string_value(token):
    """Return the text of a simple quoted JS string literal, unescaped."""
    token = token.strip()
    if len(token) >= 2 and token[0] in "\"'`" and token[-1] == token[0]:
        body = token[1:-1]
        return body.replace("\\'", "'").replace('\\"', '"').replace("\\`", "`")
    return token


def _scan_until_close(source, open_index):
    """Return the source slice from ``open_index`` through its matching close.

    Tracks quotes and escapes so brackets inside JS strings do not unbalance
    the scan. ``open_index`` may point at ``[``, ``{`` or ``(``.
    """
    opener = source[open_index]
    closer = {"[": "]", "{": "}", "(": ")"}[opener]
    depth = 0
    quote = None
    escaped = False
    for index in range(open_index, len(source)):
        char = source[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'`":
            quote = char
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return source[open_index:index + 1]
    return None


def _js_array_literal(source, name):
    """Return the bracketed array literal assigned to ``name``, or None."""
    match = re.search(r"\b%s\s*=" % re.escape(name), source)
    if not match:
        return None
    bracket = source.find("[", match.end())
    if bracket == -1:
        return None
    return _scan_until_close(source, bracket)


def _split_top_level(array_literal):
    """Split the inside of an array literal into top-level element tokens."""
    body = array_literal[1:-1]
    elements = []
    buffer = []
    depth = 0
    quote = None
    escaped = False
    pairs = {"[": "]", "{": "}", "(": ")"}
    closers = set(pairs.values())
    stack = []
    for char in body:
        if quote is not None:
            buffer.append(char)
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            continue
        if char in "\"'`":
            quote = char
            buffer.append(char)
        elif char in pairs:
            stack.append(pairs[char])
            buffer.append(char)
        elif char in closers:
            if stack and stack[-1] == char:
                stack.pop()
            buffer.append(char)
        elif char == "," and not stack:
            elements.append("".join(buffer))
            buffer = []
        else:
            buffer.append(char)
    tail = "".join(buffer)
    if tail.strip():
        elements.append(tail)
    return [element.strip() for element in elements if element.strip()]


def _demo_handler_block(source):
    """Return the body of the ``start-demo`` click handler, or None."""
    match = re.search(
        r"""\$\s*\(\s*["']start-demo["']\s*\)\s*\.addEventListener\s*\(\s*["']click["']\s*,""",
        source,
    )
    if not match:
        return None
    brace = source.find("{", match.end())
    if brace == -1:
        return None
    return _scan_until_close(source, brace)


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


# ---------------------------------------------------------------------------
# Requirement 1-2: the scripted reply array
# ---------------------------------------------------------------------------


class TestDanaDemoRepliesArray(unittest.TestCase):
    """``DANA_DEMO_REPLIES`` holds exactly the six scripted Dana lines."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.literal = _js_array_literal(cls.source, "DANA_DEMO_REPLIES")

    def test_array_is_declared(self):
        self.assertIsNotNone(
            self.literal,
            "app/ui.py has no DANA_DEMO_REPLIES array; the demo needs six "
            "scripted Dana replies so it never depends on a 409-prone API call",
        )

    def test_array_has_exactly_six_entries(self):
        self.assertIsNotNone(self.literal, "DANA_DEMO_REPLIES is missing")
        entries = _split_top_level(self.literal)
        self.assertEqual(
            len(entries),
            6,
            "DANA_DEMO_REPLIES must pair one-to-one with the six DEMO_TURNS; "
            "found %d entries: %r" % (len(entries), entries),
        )

    def test_array_entries_match_scripted_replies_in_order(self):
        self.assertIsNotNone(self.literal, "DANA_DEMO_REPLIES is missing")
        entries = [_normalize(_js_string_value(e)) for e in _split_top_level(self.literal)]
        expected = [_normalize(reply) for reply in DANA_DEMO_REPLIES]
        self.assertEqual(
            entries,
            expected,
            "DANA_DEMO_REPLIES entries do not match the Stage 12 script in "
            "turn order",
        )

    def test_each_reply_appears_in_ui_source(self):
        normalized_source = _normalize(self.source)
        missing = [
            reply
            for reply in DANA_DEMO_REPLIES
            if _normalize(reply) not in normalized_source
        ]
        self.assertEqual(
            missing,
            [],
            "These scripted Dana replies are missing from app/ui.py:\n"
            + "\n".join("  - %r" % reply for reply in missing),
        )


# ---------------------------------------------------------------------------
# Requirement 3-4: the demo loop uses the scripted replies and speaks them
# ---------------------------------------------------------------------------


class TestDemoLoopUsesScriptedReplies(unittest.TestCase):
    """The demo path is deterministic and always gives Dana a line to speak."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.handler = _demo_handler_block(cls.source)

    def test_demo_handler_found(self):
        self.assertIsNotNone(
            self.handler,
            'could not locate the $("#start-demo") click handler in app/ui.py',
        )

    def test_demo_loop_does_not_call_practice(self):
        self.assertIsNotNone(self.handler, "start-demo click handler is missing")
        self.assertFalse(
            "/practice" in self.handler,
            "the start-demo handler still calls /practice for Dana's line; the "
            "session is in demo state and the backend answers 409, leaving Dana "
            "silent. Use DANA_DEMO_REPLIES[i] instead.",
        )

    def test_demo_loop_indexes_scripted_replies(self):
        self.assertIsNotNone(self.handler, "start-demo click handler is missing")
        self.assertTrue(
            re.search(r"DANA_DEMO_REPLIES\s*\[", self.handler),
            "the start-demo handler never indexes DANA_DEMO_REPLIES; Dana's "
            "scripted line must come from the array for the current turn",
        )

    def test_dana_frame_is_sent_the_scripted_reply(self):
        self.assertIsNotNone(self.handler, "start-demo click handler is missing")
        calls = re.findall(
            r"""postToAvatarFrame\s*\(\s*["']dana-avatar-frame["']\s*,\s*(\{[^{}]*\})""",
            self.handler,
        )
        self.assertTrue(
            calls,
            'the demo handler never calls postToAvatarFrame("dana-avatar-frame", '
            "{...}); Dana's iframe would stay silent",
        )
        for call in calls:
            if "DANA_DEMO_REPLIES" in call:
                return
        for call in calls:
            variable = re.search(
                r"""text\s*:\s*([A-Za-z_$][\w$]*)""", call
            )
            if not variable:
                continue
            name = re.escape(variable.group(1))
            if re.search(
                r"""(?:const|let|var)\s+%s\s*=\s*DANA_DEMO_REPLIES\s*\[""" % name,
                self.handler,
            ):
                return
        self.fail(
            'the dana-avatar-frame postMessage does not carry a '
            "DANA_DEMO_REPLIES value; calls seen: %r" % calls
        )


# ---------------------------------------------------------------------------
# Requirement 5: cumulative Stage 5-8 and 11 guards
# ---------------------------------------------------------------------------


class TestStage12CumulativeGuards(unittest.TestCase):
    """Runs the certified Stage 5, 6, 7, 8 and 11 contracts on this tree."""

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
        self.assertEqual(
            result.returncode, 0, "%s regressed:\n%s" % (path.name, tail)
        )

    def test_stage5_to_stage11_contracts_still_pass(self):
        if _port_in_use(DOCUMENTED_PORT):
            self.skipTest(
                "documented port %d is already served by another process; the "
                "cumulative guards need the port free to start their own apps"
                % DOCUMENTED_PORT
            )
        for contract in (
            STAGE5_CONTRACT,
            STAGE6_CONTRACT,
            STAGE7_CONTRACT,
            STAGE8_CONTRACT,
            STAGE11_CONTRACT,
        ):
            self._run_contract(contract)
