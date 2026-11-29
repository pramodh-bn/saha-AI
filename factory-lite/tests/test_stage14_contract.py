"""Stage 14 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S14-MUTE-DEMO-01. Base: ``cd68b81`` (``dev-v3`` head at assignment
time). This file is a *deliberately red* contract: the base SHA never calls
``muteMic`` in either the demo iframe page or the practice page, so the demo
avatars can still hear the user. Every Stage 14 assertion below fails before
implementation and must pass after it. Only this new test module is added -- no
application, helper, docs, spec or status file is touched.

Run with::

    python -m pytest factory-lite/tests/test_stage14_contract.py -v

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **Demo iframes are muted.** The ``AVATAR_FRAME_PAGE`` template in
   ``app/ui.py`` contains a ``muteMic()`` call in the same ``<script>`` block as
   ``SDK.init``.

2. **Mute is applied where the session becomes live.** ``muteMic`` is called in
   the ``connect()`` function after ``await SDK.init(...)``, and again inside
   the ``onAvatarReady`` callback.

3. **The practice avatar stays unmuted.** The main page portion of
   ``app/ui.py`` (everything before ``AVATAR_FRAME_PAGE =``) contains no
   ``muteMic``; ``avatarInstance`` is the typed-practice avatar and must keep
   its microphone.

4. **No regression.** The certified Stage 5, Stage 7, Stage 8, Stage 11 and
   Stage 12 feature assertions (and Stage 13 once its contract exists on the
   tree) still pass. Each module's own nested cumulative guard is bypassed
   (``-k "not cumulative"``) because those guards re-run older modules and
   therefore inherit the pre-existing Stage 6 regression described below.
   Network-backed guards are skipped when port 8000 is already in use.

**Known pre-existing regression on the base SHA.** Stage 6 is red at
``cd68b81`` independently of Stage 14: Stage 11/12 replaced the old canned
``DEMO_SCRIPT`` transcript with ``DEMO_TURNS`` plus ``DANA_DEMO_REPLIES``, but
the certified Stage 6 contract still expects the old script. On the exact base,
``python -m pytest factory-lite/tests/test_stage6_contract.py -q`` gives
``4 failed, 6 passed`` (the four speech/demo-transcript tests). Requiring a
green Stage 6 would make this Stage 14 contract impossible to satisfy, so its
guard test is explicitly skipped with that reason and must be un-skipped once
Stage 6 is re-baselined by a separate assignment.

The Stage 13 contract is not present at ``cd68b81`` (its PR is still open), so
that guard is conditional: it runs when the file exists on the tree and skips
with a clear message otherwise.

All Stage 14 tests are static source inspection of ``app/ui.py``; no server or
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
STAGE13_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage13_contract.py"

DOCUMENTED_PORT = 8000

MUTE_CALL = re.compile(r"\.\s*muteMic\s*\(")


def _ui_source():
    return UI_PY.read_text(encoding="utf-8")


def _split_page_templates(source):
    """Return (main_page_part, avatar_frame_part) from app/ui.py.

    ``avatar_frame_part`` starts at the ``AVATAR_FRAME_PAGE =`` assignment.
    """
    parts = re.split(r"\bAVATAR_FRAME_PAGE\s*=", source, maxsplit=1)
    if len(parts) != 2:
        return source, ""
    return parts[0], parts[1]


def _script_blocks(html):
    """Return inline script bodies (content after each ``<script ...>`` tag)."""
    chunks = re.split(r"<script\b[^>]*>", html, flags=re.IGNORECASE)[1:]
    blocks = []
    for chunk in chunks:
        end = re.search(r"</script\s*>", chunk, flags=re.IGNORECASE)
        blocks.append(chunk[:end.start()] if end else chunk)
    return blocks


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


def _function_block(source, start_pattern):
    """Brace-match the first function/callback body after ``start_pattern``."""
    match = re.search(start_pattern, source)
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
# Requirements 1-2: the demo iframe page mutes the avatar
# ---------------------------------------------------------------------------


class TestDemoIframeIsMuted(unittest.TestCase):
    """AVATAR_FRAME_PAGE calls muteMic after the SDK session becomes live."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.main_page, cls.frame_page = _split_page_templates(cls.source)
        cls.connect_body = _function_block(cls.frame_page, r"async\s+function\s+connect\s*\(")
        cls.ready_body = _function_block(cls.frame_page, r"onAvatarReady\s*:")

    def test_avatar_frame_page_contains_mute_mic(self):
        self.assertTrue(
            self.frame_page,
            "could not locate the AVATAR_FRAME_PAGE template in app/ui.py",
        )
        self.assertIn(
            "muteMic",
            self.frame_page,
            "AVATAR_FRAME_PAGE never mentions muteMic; the demo avatars can "
            "still hear the user's microphone",
        )

    def test_mute_mic_shares_a_script_block_with_sdk_init(self):
        self.assertTrue(self.frame_page, "AVATAR_FRAME_PAGE is missing")
        blocks = _script_blocks(self.frame_page)
        self.assertTrue(blocks, "AVATAR_FRAME_PAGE has no inline <script> block")
        paired = [
            block
            for block in blocks
            if "SDK.init" in block and MUTE_CALL.search(block)
        ]
        self.assertTrue(
            paired,
            "no AVATAR_FRAME_PAGE <script> block contains both SDK.init and a "
            "muteMic() call",
        )

    def test_mute_mic_is_called_after_init_resolves(self):
        self.assertIsNotNone(
            self.connect_body,
            "AVATAR_FRAME_PAGE has no connect() function to inspect",
        )
        init_at = self.connect_body.find("await SDK.init")
        self.assertNotEqual(
            init_at, -1, "connect() does not await SDK.init"
        )
        mute_at = MUTE_CALL.search(self.connect_body, init_at)
        self.assertIsNotNone(
            mute_at,
            "connect() never calls muteMic() after await SDK.init resolves; "
            "the demo iframe becomes live unmuted",
        )

    def test_mute_mic_is_reasserted_inside_on_avatar_ready(self):
        self.assertIsNotNone(
            self.ready_body,
            "AVATAR_FRAME_PAGE has no onAvatarReady callback to inspect",
        )
        self.assertTrue(
            MUTE_CALL.search(self.ready_body),
            "onAvatarReady does not re-assert muteMic(); a reconnect/ready "
            "transition can re-enable the microphone",
        )


# ---------------------------------------------------------------------------
# Requirement 3: the practice-screen avatar stays unmuted
# ---------------------------------------------------------------------------


class TestPracticeAvatarStaysUnmuted(unittest.TestCase):
    """The main page's avatarInstance wiring must not mute the practice avatar."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.main_page, cls.frame_page = _split_page_templates(cls.source)

    def test_main_page_section_exists(self):
        self.assertTrue(
            self.frame_page,
            "could not split app/ui.py at AVATAR_FRAME_PAGE =",
        )
        self.assertIn(
            "avatarInstance",
            self.main_page,
            "the main practice-page avatar wiring (avatarInstance) is missing "
            "from the pre-AVATAR_FRAME_PAGE portion of app/ui.py",
        )

    def test_practice_avatar_does_not_call_mute_mic(self):
        self.assertFalse(
            "muteMic" in self.main_page,
            "the main practice-page section of app/ui.py mentions muteMic; the "
            "typed-practice avatar (avatarInstance) must stay unmuted",
        )


# ---------------------------------------------------------------------------
# Requirement 4: cumulative Stage 5-8 and 11-13 guards
# ---------------------------------------------------------------------------


class TestStage14CumulativeGuards(unittest.TestCase):
    """Runs the certified prior contract modules on this tree.

    Each module's own nested cumulative guard is bypassed so the guard checks
    only that module's feature assertions; otherwise the pre-existing Stage 6
    demo-transcript regression (see the module docstring) would be re-asserted
    several times and block the Stage 14 contract indefinitely.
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
        "pre-existing red at base cd68b81: Stage 11/12 replaced the canned "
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

    def test_stage13_contract_feature_assertions_still_pass(self):
        if not STAGE13_CONTRACT.is_file():
            self.skipTest(
                "factory-lite/tests/test_stage13_contract.py is not present at "
                "base cd68b81; its PR is still open. This guard activates "
                "automatically once the file exists on the tree."
            )
        self._run_contract(STAGE13_CONTRACT, feature_only=True)
