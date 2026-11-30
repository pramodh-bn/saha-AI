"""LITE-S16f-VERIFY-NARRATION-01 — deterministic demo-narration acceptance contract.

Task: LITE-S16f-VERIFY-NARRATION-01. Base: ``110d217d6c4c4b1139adfdd9b7cdb05d9aa5724f``
(``dev-v3`` after PR #144). This is a deliberately-red acceptance contract for
the owner-approved deadline path:

* the two live Napster faces stay mic-muted and visual-only;
* the exact scripted lines are spoken by browser ``SpeechSynthesisUtterance``,
  honestly labelled as browser narration;
* one line at a time, gated by ``onend`` plus a bounded readable gap;
* an honest, user-controlled fallback when speech synthesis is unavailable;
* take-my-seat cancels narration, disconnects both iframe sessions, performs
  exactly one backend Napster DELETE, waits for cleanup, and only then advances;
* a 502 cleanup retains the vendor handle, blocks advance and exposes retry.

Behaviour is exercised against the real Flask app running in-process on an
ephemeral loopback port (never port 8000), with a loopback fake Napster vendor
(from ``s4b_helpers.FakeVendor``) and Playwright/Chromium. The browser mock
provides:

* ``window.SpeechSynthesisUtterance`` / ``window.speechSynthesis`` with a test
  hook ``window.__finishSpeech(ok)``; overlapping ``speak`` calls are counted;
* a fake Napster SDK script served for the vendored bundle URL; its avatar
  records ``muteMic`` and posts ``{__testDisconnect: true, agent}`` to the
  parent on ``disconnect``/``destroy``; it also records ``Date.now()`` when
  ``onAvatarReady(true)`` fires;
* a stubbed SHA-256 digest so the main page's pinned SDK-integrity check passes
  for the fake bundle (no real vendor code or network is involved).

Contract conventions (the Builder must satisfy these observables):

1. Narration starts only after both iframe faces report ready, and the first
   spoken line is ``DEMO_TURNS[0]``. The normal-state UI states that the live
   Napster avatars are visual only and the audio is browser narration, and never
   claims a Napster voice speaks the scripted lines.
2. While an utterance is pending (``onend`` not fired), no further utterance is
   started and no new transcript row appears. Every transition (Alex→Dana and
   Dana→next Alex) starts after a shared readable minimum of **500 ms** and
   within **3 s** of the prior ``onend``.
3. Finishing Dana starts the next Alex line; all six pairs render exactly
   ``DEMO_TURNS[i]`` then ``DANA_DEMO_REPLIES[i]``. Both iframe instances receive
   **zero** ``sendCommand`` calls and stay ``muteMic``-ed throughout.
4. Missing speech synthesis, and a real utterance ``onerror`` after narration
   started, both show visible browser-narration fallback text plus a visible
   user control (retry/continue/next/advance/skip). Neither auto-advances before
   the user acts, and no text claims a Napster voice is speaking.
5. Take-my-seat cancels narration, both iframes disconnect, exactly one
   ``DELETE .../napster-session`` returns 200 before the first ``/advance``, and
   a subsequent practice avatar allocation returns 200 (no ``already_connected``).
6. A 502 DELETE leaves the demo in place with no ``/advance``, a visible retry
   control, no second demo allocation, and retry then succeeds.
7. Iframe avatars call ``muteMic``, both iframes keep the autoplay allow
   attribute, narration starts after onAvatarReady, and no console line contains
   scripted narration content.

Run with::

    python -m pytest factory-lite/tests/test_s16f_narration_contract.py -v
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

STAGE11_CONTRACT = TESTS_DIR / "test_stage11_contract.py"
STAGE12_CONTRACT = TESTS_DIR / "test_stage12_contract.py"
STAGE14_CONTRACT = TESTS_DIR / "test_stage14_contract.py"
STAGE15_CONTRACT = TESTS_DIR / "test_stage15_contract.py"
P0_CONTRACT = TESTS_DIR / "test_p0_trigger_response_static.py"

ALEX_LINES = [
    "Hi Dana, I'm really excited about this role. I was expecting something in the range of $145,000 — does that work for the team?",
    "I appreciate you saying that. Can I ask what's most important to you in reaching an agreement today?",
    "That's helpful context. I want to make sure this works for both of us — what does the budget look like on your end?",
    "I understand there's a ceiling. Given that, I'm flexible on structure — would a sign-on bonus help bridge the gap?",
    "That sounds like it could work. If we landed at $138,000 base plus a $10,000 sign-on, would that clear the threshold for you?",
    "Great — I think we have a deal. Thanks for working through this with me, Dana.",
]
DANA_LINES = [
    "Thanks, I appreciate your enthusiasm. We were thinking closer to $138,000 — would that work for you?",
    "What matters most to me is finding someone who can contribute quickly and stay long-term.",
    "Our budget ceiling is $138,000 base. I do have some flexibility on the structure if that helps.",
    "A sign-on bonus is something I could explore. What figure were you thinking?",
    "That structure — $138,000 base plus a $10,000 sign-on — works for me. Let me confirm with HR.",
    "Likewise. I think this will be a great fit. Welcome aboard, Alex.",
]

SDK_ROUTE = "**/vendor/napster-companion-api/2.0.0/bundle.js"
PINNED_SHA = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f"

FAKE_SDK_JS = r"""
(function () {
  var params = new URLSearchParams(window.location.search || "");
  var agent = params.get("agent") || "main";
  window.__agent = agent;
  window.napsterCompanionApiSDK = {
    init: async function (getToken, opts) {
      await getToken();
      var avatar = {
        muteMic: function () { window.__muted = (window.__muted || 0) + 1; },
        sendCommand: function (cmd) {
          window.__sendCommands = window.__sendCommands || [];
          window.__sendCommands.push(cmd);
        },
        disconnect: function () {
          window.__disconnected = (window.__disconnected || 0) + 1;
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ __testDisconnect: true, agent: agent }, "*");
          }
        },
        destroy: function () {
          window.__disconnected = (window.__disconnected || 0) + 1;
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ __testDisconnect: true, agent: agent }, "*");
          }
        }
      };
      window.__avatar = avatar;
      if (opts && typeof opts.onAvatarReady === "function") {
        setTimeout(function () {
          window.__readyAt = Date.now();
          opts.onAvatarReady(true);
        }, 20);
      }
      return avatar;
    }
  };
})();
"""

SPEECH_INIT = r"""
(function () {
  try {
    var hex = "%s";
    var bytes = new Uint8Array(hex.match(/../g).map(function (h) { return parseInt(h, 16); }));
    if (window.crypto && crypto.subtle) {
      crypto.subtle.digest = function () { return Promise.resolve(bytes.buffer); };
    }
  } catch (e) {}
  window.__testDisconnects = [];
  window.addEventListener("message", function (event) {
    var data = event.data || {};
    if (data.__testDisconnect) { window.__testDisconnects.push(data.agent); }
  });
  window.__speech = { spoken: [], at: [], canceled: 0, pending: null, overlaps: 0, lastEndAt: null };
  var FakeUtterance = class {
    constructor(text) { this.text = text; this.onend = null; this.onerror = null; }
  };
  var fakeSynth = {
    speak: function (utterance) {
      if (window.__speech.pending) { window.__speech.overlaps += 1; }
      window.__speech.pending = utterance;
      window.__speech.spoken.push(utterance.text);
      window.__speech.at.push(Date.now());
    },
    cancel: function () { window.__speech.canceled += 1; window.__speech.pending = null; },
    getVoices: function () { return []; }
  };
  try {
    Object.defineProperty(window, "SpeechSynthesisUtterance", { value: FakeUtterance, configurable: true });
    Object.defineProperty(window, "speechSynthesis", { value: fakeSynth, configurable: true });
  } catch (e) {
    window.SpeechSynthesisUtterance = FakeUtterance;
    window.speechSynthesis = fakeSynth;
  }
  window.__finishSpeech = function (ok) {
    var utterance = window.__speech.pending;
    if (!utterance) { return false; }
    window.__speech.pending = null;
    window.__speech.lastEndAt = Date.now();
    if (ok === false) {
      if (utterance.onerror) { utterance.onerror({ error: "synthesis-failed" }); }
    } else if (utterance.onend) {
      utterance.onend({});
    }
    return true;
  };
})();
""" % PINNED_SHA

SPEECH_ABSENT = r"""
(function () {
  try { Object.defineProperty(window, "speechSynthesis", { value: undefined, configurable: true }); } catch (e) {}
  try { delete window.SpeechSynthesisUtterance; } catch (e) {}
  window.__speech = { spoken: [], canceled: 0, unavailable: true };
  try {
    var hex = "%s";
    var bytes = new Uint8Array(hex.match(/../g).map(function (h) { return parseInt(h, 16); }));
    if (window.crypto && crypto.subtle) { crypto.subtle.digest = function () { return Promise.resolve(bytes.buffer); }; }
  } catch (e) {}
  window.__testDisconnects = [];
  window.addEventListener("message", function (event) {
    var data = event.data || {};
    if (data.__testDisconnect) { window.__testDisconnects.push(data.agent); }
  });
})();
""" % PINNED_SHA


def _wait(page, expression, timeout=12000):
    try:
        page.wait_for_function(expression, timeout=timeout)
        return True
    except Exception:
        return False


class Harness:
    """One in-process Flask server, fake vendor and Chromium for the module."""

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
        env["NAPSTER_ALEX_AGENT_ID"] = "agent-alex-s16f"
        env["NAPSTER_AGENT_ID"] = "agent-dana-s16f"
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
        self.browser = self.playwright.chromium.launch()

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

    def context(self, speech=True):
        context = self.browser.new_context()
        context.add_init_script(SPEECH_INIT if speech else SPEECH_ABSENT)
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


def _goto_demo(page):
    page.goto(_HARNESS.base_url + "/")
    page.click("#start-demo")


def _spoken(page):
    return page.evaluate("() => (window.__speech && window.__speech.spoken) || []")


def _finish(page, ok=True):
    return page.evaluate("(ok) => window.__finishSpeech(ok)", ok)


def _row_texts(page):
    return [
        text.strip()
        for text in page.locator("#demo-transcript .bubble").all_inner_texts()
    ]


def _visible_controls(page, pattern):
    controls = page.locator("button:visible, a:visible")
    result = []
    for index in range(controls.count()):
        element = controls.nth(index)
        text = (element.inner_text() or "").strip()
        if re.search(pattern, text, re.IGNORECASE):
            result.append((element, text))
    return result


def _wait_for_control(page, pattern, timeout=10000):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        controls = _visible_controls(page, pattern)
        if controls:
            return controls
        time.sleep(0.1)
    return []


def _frame_for(page, agent):
    for frame in page.frames:
        if ("agent=%s" % agent) in (frame.url or ""):
            return frame
    return None


class TestDeterministicNarration(unittest.TestCase):
    """Browser narration is onend-gated, one line at a time."""

    def setUp(self):
        self.context = _HARNESS.context(speech=True)
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def test_first_line_waits_for_avatar_readiness_and_then_speaks(self):
        _goto_demo(self.page)
        self.assertTrue(
            _wait(self.page, "() => (window.__speech.spoken || []).length >= 1"),
            "no browser utterance started within 12 s; demo narration is silent",
        )
        spoken = _spoken(self.page)
        self.assertEqual(spoken[0], ALEX_LINES[0], "first spoken line is not Alex turn 1")
        self.assertEqual(len(_row_texts(self.page)), 1, "transcript raced ahead of speech")
        demo_text = self.page.inner_text("#demo")
        self.assertTrue(
            re.search(
                r"napster[^.]{0,80}visual|visual[^.]{0,80}napster",
                demo_text,
                re.IGNORECASE,
            ),
            "normal-state UI does not state that the live Napster avatars are visual only",
        )
        self.assertTrue(
            re.search(r"browser\s+narration", demo_text, re.IGNORECASE),
            "normal-state UI does not label the audio as browser narration",
        )
        self.assertFalse(
            re.search(
                r"napster[^.]{0,40}(voice|speaks?|speaking)",
                demo_text,
                re.IGNORECASE,
            ),
            "normal-state UI claims a Napster voice speaks the scripted lines",
        )
        for agent in ("alex", "dana"):
            frame = _frame_for(self.page, agent)
            self.assertIsNotNone(frame, "missing %s iframe" % agent)
            ready_at = frame.evaluate("() => window.__readyAt || 0")
            self.assertGreater(ready_at, 0, "%s never reported avatar-ready" % agent)
        spoken_at = self.page.evaluate("() => window.__speech.at[0]")
        for agent in ("alex", "dana"):
            frame = _frame_for(self.page, agent)
            self.assertGreaterEqual(
                spoken_at,
                frame.evaluate("() => window.__readyAt || 0"),
                "narration started before %s was ready" % agent,
            )

    def test_pending_utterance_blocks_next_line(self):
        _goto_demo(self.page)
        self.assertTrue(
            _wait(self.page, "() => (window.__speech.spoken || []).length >= 1"),
            "no browser utterance started",
        )
        time.sleep(1.5)
        spoken = _spoken(self.page)
        rows = _row_texts(self.page)
        self.assertEqual(len(spoken), 1, "a fixed timer advanced to another utterance")
        self.assertEqual(len(rows), 1, "transcript advanced while the line was still speaking")
        self.assertEqual(rows[0], ALEX_LINES[0], "transcript text diverged from the script")

    def test_onend_gates_dana_then_next_alex_pair(self):
        _goto_demo(self.page)
        self.assertTrue(
            _wait(self.page, "() => (window.__speech.spoken || []).length >= 1"),
            "no browser utterance started",
        )
        self.assertTrue(_finish(self.page), "no pending utterance to finish")
        self.assertTrue(
            _wait(
                self.page,
                "() => (window.__speech.spoken || []).length >= 2",
                timeout=4000,
            ),
            "Dana did not start after Alex's utterance ended",
        )
        spoken = _spoken(self.page)
        self.assertEqual(spoken[1], DANA_LINES[0], "second spoken line is not Dana turn 1")
        gap = self.page.evaluate("() => window.__speech.at[1] - window.__speech.lastEndAt")
        self.assertGreaterEqual(gap, 500, "Dana started inside the readable minimum gap")
        self.assertLessEqual(gap, 3000, "gap after onend exceeded 3 s")
        self.assertEqual(len(_row_texts(self.page)), 2, "transcript not in lockstep with speech")

        self.assertTrue(_finish(self.page), "no Dana utterance to finish")
        self.assertTrue(
            _wait(
                self.page,
                "() => (window.__speech.spoken || []).length >= 3",
                timeout=4000,
            ),
            "Alex turn 2 did not start after Dana's utterance ended",
        )
        self.assertEqual(_spoken(self.page)[2], ALEX_LINES[1], "third spoken line is not Alex turn 2")
        gap = self.page.evaluate("() => window.__speech.at[2] - window.__speech.lastEndAt")
        self.assertGreaterEqual(gap, 500, "Alex turn 2 started inside the readable minimum gap")
        self.assertLessEqual(gap, 3000, "gap before Alex turn 2 exceeded 3 s")
        self.assertEqual(len(_row_texts(self.page)), 3, "transcript not in lockstep with speech")
        self.assertEqual(
            self.page.evaluate("() => window.__speech.overlaps"), 0,
            "two utterances were active at the same time",
        )

    def test_onerror_stops_progression_and_requires_user_action(self):
        _goto_demo(self.page)
        self.assertTrue(
            _wait(self.page, "() => (window.__speech.spoken || []).length >= 1"),
            "no browser utterance started",
        )
        rows_before = len(_row_texts(self.page))
        self.assertTrue(_finish(self.page, ok=False), "no pending utterance to fail")
        self.assertTrue(
            _wait(
                self.page,
                "() => /unavailable|failed|manual/i.test(document.body.innerText)",
                timeout=5000,
            ),
            "a real utterance error did not surface the honest fallback state",
        )
        time.sleep(1.5)
        self.assertEqual(
            len(_spoken(self.page)), 1,
            "narration auto-advanced after an utterance error",
        )
        self.assertEqual(
            len(_row_texts(self.page)), rows_before,
            "transcript advanced after an utterance error without user action",
        )
        controls = _wait_for_control(
            self.page, r"(retry|continue|next|advance|skip)", timeout=5000
        )
        self.assertTrue(controls, "no user-controlled recovery after an utterance error")
        controls[0][0].click()
        self.assertTrue(
            _wait(
                self.page,
                "() => (window.__speech.spoken || []).length >= 2 || "
                "document.querySelectorAll('#demo-transcript .message-row').length > %d"
                % rows_before,
                timeout=6000,
            ),
            "user action after an utterance error did not resume the demo",
        )

    def test_full_six_pair_transcript_matches_script(self):
        _goto_demo(self.page)
        expected = []
        for index in range(6):
            expected.append(ALEX_LINES[index])
            self.assertTrue(
                _wait(
                    self.page,
                    "() => (window.__speech.spoken || []).length >= %d" % (index * 2 + 1),
                    timeout=12000 if index == 0 else 5000,
                ),
                "Alex turn %d was never spoken" % (index + 1),
            )
            self.assertEqual(_spoken(self.page)[-1], ALEX_LINES[index],
                             "Alex turn %d text mismatch" % (index + 1))
            if index > 0:
                self._assert_readable_gap("Alex turn %d" % (index + 1))
            self.assertTrue(_finish(self.page), "no Alex utterance to finish at turn %d" % (index + 1))

            expected.append(DANA_LINES[index])
            self.assertTrue(
                _wait(
                    self.page,
                    "() => (window.__speech.spoken || []).length >= %d" % (index * 2 + 2),
                    timeout=5000,
                ),
                "Dana turn %d was never spoken" % (index + 1),
            )
            self.assertEqual(_spoken(self.page)[-1], DANA_LINES[index],
                             "Dana turn %d text mismatch" % (index + 1))
            self._assert_readable_gap("Dana turn %d" % (index + 1))
            self.assertTrue(_finish(self.page), "no Dana utterance to finish at turn %d" % (index + 1))

        self.assertEqual(_row_texts(self.page), expected,
                         "displayed transcript diverged from the scripted lines")
        self.assertEqual(self.page.evaluate("() => window.__speech.overlaps"), 0,
                         "overlapping utterances detected")
        for agent in ("alex", "dana"):
            frame = _frame_for(self.page, agent)
            self.assertIsNotNone(frame, "missing %s iframe" % agent)
            self.assertEqual(
                frame.evaluate("() => (window.__sendCommands || []).length"),
                0,
                "%s iframe received sendCommand during the demo; faces must stay visual-only"
                % agent,
            )
            self.assertGreaterEqual(
                frame.evaluate("() => window.__muted || 0"), 1,
                "%s iframe avatar is not mic-muted" % agent,
            )

    def _assert_readable_gap(self, label):
        gap = self.page.evaluate(
            "() => window.__speech.at[window.__speech.at.length - 1] - window.__speech.lastEndAt"
        )
        self.assertGreaterEqual(gap, 500, "%s started inside the readable minimum gap" % label)
        self.assertLessEqual(gap, 3000, "gap before %s exceeded 3 s" % label)


class TestNarrationFallback(unittest.TestCase):
    """Missing speech synthesis yields an honest, user-controlled fallback."""

    def setUp(self):
        self.context = _HARNESS.context(speech=False)
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()

    def test_visible_fallback_does_not_auto_advance(self):
        _goto_demo(self.page)
        shown = _wait(
            self.page,
            "() => /browser\\s+narration/i.test(document.body.innerText) && "
            "/unavailable|not available|off|disabled|manual/i.test(document.body.innerText)",
            timeout=12000,
        )
        body = self.page.inner_text("body")
        self.assertTrue(shown, "no visible browser-narration fallback text appeared")
        rows = _row_texts(self.page)
        self.assertLessEqual(
            len(rows), 1,
            "transcript auto-advanced without speech and without user action",
        )
        # Give any fixed timer a chance to race before the user acts.
        time.sleep(1.5)
        self.assertLessEqual(
            len(_row_texts(self.page)), 1,
            "transcript auto-advanced without speech and without user action",
        )
        self.assertFalse(
            re.search(r"napster[^.]{0,40}(voice|speaking)", body, re.IGNORECASE),
            "page claims a Napster voice is speaking when narration is unavailable",
        )

    def test_user_control_continues_the_demo(self):
        _goto_demo(self.page)
        controls = _wait_for_control(
            self.page, r"(continue|next|advance|skip|show transcript)", timeout=12000
        )
        self.assertTrue(
            controls, "no visible user control to continue past unavailable narration"
        )
        before = len(_row_texts(self.page))
        controls[0][0].click()
        time.sleep(1.0)
        after = len(_row_texts(self.page))
        status = self.page.inner_text("#status")
        completed = re.search(r"(complete|skipped|practice)", status, re.IGNORECASE)
        self.assertTrue(
            after > before or completed,
            "user control neither advanced the transcript nor completed/skipped the demo",
        )


class TestTakeMySeatCleanup(unittest.TestCase):
    """Take-my-seat tears down narration and both vendor sessions before advancing."""

    def setUp(self):
        self.context = _HARNESS.context(speech=True)
        self.page = self.context.new_page()
        self._console = []
        self.page.on("console", lambda message: self._console.append(message.text))
        self.events = []
        self.page.on(
            "request",
            lambda request: self.events.append(
                ("req", request.method, request.url, time.monotonic())
            ),
        )
        self.page.on(
            "response",
            lambda response: self.events.append(
                ("res", response.request.method, response.url, response.status, time.monotonic())
            ),
        )

    def tearDown(self):
        with _HARNESS.vendor.httpd.lock:
            _HARNESS.vendor.httpd.fail_delete_count = 0
        self.context.close()

    def _requests(self, method, suffix):
        return [
            event for event in self.events
            if event[0] == "req" and event[1] == method and event[2].endswith(suffix)
        ]

    def test_success_path_cancels_disconnects_deletes_once_then_advances(self):
        _goto_demo(self.page)
        self.assertTrue(
            _wait(self.page, "() => (window.__speech.spoken || []).length >= 1"),
            "narration never started",
        )
        self.page.click("#take-my-seat")
        self.assertTrue(
            _wait(
                self.page,
                "() => !document.getElementById('practice').hidden",
                timeout=15000,
            ),
            "practice screen did not open after take-my-seat",
        )

        canceled = self.page.evaluate("() => window.__speech.canceled")
        self.assertGreaterEqual(canceled, 1, "active browser narration was not cancelled")

        disconnects = self.page.evaluate("() => window.__testDisconnects")
        self.assertEqual(
            sorted(set(disconnects)), ["alex", "dana"],
            "both iframe vendor sessions must disconnect; saw %r" % (disconnects,),
        )

        deletes = self._requests("DELETE", "/napster-session")
        self.assertEqual(len(deletes), 1, "expected exactly one backend Napster DELETE")
        delete_responses = [
            event for event in self.events
            if event[0] == "res" and event[1] == "DELETE" and event[2].endswith("/napster-session")
        ]
        self.assertTrue(delete_responses, "DELETE never received a response")
        self.assertEqual(delete_responses[0][3], 200, "cleanup DELETE was not a success")
        advances = self._requests("POST", "/advance")
        self.assertTrue(advances, "take-my-seat did not advance the session")
        delete_index = min(
            index for index, event in enumerate(self.events)
            if event[0] == "res" and event[1] == "DELETE" and event[2].endswith("/napster-session")
        )
        advance_index = min(
            index for index, event in enumerate(self.events)
            if event[0] == "req" and event[1] == "POST" and event[2].endswith("/advance")
        )
        self.assertLess(
            delete_index, advance_index,
            "stage advance started before cleanup completed",
        )

        self.page.click("#napster-connect")
        connected = _wait(
            self.page,
            "() => document.querySelector('[data-testid=napster-status]').textContent === 'connected'",
            timeout=15000,
        )
        self.assertTrue(
            connected,
            "practice avatar did not connect after demo cleanup (status=%r)"
            % self.page.inner_text("[data-testid=napster-status]"),
        )
        practice_posts = [
            event for event in self.events
            if event[0] == "res" and event[1] == "POST" and event[2].endswith("/napster-session")
        ]
        self.assertTrue(practice_posts, "practice allocation POST was not observed")
        self.assertNotIn(409, [event[3] for event in practice_posts],
                         "practice allocation hit already_connected")

    def test_502_cleanup_blocks_advance_and_retry_succeeds(self):
        _HARNESS.vendor.fail_next_deletes(1)
        _goto_demo(self.page)
        self.assertTrue(
            _wait(self.page, "() => (window.__speech.spoken || []).length >= 1"),
            "narration never started",
        )
        created_before = len(_HARNESS.vendor.ledger()["created"])
        self.page.click("#take-my-seat")
        time.sleep(3.0)
        self.assertTrue(
            self.page.evaluate("() => !document.getElementById('demo').hidden"),
            "demo screen was left even though cleanup failed",
        )
        self.assertTrue(
            self.page.evaluate("() => document.getElementById('practice').hidden"),
            "practice opened despite a failed cleanup DELETE",
        )
        self.assertEqual(
            self._requests("POST", "/advance"), [],
            "session advanced despite a failed cleanup DELETE",
        )
        retry_controls = _visible_controls(self.page, r"(retry|try again)")
        self.assertTrue(retry_controls, "no visible retry control after a 502 cleanup")
        first_delete = [
            event for event in self.events
            if event[0] == "res" and event[1] == "DELETE" and event[2].endswith("/napster-session")
        ]
        self.assertTrue(first_delete, "cleanup DELETE never received a response")
        self.assertEqual(first_delete[0][3], 502, "expected a 502 cleanup response")
        self.assertEqual(
            len(_HARNESS.vendor.ledger()["created"]), created_before,
            "cleanup failure triggered a new vendor allocation",
        )
        retry_controls[0][0].click()
        self.assertTrue(
            _wait(
                self.page,
                "() => !document.getElementById('practice').hidden",
                timeout=15000,
            ),
            "retry did not complete cleanup and open practice",
        )
        deletes = self._requests("DELETE", "/napster-session")
        self.assertEqual(len(deletes), 2, "retry did not issue exactly one more DELETE")
        self.assertEqual(
            len(_HARNESS.vendor.ledger()["created"]), created_before,
            "retry created a second demo allocation",
        )

    def test_preserved_safeguards_and_no_content_logging(self):
        _goto_demo(self.page)
        self.assertTrue(
            _wait(self.page, "() => (window.__speech.spoken || []).length >= 1"),
            "narration never started",
        )
        for agent in ("alex", "dana"):
            frame = _frame_for(self.page, agent)
            self.assertIsNotNone(frame, "missing %s iframe" % agent)
            self.assertGreaterEqual(
                frame.evaluate("() => window.__muted || 0"), 1,
                "%s iframe avatar did not call muteMic" % agent,
            )
        for agent in ("alex", "dana"):
            allow = self.page.get_attribute("#%s-avatar-frame" % agent, "allow") or ""
            self.assertIn(
                "autoplay", allow,
                "%s demo iframe lost its autoplay permission" % agent,
            )
        for line in _spoken(self.page):
            self.assertFalse(
                any(line[:40] in entry for entry in self._console),
                "scripted narration content leaked into console output",
            )


class TestAllocationLifecycle(unittest.TestCase):
    """Backend allocation is freed by the app-driven DELETE and blocked on failure."""

    def setUp(self):
        with _HARNESS.vendor.httpd.lock:
            _HARNESS.vendor.httpd.fail_delete_count = 0
        self.client = _HARNESS.client()
        self.vendor = _HARNESS.vendor

    def _create(self):
        created = self.client.post("/api/rehearsal/sessions", json={})
        self.assertEqual(created.status_code, 201)
        return created.get_json()["session_id"]

    def _advance_to_practice(self, session_id):
        for target in ("take_my_seat", "practice"):
            response = self.client.post(
                "/api/rehearsal/sessions/%s/advance" % session_id,
                json={"to": target},
            )
            self.assertEqual(response.status_code, 200)

    def test_demo_delete_frees_slot_for_practice_allocation(self):
        session_id = self._create()
        demo = self.client.post(
            "/api/rehearsal/sessions/%s/napster-session" % session_id,
            json={"channel_type": "webrtc", "avatar": "dana"},
        )
        self.assertEqual(demo.status_code, 200, "demo allocation failed: %r" % (demo.get_json(),))
        self.assertGreaterEqual(len(self.vendor.ledger()["created"]), 1)

        deleted = self.client.delete(
            "/api/rehearsal/sessions/%s/napster-session" % session_id
        )
        self.assertEqual(deleted.status_code, 200, "app-driven DELETE failed")

        self._advance_to_practice(session_id)
        for scope in ("rehearsal", "avatar"):
            response = self.client.post(
                "/api/rehearsal/sessions/%s/consent" % session_id,
                json={"schema": "sah.consent.v1", "scope": scope, "granted": True},
            )
            self.assertEqual(response.status_code, 200)
        practice = self.client.post(
            "/api/rehearsal/sessions/%s/napster-session" % session_id,
            json={"channel_type": "webrtc", "avatar": "dana"},
        )
        self.assertEqual(
            practice.status_code, 200,
            "practice allocation failed after demo cleanup: %r" % (practice.get_json(),),
        )
        self.assertNotEqual(
            (practice.get_json() or {}).get("error"), "already_connected",
            "practice allocation hit already_connected",
        )

    def test_failed_delete_retains_handle_and_retry_does_not_reallocate(self):
        session_id = self._create()
        demo = self.client.post(
            "/api/rehearsal/sessions/%s/napster-session" % session_id,
            json={"channel_type": "webrtc", "avatar": "dana"},
        )
        self.assertEqual(demo.status_code, 200)
        created_before = len(self.vendor.ledger()["created"])

        self.vendor.fail_next_deletes(1)
        failed = self.client.delete(
            "/api/rehearsal/sessions/%s/napster-session" % session_id
        )
        self.assertEqual(failed.status_code, 502, "vendor DELETE failure was not surfaced")
        self.assertTrue(
            (failed.get_json() or {}).get("connection_retained"),
            "failed DELETE did not retain the vendor handle",
        )

        retried = self.client.delete(
            "/api/rehearsal/sessions/%s/napster-session" % session_id
        )
        self.assertEqual(retried.status_code, 200, "retry DELETE did not succeed")
        self.assertEqual(
            len(self.vendor.ledger()["created"]), created_before,
            "retry created a second demo allocation instead of reusing the handle",
        )


class TestS16fCumulativeSubset(unittest.TestCase):
    """Relevant prior contracts still pass, without touching port 8000."""

    def _run(self, path):
        self.assertTrue(path.is_file(), "%s is missing" % path.name)
        env = dict(os.environ)
        for key in ("NAPSTER_BASE_URL", "NAPSTER_API_KEY", "NAPSTER_AGENT_ID",
                    "NAPSTER_ALEX_AGENT_ID", "FIREWORKS_API_KEY"):
            env.pop(key, None)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", str(path), "-q", "-k", "not cumulative"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=1800,
            env=env,
        )
        tail = (result.stdout or "")[-6000:] + (result.stderr or "")[-2000:]
        self.assertEqual(result.returncode, 0, "%s regressed:\n%s" % (path.name, tail))

    def test_stage11_stage12_stage14_stage15_and_p0_features_pass(self):
        for path in (
            STAGE11_CONTRACT,
            STAGE12_CONTRACT,
            STAGE14_CONTRACT,
            STAGE15_CONTRACT,
            P0_CONTRACT,
        ):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
