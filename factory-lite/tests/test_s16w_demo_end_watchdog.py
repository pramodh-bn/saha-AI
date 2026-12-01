"""LITE-S16w-VERIFY-DEMO-END-WATCHDOG-01 — demo end watchdog contract.

Task: LITE-S16w-VERIFY-DEMO-END-WATCHDOG-01. Base:
``8a10aae0c898b8501546aa32ca7bc94f2eceaaaf`` (release-frozen ``dev-v3``).
Deliberately-red, offline browser contract for the final demo speech-delay hotfix.

Contract
--------
1. The provisioned Puppeteer demo ``started`` -> missing-``ended`` watchdog is
   exactly **20000 ms**, replacing 11500 ms. It is a maximum recovery guard, not
   a fixed per-line delay.
2. A normal ``ended``/``canceled`` settles immediately and clears the watchdog;
   the next speaker still starts only after the existing 650 ms gap. Normal
   demos never wait 20 seconds.
3. A line speaking longer than 11.5 s stays active and is not cut off; with no
   terminal event it settles once at 20 s with no duplicate line, overlap or
   late-event replay.
4. Exact talk text/IDs, ``split:false``, Alex->Dana serialization, browser
   fallback, practice, cleanup and privacy remain unchanged.

Run with::

    python -m pytest factory-lite/tests/test_s16w_demo_end_watchdog.py -v
"""
import os
import re
import sys
import threading
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"
TESTS_DIR = REPO_ROOT / "factory-lite" / "tests"

S16V_CONTRACT = TESTS_DIR / "test_s16v_turn_aware_suggestions.py"
S16T_CONTRACT = TESTS_DIR / "test_s16t_right_column_suggestion.py"
S16O_CONTRACT = TESTS_DIR / "test_s16o_demo_split_contract.py"
S16G_CONTRACT = TESTS_DIR / "test_s16g_puppeteer_contract.py"

ALEX_LINES = [
    "Hi Dana, I'm really excited about this role. I was expecting something in the range of $145,000 — does that work for the team?",
    "I appreciate you saying that. Can I ask what's most important to you in reaching an agreement today?",
]
DANA_LINES = [
    "Thanks, I appreciate your enthusiasm. We were thinking closer to $138,000 — would that work for you?",
    "What matters most to me is finding someone who can contribute quickly and stay long-term.",
]

SDK_ROUTE = "**/vendor/napster-companion-api/2.0.0/bundle.js"
PINNED_SHA = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f"

DEMO_KEY = "demo-key-S16w-SENTINEL"
DEMO_ALEX = "demo-alex-S16w-SENTINEL"
DEMO_DANA = "demo-dana-S16w-SENTINEL"

FAKE_SDK_JS = r"""
(function () {
  var params = new URLSearchParams(window.location.search || "");
  var agent = params.get("agent") || "main";
  window.__agent = agent;
  window.__sendCommands = [];
  window.__talkAt = [];
  var opts = null;
  window.napsterCompanionApiSDK = {
    init: async function (getToken, o) {
      opts = o || {};
      try { await getToken(); } catch (e) {}
      var avatar = {
        muteMic: function () {},
        sendCommand: function (cmd) {
          window.__sendCommands.push(cmd);
          if (cmd && cmd.type === "talk") { window.__talkAt.push(Date.now()); }
        },
        destroy: function () { return Promise.resolve(); },
        disconnect: function () {}
      };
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
            "NAPSTER_API_KEY": "practice-key-S16w-SENTINEL",
            "NAPSTER_AGENT_ID": "practice-dana-S16w-SENTINEL",
            "NAPSTER_ALEX_AGENT_ID": "practice-alex-S16w-SENTINEL",
            "NAPSTER_DEMO_API_KEY": DEMO_KEY,
            "NAPSTER_DEMO_ALEX_AGENT_ID": DEMO_ALEX,
            "NAPSTER_DEMO_DANA_AGENT_ID": DEMO_DANA,
        })
        env.pop("FIREWORKS_API_KEY", None)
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


def _wait(page, expression, timeout=20000):
    try:
        page.wait_for_function(expression, timeout=timeout)
        return True
    except Exception:
        return False


def _frame_for(page, agent):
    for frame in page.frames:
        if ("agent=%s" % agent) in (frame.url or ""):
            return frame
    return None


def _talks(frame):
    return [
        command.get("data") or {}
        for command in frame.evaluate("() => window.__sendCommands || []")
        if command.get("type") == "talk"
    ]


def _wait_talk(frame, count, timeout=20000):
    try:
        frame.wait_for_function(
            "(n) => (window.__sendCommands || []).filter("
            "c => c.type === 'talk').length >= n",
            arg=count,
            timeout=timeout,
        )
        return True
    except Exception:
        return False


def _emit(frame, talk_id, state):
    frame.evaluate(
        "(args) => window.__emitData({event: 'talk_state_changed',"
        " data: {talk_id: args[0], state: args[1], sentence_index: null}})",
        [talk_id, state],
    )


def _rows(page):
    return [text.strip() for text in
            page.locator("#demo-transcript .bubble").all_inner_texts()]


def _fallback_visible(page):
    return page.evaluate(
        "() => { var el = document.getElementById('demo-narration-fallback');"
        " return !!el && !el.hidden; }"
    )


def _goto_demo(page):
    page.goto(_HARNESS.base_url + "/")
    page.click("#start-demo")
    if not _wait(
        page,
        "() => { var a = document.getElementById('alex-avatar-frame');"
        " var d = document.getElementById('dana-avatar-frame');"
        " return !!a && !!d && a.getAttribute('data-avatar-ready') === 'true'"
        " && d.getAttribute('data-avatar-ready') === 'true'; }",
    ):
        raise AssertionError("demo avatars never became ready")


class TestDemoEndWatchdog(unittest.TestCase):
    def setUp(self):
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def _start_first_talk(self):
        _goto_demo(self.page)
        self.alex = _frame_for(self.page, "alex")
        self.dana = _frame_for(self.page, "dana")
        self.assertTrue(_wait_talk(self.alex, 1), "first Alex talk never issued")
        self.talk = _talks(self.alex)[0]
        self.assertEqual(self.talk.get("text"), ALEX_LINES[0])
        self.assertIs(self.talk.get("split"), False)
        self.page.clock.install()
        _emit(self.alex, self.talk.get("talkId"), "started")
        self.assertTrue(
            _wait(self.page,
                  "() => document.querySelectorAll('#demo-transcript .bubble').length === 1",
                  timeout=6000),
            "started did not reveal the first line",
        )

    def test_watchdog_is_20000_and_long_speech_is_not_cut_off(self):
        self._start_first_talk()
        self.page.clock.fast_forward(11900)
        self.assertFalse(
            _fallback_visible(self.page),
            "the line was cut off before 11.9 s (old 11500 ms watchdog)",
        )
        self.assertEqual(len(_rows(self.page)), 1,
                         "a missing terminal event duplicated the line early")
        self.assertEqual(len(_talks(self.dana)), 0,
                         "the next speaker started without a terminal event")

        self.page.clock.fast_forward(8200)  # total ~20100 ms
        self.assertTrue(
            _fallback_visible(self.page),
            "no recovery was shown after the 20000 ms watchdog",
        )
        self.assertEqual(len(_rows(self.page)), 1,
                         "watchdog recovery duplicated the line")
        self.assertEqual(len(_talks(self.dana)), 0,
                         "watchdog recovery started the next speaker")
        # A late terminal event must not replay or advance anything.
        _emit(self.alex, self.talk.get("talkId"), "ended")
        self.page.clock.fast_forward(1000)
        self.assertEqual(len(_rows(self.page)), 1)
        self.assertEqual(len(_talks(self.dana)), 0,
                         "a late ended event replayed/advanced the demo")

    def test_normal_end_settles_immediately_then_650ms_gap(self):
        self._start_first_talk()
        self.page.clock.fast_forward(5000)
        self.assertFalse(_fallback_visible(self.page),
                         "a normal 5 s line was treated as an error")
        _emit(self.alex, self.talk.get("talkId"), "ended")
        self.page.clock.fast_forward(600)
        self.assertEqual(
            len(_talks(self.dana)), 0,
            "Dana started inside the 650 ms inter-speaker gap",
        )
        self.page.clock.fast_forward(100)
        self.assertTrue(
            _wait_talk(self.dana, 1, timeout=6000),
            "Dana did not start after the 650 ms gap",
        )
        self.assertEqual(_talks(self.dana)[0].get("text"), DANA_LINES[0])
        self.assertIs(_talks(self.dana)[0].get("split"), False)


class TestS16wCumulativeSubset(unittest.TestCase):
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
        for path in (S16V_CONTRACT, S16T_CONTRACT, S16O_CONTRACT, S16G_CONTRACT):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
