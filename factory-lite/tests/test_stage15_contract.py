"""Stage 15 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S15-COACH-DEBRIEF-01. Base: ``e28ed9f`` (``dev-v3`` head after the
Stage 15 spec merge). This file is a *deliberately red* contract: the base SHA
has no coach-hint/debrief endpoints, no fallback data, no Coach Alex panel, no
debrief view, and no automatic camera request on practice mount. Every Stage 15
feature assertion below fails before implementation and must pass after it.
Only this new test module is added -- no application, helper, docs, spec or
status file is touched.

Run with::

    python -m pytest factory-lite/tests/test_stage15_contract.py -v

Design of this contract
-----------------------
Backend assertions (routes, practice-state 409, fewer-than-six-turns 400,
fallback data) are checked at the real Flask boundary in-process through
``app.test_client()`` and by reading the imported ``rehearsal`` module. No
socket, no live server, no paid call. Frontend assertions inspect ``app/ui.py``
source and follow the call graph from the utterance handler and the
practice-mount handlers, so a helper function is accepted and a dead string in
an unrelated corner is not.

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **Hint after every exchange.** The ``doSendUtterance`` path reaches a
   ``coach-hint`` fetch.
2. **Auto-debrief at six user turns.** The same path reaches a ``debrief``
   fetch and contains a ``>= 6`` turn check.
3. **Endpoints behave.** ``GET .../coach-hint`` returns 409 while the session is
   in ``demo`` state; ``GET .../debrief`` returns 400 with ``not enough turns``
   after advancing to ``practice`` with no user turns.
4. **Offline fallbacks exist.** ``COACH_HINTS_FALLBACK`` is a sequence of at
   least three strings and ``DEBRIEF_FALLBACK`` has ``summary``, ``strengths``,
   ``improvements`` and ``scripts``.
5. **Debrief UI.** ``data-testid="debrief-view"`` and
   ``data-testid="practice-again"`` are present.
6. **Camera on practice mount.** The practice-mount path reaches a
   ``getUserMedia`` call whose rejection path hides the camera stage.
7. **No regression.** Stage 5 full, Stage 7/8/11/12/13/14 feature assertions.
   Stage 6 is explicitly skipped for the known pre-existing DEMO_SCRIPT
   regression (4 failed / 6 passed on this base), exactly as in the Stage
   10/13/14 contracts. Network-backed guards skip when port 8000 is busy.
"""
import re
import socket
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"
UI_PY = APP_DIR / "ui.py"
REHEARSAL_PY = APP_DIR / "rehearsal.py"

STAGE5_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage5_contract.py"
STAGE6_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage6_contract.py"
STAGE7_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage7_contract.py"
STAGE8_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage8_contract.py"
STAGE11_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage11_contract.py"
STAGE12_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage12_contract.py"
STAGE13_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage13_contract.py"
STAGE14_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage14_contract.py"

DOCUMENTED_PORT = 8000

_APP = None
_REHEARSAL = None


def _app():
    global _APP
    if _APP is None:
        if str(APP_DIR) not in sys.path:
            sys.path.insert(0, str(APP_DIR))
        import main  # noqa: WPS433 -- deliberate lazy import of the app entrypoint

        main.app.config.update(TESTING=True)
        _APP = main.app
    return _APP


def _rehearsal_module():
    global _REHEARSAL
    if _REHEARSAL is None:
        if str(APP_DIR) not in sys.path:
            sys.path.insert(0, str(APP_DIR))
        import rehearsal  # noqa: WPS433 -- deliberate lazy import

        _REHEARSAL = rehearsal
    return _REHEARSAL


def _client():
    return _app().test_client()


def _ui_source():
    return UI_PY.read_text(encoding="utf-8")


def _scan_until_close(source, open_index):
    """Return the source slice from ``open_index`` through its matching close.

    Skips quoted strings plus ``//`` line comments and ``/* ... */`` block
    comments; ``app/ui.py`` comments contain apostrophes that would otherwise
    look like an unterminated string.
    """
    opener = source[open_index]
    closer = {"[": "]", "{": "}", "(": ")"}[opener]
    depth = 0
    quote = None
    escaped = False
    index = open_index
    while index < len(source):
        char = source[index]
        if quote is not None:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = None
            index += 1
            continue
        if char == "/" and source.startswith("//", index):
            newline = source.find("\n", index)
            if newline == -1:
                return None
            index = newline + 1
            continue
        if char == "/" and source.startswith("/*", index):
            end = source.find("*/", index + 2)
            if end == -1:
                return None
            index = end + 2
            continue
        if char in "\"'`":
            quote = char
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return source[open_index:index + 1]
        index += 1
    return None


def _block_after(source, pattern):
    match = re.search(pattern, source)
    if not match:
        return None
    brace = source.find("{", match.end())
    if brace == -1:
        return None
    return _scan_until_close(source, brace)


def _function_bodies(source):
    """Map named JS function/arrow-function names to their brace-matched body."""
    bodies = {}
    patterns = [
        r"(?:async\s+)?function\s+([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{",
        r"(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|[A-Za-z_$][\w$]*)\s*=>\s*\{",
    ]
    for pattern in patterns:
        for match in re.finditer(pattern, source):
            brace = source.find("{", match.end() - 1)
            if brace == -1:
                continue
            body = _scan_until_close(source, brace)
            if body:
                bodies.setdefault(match.group(1), body)
    return bodies


def _reachable_bodies(source, root_names, root_blocks):
    """Return bodies reachable from named functions and raw handler blocks."""
    definitions = _function_bodies(source)
    queue = [definitions[name] for name in root_names if name in definitions]
    queue.extend(block for block in root_blocks if block)
    seen = set()
    reachable = []
    while queue:
        body = queue.pop()
        if body in seen:
            continue
        seen.add(body)
        reachable.append(body)
        for match in re.finditer(r"\b([A-Za-z_$][\w$]*)\s*\(", body):
            name = match.group(1)
            if name in definitions and definitions[name] not in seen:
                queue.append(definitions[name])
    return reachable


def _utterance_reachable(source):
    roots = [
        _block_after(source, r"\$\(\s*[\"']take-my-seat[\"']\s*\)\s*\.addEventListener"),
        _block_after(source, r"\$\(\s*[\"']retry-button[\"']\s*\)\s*\.addEventListener"),
    ]
    return _reachable_bodies(source, ["doSendUtterance"], roots)


def _practice_mount_reachable(source):
    roots = [
        _block_after(source, r"\$\(\s*[\"']take-my-seat[\"']\s*\)\s*\.addEventListener"),
        _block_after(source, r"\$\(\s*[\"']retry-button[\"']\s*\)\s*\.addEventListener"),
        _block_after(source, r"\$\(\s*[\"']retry-button-summary[\"']\s*\)\s*\.addEventListener"),
    ]
    return _reachable_bodies(source, ["show"], roots)


def _catch_regions(body):
    """Return the source regions following each ``.catch(`` call."""
    regions = []
    for match in re.finditer(r"\.catch\s*\(", body):
        brace = body.find("{", match.end())
        if brace != -1:
            block = _scan_until_close(body, brace)
            if block:
                regions.append(block)
                continue
        regions.append(body[match.start():match.start() + 400])
    return regions


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


# ---------------------------------------------------------------------------
# Requirements 2-3: backend endpoints and fallbacks
# ---------------------------------------------------------------------------


class TestCoachHintEndpoint(unittest.TestCase):
    """The /coach-hint route exists and requires practice state."""

    @classmethod
    def setUpClass(cls):
        cls.rules = [rule.rule for rule in _app().url_map.iter_rules()]

    def test_route_registered(self):
        matching = [rule for rule in self.rules if rule.endswith("/coach-hint")]
        self.assertEqual(
            matching,
            ["/api/rehearsal/sessions/<session_id>/coach-hint"],
            "no /coach-hint route registered on the rehearsal blueprint; "
            "registered rules: %r" % sorted(self.rules),
        )

    def test_returns_409_outside_practice_state(self):
        client = _client()
        created = client.post("/api/rehearsal/sessions", json={})
        self.assertEqual(created.status_code, 201, "could not create a session")
        session_id = created.get_json()["session_id"]
        response = client.get(
            "/api/rehearsal/sessions/%s/coach-hint" % session_id
        )
        self.assertEqual(
            response.status_code,
            409,
            "GET /coach-hint in demo state returned %s, expected 409 "
            "(practice-state guard)" % response.status_code,
        )


class TestDebriefEndpoint(unittest.TestCase):
    """The /debrief route exists and rejects fewer than six user turns."""

    @classmethod
    def setUpClass(cls):
        cls.rules = [rule.rule for rule in _app().url_map.iter_rules()]

    def test_route_registered(self):
        matching = [rule for rule in self.rules if rule.endswith("/debrief")]
        self.assertEqual(
            matching,
            ["/api/rehearsal/sessions/<session_id>/debrief"],
            "no /debrief route registered on the rehearsal blueprint; "
            "registered rules: %r" % sorted(self.rules),
        )

    def test_returns_400_with_fewer_than_six_user_turns(self):
        client = _client()
        created = client.post("/api/rehearsal/sessions", json={})
        self.assertEqual(created.status_code, 201, "could not create a session")
        session_id = created.get_json()["session_id"]
        for target in ("take_my_seat", "practice"):
            advanced = client.post(
                "/api/rehearsal/sessions/%s/advance" % session_id,
                json={"to": target},
            )
            self.assertEqual(
                advanced.status_code, 200, "could not advance to %s" % target
            )
        response = client.get(
            "/api/rehearsal/sessions/%s/debrief" % session_id
        )
        self.assertEqual(
            response.status_code,
            400,
            "GET /debrief with zero user turns returned %s, expected 400"
            % response.status_code,
        )
        payload = response.get_json() or {}
        self.assertEqual(
            payload.get("error"),
            "not enough turns",
            "GET /debrief should return {'error': 'not enough turns'}, got %r"
            % (payload,),
        )


class TestStage15Fallbacks(unittest.TestCase):
    """Offline fallback data is defined in app/rehearsal.py."""

    @classmethod
    def setUpClass(cls):
        cls.module = _rehearsal_module()

    def test_coach_hints_fallback_has_at_least_three_entries(self):
        hints = getattr(self.module, "COACH_HINTS_FALLBACK", None)
        self.assertIsNotNone(
            hints,
            "app/rehearsal.py has no COACH_HINTS_FALLBACK; offline /coach-hint "
            "needs deterministic scripted hints",
        )
        self.assertIsInstance(
            hints, (list, tuple), "COACH_HINTS_FALLBACK must be a sequence"
        )
        self.assertGreaterEqual(
            len(hints),
            3,
            "COACH_HINTS_FALLBACK needs at least 3 entries, found %d" % len(hints),
        )
        self.assertTrue(
            all(isinstance(hint, str) and hint.strip() for hint in hints),
            "every COACH_HINTS_FALLBACK entry must be a non-empty string",
        )

    def test_debrief_fallback_has_all_four_keys(self):
        fallback = getattr(self.module, "DEBRIEF_FALLBACK", None)
        self.assertIsNotNone(
            fallback,
            "app/rehearsal.py has no DEBRIEF_FALLBACK; offline /debrief needs a "
            "scripted debrief",
        )
        self.assertIsInstance(fallback, dict, "DEBRIEF_FALLBACK must be a dict")
        required = {"summary", "strengths", "improvements", "scripts"}
        missing = required - set(fallback)
        self.assertEqual(
            sorted(missing),
            [],
            "DEBRIEF_FALLBACK is missing keys: %r" % sorted(missing),
        )
        self.assertTrue(
            isinstance(fallback["summary"], str) and fallback["summary"].strip(),
            "DEBRIEF_FALLBACK['summary'] must be a non-empty string",
        )
        for key in ("strengths", "improvements", "scripts"):
            self.assertIsInstance(
                fallback[key], (list, tuple), "DEBRIEF_FALLBACK[%r] must be a list" % key
            )
            self.assertGreater(
                len(fallback[key]), 0, "DEBRIEF_FALLBACK[%r] must not be empty" % key
            )


# ---------------------------------------------------------------------------
# Requirements 4-5: frontend hint, debrief, debrief UI
# ---------------------------------------------------------------------------


class TestCoachHintFrontend(unittest.TestCase):
    """The utterance handler fetches a coach hint after every exchange."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.reachable = _utterance_reachable(cls.source)

    def test_hint_fetch_reachable_from_utterance_handler(self):
        self.assertTrue(
            any("coach-hint" in body for body in self.reachable),
            "the doSendUtterance path never fetches /coach-hint; no coaching "
            "tip can appear after an exchange",
        )


class TestDebriefFrontend(unittest.TestCase):
    """The utterance handler triggers the debrief at six user turns."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.reachable = _utterance_reachable(cls.source)

    def test_debrief_fetch_reachable_from_utterance_handler(self):
        self.assertTrue(
            any("debrief" in body for body in self.reachable),
            "the doSendUtterance path never calls /debrief; the automatic "
            "debrief cannot appear",
        )

    def test_six_user_turn_trigger_present(self):
        self.assertTrue(
            any(re.search(r">=\s*6\b", body) for body in self.reachable),
            "no '>= 6' user-turn check on the doSendUtterance path; the debrief "
            "must auto-trigger after six user turns",
        )


class TestDebriefViewMarkup(unittest.TestCase):
    """The debrief view and retry button carry their contract test ids."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()

    def test_debrief_view_testid_present(self):
        self.assertTrue(
            re.search(
                r"""data-testid\s*=\s*["']debrief-view["']""", self.source
            ),
            'app/ui.py has no data-testid="debrief-view" element',
        )

    def test_practice_again_testid_present(self):
        self.assertTrue(
            re.search(
                r"""data-testid\s*=\s*["']practice-again["']""", self.source
            ),
            'app/ui.py has no data-testid="practice-again" retry button',
        )


# ---------------------------------------------------------------------------
# Requirement 6: camera auto-request on practice mount
# ---------------------------------------------------------------------------


class TestPracticeCameraMount(unittest.TestCase):
    """Practice mount requests the camera and degrades gracefully on deny."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.reachable = _practice_mount_reachable(cls.source)
        cls.camera_bodies = [
            body
            for body in cls.reachable
            if "getUserMedia" in body
            and re.search(r"video\s*:\s*true", body)
        ]

    def test_practice_mount_requests_camera(self):
        self.assertTrue(
            self.camera_bodies,
            "the practice-mount path (show('practice') / take-my-seat / retry) "
            "never calls getUserMedia; the camera is not auto-requested",
        )

    def test_camera_denial_hides_camera_stage(self):
        self.assertTrue(self.camera_bodies, "no getUserMedia call to inspect")
        hiding = []
        for body in self.camera_bodies:
            for region in _catch_regions(body):
                if (
                    ("camera-stage" in region or "cameraStage" in region)
                    and re.search(r"\.style\.display|\.hidden|remove\s*\(", region)
                ):
                    hiding.append(region)
        self.assertTrue(
            hiding,
            "no getUserMedia rejection path hides the camera stage gracefully; "
            "camera denial must not block practice",
        )


# ---------------------------------------------------------------------------
# Requirement 7: cumulative Stage 5-8 and 11-14 guards
# ---------------------------------------------------------------------------


class TestStage15CumulativeGuards(unittest.TestCase):
    """Runs the certified prior contract modules on this tree."""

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
        "pre-existing red at base e28ed9f: Stage 11/12 replaced the canned "
        "DEMO_SCRIPT transcript with DEMO_TURNS, but the certified Stage 6 "
        "contract still expects the old script (4 failed, 6 passed on the exact "
        "base). LITE-S6-REBASELINE-01 is queued; un-skip once it lands."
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
        self._run_contract(STAGE13_CONTRACT, feature_only=True)

    def test_stage14_contract_feature_assertions_still_pass(self):
        self._run_contract(STAGE14_CONTRACT, feature_only=True)
