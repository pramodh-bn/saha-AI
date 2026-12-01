"""Stage 11 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S11-CONTRACT-01. Base: ``6efed01`` (``dev-v3`` head at assignment
time). This file is a *deliberately red* contract: every Stage 11 feature
assertion below targets observable behaviour that does not exist at the base SHA
(``app/ui.py`` has only placeholder ``.avatar-frame`` divs, no ``/avatar-frame``
route, and no parent/iframe ``postMessage`` wiring). The module fails before
implementation and must pass after it; the only checks that pass on the base are
the two prerequisites (``GET /`` is served and its ``#demo`` section exists).
Only this new test module is added -- no application, helper, docs, spec or
status file is touched.

Run with::

    python -m pytest factory-lite/tests/test_stage11_contract.py -v

Design of this contract
-----------------------
The Stage 11 spec fixes behaviour at the application boundary, so the tests
drive the real Flask app in-process through ``app.test_client()`` (WSGI, no
socket, no live server, no paid call). That is a black-box check of the HTTP
surface: if the builder places the route in a blueprint rather than literally
in ``app/ui.py``, the observable contract still holds. No test inspects
function names or parses the app with ``ast``.

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **Two iframes on the demo screen.** ``GET /`` returns HTML whose ``#demo``
   section contains an ``<iframe>`` with ``data-testid="alex-avatar-frame"``
   and one with ``data-testid="dana-avatar-frame"``. Each ``src`` targets
   ``/avatar-frame?agent=alex`` / ``?agent=dana`` and each carries the
   ``allow="microphone; camera"`` grant required for the avatar video feed.

2. **``GET /avatar-frame``.** The route returns ``200`` with an HTML document
   for ``?agent=alex`` and ``?agent=dana``. The document loads the vendored
   Napster Web SDK (``/vendor/napster-companion-api/2.0.0/bundle.js``), calls
   ``sendCommand`` with ``trigger_response: false`` (P0 ruling), guards
   ``event.origin``, and posts a ``ready`` message to the parent.

3. **Unknown/missing agent is a client error.** Any ``agent`` value other than
   ``alex`` or ``dana`` -- including no value -- returns HTTP ``400``.

4. **Parent-to-iframe dispatch.** The parent demo page uses ``postMessage`` on
   a frame's ``contentWindow`` with a ``speak`` message, and references both
   frame ids.

5. **No regression.** The certified Stage 5, Stage 6, Stage 7 and Stage 8
   contract modules still exit 0 on the same tree (skipped when the documented
   port 8000 is already in use, exactly as the Stage 6-8 guards do).
"""
import re
import socket
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"

STAGE5_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage5_contract.py"
STAGE6_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage6_contract.py"
STAGE7_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage7_contract.py"
STAGE8_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage8_contract.py"

DOCUMENTED_PORT = 8000
SDK_SRC = "/vendor/napster-companion-api/2.0.0/bundle.js"

# Accepts `trigger_response: false`, `"trigger_response": false`,
# `'trigger_response' : false`, and similar spacing/quoting.
TRIGGER_RESPONSE_FALSE = re.compile(
    r"""["']?trigger_response["']?\s*:\s*false""", re.IGNORECASE
)

_APP = None


def _app():
    """Import the Flask app once, with ``app/`` on sys.path like its entrypoint."""
    global _APP
    if _APP is None:
        if str(APP_DIR) not in sys.path:
            sys.path.insert(0, str(APP_DIR))
        import main  # noqa: WPS433 -- deliberate lazy import of the app entrypoint

        main.app.config.update(TESTING=True)
        _APP = main.app
    return _APP


def _get(path):
    return _app().test_client().get(path)


def _html(response):
    return response.get_data(as_text=True)


def _iframes(html):
    return re.findall(r"<iframe\b[^>]*>", html, flags=re.IGNORECASE)


def _iframe_by_testid(html, testid):
    for tag in _iframes(html):
        if re.search(
            r"""data-testid\s*=\s*["']%s["']""" % re.escape(testid), tag, re.IGNORECASE
        ):
            return tag
    return None


def _demo_section(html):
    match = re.search(
        r"""<section\b[^>]*\bid\s*=\s*["']demo["'][^>]*>(.*?)</section>""",
        html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return match.group(1) if match else None


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


# ---------------------------------------------------------------------------
# Requirement 1: two iframe avatar containers on the demo screen
# ---------------------------------------------------------------------------


class TestDemoScreenIframes(unittest.TestCase):
    """The demo page serves two live avatar iframes, one per participant."""

    @classmethod
    def setUpClass(cls):
        cls.response = _get("/")
        cls.page = _html(cls.response)

    def test_demo_page_served(self):
        self.assertEqual(self.response.status_code, 200, "GET / did not return 200")
        self.assertIn("text/html", self.response.headers.get("Content-Type", ""))

    def test_demo_section_present(self):
        self.assertIsNotNone(
            _demo_section(self.page),
            "GET / has no <section id=\"demo\">; Stage 11 changes the demo screen",
        )

    def test_alex_avatar_iframe_present(self):
        tag = _iframe_by_testid(self.page, "alex-avatar-frame")
        self.assertIsNotNone(
            tag,
            'no <iframe data-testid="alex-avatar-frame"> in the demo page; '
            "Alex must be a live Napster avatar frame",
        )
        self.assertRegex(
            tag,
            r"""src\s*=\s*["'][^"']*/avatar-frame\?[^"']*agent=alex""",
            'alex iframe must load src="/avatar-frame?agent=alex", got: %r' % tag,
        )
        self.assertRegex(
            tag,
            r"""allow\s*=\s*["'][^"']*microphone""",
            "alex iframe must grant microphone access for the avatar feed",
        )

    def test_dana_avatar_iframe_present(self):
        tag = _iframe_by_testid(self.page, "dana-avatar-frame")
        self.assertIsNotNone(
            tag,
            'no <iframe data-testid="dana-avatar-frame"> in the demo page; '
            "Dana must be a live Napster avatar frame",
        )
        self.assertRegex(
            tag,
            r"""src\s*=\s*["'][^"']*/avatar-frame\?[^"']*agent=dana""",
            'dana iframe must load src="/avatar-frame?agent=dana", got: %r' % tag,
        )
        self.assertRegex(
            tag,
            r"""allow\s*=\s*["'][^"']*microphone""",
            "dana iframe must grant microphone access for the avatar feed",
        )

    def test_both_iframes_live_in_demo_section(self):
        demo = _demo_section(self.page) or ""
        self.assertIsNotNone(
            _iframe_by_testid(demo, "alex-avatar-frame"),
            "alex-avatar-frame iframe is not inside the demo section",
        )
        self.assertIsNotNone(
            _iframe_by_testid(demo, "dana-avatar-frame"),
            "dana-avatar-frame iframe is not inside the demo section",
        )


# ---------------------------------------------------------------------------
# Requirement 4: parent-to-iframe postMessage dispatch
# ---------------------------------------------------------------------------


class TestParentPostMessageDispatch(unittest.TestCase):
    """The parent demo page speaks through both iframes via postMessage."""

    @classmethod
    def setUpClass(cls):
        cls.page = _html(_get("/"))

    def test_post_message_dispatch_present(self):
        self.assertTrue(
            "postMessage" in self.page,
            "parent demo page has no postMessage; it cannot dispatch lines to the "
            "avatar iframes",
        )
        self.assertTrue(
            "contentWindow" in self.page,
            "parent demo page never targets a frame's contentWindow; postMessage "
            "must be addressed to the avatar iframe window",
        )

    def test_speak_message_type_present(self):
        self.assertTrue(
            re.search(r"""type\s*:\s*["']speak["']""", self.page),
            "parent demo page does not build a {type: 'speak', ...} message for the "
            "iframes",
        )

    def test_both_frame_ids_are_wired(self):
        self.assertTrue(
            "alex-avatar-frame" in self.page,
            "parent page does not reference alex-avatar-frame",
        )
        self.assertTrue(
            "dana-avatar-frame" in self.page,
            "parent page does not reference dana-avatar-frame",
        )


# ---------------------------------------------------------------------------
# Requirements 2-5: the /avatar-frame route
# ---------------------------------------------------------------------------


class TestAvatarFrameRoute(unittest.TestCase):
    """``GET /avatar-frame`` serves the standalone Napster SDK harness."""

    def _frame_page(self, agent):
        response = _get("/avatar-frame?agent=%s" % agent)
        self.assertEqual(
            response.status_code,
            200,
            "GET /avatar-frame?agent=%s returned %s, expected 200"
            % (agent, response.status_code),
        )
        self.assertIn("text/html", response.headers.get("Content-Type", ""))
        return _html(response)

    def _assert_sdk_loaded(self, agent):
        page = self._frame_page(agent)
        self.assertTrue(
            re.search(
                r"""<script\b[^>]*\bsrc\s*=\s*["'][^"']*%s""" % re.escape(SDK_SRC),
                page,
            ),
            "%s frame page does not load the vendored Napster SDK" % agent,
        )

    def test_alex_returns_happy_page(self):
        self._assert_sdk_loaded("alex")

    def test_dana_returns_happy_page(self):
        self._assert_sdk_loaded("dana")

    def test_unknown_agent_returns_400(self):
        response = _get("/avatar-frame?agent=unknown")
        self.assertEqual(
            response.status_code,
            400,
            "GET /avatar-frame?agent=unknown returned %s, expected 400"
            % response.status_code,
        )

    def test_missing_agent_returns_400(self):
        response = _get("/avatar-frame")
        self.assertEqual(
            response.status_code,
            400,
            "GET /avatar-frame with no agent returned %s, expected 400"
            % response.status_code,
        )

    def _assert_speaks_without_triggering_llm(self, agent):
        page = self._frame_page(agent)
        self.assertTrue(
            "sendCommand" in page,
            "%s frame page never calls sendCommand" % agent,
        )
        self.assertTrue(
            TRIGGER_RESPONSE_FALSE.search(page),
            "%s frame page does not set trigger_response: false (P0 ruling)" % agent,
        )

    def _assert_origin_guard_and_ready(self, agent):
        page = self._frame_page(agent)
        self.assertTrue(
            "event.origin" in page,
            "%s frame page does not check event.origin on incoming messages" % agent,
        )
        self.assertTrue(
            "postMessage" in page,
            "%s frame page never posts a message to the parent" % agent,
        )
        self.assertTrue(
            re.search(r"""["']ready["']""", page),
            "%s frame page does not report {type: 'ready'} to the parent" % agent,
        )

    def test_alex_frame_page_speaks_without_triggering_llm(self):
        self._assert_speaks_without_triggering_llm("alex")

    def test_dana_frame_page_speaks_without_triggering_llm(self):
        self._assert_speaks_without_triggering_llm("dana")

    def test_alex_frame_page_guards_origin_and_reports_ready(self):
        self._assert_origin_guard_and_ready("alex")

    def test_dana_frame_page_guards_origin_and_reports_ready(self):
        self._assert_origin_guard_and_ready("dana")


class TestAvatarFrameRouteRegistration(unittest.TestCase):
    """The application registers /avatar-frame in its Flask URL map."""

    def test_route_registered(self):
        rules = [rule.rule for rule in _app().url_map.iter_rules()]
        self.assertIn(
            "/avatar-frame",
            rules,
            "/avatar-frame is not registered in the Flask URL map; registered "
            "rules: %r" % sorted(rules),
        )


# ---------------------------------------------------------------------------
# Requirement 9: cumulative Stage 5-8 guards
# ---------------------------------------------------------------------------


class TestStage11CumulativeGuards(unittest.TestCase):
    """Runs the certified Stage 5, 6, 7 and 8 contracts on the same tree.

    Stage 11 is additive (UI-only changes plus one route); prior backend and
    UI contracts must continue to pass unchanged.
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
        self.assertEqual(
            result.returncode, 0, "%s regressed:\n%s" % (path.name, tail)
        )

    def test_stage5_to_stage8_contracts_still_pass(self):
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
        ):
            self._run_contract(contract)
