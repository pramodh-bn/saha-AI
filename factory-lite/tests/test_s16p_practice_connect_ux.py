"""LITE-S16p-VERIFY-PRACTICE-CONNECT-UX-01 — practice connection-state UX.

Task: LITE-S16p-VERIFY-PRACTICE-CONNECT-UX-01. Base:
``562318f743c85477cf2a34118ac16acb887fa043`` (``dev-v3`` after PR #157).
Deliberately-red, offline, browser-only contract for the practice connection UX.

Contract
--------
1. Entering practice with no live connection shows a practice-scoped primary
   button **Connect Dana**, helper copy exactly
   **Connect Dana to talk to the live avatar.**, and a persistent accessible
   status **Dana is not connected**.
2. No connected state is invented: before readiness the page does not claim
   "Dana connected", typed text uses the existing offline ``POST /practice``
   fallback, and no live ``send_command`` is emitted.
3. A connect click disables the CTA, sets the accessible status
   **Connecting Dana…**, and makes exactly one connection attempt even when
   dispatched twice.
4. On ready: status **Dana connected**; the connect CTA is no longer a visible
   primary action; input/send are enabled.
5. On SDK error: status returns to **Dana is not connected**, a visible
   **Try again** action appears, no fake transcript or coach hint is shown, and
   retry makes exactly one new connection attempt.
6. Take-my-seat entry, privacy (no credentials/agent ids in the DOM) and the
   accessible status/button semantics are preserved.

Run with::

    python -m pytest factory-lite/tests/test_s16p_practice_connect_ux.py -v
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"
TESTS_DIR = REPO_ROOT / "factory-lite" / "tests"

S16N_CONTRACT = TESTS_DIR / "test_s16n_practice_transcript_contract.py"
S16M_CONTRACT = TESTS_DIR / "test_s16i_delete_pacing.py"
S16O_CONTRACT = TESTS_DIR / "test_s16o_demo_split_contract.py"
S16G_CONTRACT = TESTS_DIR / "test_s16g_puppeteer_contract.py"

CONNECT_LABEL = "Connect Dana"
HELPER_TEXT = "Connect Dana to talk to the live avatar."
STATUS_IDLE = "Dana is not connected"
STATUS_CONNECTING = "Connecting Dana\u2026"
STATUS_READY = "Dana connected"
RETRY_LABEL = "Try again"

SDK_ROUTE = "**/vendor/napster-companion-api/2.0.0/bundle.js"
PINNED_SHA = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f"

PRACTICE_KEY = "practice-key-S16p-SENTINEL"
PRACTICE_AGENT = "practice-agent-S16p-SENTINEL"

FAKE_SDK_JS = r"""
(function () {
  window.__sendCommands = [];
  var opts = null;
  window.napsterCompanionApiSDK = {
    init: async function (getToken, o) {
      opts = o || {};
      await getToken();
      var avatar = {
        muteMic: function () {},
        sendCommand: function (cmd) { window.__sendCommands.push(cmd); },
        destroy: function () { return Promise.resolve(); },
        disconnect: function () {}
      };
      window.__avatar = avatar;
      if (o && typeof o.onAvatarReady === "function") {
        setTimeout(function () { o.onAvatarReady(true); }, 10);
      }
      return avatar;
    }
  };
  window.__emitError = function () {
    if (opts && typeof opts.onError === "function") { opts.onError({ code: "synthetic" }); }
  };
})();
"""

INIT_SCRIPT = r"""
(function () {
  window.__speech = { spoken: [], canceled: 0 };
  var FakeUtterance = class { constructor(text) { this.text = text; } };
  var fakeSynth = {
    speak: function (u) { window.__speech.spoken.push(u.text); },
    cancel: function () { window.__speech.canceled += 1; },
    getVoices: function () { return []; }
  };
  try {
    Object.defineProperty(window, "SpeechSynthesisUtterance",
      { value: FakeUtterance, configurable: true });
    Object.defineProperty(window, "speechSynthesis",
      { value: fakeSynth, configurable: true });
  } catch (e) {}
  try {
    var hex = "%s";
    var bytes = new Uint8Array(hex.match(/../g).map(function (h) { return parseInt(h, 16); }));
    if (window.crypto && crypto.subtle) {
      crypto.subtle.digest = function () { return Promise.resolve(bytes.buffer); };
    }
  } catch (e) {}
})();
""" % PINNED_SHA


def _wait(page, expression, timeout=15000):
    try:
        page.wait_for_function(expression, timeout=timeout)
        return True
    except Exception:
        return False


def _practice(page):
    return page.locator("#practice")


def _connect_button(page):
    return _practice(page).locator(
        "button", has_text=re.compile(r"^\s*Connect Dana\s*$")
    )


def _status(page):
    return _practice(page).locator("[role=status]", has_text="Dana")


def _status_text(page):
    locator = _status(page)
    if locator.count() == 0:
        return ""
    return (locator.first.inner_text() or "").strip()


def _goto_practice(page):
    page.goto(_HARNESS.base_url + "/")
    session_id = page.evaluate("async () => { await ensureSession(); return sid; }")
    for target in ("take_my_seat", "practice"):
        response = page.request.post(
            _HARNESS.base_url + "/api/rehearsal/sessions/%s/advance" % session_id,
            data=json.dumps({"to": target}),
            headers={"Content-Type": "application/json"},
        )
        if response.status != 200:
            raise AssertionError("advance to %s failed: %s" % (target, response.status))
    page.evaluate("() => show('practice')")


class Harness:
    def __init__(self):
        self.server = None
        self.vendor = None
        self.playwright = None
        self.browser = None
        self.base_url = None
        self._saved_env = {}

    def start(self):
        if str(TESTS_DIR) not in sys.path:
            sys.path.insert(0, str(TESTS_DIR))
        if str(APP_DIR) not in sys.path:
            sys.path.insert(0, str(APP_DIR))
        from s4b_helpers import FakeVendor

        self.vendor = FakeVendor()
        threading.Thread(target=self.vendor.httpd.serve_forever, daemon=True).start()
        env = self.vendor.env()
        env.update({
            "NAPSTER_API_KEY": PRACTICE_KEY,
            "NAPSTER_AGENT_ID": PRACTICE_AGENT,
            "NAPSTER_ALEX_AGENT_ID": "practice-alex-S16p-SENTINEL",
        })
        for key in ("FIREWORKS_API_KEY", "NAPSTER_DEMO_API_KEY",
                    "NAPSTER_DEMO_ALEX_AGENT_ID", "NAPSTER_DEMO_DANA_AGENT_ID"):
            env.pop(key, None)
        for key, value in env.items():
            self._saved_env[key] = os.environ.get(key)
            os.environ[key] = value

        import main
        from werkzeug.serving import make_server

        self.server = make_server("127.0.0.1", 0, main.app, threaded=True)
        self.base_url = "http://127.0.0.1:%d" % self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

        from playwright.sync_api import sync_playwright

        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(args=["--mute-audio"])

    def stop(self):
        if self.browser is not None:
            self.browser.close()
        if self.playwright is not None:
            self.playwright.stop()
        if self.server is not None:
            self.server.shutdown()
        if self.vendor is not None:
            self.vendor.httpd.shutdown()
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def context(self):
        context = self.browser.new_context()
        context.add_init_script(INIT_SCRIPT)
        context.route(
            SDK_ROUTE,
            lambda route: route.fulfill(
                status=200, content_type="application/javascript", body=FAKE_SDK_JS
            ),
        )
        context.set_default_timeout(20000)
        return context


_HARNESS = Harness()


def setUpModule():
    _HARNESS.start()


def tearDownModule():
    _HARNESS.stop()


class TestPracticeConnectUX(unittest.TestCase):
    def setUp(self):
        self.context = _HARNESS.context()
        self.page = self.context.new_page()
        self.requests = []
        self.page.on(
            "request",
            lambda request: self.requests.append((request.method, request.url)),
        )

    def tearDown(self):
        self.context.close()

    def _connect_attempts(self):
        return len([
            entry for entry in self.requests
            if entry[0] == "POST" and entry[1].endswith("/napster-session")
        ])

    def test_entry_shows_connect_cta_helper_and_accessible_status(self):
        _goto_practice(self.page)
        button = _connect_button(self.page)
        self.assertEqual(button.count(), 1,
                         "practice has no single Connect Dana button")
        self.assertTrue(button.first.is_visible(), "Connect Dana CTA is not visible")
        classes = button.first.get_attribute("class") or ""
        self.assertIn("primary", classes,
                      "Connect Dana is not presented as the primary action")
        text = re.sub(r"\s+", " ", _practice(self.page).inner_text())
        self.assertIn(HELPER_TEXT, text,
                      "missing helper copy %r" % HELPER_TEXT)
        self.assertTrue(_status(self.page).count() >= 1,
                        "missing accessible Dana connection status")
        self.assertEqual(_status_text(self.page), STATUS_IDLE,
                         "idle status is not %r" % STATUS_IDLE)

    def test_no_connected_state_before_ready_and_offline_fallback_available(self):
        _goto_practice(self.page)
        self.page.fill("#practice-input", "Is the budget firm?")
        self.page.click("#send-utterance")
        self.assertTrue(
            _wait(self.page, "() => document.querySelectorAll('#transcript p').length >= 2",
                  timeout=10000),
            "offline typed fallback no longer produces a transcript",
        )
        self.assertEqual(
            len([e for e in self.requests
                 if e[0] == "POST" and e[1].endswith("/practice")]),
            1,
            "offline typed fallback did not use POST /practice",
        )
        self.assertEqual(self.page.evaluate("() => window.__sendCommands || []"), [],
                         "an unconnected practice turn emitted a live send_command")
        self.assertNotIn(STATUS_READY, self.page.inner_text("#practice"),
                         "the page invented a connected state before readiness")

    def test_connect_click_is_single_attempt_and_shows_connecting(self):
        _goto_practice(self.page)
        self.page.evaluate(
            """() => {
              const panel = document.getElementById('practice');
              const button = Array.from(panel.querySelectorAll('button'))
                .find((el) => el.textContent.trim() === 'Connect Dana');
              if (!button) throw new Error('no practice Connect Dana button');
              button.dispatchEvent(new MouseEvent('click', {bubbles: true}));
              button.dispatchEvent(new MouseEvent('click', {bubbles: true}));
            }"""
        )
        self.assertTrue(
            _wait(self.page, "() => document.getElementById('practice') "
                            ".innerText.includes('Connecting Dana')", timeout=4000),
            "status did not show %r after the click" % STATUS_CONNECTING,
        )
        self.assertEqual(_status_text(self.page), STATUS_CONNECTING,
                         "accessible status did not change to %r" % STATUS_CONNECTING)
        self.assertTrue(_connect_button(self.page).first.is_disabled(),
                        "Connect Dana was not disabled while connecting")
        time.sleep(0.5)
        self.assertEqual(self._connect_attempts(), 1,
                         "double dispatch made more than one connection attempt")

    def test_ready_shows_connected_hides_cta_and_enables_input(self):
        _goto_practice(self.page)
        _connect_button(self.page).first.click()
        self.assertTrue(
            _wait(self.page, "() => { var s = document.querySelector('#practice [role=status]');"
                            " return !!s && s.textContent.trim() === 'Dana connected'; }",
                  timeout=15000),
            "status did not reach %r" % STATUS_READY,
        )
        button = _connect_button(self.page)
        if button.count():
            self.assertFalse(button.first.is_visible(),
                             "Connect Dana remains visible after readiness")
        self.assertFalse(self.page.locator("#practice-input").is_disabled(),
                         "practice input is disabled after readiness")
        self.assertFalse(self.page.locator("#send-utterance").is_disabled(),
                         "send button is disabled after readiness")

    def test_error_shows_disconnected_try_again_and_retry_one_attempt(self):
        _goto_practice(self.page)
        _connect_button(self.page).first.click()
        self.assertTrue(
            _wait(self.page, "() => { var s = document.querySelector('#practice [role=status]');"
                            " return !!s && s.textContent.trim() === 'Dana connected'; }",
                  timeout=15000),
        )
        self.page.evaluate("() => window.__emitError()")
        self.assertTrue(
            _wait(self.page, "() => { var s = document.querySelector('#practice [role=status]');"
                            " return !!s && s.textContent.trim() === 'Dana is not connected'; }",
                  timeout=6000),
            "error did not return the status to %r" % STATUS_IDLE,
        )
        retry = _practice(self.page).get_by_role("button", name=re.compile(r"^Try again$"))
        self.assertEqual(retry.count(), 1, "no visible Try again action after an error")
        self.assertTrue(retry.first.is_visible())
        self.assertEqual(self.page.locator("#transcript p").count(), 0,
                         "an error invented transcript content")
        self.assertEqual(self.page.locator("#coach-hints .coach-hint").count(), 0,
                         "an error invented a coach hint")
        attempts_before = self._connect_attempts()
        with self.page.expect_response(
            lambda response: response.url.endswith("/napster-session")
            and response.request.method == "POST"
        ):
            retry.first.click()
        self.assertEqual(self._connect_attempts(), attempts_before + 1,
                         "retry did not make exactly one new connection attempt")

    def test_take_my_seat_and_privacy_preserved(self):
        _goto_practice(self.page)
        self.assertEqual(self.page.locator("#take-my-seat").count(), 1,
                         "take-my-seat entry disappeared")
        body = self.page.inner_text("body")
        self.assertNotIn(PRACTICE_KEY, body,
                         "a credential leaked into browser-visible text")
        self.assertNotIn(PRACTICE_AGENT, body,
                         "a raw agent id leaked into browser-visible text")
        self.assertEqual(_status(self.page).first.get_attribute("role"), "status",
                         "connection status is not exposed as role=status")


class TestS16pCumulativeSubset(unittest.TestCase):
    def _run(self, path):
        self.assertTrue(path.is_file(), "%s is missing" % path.name)
        env = dict(os.environ)
        for key in ("NAPSTER_BASE_URL", "NAPSTER_API_KEY", "NAPSTER_AGENT_ID",
                    "NAPSTER_ALEX_AGENT_ID", "NAPSTER_DEMO_API_KEY",
                    "NAPSTER_DEMO_ALEX_AGENT_ID", "NAPSTER_DEMO_DANA_AGENT_ID",
                    "FIREWORKS_API_KEY"):
            env.pop(key, None)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", str(path), "-q", "-k", "not cumulative"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=2400,
            env=env,
        )
        tail = (result.stdout or "")[-6000:] + (result.stderr or "")[-2000:]
        self.assertEqual(result.returncode, 0, "%s regressed:\n%s" % (path.name, tail))

    def test_relevant_focused_contracts_stay_green(self):
        for path in (S16N_CONTRACT, S16M_CONTRACT, S16O_CONTRACT, S16G_CONTRACT):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
