"""LITE-S16g-VERIFY-PUPPETEER-01 — owner-provisioned four-agent demo contract.

Task: LITE-S16g-VERIFY-PUPPETEER-01. Base: ``4efaf8b91ec42ea13c7ed13770e11d98d6ada3ad``
(``dev-v3`` after PR #146). This is a deliberately-red acceptance contract for
the owner-provisioned, Puppeteer-driven demo. It defines observable behaviour at
two real boundaries only: the HTTP API (Flask test client) and the Napster SDK
(fake bundle inside the real iframes, driven by Playwright/Chromium). No source
name/AST checks are used.

Provisioned mode = all three ``NAPSTER_DEMO_API_KEY``,
``NAPSTER_DEMO_ALEX_AGENT_ID`` and ``NAPSTER_DEMO_DANA_AGENT_ID`` set. Sentinel
values are used, never real credentials.

Wire contract the implementation must satisfy
---------------------------------------------
A. Credential routing (HTTP boundary)
   ``POST /api/rehearsal/sessions/<id>/napster-session`` accepts an explicit
   ``purpose`` field, ``"demo"`` or ``"practice"``.
   * When any demo variable is configured, a request without ``purpose`` is
     rejected with 400 ``{"error": "purpose_required"}`` and makes no upstream
     call.
   * An unknown ``purpose`` is rejected with 400 ``{"error":
     "unsupported_purpose"}``.
   * ``purpose="demo"`` uses ``NAPSTER_DEMO_API_KEY`` plus
     ``NAPSTER_DEMO_ALEX_AGENT_ID`` (avatar ``alex``) or
     ``NAPSTER_DEMO_DANA_AGENT_ID`` (avatar ``dana``). If any demo variable is
     missing it answers 503 ``{"error": "demo_unavailable"}`` without any
     upstream call and without falling back to practice credentials.
   * ``purpose="practice"`` uses ``NAPSTER_API_KEY`` plus
     ``NAPSTER_ALEX_AGENT_ID`` (alex) or ``NAPSTER_AGENT_ID`` (dana).
   * No configured credential appears in any API response, the main page HTML or
     the avatar-frame HTML.

B. Puppeteer-safe iframe configuration (SDK boundary)
   ``GET /avatar-frame?agent=alex|dana`` still serves one SDK context per iframe.
   Each demo iframe calls ``SDK.init`` with
   ``features.inactiveTimeout.enabled === false``, calls ``muteMic`` after
   readiness, allocates through ``purpose="demo"`` with a distinct demo agent per
   face, and never issues a ``send_message`` command.

C. Talk protocol (SDK + DOM boundary)
   The parent drives each scripted line with a ``talk`` command delivered to the
   owning iframe as ``postMessage({type: "talk", talkId, text})``. The iframe
   forwards exactly ``avatar.sendCommand({type: "talk", data: {talkId, text}})``
   — camel-case ``talkId`` on the outbound command. ``talkId`` values are unique
   across the twelve turns, deterministic across runs, and a retry of the same
   line uses a fresh unique ``talkId``.
   The real SDK 2.0.0 delivers speech events through
   ``SDK.init(getToken, {onData(evt)})`` with ``evt.event ===
   "talk_state_changed"`` and the state under ``evt.data`` as snake-case
   ``talk_id``. The iframe must filter that authentic envelope and relay it to
   the parent as ``postMessage({type: "talk_state_changed", agent, talk_id,
   state})`` where ``state`` is one of
   ``preparing | started | in_progress | ended | canceled``.
   * The transcript reveals a line only when the matching ``started`` arrives.
   * Only a matching ``ended`` may complete that turn and start the next line
     after a shared readable gap of 500-3000 ms.
   * A matching ``canceled`` must not complete the line: it pauses the demo and
     requires an explicit user choice. Stale, wrong-agent and wrong-``talk_id``
     events are ignored.
   * Six Alex/Dana pairs serialize with zero overlap and exact script text.
   * Provider failures arrive through ``onError`` (or a bounded missing
     ``started``/``ended`` timeout), not as a ``talk_state_changed`` error
     state. They show honest user-controlled retry/continue/skip, never race the
     transcript, and retry reissues the same line with a fresh unique ``talkId``.

D. Take-my-seat
   Sends the documented ``cancel`` command to the iframe owning the active talk
   before destroy, destroys both iframe SDK sessions, deletes both retained demo
   vendor connections exactly once through the app boundary, and advances only
   after confirmed cleanup. A failed teardown or DELETE retains handles, blocks
   practice and offers a deterministic retry without reallocation.

E. Fallback preservation
   When no demo variable is configured the merged S16f browser-narration
   fallback still runs against practice credentials; the S16f, S16e and Stage
   11/12/14/15/P0 focused contracts stay green.

Run with::

    python -m pytest factory-lite/tests/test_s16g_puppeteer_contract.py -v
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

S16F_CONTRACT = TESTS_DIR / "test_s16f_narration_contract.py"
S16E_CONTRACT = TESTS_DIR / "test_s16e_coach_fireworks.py"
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
SCRIPT = []
for _index in range(6):
    SCRIPT.append(("alex", ALEX_LINES[_index]))
    SCRIPT.append(("dana", DANA_LINES[_index]))

SDK_ROUTE = "**/vendor/napster-companion-api/2.0.0/bundle.js"
PINNED_SHA = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f"

PRACTICE_KEY = "practice-key-S16G-SENTINEL"
PRACTICE_ALEX = "practice-alex-S16G-SENTINEL"
PRACTICE_DANA = "practice-dana-S16G-SENTINEL"
DEMO_KEY = "demo-key-S16G-SENTINEL"
DEMO_ALEX = "demo-alex-S16G-SENTINEL"
DEMO_DANA = "demo-dana-S16G-SENTINEL"

FAKE_SDK_JS = r"""
(function () {
  var params = new URLSearchParams(window.location.search || "");
  var agent = params.get("agent") || "main";
  window.__agent = agent;
  window.__muted = 0;
  window.__destroyed = 0;
  window.__sendCommands = [];
  window.__talks = [];
  window.__talkAt = [];
  window.__eventLog = [];
  window.__initOpts = null;
  var initOpts = null;
  window.napsterCompanionApiSDK = {
    init: async function (getToken, opts) {
      initOpts = opts || {};
      window.__initOpts = opts || {};
      await getToken();
      var avatar = {
        muteMic: function () { window.__muted += 1; },
        sendCommand: function (cmd) {
          window.__sendCommands.push(cmd);
          window.__eventLog.push({ kind: "command", type: cmd && cmd.type });
          if (cmd && cmd.type === "talk") {
            var data = cmd.data || {};
            window.__talks.push({ talk_id: data.talkId, text: data.text });
            window.__talkAt.push(Date.now());
          }
        },
        destroy: function () {
          window.__eventLog.push({ kind: "destroy" });
          if (window.__failDestroy) {
            return Promise.reject(new Error("synthetic destroy failure"));
          }
          window.__destroyed += 1;
          if (window.parent && window.parent !== window) {
            window.parent.postMessage({ __testDisconnect: true, agent: agent }, "*");
          }
          return Promise.resolve();
        },
        disconnect: function () {
          window.__eventLog.push({ kind: "disconnect" });
          window.__destroyed += 1;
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
  // Authentic SDK 2.0.0 delivery: SDK.init(..., { onData(evt) }) with
  // evt.event === "talk_state_changed" and the state under evt.data.
  window.__emitTalk = function (talkId, state) {
    if (initOpts && typeof initOpts.onData === "function") {
      initOpts.onData({
        event: "talk_state_changed",
        data: { talk_id: talkId, state: state, sentence_index: null }
      });
    }
    return true;
  };
  // Provider/SDK failure path: SDK.init(..., { onError }) with a metadata-free
  // synthetic error. There is no documented talk_state_changed "error" state.
  window.__emitError = function () {
    if (initOpts && typeof initOpts.onError === "function") {
      initOpts.onError({ code: "synthetic_sdk_failure" });
    }
    return true;
  };
})();
"""

AUDIO_ISOLATION_INIT = r"""
// Harness isolation: run before any page/app script. Windows native
// SpeechSynthesis ignores Chromium's --mute-audio, so replace the host-audio
// path with a deterministic no-op and record harmless counters.
(function () {
  window.__audioIsolation = { installed: false, speak: 0, cancel: 0 };
  var marker = window.__audioIsolation;
  function noopSpeak() { marker.speak += 1; }
  function noopCancel() { marker.cancel += 1; }
  try {
    var synth = window.speechSynthesis;
    var patched = false;
    if (synth) {
      try {
        Object.defineProperty(synth, "speak", {
          value: noopSpeak, configurable: true, writable: true
        });
        Object.defineProperty(synth, "cancel", {
          value: noopCancel, configurable: true, writable: true
        });
        patched = true;
      } catch (inner) {}
      if (!patched) {
        try { synth.speak = noopSpeak; synth.cancel = noopCancel; patched = true; }
        catch (inner2) {}
      }
      if (!patched) {
        // Native property shape: swap in a safe stand-in object.
        var standin = {
          speak: noopSpeak,
          cancel: noopCancel,
          pause: function () {},
          resume: function () {},
          getVoices: function () { return []; },
          pending: false,
          speaking: false,
          paused: false,
          onvoiceschanged: null
        };
        try {
          Object.defineProperty(window, "speechSynthesis", {
            value: standin, configurable: true, writable: true
          });
          patched = true;
        } catch (inner3) {}
      }
    }
    marker.installed = patched;
  } catch (e) {
    marker.installed = false;
  }
})();
"""

DIGEST_INIT = r"""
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
})();
""" % PINNED_SHA


def _wait(page, expression, timeout=15000):
    try:
        page.wait_for_function(expression, timeout=timeout)
        return True
    except Exception:
        return False


def _frames(page):
    return {
        "alex": _frame_for(page, "alex"),
        "dana": _frame_for(page, "dana"),
    }


def _frame_for(page, agent):
    for frame in page.frames:
        if ("agent=%s" % agent) in (frame.url or ""):
            return frame
    return None


def _talks(frame):
    return frame.evaluate("() => window.__talks || []")


def _emit(frame, talk_id, state):
    return frame.evaluate(
        "(args) => window.__emitTalk(args[0], args[1])", [talk_id, state]
    )


def _talk_count(frame):
    return frame.evaluate("() => (window.__talks || []).length")


def _wait_talk(frame, count, timeout=15000):
    try:
        frame.wait_for_function(
            "(n) => (window.__talks || []).length >= n", arg=count, timeout=timeout
        )
        return True
    except Exception:
        return False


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


def _goto_demo(page):
    page.goto(_HARNESS.base_url + "/")
    page.click("#start-demo")


def _wait_both_ready(page, timeout=20000):
    return _wait(
        page,
        "() => { var a = document.getElementById('alex-avatar-frame');"
        " var d = document.getElementById('dana-avatar-frame');"
        " return !!a && !!d && a.getAttribute('data-avatar-ready') === 'true'"
        " && d.getAttribute('data-avatar-ready') === 'true'; }",
        timeout=timeout,
    )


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
        env.update({
            "NAPSTER_API_KEY": PRACTICE_KEY,
            "NAPSTER_AGENT_ID": PRACTICE_DANA,
            "NAPSTER_ALEX_AGENT_ID": PRACTICE_ALEX,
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
        # Harness isolation: never let the headless browser reach the host audio
        # device. The base app may attempt SpeechSynthesis audio even though the
        # acceptance tests only inspect DOM/SDK state.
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
        # Isolation script is registered first so it runs before any app code.
        context.add_init_script(AUDIO_ISOLATION_INIT)
        context.add_init_script(DIGEST_INIT)
        context.route(
            SDK_ROUTE,
            lambda route: route.fulfill(
                status=200, content_type="application/javascript", body=FAKE_SDK_JS
            ),
        )
        context.set_default_timeout(20000)
        return context

    def client(self):
        import main

        return main.app.test_client()


_HARNESS = Harness()


def setUpModule():
    _HARNESS.start()


def tearDownModule():
    _HARNESS.stop()


class DemoEnvMixin(unittest.TestCase):
    """Restore the module's demo environment and the fake vendor ledger."""

    DEMO_KEYS = ("NAPSTER_DEMO_API_KEY", "NAPSTER_DEMO_ALEX_AGENT_ID",
                 "NAPSTER_DEMO_DANA_AGENT_ID")

    def setUp(self):
        with _HARNESS.vendor.httpd.lock:
            _HARNESS.vendor.httpd.fail_delete_count = 0
        self._saved = {key: os.environ.get(key) for key in self.DEMO_KEYS}
        os.environ.update({
            "NAPSTER_DEMO_API_KEY": DEMO_KEY,
            "NAPSTER_DEMO_ALEX_AGENT_ID": DEMO_ALEX,
            "NAPSTER_DEMO_DANA_AGENT_ID": DEMO_DANA,
        })

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        with _HARNESS.vendor.httpd.lock:
            _HARNESS.vendor.httpd.fail_delete_count = 0

    def forget_demo(self):
        for key in self.DEMO_KEYS:
            os.environ.pop(key, None)


class TestDemoCredentialRouting(DemoEnvMixin):
    """Purpose is explicit and routing never crosses demo/practice credentials."""

    def setUp(self):
        super().setUp()
        _HARNESS.vendor.reset()
        self.client = _HARNESS.client()

    def _session(self):
        created = self.client.post("/api/rehearsal/sessions", json={})
        self.assertEqual(created.status_code, 201)
        return created.get_json()["session_id"]

    def _allocate(self, session_id, avatar, purpose=None):
        payload = {"channel_type": "webrtc", "avatar": avatar}
        if purpose is not None:
            payload["purpose"] = purpose
        return self.client.post(
            "/api/rehearsal/sessions/%s/napster-session" % session_id, json=payload
        )

    def _vendor_calls(self):
        return [
            request for request in _HARNESS.vendor.requests()
            if request["method"] == "POST" and "/public/agents/" in request["path"]
        ]

    def test_demo_purpose_routes_to_demo_key_and_demo_agents(self):
        session_id = self._session()
        for avatar, agent in (("alex", DEMO_ALEX), ("dana", DEMO_DANA)):
            response = self._allocate(session_id, avatar, "demo")
            self.assertEqual(
                response.status_code, 200,
                "demo %s allocation failed: %r" % (avatar, response.get_json()),
            )
        calls = self._vendor_calls()
        self.assertEqual(len(calls), 2, "expected one upstream create per demo face")
        seen = {}
        for call in calls:
            self.assertEqual(
                call["headers"].get("X-Api-Key"), DEMO_KEY,
                "demo allocation did not use NAPSTER_DEMO_API_KEY",
            )
            match = re.search(r"/public/agents/([^/]+)/connections", call["path"])
            self.assertIsNotNone(match, "unexpected vendor path %r" % call["path"])
            seen[match.group(1)] = seen.get(match.group(1), 0) + 1
        self.assertEqual(
            seen, {DEMO_ALEX: 1, DEMO_DANA: 1},
            "demo faces were not routed to distinct demo agents",
        )

    def test_practice_purpose_routes_to_practice_key_and_agents(self):
        session_id = self._session()
        for target in ("take_my_seat", "practice"):
            advanced = self.client.post(
                "/api/rehearsal/sessions/%s/advance" % session_id, json={"to": target}
            )
            self.assertEqual(advanced.status_code, 200)
        for scope in ("rehearsal", "avatar"):
            self.client.post(
                "/api/rehearsal/sessions/%s/consent" % session_id,
                json={"schema": "sah.consent.v1", "scope": scope, "granted": True},
            )
        for avatar, agent in (("alex", PRACTICE_ALEX), ("dana", PRACTICE_DANA)):
            response = self._allocate(session_id, avatar, "practice")
            self.assertEqual(
                response.status_code, 200,
                "practice %s allocation failed: %r" % (avatar, response.get_json()),
            )
        calls = self._vendor_calls()
        self.assertEqual(len(calls), 2)
        seen = {}
        for call in calls:
            self.assertEqual(
                call["headers"].get("X-Api-Key"), PRACTICE_KEY,
                "practice allocation did not use NAPSTER_API_KEY",
            )
            match = re.search(r"/public/agents/([^/]+)/connections", call["path"])
            self.assertIsNotNone(match)
            seen[match.group(1)] = seen.get(match.group(1), 0) + 1
        self.assertEqual(seen, {PRACTICE_ALEX: 1, PRACTICE_DANA: 1})
        self.assertNotIn(DEMO_KEY, [call["headers"].get("X-Api-Key") for call in calls])

    def test_missing_purpose_is_rejected_without_routing(self):
        session_id = self._session()
        response = self._allocate(session_id, "dana")
        self.assertEqual(
            response.status_code, 400,
            "a demo-configured server accepted an untyped allocation",
        )
        self.assertEqual((response.get_json() or {}).get("error"), "purpose_required")
        self.assertEqual(self._vendor_calls(), [],
                         "untyped allocation reached the vendor")

    def test_unknown_purpose_is_rejected(self):
        session_id = self._session()
        response = self._allocate(session_id, "dana", "root")
        self.assertEqual(response.status_code, 400)
        self.assertEqual((response.get_json() or {}).get("error"), "unsupported_purpose")
        self.assertEqual(self._vendor_calls(), [])

    def test_demo_unavailable_never_falls_back_to_practice(self):
        self.forget_demo()
        session_id = self._session()
        response = self._allocate(session_id, "dana", "demo")
        self.assertEqual(
            response.status_code, 503,
            "demo allocation without demo credentials should be unavailable",
        )
        self.assertEqual((response.get_json() or {}).get("error"), "demo_unavailable")
        self.assertEqual(self._vendor_calls(), [],
                         "demo allocation fell through to a vendor call")

    def test_no_credential_in_any_response_or_page(self):
        session_id = self._session()
        bodies = []
        for avatar in ("alex", "dana"):
            response = self._allocate(session_id, avatar, "demo")
            bodies.append(response.get_data(as_text=True))
        bodies.append(self.client.get("/").get_data(as_text=True))
        for agent in ("alex", "dana"):
            bodies.append(
                self.client.get("/avatar-frame?agent=%s" % agent).get_data(as_text=True)
            )
        blob = "\n".join(bodies)
        for secret in (DEMO_KEY, PRACTICE_KEY):
            self.assertNotIn(secret, blob,
                             "a configured credential leaked into a response or page")


class TestPuppeteerFrameConfiguration(DemoEnvMixin):
    """Demo iframes are Puppeteer-safe and speak only via talk commands."""

    def setUp(self):
        super().setUp()
        _HARNESS.vendor.reset()
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()
        super().tearDown()

    def test_init_options_mute_and_demo_agent_routing(self):
        _goto_demo(self.page)
        self.assertTrue(_wait_both_ready(self.page), "demo avatars never became ready")
        frames = _frames(self.page)
        for agent in ("alex", "dana"):
            frame = frames[agent]
            self.assertIsNotNone(frame, "missing %s iframe" % agent)
            enabled = frame.evaluate(
                "() => { var o = window.__initOpts || {};"
                " var f = o.features || {}; var t = f.inactiveTimeout || {};"
                " return t.enabled; }"
            )
            self.assertIs(
                enabled, False,
                "%s demo iframe did not disable features.inactiveTimeout" % agent,
            )
            self.assertGreaterEqual(
                frame.evaluate("() => window.__muted || 0"), 1,
                "%s demo iframe did not mute its mic after ready" % agent,
            )
        calls = [
            request for request in _HARNESS.vendor.requests()
            if request["method"] == "POST" and "/public/agents/" in request["path"]
        ]
        routed = {}
        for call in calls:
            self.assertEqual(call["headers"].get("X-Api-Key"), DEMO_KEY)
            match = re.search(r"/public/agents/([^/]+)/connections", call["path"])
            routed[match.group(1)] = routed.get(match.group(1), 0) + 1
        self.assertEqual(routed, {DEMO_ALEX: 1, DEMO_DANA: 1},
                         "demo iframes shared or crossed demo agent ids")

    def test_no_conversation_send_message_commands(self):
        _goto_demo(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(_frames(self.page)["alex"], 1),
                        "the first talk command never reached Alex")
        frame = _frames(self.page)["alex"]
        _emit(frame, _talks(frame)[0]["talk_id"], "started")
        _emit(frame, _talks(frame)[0]["talk_id"], "ended")
        time.sleep(1.0)
        for agent in ("alex", "dana"):
            commands = _frames(self.page)[agent].evaluate(
                "() => window.__sendCommands || []"
            )
            for command in commands:
                self.assertNotEqual(
                    command.get("type"), "send_message",
                    "%s demo frame issued a Conversation send_message" % agent,
                )


class TestTalkSerialization(DemoEnvMixin):
    """Lockstep talk: reveal on matching started, complete on matching end."""

    def setUp(self):
        super().setUp()
        _HARNESS.vendor.reset()
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()
        super().tearDown()

    def test_transcript_reveals_only_on_matching_started(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1), "Alex talk command never sent")
        talk = _talks(frames["alex"])[0]
        self.assertEqual(talk["text"], ALEX_LINES[0],
                         "Alex line 1 was not sent verbatim as a talk command")
        raw = [
            command for command in
            frames["alex"].evaluate("() => window.__sendCommands || []")
            if command.get("type") == "talk"
        ]
        self.assertTrue(raw, "the frame never forwarded a talk command to the SDK")
        data = raw[0].get("data") or {}
        self.assertIsInstance(data.get("talkId"), str,
                              "outbound talk command has no camel-case talkId")
        self.assertEqual(data.get("talkId"), talk["talk_id"])
        self.assertNotIn("talk_id", data,
                         "outbound talk command used snake-case talk_id")
        self.assertEqual(data.get("text"), ALEX_LINES[0])
        time.sleep(0.8)
        self.assertEqual(
            _row_texts(self.page), [],
            "transcript revealed a line before the matching started event",
        )
        _emit(frames["alex"], talk["talk_id"], "started")
        self.assertTrue(
            _wait(
                self.page,
                "() => document.querySelectorAll('#demo-transcript .bubble').length === 1",
                timeout=6000,
            ),
            "transcript did not reveal the line on the matching started event",
        )
        self.assertEqual(_row_texts(self.page)[0], ALEX_LINES[0])

    def test_wrong_and_stale_events_are_ignored(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1))
        talk = _talks(frames["alex"])[0]
        _emit(frames["alex"], "stale-talk-id", "started")
        _emit(frames["alex"], "stale-talk-id", "ended")
        _emit(frames["dana"], talk["talk_id"], "started")
        time.sleep(1.2)
        self.assertEqual(_row_texts(self.page), [],
                         "a stale or wrong-agent event revealed a transcript line")
        self.assertEqual(_talk_count(frames["dana"]), 0,
                         "a wrong talk_state_changed advanced to the next turn")
        _emit(frames["alex"], talk["talk_id"], "started")
        self.assertTrue(
            _wait(
                self.page,
                "() => document.querySelectorAll('#demo-transcript .bubble').length === 1",
                timeout=6000,
            )
        )
        _emit(frames["alex"], talk["talk_id"], "ended")
        self.assertTrue(_wait_talk(frames["dana"], 1),
                        "a matching ended did not start the Dana turn")
        self.assertEqual(_talks(frames["dana"])[0]["text"], DANA_LINES[0])

    def test_full_six_pairs_serialize_with_gaps_and_exact_text(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page), "avatars never became ready")
        expected = []
        first_id = None
        for index, (agent, line) in enumerate(SCRIPT):
            frame = frames[agent]
            pair_index = index // 2
            count = pair_index + 1 if agent == "alex" else pair_index + 1
            self.assertTrue(
                _wait_talk(frame, count, timeout=15000 if index == 0 else 8000),
                "turn %d (%s) never issued a talk command" % (index + 1, agent),
            )
            talks = _talks(frame)
            talk = talks[count - 1]
            if first_id is None:
                first_id = talk["talk_id"]
            self.assertEqual(
                talk["text"], line,
                "turn %d text diverged from the script" % (index + 1),
            )
            if index > 0:
                gap = frame.evaluate("() => window.__talkAt[window.__talkAt.length - 1]") \
                    - self.page.evaluate("() => window.__lastEndedAt || 0")
                self.assertGreaterEqual(gap, 500,
                                        "turn %d started inside the readable gap" % (index + 1))
                self.assertLessEqual(gap, 3000,
                                     "turn %d started more than 3 s after the prior end"
                                     % (index + 1))
            _emit(frame, talk["talk_id"], "started")
            self.assertTrue(
                _wait(
                    self.page,
                    "() => document.querySelectorAll('#demo-transcript .bubble').length === %d"
                    % (index + 1),
                    timeout=6000,
                ),
                "transcript did not reveal turn %d on started" % (index + 1),
            )
            expected.append(line)
            rows = _row_texts(self.page)
            self.assertEqual(len(rows), index + 1,
                             "transcript raced after turn %d" % (index + 1))
            if index < len(SCRIPT) - 1:
                self.page.evaluate("(t) => { window.__lastEndedAt = t; }",
                                   int(time.time() * 1000))
                _emit(frame, talk["talk_id"], "ended")
            else:
                _emit(frame, talk["talk_id"], "ended")

        self.assertEqual(_row_texts(self.page), expected,
                         "final transcript diverged from the scripted lines")
        for agent in ("alex", "dana"):
            commands = frames[agent].evaluate("() => window.__sendCommands || []")
            talk_types = {command.get("type") for command in commands}
            self.assertLessEqual(
                talk_types, {"talk", "cancel"},
                "%s frame issued a non-talk command: %r" % (agent, talk_types),
            )
        # Unique talk ids.
        all_ids = []
        for agent in ("alex", "dana"):
            all_ids.extend(talk["talk_id"] for talk in _talks(frames[agent]))
        self.assertEqual(len(all_ids), 12)
        self.assertEqual(len(set(all_ids)), 12,
                         "talk ids were not unique across the demo")
        self.assertGreater(
            len(set(all_ids) & {first_id}), 0, "first talk id was not recorded"
        )

    def test_talk_ids_are_deterministic_across_runs(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1))
        first_run = _talks(frames["alex"])[0]["talk_id"]

        self.page.reload()
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1))
        second_run = _talks(frames["alex"])[0]["talk_id"]
        self.assertEqual(first_run, second_run,
                         "talk ids were not deterministic across demo runs")


class TestTalkRecovery(DemoEnvMixin):
    """A bounded talk failure shows honest user control and never races."""

    def setUp(self):
        super().setUp()
        _HARNESS.vendor.reset()
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()
        super().tearDown()

    def test_sdk_error_pauses_with_user_control(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1))
        talk = _talks(frames["alex"])[0]
        _emit(frames["alex"], talk["talk_id"], "started")
        self.assertTrue(
            _wait(
                self.page,
                "() => document.querySelectorAll('#demo-transcript .bubble').length === 1",
                timeout=6000,
            )
        )
        self.assertTrue(frames["alex"].evaluate("() => window.__emitError()"),
                        "the fake SDK has no onError path")
        controls = _wait_for_control(self.page, r"(retry|continue|next|advance|skip)",
                                     timeout=6000)
        self.assertTrue(controls, "no honest user-controlled recovery after an SDK error")
        rows_before = len(_row_texts(self.page))
        time.sleep(1.5)
        self.assertEqual(len(_row_texts(self.page)), rows_before,
                         "transcript advanced after an SDK error without user action")
        self.assertEqual(_talk_count(frames["dana"]), 0,
                         "the next turn started after an SDK error without user action")

    def test_missing_start_pauses_with_user_control(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1))
        talk = _talks(frames["alex"])[0]
        _emit(frames["alex"], talk["talk_id"], "ended")
        controls = _wait_for_control(self.page, r"(retry|continue|next|advance|skip)",
                                     timeout=6000)
        self.assertTrue(controls, "a missing started event did not surface user control")
        time.sleep(1.2)
        self.assertEqual(_row_texts(self.page), [],
                         "a line was revealed without a matching started event")
        self.assertEqual(_talk_count(frames["dana"]), 0,
                         "a missing started event advanced the demo")

    def test_missing_end_pauses_with_user_control(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1))
        talk = _talks(frames["alex"])[0]
        _emit(frames["alex"], talk["talk_id"], "started")
        self.assertTrue(
            _wait(
                self.page,
                "() => document.querySelectorAll('#demo-transcript .bubble').length === 1",
                timeout=6000,
            )
        )
        controls = _wait_for_control(self.page, r"(retry|continue|next|advance|skip)",
                                     timeout=13000)
        self.assertTrue(controls, "a missing ended event did not surface user control")
        self.assertEqual(_talk_count(frames["dana"]), 0,
                         "a missing ended event advanced the demo")

    def test_canceled_pauses_and_retry_reissues_fresh_talk_id(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1))
        first = _talks(frames["alex"])[0]
        _emit(frames["alex"], first["talk_id"], "started")
        self.assertTrue(
            _wait(
                self.page,
                "() => document.querySelectorAll('#demo-transcript .bubble').length === 1",
                timeout=6000,
            )
        )
        _emit(frames["alex"], first["talk_id"], "canceled")
        controls = _wait_for_control(self.page, r"(retry)", timeout=6000)
        self.assertTrue(controls, "a canceled talk did not offer an explicit retry")
        time.sleep(1.5)
        self.assertEqual(_talk_count(frames["alex"]), 1,
                         "a canceled talk auto-reissued without user action")
        self.assertEqual(_talk_count(frames["dana"]), 0,
                         "a canceled talk auto-advanced to the next turn")
        self.assertEqual(len(_row_texts(self.page)), 1,
                         "a canceled talk raced the transcript")
        controls[0][0].click()
        self.assertTrue(
            _wait_talk(frames["alex"], 2, timeout=8000),
            "retry after cancel did not reissue the line",
        )
        retried = _talks(frames["alex"])[1]
        self.assertEqual(retried["text"], ALEX_LINES[0],
                         "retry did not reissue the same exact line")
        self.assertNotEqual(retried["talk_id"], first["talk_id"],
                            "retry reused the canceled talkId instead of a fresh one")


class TestTakeMySeatPuppeteer(DemoEnvMixin):
    """Cancel talk, destroy both frames, delete both connections once, then advance."""

    def setUp(self):
        super().setUp()
        _HARNESS.vendor.reset()
        self.context = _HARNESS.context()
        self.page = self.context.new_page()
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
                ("res", response.request.method, response.url, response.status,
                 time.monotonic())
            ),
        )

    def tearDown(self):
        self.context.close()
        super().tearDown()

    def _start(self):
        _goto_demo(self.page)
        frames = _frames(self.page)
        self.assertTrue(_wait_both_ready(self.page))
        self.assertTrue(_wait_talk(frames["alex"], 1))
        talk = _talks(frames["alex"])[0]
        _emit(frames["alex"], talk["talk_id"], "started")
        return frames

    def test_cancels_talk_tears_down_both_once_and_advances(self):
        frames = self._start()
        created_before = len(_HARNESS.vendor.ledger()["created"])
        self.assertEqual(created_before >= 2, True)
        self.page.click("#take-my-seat")
        self.assertTrue(
            _wait(self.page, "() => !document.getElementById('practice').hidden",
                  timeout=20000),
            "practice did not open after successful cleanup",
        )
        active_log = frames["alex"].evaluate("() => window.__eventLog || []")
        cancel_index = next(
            (index for index, entry in enumerate(active_log)
             if entry.get("kind") == "command" and entry.get("type") == "cancel"),
            None,
        )
        destroy_index = next(
            (index for index, entry in enumerate(active_log)
             if entry.get("kind") == "destroy"),
            None,
        )
        self.assertIsNotNone(
            cancel_index,
            "the iframe owning the active talk was not sent the documented cancel command",
        )
        self.assertIsNotNone(destroy_index, "active talk iframe was never destroyed")
        self.assertLess(
            cancel_index, destroy_index,
            "cancel was not sent to the active talk iframe before destroy",
        )
        for agent in ("alex", "dana"):
            commands = frames[agent].evaluate("() => window.__sendCommands || []")
            self.assertFalse(
                any(command.get("type") == "talk_cancel" for command in commands),
                "%s iframe used the undocumented talk_cancel command" % agent,
            )
            self.assertGreaterEqual(
                frames[agent].evaluate("() => window.__destroyed || 0"), 1,
                "%s iframe SDK session was not destroyed" % agent,
            )
        ledger = _HARNESS.vendor.ledger()
        deleted = ledger["deleted"]
        self.assertEqual(len(deleted), 2,
                         "expected both demo vendor connections deleted, saw %r" % deleted)
        self.assertEqual(len(set(deleted)), 2,
                         "a vendor connection was deleted more than once")
        advances = [
            event for event in self.events
            if event[0] == "req" and event[1] == "POST" and event[2].endswith("/advance")
        ]
        self.assertTrue(advances, "take-my-seat did not advance the session")
        delete_index = min(
            index for index, event in enumerate(self.events)
            if event[0] == "res" and event[1] == "DELETE"
            and event[2].endswith("/napster-session")
        )
        advance_index = min(
            index for index, event in enumerate(self.events)
            if event[0] == "req" and event[1] == "POST" and event[2].endswith("/advance")
        )
        self.assertLess(delete_index, advance_index,
                        "stage advanced before vendor cleanup completed")

    def test_teardown_failure_blocks_practice_and_retry_succeeds(self):
        frames = self._start()
        frames["dana"].evaluate("() => { window.__failDestroy = true; }")
        created_before = len(_HARNESS.vendor.ledger()["created"])
        self.page.click("#take-my-seat")
        time.sleep(3.5)
        self.assertTrue(
            self.page.evaluate("() => !document.getElementById('demo').hidden"),
            "demo was left despite a failed iframe teardown",
        )
        self.assertTrue(
            self.page.evaluate("() => document.getElementById('practice').hidden"),
            "practice opened despite a failed iframe teardown",
        )
        self.assertEqual(
            [event for event in self.events
             if event[0] == "req" and event[1] == "POST" and event[2].endswith("/advance")],
            [], "session advanced despite a failed teardown",
        )
        retry = _wait_for_control(self.page, r"(retry|try again)", timeout=3000)
        self.assertTrue(retry, "no retry control after a failed teardown")
        self.assertEqual(len(_HARNESS.vendor.ledger()["created"]), created_before,
                         "teardown failure reallocated a vendor connection")
        frames["dana"].evaluate("() => { window.__failDestroy = false; }")
        retry[0][0].click()
        self.assertTrue(
            _wait(self.page, "() => !document.getElementById('practice').hidden",
                  timeout=20000),
            "retry did not complete teardown and open practice",
        )
        self.assertEqual(len(_HARNESS.vendor.ledger()["created"]), created_before,
                         "retry reallocated instead of reusing retained handles")

    def test_delete_failure_retains_handles_and_retries_without_reallocation(self):
        frames = self._start()
        _HARNESS.vendor.fail_next_deletes(1)
        created_before = len(_HARNESS.vendor.ledger()["created"])
        self.page.click("#take-my-seat")
        time.sleep(3.5)
        self.assertTrue(
            self.page.evaluate("() => !document.getElementById('demo').hidden"),
            "demo was left despite a failed vendor DELETE",
        )
        self.assertTrue(
            self.page.evaluate("() => document.getElementById('practice').hidden"),
            "practice opened despite a failed vendor DELETE",
        )
        self.assertEqual(
            [event for event in self.events
             if event[0] == "req" and event[1] == "POST" and event[2].endswith("/advance")],
            [], "session advanced despite a failed vendor DELETE",
        )
        deletes = [
            event for event in self.events
            if event[0] == "res" and event[1] == "DELETE"
            and event[2].endswith("/napster-session")
        ]
        self.assertTrue(deletes and deletes[0][3] == 502,
                        "a failed cleanup DELETE was not surfaced")
        retry = _wait_for_control(self.page, r"(retry|try again)", timeout=3000)
        self.assertTrue(retry, "no retry control after a failed cleanup DELETE")
        retry[0][0].click()
        self.assertTrue(
            _wait(self.page, "() => !document.getElementById('practice').hidden",
                  timeout=20000),
            "retry did not finish cleanup and open practice",
        )
        self.assertEqual(len(_HARNESS.vendor.ledger()["created"]), created_before,
                         "retry created a new demo allocation")


class TestFallbackPreserved(DemoEnvMixin):
    """Without demo provisioning the merged S16f path still drives the demo."""

    def setUp(self):
        super().setUp()
        self.forget_demo()
        _HARNESS.vendor.reset()
        self.client = _HARNESS.client()

    def test_unprovisioned_demo_allocation_uses_practice_not_demo(self):
        created = self.client.post("/api/rehearsal/sessions", json={})
        self.assertEqual(created.status_code, 201)
        session_id = created.get_json()["session_id"]
        response = self.client.post(
            "/api/rehearsal/sessions/%s/napster-session" % session_id,
            json={"channel_type": "webrtc", "avatar": "dana"},
        )
        self.assertEqual(response.status_code, 200,
                         "unprovisioned demo allocation broke: %r" % (response.get_json(),))
        calls = [
            request for request in _HARNESS.vendor.requests()
            if request["method"] == "POST" and "/public/agents/" in request["path"]
        ]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["headers"].get("X-Api-Key"), PRACTICE_KEY,
                         "unprovisioned demo did not use the practice credential")


class TestHarnessAudioIsolation(unittest.TestCase):
    """The harness installs a no-op host-audio path before app scripts run."""

    def test_host_audio_is_intercepted_before_app_scripts(self):
        context = _HARNESS.context()
        page = context.new_page()
        try:
            page.goto(_HARNESS.base_url + "/")
            marker = page.evaluate(
                "() => window.__audioIsolation || {installed: false}"
            )

            self.assertTrue(
                marker.get("installed"),
                "host-audio interception was not installed before app scripts",
            )
            before = marker.get("speak", 0)
            page.evaluate(
                "() => { try { window.speechSynthesis.speak("
                "new window.SpeechSynthesisUtterance('isolation-probe')); } catch (e) {} }"
            )
            after = page.evaluate("() => window.__audioIsolation.speak")
            self.assertEqual(
                after, before + 1,
                "speak was not replaced by the deterministic no-op interceptor",
            )
        finally:
            context.close()


class TestS16gCumulativeSubset(unittest.TestCase):
    """Prior certified contracts stay green on the same base."""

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

    def test_prior_contracts_stay_green(self):
        for path in (
            S16F_CONTRACT,
            S16E_CONTRACT,
            STAGE11_CONTRACT,
            STAGE12_CONTRACT,
            STAGE14_CONTRACT,
            STAGE15_CONTRACT,
            P0_CONTRACT,
        ):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
