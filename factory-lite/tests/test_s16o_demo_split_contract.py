"""LITE-S16o-VERIFY-DEMO-SPLIT-01 — demo speech-pacing split flag contract.

Task: LITE-S16o-VERIFY-DEMO-SPLIT-01. Base:
``edce91567b06f218b4d3763bf37faca8ff705305`` (``dev-v3`` after PR #155).
Deliberately-red, offline, behaviour-only contract for the final demo
speech-pacing polish.

Contract
--------
1. The parent ``issueTalk`` posts ``{type:"talk", talkId, text, split:false}``
   for every provisioned Puppeteer demo line.
2. The demo iframe forwards the same value as
   ``SDK.sendCommand({type:"talk", data:{talkId, text, split:false}})`` with no
   ``rate``, ``speed``, ``pitch`` or other unsupported keys.
3. Demo text and talkIds are unchanged; Alex -> Dana stays serialized on
   terminal talk events with the existing readable gap and no overlap.
4. The non-provisioned browser-narration fallback and the live Conversation
   practice path are unchanged: no ``split`` leaks into either.
5. Existing S16n/S16m/S16g focused contracts stay green.

Only fake SDK, postMessage capture and timers are used; no app code, live
calls, credentials, port 8000 or host audio.

Run with::

    python -m pytest factory-lite/tests/test_s16o_demo_split_contract.py -v
"""
import json
import os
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
S16G_CONTRACT = TESTS_DIR / "test_s16g_puppeteer_contract.py"

ALEX_LINES = [
    "Hi Dana, I'm really excited about this role. I was expecting something in the range of $145,000 — does that work for the team?",
    "I appreciate you saying that. Can I ask what's most important to you in reaching an agreement today?",
]
DANA_LINES = [
    "Thanks, I appreciate your enthusiasm. We were thinking closer to $138,000 — would that work for you?",
    "What matters most to me is finding someone who can contribute quickly and stay long-term.",
]
PAIR_SCRIPT = [
    ("alex", ALEX_LINES[0]),
    ("dana", DANA_LINES[0]),
    ("alex", ALEX_LINES[1]),
    ("dana", DANA_LINES[1]),
]

SDK_ROUTE = "**/vendor/napster-companion-api/2.0.0/bundle.js"
PINNED_SHA = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f"

DEMO_KEY = "demo-key-S16o-SENTINEL"
DEMO_ALEX = "demo-alex-S16o-SENTINEL"
DEMO_DANA = "demo-dana-S16o-SENTINEL"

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
      await getToken();
      var avatar = {
        muteMic: function () {},
        sendCommand: function (cmd) {
          window.__sendCommands.push(cmd);
          if (cmd && cmd.type === "talk") { window.__talkAt.push(Date.now()); }
        },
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
  window.__emitData = function (evt) {
    if (opts && typeof opts.onData === "function") { opts.onData(evt); }
  };
})();
"""

INIT_SCRIPT = r"""
(function () {
  // Record raw parent -> frame talk messages without altering app behaviour.
  window.__inboundTalkMessages = [];
  var origAdd = window.addEventListener.bind(window);
  window.addEventListener = function (type, fn, opts) {
    if (type === "message" && typeof fn === "function") {
      origAdd(type, function (event) {
        try {
          var data = event.data || {};
          if (data && data.type === "talk") { window.__inboundTalkMessages.push(data); }
        } catch (e) {}
        return fn.call(this, event);
      }, opts);
      return;
    }
    return origAdd(type, fn, opts);
  };
  // Host-audio isolation plus a deterministic speech stub for narration tests.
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


def _wait_talk(frame, count, timeout=15000):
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
    return [text.strip() for text in page.locator("#demo-transcript .bubble").all_inner_texts()]


def _goto_demo(page):
    page.goto(_HARNESS.base_url + "/")
    page.click("#start-demo")


def _wait_ready(page):
    return _wait(
        page,
        "() => { var a = document.getElementById('alex-avatar-frame');"
        " var d = document.getElementById('dana-avatar-frame');"
        " return !!a && !!d && a.getAttribute('data-avatar-ready') === 'true'"
        " && d.getAttribute('data-avatar-ready') === 'true'; }",
        timeout=20000,
    )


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
            "NAPSTER_API_KEY": "practice-key-S16o-SENTINEL",
            "NAPSTER_AGENT_ID": "practice-dana-S16o-SENTINEL",
            "NAPSTER_ALEX_AGENT_ID": "practice-alex-S16o-SENTINEL",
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


class TestDemoSplitFlag(unittest.TestCase):
    def setUp(self):
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def test_parent_issue_talk_sends_split_false(self):
        _goto_demo(self.page)
        frames = {
            "alex": _frame_for(self.page, "alex"),
            "dana": _frame_for(self.page, "dana"),
        }
        self.assertTrue(_wait_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1), "Alex talk command never sent")
        inbound = frames["alex"].evaluate("() => window.__inboundTalkMessages || []")
        self.assertTrue(inbound, "the parent never posted a talk message to the iframe")
        message = inbound[0]
        self.assertEqual(
            set(message.keys()), {"type", "talkId", "text", "split"},
            "parent talk payload has unexpected keys: %r" % sorted(message.keys()),
        )
        self.assertIs(message.get("split"), False,
                      "parent talk payload did not set split:false")
        self.assertEqual(message.get("text"), ALEX_LINES[0],
                         "parent talk text changed")
        self.assertEqual(message.get("talkId"), _talks(frames["alex"])[0].get("talkId"))

    def test_iframe_forwards_split_false_without_unsupported_keys(self):
        _goto_demo(self.page)
        alex = _frame_for(self.page, "alex")
        self.assertTrue(_wait_ready(self.page))
        self.assertTrue(_wait_talk(alex, 1))
        data = _talks(alex)[0]
        self.assertEqual(
            set(data.keys()), {"talkId", "text", "split"},
            "forwarded talk data has unsupported keys: %r" % sorted(data.keys()),
        )
        self.assertIs(data.get("split"), False,
                      "iframe did not forward split:false")
        for unsupported in ("rate", "speed", "pitch"):
            self.assertNotIn(unsupported, data,
                             "forwarded talk data contains %r" % unsupported)
        self.assertNotIn("rate", json.dumps(data).lower())

    def test_alex_then_dana_serialized_with_gap_and_split(self):
        _goto_demo(self.page)
        frames = {
            "alex": _frame_for(self.page, "alex"),
            "dana": _frame_for(self.page, "dana"),
        }
        self.assertTrue(_wait_ready(self.page))
        seen_ids = []
        counts = {"alex": 0, "dana": 0}
        for index, (agent, line) in enumerate(PAIR_SCRIPT):
            counts[agent] += 1
            self.assertTrue(
                _wait_talk(frames[agent], counts[agent],
                           timeout=15000 if index == 0 else 8000),
                "turn %d never issued a talk command" % (index + 1),
            )
            data = _talks(frames[agent])[-1]
            self.assertEqual(data.get("text"), line,
                             "turn %d text changed" % (index + 1))
            self.assertIs(data.get("split"), False,
                          "turn %d omitted split:false" % (index + 1))
            self.assertNotIn(data.get("talkId"), seen_ids,
                             "talkId repeated across turns")
            seen_ids.append(data.get("talkId"))
            if index > 0:
                talk_at = frames[agent].evaluate(
                    "() => (window.__talkAt || [])[window.__talkAt.length - 1]"
                )
                ended_at = self.page.evaluate("() => window.__lastEndedAt || 0")
                gap = talk_at - ended_at
                self.assertGreaterEqual(gap, 500,
                                        "turn %d started inside the readable gap" % (index + 1))
                self.assertLessEqual(gap, 3000,
                                     "turn %d started more than 3 s after the prior end"
                                     % (index + 1))
            _emit(frames[agent], data.get("talkId"), "started")
            self.assertTrue(
                _wait(
                    self.page,
                    "() => document.querySelectorAll('#demo-transcript .bubble').length === %d"
                    % (index + 1),
                    timeout=6000,
                ),
                "transcript did not reveal turn %d on started" % (index + 1),
            )
            if index < len(PAIR_SCRIPT) - 1:
                self.page.evaluate("() => { window.__lastEndedAt = Date.now(); }")
                _emit(frames[agent], data.get("talkId"), "ended")
        self.assertEqual(_rows(self.page), [line for _, line in PAIR_SCRIPT])
        self.assertEqual(len(set(seen_ids)), len(PAIR_SCRIPT))

    def test_unprovisioned_fallback_emits_no_talk(self):
        saved = {
            key: os.environ.get(key)
            for key in ("NAPSTER_DEMO_API_KEY", "NAPSTER_DEMO_ALEX_AGENT_ID",
                        "NAPSTER_DEMO_DANA_AGENT_ID")
        }
        for key in saved:
            os.environ.pop(key, None)
        try:
            _goto_demo(self.page)
            frames = {
                "alex": _frame_for(self.page, "alex"),
                "dana": _frame_for(self.page, "dana"),
            }
            self.assertTrue(_wait_ready(self.page))
            spoken = False
            for _ in range(60):
                if self.page.evaluate("() => (window.__speech || {}).spoken || []"):
                    spoken = True
                    break
                time.sleep(0.1)
            self.assertTrue(spoken, "browser-narration fallback did not speak")
            self.assertEqual(
                self.page.evaluate("() => (window.__speech.spoken || [])[0]"),
                ALEX_LINES[0],
                "fallback narration no longer starts with Alex line 1",
            )
            for agent in ("alex", "dana"):
                self.assertEqual(_talks(frames[agent]), [],
                                 "%s frame received a talk command in fallback mode" % agent)
            self.assertFalse(
                any("split" in json.dumps(c) for c in
                    frames["alex"].evaluate("() => window.__sendCommands || []")),
                "fallback narration leaked split into a command",
            )
        finally:
            for key, value in saved.items():
                if value is not None:
                    os.environ[key] = value


class TestPracticePathUnchanged(unittest.TestCase):
    def setUp(self):
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def test_live_practice_typed_command_has_no_split(self):
        self.page.goto(_HARNESS.base_url + "/")
        with self.page.expect_response(
            lambda response: response.url.endswith("/api/rehearsal/sessions")
            and response.request.method == "POST"
        ) as info:
            self.page.click("#napster-connect")
        session_id = info.value.json()["session_id"]
        self.assertTrue(_wait(
            self.page,
            "() => document.querySelector('[data-testid=napster-status]')"
            ".getAttribute('data-avatar-ready') === 'true'",
            timeout=15000,
        ))
        for target in ("take_my_seat", "practice"):
            response = self.page.request.post(
                _HARNESS.base_url + "/api/rehearsal/sessions/%s/advance" % session_id,
                data=json.dumps({"to": target}),
                headers={"Content-Type": "application/json"},
            )
            self.assertEqual(response.status, 200)
        self.page.evaluate("() => show('practice')")
        self.page.fill("#practice-input", "Hello Dana, is the budget firm?")
        self.page.click("#send-utterance")
        self.assertTrue(_wait(
            self.page, "() => (window.__sendCommands || []).length >= 1", timeout=6000
        ))
        command = self.page.evaluate("() => window.__sendCommands[0]")
        self.assertEqual(command.get("type"), "send_message")
        data = command.get("data") or {}
        self.assertNotIn("split", data, "practice send_command leaked split")
        self.assertEqual(data.get("role"), "user")


class TestS16oCumulativeSubset(unittest.TestCase):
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

    def test_existing_focused_contracts_stay_green(self):
        for path in (S16N_CONTRACT, S16M_CONTRACT, S16G_CONTRACT):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
