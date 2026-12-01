"""LITE-S16v-VERIFY-TURN-AWARE-SUGGESTIONS-01 — turn-aware hint advancement.

Task: LITE-S16v-VERIFY-TURN-AWARE-SUGGESTIONS-01. Base:
``17664004535e1ca28dc13851f2ea3108d92f99f8`` (``dev-v3`` after PR #166).
Deliberately-red, offline browser contract for the live turn-aware hint fix.

Contract
--------
1. A pending right-column hint stays exact and visible with no timer while the
   user reads/speaks the current turn: speech start/stop/final, Dana events,
   transcript/status/connection/responsive updates and duplicate same-turn
   coach responses cannot hide or overwrite it.
2. A genuinely new finalised user turn (new vendor ``item_id`` for voice or a
   new local typed turn) lets that turn's new coach response replace the
   previous hint exactly once on the same right-column surface, with no click.
3. Duplicate final events, repeated item ids, delayed/older responses and
   multiple coach responses for one turn never replace twice or regress to an
   older hint; a stale async response cannot beat a newer turn.
4. Reading/speaking never auto-sends; transcript and live ``send_message``
   remain unchanged until an explicit Use this / Send mine / Dismiss action.
5. One right-column surface on desktop/mobile; exact coach prompt,
   normalisation, privacy, connection UX, transcript, demo, cleanup and
   fallbacks remain unchanged.

Run with::

    python -m pytest factory-lite/tests/test_s16v_turn_aware_suggestions.py -v
"""
import json
import os
import re
import sys
import threading
import time
import unittest
import http.server
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"
TESTS_DIR = REPO_ROOT / "factory-lite" / "tests"

S16T_CONTRACT = TESTS_DIR / "test_s16t_right_column_suggestion.py"
S16S_CONTRACT = TESTS_DIR / "test_s16s_user_coaching_ux.py"
S16R_CONTRACT = TESTS_DIR / "test_s16r_demo_audio_disclosure.py"
S16P_CONTRACT = TESTS_DIR / "test_s16p_practice_connect_ux.py"
S16O_CONTRACT = TESTS_DIR / "test_s16o_demo_split_contract.py"
S16N_CONTRACT = TESTS_DIR / "test_s16n_practice_transcript_contract.py"
S16M_CONTRACT = TESTS_DIR / "test_s16i_delete_pacing.py"
S16G_CONTRACT = TESTS_DIR / "test_s16g_puppeteer_contract.py"

TURN1 = "I was hoping for a base closer to one forty-five."
TURN2 = "Could we bridge the gap with a sign-on?"
HINT1 = "Let's anchor at one forty-five."
HINT2 = "Could we revisit the sign-on?"
SDK_ROUTE = "**/vendor/napster-companion-api/2.0.0/bundle.js"
PINNED_SHA = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f"

FAKE_SDK_JS = r"""
(function () {
  window.__sendCommands = [];
  window.__initOpts = null;
  var opts = null;
  window.napsterCompanionApiSDK = {
    init: async function (getToken, o) {
      opts = o || {};
      window.__initOpts = o || {};
      try { await getToken(); } catch (e) {}
      var avatar = { muteMic: function () {}, sendCommand: function (cmd) {
                       window.__sendCommands.push(cmd);
                     },
                     destroy: function () { return Promise.resolve(); },
                     disconnect: function () {} };
      if (o && typeof o.onAvatarReady === "function") {
        setTimeout(function () { o.onAvatarReady(true); }, 10);
      }
      return avatar;
    }
  };
  window.__emitData = function (evt) {
    if (opts && typeof opts.onData === "function") { opts.onData(evt); }
    return true;
  };
})();
"""

INIT_SCRIPT = r"""
(function () {
  window.__speech = { spoken: [] };
  var U = class { constructor(text) { this.text = text; } };
  var synth = { speak: function (u) { window.__speech.spoken.push(u.text); },
                cancel: function () {}, getVoices: function () { return []; } };
  try {
    Object.defineProperty(window, "SpeechSynthesisUtterance",
      { value: U, configurable: true });
    Object.defineProperty(window, "speechSynthesis",
      { value: synth, configurable: true });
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


class _FakeFireworksHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b""
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            parsed = {}
        self.server.requests.append(parsed)
        replies = getattr(self.server, "replies", [])
        if replies:
            item = replies.pop(0)
            content, delay = (item if isinstance(item, tuple) else (item, 0))
        else:
            content, delay = 'Suggestion: "%s"' % HINT1, 0
        if delay:
            time.sleep(delay)
        body = json.dumps({"choices": [{
            "message": {"role": "assistant", "content": content},
            "finish_reason": "stop",
        }]}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class FakeFireworks:
    def __init__(self):
        self.httpd = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), _FakeFireworksHandler
        )
        self.httpd.replies = []
        self.httpd.requests = []
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def set_replies(self, replies):
        self.httpd.replies = list(replies)

    def clear(self):
        self.httpd.replies = []
        self.httpd.requests = []

    @property
    def requests(self):
        return list(self.httpd.requests)

    @property
    def base_url(self):
        return "http://127.0.0.1:%d" % self.httpd.server_address[1]


class Harness:
    def __init__(self):
        self.server = None
        self.vendor = None
        self.fireworks = None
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
        self.fireworks = FakeFireworks()
        self.fireworks.thread.start()

        env = self.vendor.env()
        env.update({
            "NAPSTER_API_KEY": "practice-key-S16v-SENTINEL",
            "NAPSTER_AGENT_ID": "practice-dana-S16v-SENTINEL",
            "NAPSTER_ALEX_AGENT_ID": "practice-alex-S16v-SENTINEL",
            "FIREWORKS_API_KEY": "fake-fireworks-S16v",
            "FIREWORKS_BASE_URL": self.fireworks.base_url,
        })
        for key in ("NAPSTER_DEMO_API_KEY", "NAPSTER_DEMO_ALEX_AGENT_ID",
                    "NAPSTER_DEMO_DANA_AGENT_ID"):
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
        if self.fireworks is not None:
            self.fireworks.httpd.shutdown()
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
        context.set_default_timeout(15000)
        return context


_HARNESS = Harness()


def setUpModule():
    _HARNESS.start()


def tearDownModule():
    _HARNESS.stop()


def _wait(page, expression, timeout=12000):
    try:
        page.wait_for_function(expression, timeout=timeout)
        return True
    except Exception:
        return False


def _hint(page):
    return (page.locator("#whisper-text").inner_text() or "").strip()


def _wait_hint(page, text, timeout=10000):
    return _wait(
        page,
        "() => document.getElementById('whisper-text')"
        ".textContent.trim() === %r" % text,
        timeout=timeout,
    )


def _emit_user(page, text, item_id):
    page.evaluate(
        "(m) => window.__emitData({event:'message_received', data:{message:m}})",
        {"role": "user", "action": "completed", "content": text,
         "item_id": item_id},
    )


def _emit_assistant(page, text, item_id):
    page.evaluate(
        "(m) => window.__emitData({event:'message_received', data:{message:m}})",
        {"role": "assistant", "action": "completed", "content": text,
         "item_id": item_id},
    )


def _goto_practice_live(page):
    page.goto(_HARNESS.base_url + "/")
    session_id = page.evaluate("async () => { await ensureSession(); return sid; }")
    for target in ("take_my_seat", "practice"):
        response = page.request.post(
            _HARNESS.base_url + "/api/rehearsal/sessions/%s/advance" % session_id,
            data=json.dumps({"to": target}),
            headers={"Content-Type": "application/json"},
        )
        if response.status != 200:
            raise AssertionError("advance failed: %s" % response.status)
    page.evaluate("() => show('practice')")
    page.click("#practice-connect")
    if not _wait(
        page,
        "() => document.querySelector('#practice-connect-status')"
        ".textContent.trim() === 'Dana connected'",
        timeout=15000,
    ):
        raise AssertionError("practice avatar never connected")
    return session_id


class TestTurnAwareSuggestions(unittest.TestCase):
    def setUp(self):
        _HARNESS.fireworks.clear()
        self.context = _HARNESS.context()
        self.page = self.context.new_page()
        self.requests = []
        self.page.on(
            "request",
            lambda request: self.requests.append(
                (request.method, request.url, request.post_data or "")
            ),
        )

    def tearDown(self):
        self.context.close()

    def _coach_requests(self):
        return len(_HARNESS.fireworks.requests)

    def _practice_posts(self):
        return [entry for entry in self.requests
                if entry[0] == "POST" and entry[1].endswith("/practice")]

    def _check_requests(self):
        return [entry for entry in self.requests
                if "accepted=" in entry[1] and "coach-whisper" not in entry[1]]

    def test_same_turn_hint_persists_through_events(self):
        _HARNESS.fireworks.set_replies([
            ('Suggestion: "%s"' % HINT1, 0),
        ])
        _goto_practice_live(self.page)
        _emit_user(self.page, TURN1, "u1")
        self.assertTrue(_wait_hint(self.page, HINT1), "first hint never appeared")
        requests_before = self._coach_requests()

        for event in ("speech_started", "speech_stopped", "speech_final"):
            self.page.evaluate(
                "(name) => handlePracticeData({event: name, data: {}})", event
            )
        _emit_assistant(self.page, "Dana acknowledges the range.", "a1")
        self.page.evaluate("() => setStatus('Dana connected')")
        self.page.set_viewport_size({"width": 375, "height": 667})
        time.sleep(0.2)
        self.page.set_viewport_size({"width": 1280, "height": 800})
        time.sleep(0.2)
        _emit_user(self.page, TURN1, "u1")  # duplicate same item

        self.assertEqual(_hint(self.page), HINT1,
                         "a same-turn event replaced the pending hint")
        self.assertEqual(self._coach_requests(), requests_before,
                         "a duplicate same-turn event requested another hint")
        self.assertGreaterEqual(self.page.locator("#whisper-panel").count(), 1)
        self.assertEqual(self._practice_posts(), [],
                         "reading the hint auto-sent a practice turn")

    def test_new_finalized_turn_replaces_hint_exactly_once(self):
        _HARNESS.fireworks.set_replies([
            ('Suggestion: "%s"' % HINT1, 0),
            ('Suggestion: "%s"' % HINT2, 0),
        ])
        _goto_practice_live(self.page)
        _emit_user(self.page, TURN1, "u1")
        self.assertTrue(_wait_hint(self.page, HINT1))
        _emit_user(self.page, TURN2, "u2")
        self.assertTrue(
            _wait_hint(self.page, HINT2),
            "a new finalised turn did not advance the right-column hint",
        )
        self.assertEqual(self._coach_requests(), 2,
                         "the new turn did not request exactly one new hint")

        # Duplicate final event for the same item must not replace again.
        _emit_user(self.page, TURN2, "u2")
        time.sleep(0.6)
        self.assertEqual(_hint(self.page), HINT2,
                         "a duplicate final event changed the hint")
        self.assertEqual(self._coach_requests(), 2,
                         "a duplicate final event requested another hint")

        # A stale re-delivery of the older turn must not regress the hint.
        _emit_user(self.page, TURN1, "u1")
        time.sleep(0.6)
        self.assertEqual(_hint(self.page), HINT2,
                         "a stale prior-turn event regressed the hint")
        self.assertEqual(self._coach_requests(), 2)

    def test_new_local_typed_turn_advances_hint(self):
        _HARNESS.fireworks.set_replies([
            ('Suggestion: "%s"' % HINT1, 0),
            ('Suggestion: "%s"' % HINT2, 0),
            ('Suggestion: "An older turn response that must be ignored."', 0),
        ])
        session_id = _goto_practice_live(self.page)
        _emit_user(self.page, TURN1, "u1")
        self.assertTrue(_wait_hint(self.page, HINT1), "first hint never appeared")
        # Reading Hint 1 alone sends nothing.
        self.assertEqual(self.page.evaluate("() => window.__sendCommands || []"), [])
        self.assertEqual(self._practice_posts(), [])

        self.page.fill("#practice-input", TURN2)
        self.page.click("#send-utterance")
        # Resolve the typed pending state as the vendor echo path would.
        _emit_user(self.page, TURN2, "local-user-1")
        self.assertTrue(
            _wait_hint(self.page, HINT2, timeout=10000),
            "a new local typed turn did not advance the right-column hint",
        )
        self.assertEqual(self._coach_requests(), 2,
                         "the typed turn did not request exactly one new hint")

        commands = [command for command in
                    self.page.evaluate("() => window.__sendCommands || []")
                    if command.get("type") == "send_message"]
        self.assertEqual(len(commands), 1, "the typed turn was sent more than once")
        self.assertEqual((commands[0].get("data") or {}).get("text"), TURN2)
        snapshot = self.page.request.get(
            _HARNESS.base_url + "/api/rehearsal/sessions/%s" % session_id
        ).json()
        typed_rows = [entry["utterance"] for entry in snapshot["transcript"]
                      if entry.get("speaker") == "user"
                      and entry.get("utterance") == TURN2]
        self.assertEqual(len(typed_rows), 1,
                         "the typed turn was persisted more than once")

        # Duplicate typed echo must not request or replace again.
        _emit_user(self.page, TURN2, "local-user-1")
        time.sleep(0.6)
        self.assertEqual(_hint(self.page), HINT2,
                         "a duplicate typed echo changed the hint")
        self.assertEqual(self._coach_requests(), 2,
                         "a duplicate typed echo requested another hint")

        # A delayed/uncorrelated older response cannot regress the hint.
        self.page.evaluate(
            "async () => { const s = await fetchWhisper('older turn');"
            " if (s) showWhisper(s, 'older turn'); }"
        )
        time.sleep(0.6)
        self.assertEqual(_hint(self.page), HINT2,
                         "a stale older response regressed the typed-turn hint")

    def test_stale_async_response_cannot_win(self):
        _HARNESS.fireworks.set_replies([
            ('Suggestion: "%s"' % HINT1, 1.2),
            ('Suggestion: "%s"' % HINT2, 0),
        ])
        _goto_practice_live(self.page)
        _emit_user(self.page, TURN1, "u1")
        time.sleep(0.05)
        _emit_user(self.page, TURN2, "u2")
        self.assertTrue(
            _wait_hint(self.page, HINT2, timeout=4000),
            "the newer turn's hint did not appear first",
        )
        time.sleep(1.6)
        self.assertEqual(_hint(self.page), HINT2,
                         "a delayed older response overwrote the newer hint")

    def test_reading_never_sends_and_explicit_action_delivers_once(self):
        _HARNESS.fireworks.set_replies([
            ('Suggestion: "%s"' % HINT1, 0),
        ])
        _goto_practice_live(self.page)
        _emit_user(self.page, TURN1, "u1")
        self.assertTrue(_wait_hint(self.page, HINT1))
        self.assertEqual(self.page.evaluate("() => window.__sendCommands || []"), [],
                         "reading the hint sent a live command")
        self.assertEqual(self._practice_posts(), [],
                         "reading the hint sent a practice turn")

        self.page.get_by_role("button", name=re.compile(r"^Send mine$")).click()
        self.assertTrue(
            _wait(self.page,
                  "() => (window.__sendCommands || []).filter("
                  "c => c.type === 'send_message').length >= 1",
                  timeout=10000),
            "Send mine did not deliver the user's words",
        )
        commands = [command for command in
                    self.page.evaluate("() => window.__sendCommands || []")
                    if command.get("type") == "send_message"]
        self.assertEqual(len(commands), 1, "Send mine delivered more than once")
        self.assertEqual((commands[0].get("data") or {}).get("text"), TURN1)
        self.assertEqual(self._practice_posts(), [],
                         "Send mine incorrectly used POST /practice in live mode")


class TestS16vCumulativeSubset(unittest.TestCase):
    def _run(self, path):
        self.assertTrue(path.is_file(), "%s is missing" % path.name)
        env = dict(os.environ)
        for key in ("NAPSTER_BASE_URL", "NAPSTER_API_KEY", "NAPSTER_AGENT_ID",
                    "NAPSTER_ALEX_AGENT_ID", "NAPSTER_DEMO_API_KEY",
                    "NAPSTER_DEMO_ALEX_AGENT_ID", "NAPSTER_DEMO_DANA_AGENT_ID",
                    "FIREWORKS_API_KEY", "FIREWORKS_BASE_URL"):
            env.pop(key, None)
        import subprocess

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

    def test_relevant_contracts_stay_green(self):
        for path in (S16T_CONTRACT, S16S_CONTRACT, S16R_CONTRACT, S16P_CONTRACT,
                     S16O_CONTRACT, S16N_CONTRACT, S16M_CONTRACT, S16G_CONTRACT):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
