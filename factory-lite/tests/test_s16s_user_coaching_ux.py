"""LITE-S16s-VERIFY-USER-COACHING-UX-01 — consolidated identity/coaching UX.

Task: LITE-S16s-VERIFY-USER-COACHING-UX-01. Base:
``4a611ca825b097420f2792e986a2ee37eaad70bb`` (``dev-v3`` after PR #161).
Deliberately-red, offline contract for the owner's final identity and coaching UX.

Contract
--------
1. Visible role copy throughout landing/demo/practice: **YOU are Alex, the
   candidate: get more money** and **Dana, the employer: wants to pay less**;
   no visible "Your body-double".
2. Practice shows exactly one gold/private suggestion surface titled
   **Words you could say (Dana hasn't heard these)**; no visible "Alex might
   say" card and no visible "Coach Alex" panel.
3. No rendered UI, README or project_writeup.md calls the coach "Alex" /
   "Coach Alex".
4. Alex's portrait stays visible beside the user camera and is marked **YOU**;
   Dana stays separately identified as the employer.
5. Coach endpoints/fallbacks return only candidate words: a fake Fireworks
   reply `Suggestion: "I can be flexible on sign-on."` normalises to the direct
   utterance, with no meta labels; the suggestion never enters the transcript
   unless the user explicitly sends it.
6. Provisioned disclosure: no OFFLINE MODE / visual-only / browser-narration
   notes; unprovisioned keeps the single honest note (see S16r rebaseline).
7. S16p/S16o/S16n/S16m/S16r/S16g behaviour is preserved.

Run with::

    python -m pytest factory-lite/tests/test_s16s_user_coaching_ux.py -v
"""
import json
import os
import re
import sys
import threading
import unittest
import http.server
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"
TESTS_DIR = REPO_ROOT / "factory-lite" / "tests"

S16P_CONTRACT = TESTS_DIR / "test_s16p_practice_connect_ux.py"
S16O_CONTRACT = TESTS_DIR / "test_s16o_demo_split_contract.py"
S16N_CONTRACT = TESTS_DIR / "test_s16n_practice_transcript_contract.py"
S16M_CONTRACT = TESTS_DIR / "test_s16i_delete_pacing.py"
S16R_CONTRACT = TESTS_DIR / "test_s16r_demo_audio_disclosure.py"
S16G_CONTRACT = TESTS_DIR / "test_s16g_puppeteer_contract.py"

ROLE_LINES = (
    "YOU are Alex, the candidate: get more money",
    "Dana, the employer: wants to pay less",
)
SUGGESTION_TITLE = "Words you could say (Dana hasn't heard these)"
PREFIXED_REPLY = 'Suggestion: "I can be flexible on sign-on."'
CLEAN_REPLY = "I can be flexible on sign-on."
META_PREFIX = re.compile(
    r"^(suggestion|try saying|try responding|if they deflect|alex should|"
    r"consider|good start)\b", re.IGNORECASE,
)

DEMO_KEYS = ("NAPSTER_DEMO_API_KEY", "NAPSTER_DEMO_ALEX_AGENT_ID",
             "NAPSTER_DEMO_DANA_AGENT_ID")

SDK_ROUTE = "**/vendor/napster-companion-api/2.0.0/bundle.js"
PINNED_SHA = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f"

FAKE_SDK_JS = r"""
(function () {
  window.napsterCompanionApiSDK = {
    init: async function (getToken, o) {
      try { await getToken(); } catch (e) {}
      var avatar = { muteMic: function () {}, sendCommand: function () {},
                     destroy: function () { return Promise.resolve(); },
                     disconnect: function () {} };
      if (o && typeof o.onAvatarReady === "function") {
        setTimeout(function () { o.onAvatarReady(true); }, 10);
      }
      return avatar;
    }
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
        if length:
            self.rfile.read(length)
        mode = getattr(self.server, "mode", "prefixed")
        if mode == "reasoning":
            message = {"role": "assistant", "content": "",
                       "reasoning_content": "SECRET-REASONING"}
        else:
            message = {"role": "assistant", "content": PREFIXED_REPLY}
        body = json.dumps({"choices": [{"message": message,
                                        "finish_reason": "stop"}]}).encode("utf-8")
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
        self.httpd.mode = "prefixed"
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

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
            "NAPSTER_API_KEY": "practice-key-S16s-SENTINEL",
            "NAPSTER_AGENT_ID": "practice-dana-S16s-SENTINEL",
            "NAPSTER_ALEX_AGENT_ID": "practice-alex-S16s-SENTINEL",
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

    def client(self):
        import main

        return main.app.test_client()


_HARNESS = Harness()


def setUpModule():
    _HARNESS.start()


def tearDownModule():
    _HARNESS.stop()


def _visible_text(page):
    return re.sub(r"\s+", " ", page.inner_text("body"))


def _practice_session(client):
    created = client.post("/api/rehearsal/sessions", json={})
    session_id = created.get_json()["session_id"]
    for target in ("take_my_seat", "practice"):
        client.post("/api/rehearsal/sessions/%s/advance" % session_id,
                    json={"to": target})
    return session_id


class TestRoleIdentity(unittest.TestCase):
    def setUp(self):
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def test_role_copy_on_landing_demo_and_practice(self):
        self.page.goto(_HARNESS.base_url + "/")
        for screen in ("landing", "demo", "practice"):
            self.page.evaluate("(name) => show(name)", screen)
            text = _visible_text(self.page)
            for line in ROLE_LINES:
                self.assertIn(line, text,
                              "%s does not show role copy %r" % (screen, line))
            self.assertNotIn("body-double", text.lower(),
                             "%s still shows 'Your body-double'" % screen)

    def test_practice_keeps_user_camera_and_dana_employer(self):
        self.page.goto(_HARNESS.base_url + "/")
        self.page.evaluate("() => show('practice')")
        user = self.page.locator("#user-col")
        self.assertTrue(user.is_visible(), "user camera/input column is missing")
        self.assertTrue(self.page.locator("#practice-input").is_visible(),
                        "text practice input is missing")
        dana = self.page.locator("#dana-col")
        self.assertTrue(dana.is_visible())
        self.assertIn("EMPLOYER", (dana.inner_text() or "").upper(),
                      "Dana is not identified as the employer")
        # Superseded by LITE-S16t: the Alex reference card leaves practice.
        alex = self.page.locator("#alex-col")
        for index in range(alex.count()):
            self.assertFalse(alex.nth(index).is_visible(),
                             "the superseded Alex reference card is still visible")


class TestSuggestionSurface(unittest.TestCase):
    def setUp(self):
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def test_single_gold_suggestion_surface_and_no_coach_alex(self):
        self.page.goto(_HARNESS.base_url + "/")
        self.page.evaluate("() => show('practice')")
        practice = self.page.locator("#practice")
        title = practice.get_by_text(SUGGESTION_TITLE, exact=False)
        visible = [title.nth(i) for i in range(title.count()) if title.nth(i).is_visible()]
        self.assertEqual(len(visible), 1,
                         "practice does not show exactly one %r surface" % SUGGESTION_TITLE)
        surface = visible[0]
        container = surface.locator(
            "xpath=ancestor-or-self::*[contains(@class,'whisper') or "
            "contains(@class,'gold') or contains(@class,'private')]"
        )
        self.assertGreater(container.count(), 0,
                           "suggestion surface is not gold/private styled")
        text = _visible_text(self.page)
        self.assertNotIn("ALEX MIGHT SAY", text.upper(),
                         "the separate 'Alex might say' card is still visible")
        self.assertNotIn("COACH ALEX", text.upper(),
                         "a visible 'Coach Alex' panel remains")
        self.assertEqual(
            self.page.locator("#coach-hints .coach-hint").count(), 0,
            "a second simultaneous coaching hint surface is visible",
        )


class TestStaticNaming(unittest.TestCase):
    def test_no_docs_or_rendered_ui_call_the_coach_alex(self):
        for name in ("README.md", "project_writeup.md"):
            path = REPO_ROOT / name
            self.assertTrue(path.is_file(), "%s missing" % name)
            text = path.read_text(encoding="utf-8", errors="replace").lower()
            self.assertNotIn("coach alex", text,
                             "%s still calls the coach 'Coach Alex'" % name)
            self.assertNotIn("alex might say", text,
                             "%s still says 'Alex might say'" % name)
        html = _HARNESS.client().get("/").get_data(as_text=True).lower()
        self.assertNotIn("coach alex", html,
                         "rendered UI still calls the coach 'Coach Alex'")
        self.assertNotIn("alex might say", html,
                         "rendered UI still says 'Alex might say'")


class TestCoachNormalization(unittest.TestCase):
    def setUp(self):
        self.client = _HARNESS.client()
        self.session_id = _practice_session(self.client)
        self._saved = {
            "FIREWORKS_API_KEY": os.environ.get("FIREWORKS_API_KEY"),
            "FIREWORKS_BASE_URL": os.environ.get("FIREWORKS_BASE_URL"),
        }
        os.environ["FIREWORKS_API_KEY"] = "fake-fireworks-S16s"
        os.environ["FIREWORKS_BASE_URL"] = _HARNESS.fireworks.base_url

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _whisper(self, utterance="Can you do better?"):
        return self.client.post(
            "/api/rehearsal/sessions/%s/coach-whisper" % self.session_id,
            json={"utterance": utterance},
        )

    def test_prefixed_reply_normalises_to_direct_utterance(self):
        _HARNESS.fireworks.httpd.mode = "prefixed"
        response = self._whisper()
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        suggestion = (response.get_json() or {}).get("suggestion", "")
        self.assertEqual(suggestion, CLEAN_REPLY,
                         "coach suggestion was not normalised to the direct utterance")
        self.assertIsNone(META_PREFIX.match(suggestion),
                          "coach suggestion still carries a meta preface")
        self.assertNotIn("alex", suggestion.lower())
        transcript = self.client.get(
            "/api/rehearsal/sessions/%s" % self.session_id
        ).get_json()["transcript"]
        self.assertEqual(transcript, [],
                         "the coaching suggestion entered the transcript unasked")

    def test_reasoning_only_fallback_is_a_direct_utterance(self):
        _HARNESS.fireworks.httpd.mode = "reasoning"
        response = self._whisper()
        self.assertEqual(response.status_code, 200)
        suggestion = (response.get_json() or {}).get("suggestion", "")
        self.assertTrue(suggestion, "fallback suggestion is empty")
        self.assertIsNone(META_PREFIX.match(suggestion),
                          "fallback suggestion still carries a meta preface: %r"
                          % suggestion)
        self.assertNotIn("alex", suggestion.lower())


class TestS16sCumulativeSubset(unittest.TestCase):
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

    def test_prior_contracts_stay_green(self):
        for path in (S16P_CONTRACT, S16O_CONTRACT, S16N_CONTRACT,
                     S16M_CONTRACT, S16R_CONTRACT, S16G_CONTRACT):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
