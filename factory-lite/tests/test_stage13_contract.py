"""Stage 13 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S13-ENTER-KEY-01. Base: ``5a67168`` (``dev-v3`` head at assignment
time). This file is a *deliberately red* contract: the base SHA has no
``keydown`` listener on ``#practice-input``, so Enter in the practice field does
nothing and every Stage 13 assertion below fails before implementation. Only
this new test module is added -- no application, helper, docs, spec or status
file is touched.

Run with::

    python -m pytest factory-lite/tests/test_stage13_contract.py -v

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **A keydown listener exists.** ``app/ui.py`` registers a ``keydown``
   listener inside a ``<script>`` block.

2. **Only Enter submits.** The handler compares the event's ``key`` with
   ``"Enter"`` (``e.key === "Enter"`` / ``event.key === "Enter"``).

3. **The listener is wired to the practice input.** ``practice-input`` is the
   registration target (or the handler is registered on it by variable), and
   the handler invokes the send path (``send-utterance`` click or
   ``doSendUtterance``).

4. **No regression.** The certified Stage 5, Stage 7, Stage 8, Stage 11 and
   Stage 12 feature assertions still pass on the same tree. Each module's own
   nested cumulative guard is bypassed (``-k "not cumulative"``) because those
   guards re-run older modules and therefore inherit the pre-existing Stage 6
   regression described below. Network-backed guards are skipped when port 8000
   is already in use.

**Known pre-existing regression on the base SHA.** Stage 6 is red at
``5a67168`` independently of Stage 13: Stage 11/12 replaced the old canned
``DEMO_SCRIPT`` transcript with ``DEMO_TURNS`` plus ``DANA_DEMO_REPLIES``, but
the certified Stage 6 contract still expects the old script. On the exact base,
``python -m pytest factory-lite/tests/test_stage6_contract.py -q`` gives
``4 failed, 6 passed`` (the four speech/demo-transcript tests). Requiring a
green Stage 6 would make this Stage 13 contract impossible to satisfy, so its
guard test is explicitly skipped with that reason and must be un-skipped once
Stage 6 is re-baselined by a separate assignment.

All Stage 13 tests are static source inspection of ``app/ui.py``; no server or
browser is used except by the cumulative guard's subprocesses.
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
STAGE12_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage12_contract.py"

DOCUMENTED_PORT = 8000

KEYDOWN_CALL = re.compile(
    r"""\.addEventListener\s*\(\s*["']keydown["']\s*,""",
    re.IGNORECASE,
)
ENTER_KEY_CHECK = re.compile(
    r"""\.\s*key\s*===?\s*["']Enter["']""",
    re.IGNORECASE,
)


def _ui_source():
    return UI_PY.read_text(encoding="utf-8")


def _scan_until_close(source, open_index):
    """Return the source slice from ``open_index`` through its matching close."""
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


def _keydown_registrations(source):
    """Return (prefix, handler_body) for each keydown listener, best effort.

    ``prefix`` is the ~200 characters before ``addEventListener`` so the
    registration target can be inspected; ``handler_body`` is brace-matched
    from the first ``{`` after the listener argument list.
    """
    registrations = []
    for match in KEYDOWN_CALL.finditer(source):
        brace = source.find("{", match.end())
        if brace == -1:
            continue
        body = _scan_until_close(source, brace)
        if not body:
            continue
        prefix = source[max(0, match.start() - 200):match.start()]
        registrations.append((prefix, body))
    return registrations


def _script_blocks(source):
    return re.split(r"<script\b[^>]*>", source, flags=re.IGNORECASE)[1:]


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


# ---------------------------------------------------------------------------
# Requirements 1-3: Enter key submits the practice message
# ---------------------------------------------------------------------------


class TestEnterKeySubmitsPractice(unittest.TestCase):
    """A keydown listener on the practice input sends on Enter."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.registrations = _keydown_registrations(cls.source)

    def test_keydown_listener_present(self):
        self.assertTrue(
            KEYDOWN_CALL.search(self.source),
            "app/ui.py registers no keydown listener; pressing Enter in the "
            "practice input must trigger the send action",
        )

    def test_keydown_listener_is_in_a_script_block(self):
        self.assertTrue(
            any(KEYDOWN_CALL.search(block) for block in _script_blocks(self.source)),
            "the keydown listener is not inside a <script> block",
        )

    def test_handler_checks_for_enter(self):
        self.assertTrue(self.registrations, "no keydown listener to inspect")
        self.assertTrue(
            any(ENTER_KEY_CHECK.search(body) for _prefix, body in self.registrations),
            'no keydown handler compares .key with "Enter" (e.g. '
            'e.key === "Enter")',
        )

    def test_listener_is_wired_to_practice_input(self):
        self.assertTrue(self.registrations, "no keydown listener to inspect")
        wired = [
            (prefix, body)
            for prefix, body in self.registrations
            if "practice-input" in prefix or "practice-input" in body
        ]
        self.assertTrue(
            wired,
            "the keydown listener is not associated with practice-input; the "
            "listener must be registered on the practice text field",
        )

    def test_handler_invokes_the_send_action(self):
        self.assertTrue(self.registrations, "no keydown listener to inspect")
        invokes_send = any(
            re.search(
                r"""send-utterance["']\s*\)\s*\.click\s*\(""", body
            )
            or re.search(r"""doSendUtterance\s*\(""", body)
            for _prefix, body in self.registrations
        )
        self.assertTrue(
            invokes_send,
            "the keydown handler never invokes the send path "
            '($("send-utterance").click() or doSendUtterance()); Enter would '
            "do nothing",
        )


# ---------------------------------------------------------------------------
# Requirement 4: cumulative Stage 5-8 and 11-12 guards
# ---------------------------------------------------------------------------


class TestStage13CumulativeGuards(unittest.TestCase):
    """Runs the certified prior contract modules on this tree.

    Each module's own nested cumulative guard is bypassed so the guard checks
    only that module's feature assertions; otherwise the pre-existing Stage 6
    demo-transcript regression (see the module docstring) would be re-asserted
    several times and block the Stage 13 contract indefinitely.
    """

    def _require_free_port(self):
        if _port_in_use(DOCUMENTED_PORT):
            self.skipTest(
                "documented port %d is already served by another process; the "
                "cumulative guards need the port free to start their own apps"
                % DOCUMENTED_PORT
            )

    def _run_contract(self, path, feature_only=False):
        self.assertTrue(path.is_file(), "%s is missing" % path.name)
        command = [sys.executable, "-m", "pytest", str(path), "-q"]
        if feature_only:
            command.extend(["-k", "not cumulative"])
        result = subprocess.run(
            command,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=1800,
        )
        tail = (result.stdout or "")[-6000:] + (result.stderr or "")[-2000:]
        self.assertEqual(
            result.returncode, 0, "%s regressed:\n%s" % (path.name, tail)
        )

    def test_stage5_contract_still_passes(self):
        self._require_free_port()
        self._run_contract(STAGE5_CONTRACT)

    @unittest.skip(
        "pre-existing red at base 5a67168: Stage 11/12 replaced the canned "
        "DEMO_SCRIPT transcript with DEMO_TURNS, but the certified Stage 6 "
        "contract still expects the old script (4 failed, 6 passed on the exact "
        "base). Un-skip once Stage 6 is re-baselined by a separate assignment."
    )
    def test_stage6_contract_still_passes(self):
        self._require_free_port()
        self._run_contract(STAGE6_CONTRACT)

    def test_stage7_contract_feature_assertions_still_pass(self):
        self._require_free_port()
        self._run_contract(STAGE7_CONTRACT, feature_only=True)

    def test_stage8_contract_feature_assertions_still_pass(self):
        self._require_free_port()
        self._run_contract(STAGE8_CONTRACT, feature_only=True)

    def test_stage11_contract_feature_assertions_still_pass(self):
        self._run_contract(STAGE11_CONTRACT, feature_only=True)

    def test_stage12_contract_feature_assertions_still_pass(self):
        self._run_contract(STAGE12_CONTRACT, feature_only=True)
