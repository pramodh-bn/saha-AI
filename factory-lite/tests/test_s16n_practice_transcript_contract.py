"""LITE-S16n-VERIFY-PRACTICE-TRANSCRIPT-01 — live practice transcript contract.

Task: LITE-S16n-VERIFY-PRACTICE-TRANSCRIPT-01. Base:
``d7882b3f108d08ac9777bd10d57c691469fce658`` (frozen ``dev-v3``). This is a
deliberately-red, behaviour-only acceptance contract for typed and spoken live
practice transcript plus coaching. It runs the real Flask app in-process on an
ephemeral loopback port with a loopback fake Napster vendor, and Playwright
Chromium with a fake SDK bundle and native SpeechSynthesis interception.

Official SDK shapes (from the specialist result):
``SDK.init(getToken, {onData(evt)})`` delivers
``{event: "message_received", data: {message: {role, action, content,
item_id, response_id, previous_item_id}}}``.
Typed practice sends exactly
``{type: "send_message", data: {role: "user", text, trigger_response: true,
delay: false}}``.

Contract (behavioural observables)
----------------------------------
1. Practice SDK init registers ``onData``. Only ``message_received`` with
   ``message.role in {user, assistant}``, ``action == "completed"``, non-empty
   bounded content and a non-empty string ``item_id`` may cause a transcript
   effect. Raw/unknown frames (system, tool, MCP, error, deltas) never relay or
   log content.
2. Typed live turn after avatar readiness: exactly one ``send_message`` command,
   zero ``POST /practice``, one optimistic user row and one coach whisper. A
   double submit is blocked. A vendor user ``completed`` echo reconciles by
   item_id/normalised text with no duplicate row, send or whisper.
3. Spoken user ``completed``: exactly one persisted user row and one whisper,
   zero ``send_command``. Empty/partial/created/canceled/interrupted/failed
   events are ignored for text and coaching.
4. Assistant ``completed``: exactly one counterpart row and one coach hint after
   a matching user turn; deltas are ignored. Assistant-before-user is buffered
   and reordered user -> counterpart.
5. ``POST /api/rehearsal/sessions/<id>/transcript-record`` records only:
   user -> ``user``, assistant -> ``counterpart``; idempotent by ``item_id``;
   bounded/cleaned content; writes transcript/user_turns; never calls the
   counterpart LLM; never echoes raw content in the response or logs.
6. Offline/unavailable SDK typed fallback keeps ``POST /practice`` and coaching.
7. If no final user transcript arrives after ``speech_stopped`` or onData is
   unavailable, the page visibly shows "Live transcript unavailable — type
   instead" and does not hang or invent a coach hint.

Run with::

    python -m pytest factory-lite/tests/test_s16n_practice_transcript_contract.py -v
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

S16M_CONTRACT = TESTS_DIR / "test_s16i_delete_pacing.py"
S16G_CONTRACT = TESTS_DIR / "test_s16g_puppeteer_contract.py"
S16F_CONTRACT = TESTS_DIR / "test_s16f_narration_contract.py"
S16E_CONTRACT = TESTS_DIR / "test_s16e_coach_fireworks.py"
STAGE11_CONTRACT = TESTS_DIR / "test_stage11_contract.py"
STAGE12_CONTRACT = TESTS_DIR / "test_stage12_contract.py"
STAGE14_CONTRACT = TESTS_DIR / "test_stage14_contract.py"
STAGE15_CONTRACT = TESTS_DIR / "test_stage15_contract.py"
P0_CONTRACT = TESTS_DIR / "test_p0_trigger_response_static.py"

USER_TEXT = "I can offer 138 base plus a 10,000 sign-on. Is that workable?"
DANA_TEXT = "That structure works for me. Let me confirm with HR."
SECOND_TEXT = "Then I will send the written offer today."

SDK_ROUTE = "**/vendor/napster-companion-api/2.0.0/bundle.js"
PINNED_SHA = "c1b2db52267af46e172e4c5fbb0c46b67f57729bc841b26ac4e112a14ddd025f"

FAKE_SDK_JS = r"""
(function () {
  window.__sendCommands = [];
  window.__initOpts = null;
  window.__muted = 0;
  window.__destroyed = 0;
  var opts = null;
  window.napsterCompanionApiSDK = {
    init: async function (getToken, o) {
      opts = o || {};
      window.__initOpts = o || {};
      await getToken();
      var avatar = {
        muteMic: function () { window.__muted += 1; },
        sendCommand: function (cmd) { window.__sendCommands.push(cmd); },
        destroy: function () { window.__destroyed += 1; return Promise.resolve(); },
        disconnect: function () { window.__destroyed += 1; }
      };
      window.__avatar = avatar;
      setTimeout(function () {
        window.__readyAt = Date.now();
        if (o && typeof o.onAvatarReady === "function") { o.onAvatarReady(true); }
      }, 10);
      return avatar;
    }
  };
  window.__emitData = function (evt) {
    if (opts && typeof opts.onData === "function") { opts.onData(evt); }
    return true;
  };
  window.__emitError = function () {
    if (opts && typeof opts.onError === "function") { opts.onError({ code: "synthetic" }); }
    return true;
  };
})();
"""

AUDIO_AND_DIGEST_INIT = r"""
(function () {
  // Harness isolation: Windows native SpeechSynthesis ignores --mute-audio.
  window.__audioIsolation = { installed: false, speak: 0, cancel: 0 };
  var marker = window.__audioIsolation;
  try {
    var synth = window.speechSynthesis;
    if (synth) {
      Object.defineProperty(synth, "speak", {
        value: function () { marker.speak += 1; }, configurable: true, writable: true
      });
      Object.defineProperty(synth, "cancel", {
        value: function () { marker.cancel += 1; }, configurable: true, writable: true
      });
      marker.installed = true;
    }
  } catch (e) { marker.installed = false; }
  try {
    var hex = "%s";
    var bytes = new Uint8Array(hex.match(/../g).map(function (h) { return parseInt(h, 16); }));
    if (window.crypto && crypto.subtle) {
      crypto.subtle.digest = function () { return Promise.resolve(bytes.buffer); };
    }
  } catch (e) {}
})();
""" % PINNED_SHA


def _wait(page, expression, timeout=12000):
    try:
        page.wait_for_function(expression, timeout=timeout)
        return True
    except Exception:
        return False


def _rows(page):
    return [
        text.strip()
        for text in page.locator("#transcript p").all_inner_texts()
    ]


def _row_count(page):
    return page.locator("#transcript p").count()


def _whisper(page):
    panel = page.locator("#whisper-panel")
    if panel.count() == 0 or panel.get_attribute("hidden") is not None:
        return ""
    return (page.locator("#whisper-text").inner_text() or "").strip()


def _hints(page):
    return [
        text.strip()
        for text in page.locator("#coach-hints .coach-hint").all_inner_texts()
    ]


def _sends(page):
    return page.evaluate("() => window.__sendCommands || []")


def _emit(page, evt):
    return page.evaluate("(e) => window.__emitData(e)", evt)


def _msg_event(role, content, item_id, action="completed", **extra):
    message = {
        "role": role,
        "action": action,
        "content": content,
        "item_id": item_id,
    }
    message.update(extra)
    return {"event": "message_received", "data": {"message": message}}


def _goto_practice(page, live=True):
    """Navigate to the practice screen; optionally connect the live SDK."""
    page.goto(_HARNESS.base_url + "/")
    sid = None
    if live:
        with page.expect_response(
            lambda response: response.url.endswith("/api/rehearsal/sessions")
            and response.request.method == "POST"
        ) as info:
            page.click("#napster-connect")
        sid = info.value.json()["session_id"]
        if not _wait(
            page,
            "() => document.querySelector('[data-testid=napster-status]')"
            ".getAttribute('data-avatar-ready') === 'true'",
            timeout=15000,
        ):
            raise AssertionError("practice avatar never became ready")
    else:
        sid = page.evaluate("async () => { await ensureSession(); return sid; }")
    for target in ("take_my_seat", "practice"):
        advanced = page.request.post(
            _HARNESS.base_url + "/api/rehearsal/sessions/%s/advance" % sid,
            data=json.dumps({"to": target}),
            headers={"Content-Type": "application/json"},
        )
        if advanced.status != 200:
            raise AssertionError("advance to %s failed: %s" % (target, advanced.status))
    page.evaluate("() => show('practice')")
    return sid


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
            "NAPSTER_ALEX_AGENT_ID": "practice-alex-S16n",
            "NAPSTER_AGENT_ID": "practice-dana-S16n",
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

    def context(self, coach=None):
        context = self.browser.new_context()
        context.add_init_script(AUDIO_AND_DIGEST_INIT)
        context.route(
            SDK_ROUTE,
            lambda route: route.fulfill(
                status=200, content_type="application/javascript", body=FAKE_SDK_JS
            ),
        )
        if coach is not None:
            coach(context)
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


def _practice_session(client):
    created = client.post("/api/rehearsal/sessions", json={})
    if created.status_code != 201:
        raise AssertionError("session create failed: %r" % (created.get_json(),))
    session_id = created.get_json()["session_id"]
    for target in ("take_my_seat", "practice"):
        response = client.post(
            "/api/rehearsal/sessions/%s/advance" % session_id, json={"to": target}
        )
        if response.status_code != 200:
            raise AssertionError("advance failed: %r" % (response.get_json(),))
    return session_id


class TestRecordOnlyTranscriptEndpoint(unittest.TestCase):
    """Server record-only endpoint: mapping, idempotency, bounds, no LLM."""

    def setUp(self):
        self.client = _HARNESS.client()
        self.session_id = _practice_session(self.client)

    def _record(self, **body):
        return self.client.post(
            "/api/rehearsal/sessions/%s/transcript-record" % self.session_id,
            json=body,
        )

    def _transcript(self):
        response = self.client.get(
            "/api/rehearsal/sessions/%s" % self.session_id
        )
        return response.get_json()["transcript"]

    def test_role_mapping_user_and_counterpart(self):
        user = self._record(
            speaker="user", text=USER_TEXT, item_id="item-user-1"
        )
        self.assertEqual(user.status_code, 200, user.get_data(as_text=True))
        assistant = self._record(
            speaker="assistant", text=DANA_TEXT, item_id="item-assistant-1"
        )
        self.assertEqual(assistant.status_code, 200, assistant.get_data(as_text=True))
        transcript = self._transcript()
        speakers = [entry["speaker"] for entry in transcript]
        self.assertEqual(speakers, ["user", "counterpart"])
        self.assertEqual(transcript[0]["utterance"], USER_TEXT)
        self.assertEqual(transcript[1]["utterance"], DANA_TEXT)

    def test_item_id_is_idempotent(self):
        first = self._record(speaker="user", text=USER_TEXT, item_id="item-dup")
        second = self._record(
            speaker="user", text="different text for the same item", item_id="item-dup"
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        transcript = self._transcript()
        self.assertEqual(len(transcript), 1)
        self.assertEqual(transcript[0]["utterance"], USER_TEXT)

    def test_validation_rejects_bad_shapes(self):
        self.assertEqual(
            self._record(speaker="system", text="x", item_id="a").status_code, 400
        )
        self.assertEqual(
            self._record(speaker="user", text="x", item_id="").status_code, 400
        )
        self.assertEqual(
            self._record(speaker="user", text="   ", item_id="b").status_code, 400
        )

    def test_content_is_bounded_and_cleaned(self):
        noisy = "\x00  " + ("A" * 5000) + "  "
        response = self._record(speaker="user", text=noisy, item_id="item-big")
        self.assertEqual(response.status_code, 200)
        stored = self._transcript()[0]["utterance"]
        self.assertLessEqual(len(stored), 2000)
        self.assertNotIn("\x00", stored)
        self.assertTrue(stored.startswith("A"))

    def test_no_counterpart_llm_call_and_no_raw_content_echo(self):
        marker = "S16N-RAW-MARKER-77Q"
        response = self._record(
            speaker="user", text="please keep " + marker, item_id="item-no-llm"
        )
        self.assertEqual(response.status_code, 200)
        body = response.get_data(as_text=True)
        self.assertNotIn(marker, body, "record response echoed raw content")
        transcript = self._transcript()
        self.assertEqual([entry["speaker"] for entry in transcript], ["user"],
                         "record-only endpoint generated a counterpart reply")


class TestLivePracticeTranscript(unittest.TestCase):
    """Typed/spoken practice turns reconcile without duplicate sends."""

    def setUp(self):
        self.counts = {"whisper": 0, "hint": 0}
        self.requests = []

        def coach(context):
            def whisper(route):
                self.counts["whisper"] += 1
                route.fulfill(status=200, json={"suggestion": "Name the constraint."})

            def hint(route):
                self.counts["hint"] += 1
                route.fulfill(status=200, json={"hint": "Good probe."})

            context.route("**/coach-whisper", whisper)
            context.route("**/coach-hint", hint)

        self.context = _HARNESS.context(coach=coach)
        self.page = self.context.new_page()
        self.console = []
        self.page.on("console", lambda message: self.console.append(message.text))
        self.page.on(
            "request",
            lambda request: self.requests.append(
                (request.method, request.url)
            ),
        )

    def tearDown(self):
        self.context.close()

    def _practice_count(self):
        return len([
            entry for entry in self.requests
            if entry[0] == "POST" and entry[1].endswith("/practice")
        ])

    def _record_count(self):
        return len([
            entry for entry in self.requests
            if entry[0] == "POST" and entry[1].endswith("/transcript-record")
        ])

    def test_sdk_init_registers_on_data_and_ignores_raw_frames(self):
        _goto_practice(self.page)
        self.assertTrue(
            self.page.evaluate(
                "() => !!(window.__initOpts && typeof window.__initOpts.onData === 'function')"
            ),
            "practice SDK init did not register onData",
        )
        raw = "RAW-S16N-SYSTEM-MARKER"
        for evt in (
            {"event": "system", "data": {"message": {"role": "system",
                                                     "content": raw,
                                                     "item_id": "sys-1"}}},
            {"event": "tool", "data": {"message": {"role": "tool",
                                                   "content": raw,
                                                   "item_id": "tool-1"}}},
            {"event": "mcp", "data": {"content": raw}},
            {"event": "error", "data": {"message": raw}},
            _msg_event("system", raw, "sys-2"),
        ):
            _emit(self.page, evt)
        time.sleep(0.8)
        self.assertEqual(_row_count(self.page), 0,
                         "a raw/non-allowlisted frame reached the transcript")
        self.assertEqual(_whisper(self.page), "",
                         "a raw frame produced a coach whisper")
        console = "\n".join(self.console)
        self.assertNotIn(raw, console)

    def test_typed_live_turn_sends_once_and_reconciles(self):
        _goto_practice(self.page)
        self.page.fill("#practice-input", USER_TEXT)
        self.page.click("#send-utterance")
        # A second click before the echo must be blocked, not treated as feedback.
        self.page.click("#send-utterance")

        self.assertTrue(
            _wait(self.page, "() => (window.__sendCommands || []).length >= 1",
                  timeout=6000),
            "typed live turn did not emit a send_command",
        )
        time.sleep(0.5)
        commands = _sends(self.page)
        self.assertEqual(len(commands), 1, "double submit emitted more than one command")
        command = commands[0]
        self.assertEqual(command.get("type"), "send_message")
        data = command.get("data") or {}
        self.assertEqual(data.get("role"), "user")
        self.assertEqual(data.get("text"), USER_TEXT)
        self.assertIs(data.get("trigger_response"), True)
        self.assertIs(data.get("delay"), False)
        self.assertEqual(self._practice_count(), 0,
                         "live typed turn fell back to POST /practice")
        self.assertEqual(_row_count(self.page), 1)
        self.assertIn("You:", _rows(self.page)[0])
        self.assertTrue(
            _wait(self.page, "() => !document.getElementById('whisper-panel').hidden",
                  timeout=6000),
            "typed live turn produced no coach whisper",
        )
        whisper_calls = self.counts["whisper"]
        self.assertEqual(whisper_calls, 1)

        # Vendor echo for the same turn reconciles without duplication.
        _emit(self.page, _msg_event("user", USER_TEXT, "item-user-typed"))
        time.sleep(0.8)
        self.assertEqual(_row_count(self.page), 1,
                         "user echo duplicated the optimistic row")
        self.assertEqual(len(_sends(self.page)), 1,
                         "user echo re-sent the typed turn")
        self.assertEqual(self.counts["whisper"], whisper_calls,
                         "user echo produced a second coach whisper")

    def test_spoken_user_completed_persists_once_without_send(self):
        _goto_practice(self.page)
        _emit(self.page, _msg_event("user", USER_TEXT, "item-user-spoken"))
        self.assertTrue(
            _wait(self.page, "() => document.querySelectorAll('#transcript p').length === 1",
                  timeout=6000),
            "spoken user completed produced no transcript row",
        )
        self.assertIn("You:", _rows(self.page)[0])
        self.assertEqual(_sends(self.page), [],
                         "spoken user turn issued a typed send_command")
        self.assertEqual(self._practice_count(), 0)
        self.assertEqual(self._record_count(), 1,
                         "spoken user turn was not persisted record-only")
        self.assertTrue(
            _wait(self.page, "() => !document.getElementById('whisper-panel').hidden",
                  timeout=6000),
            "spoken user turn produced no whisper",
        )
        # Partial/created/cancelled/interrupted/failed are ignored.
        for action in ("created", "partial", "canceled", "interrupted", "failed"):
            _emit(self.page, _msg_event("user", "ignored " + action,
                                        "item-" + action, action=action))
        time.sleep(0.6)
        self.assertEqual(_row_count(self.page), 1,
                         "a non-completed user event reached the transcript")

    def test_assistant_completed_adds_counterpart_row_and_hint(self):
        _goto_practice(self.page)
        _emit(self.page, _msg_event("user", USER_TEXT, "item-user-a"))
        _emit(self.page, _msg_event("assistant", DANA_TEXT, "item-dana-a"))
        self.assertTrue(
            _wait(self.page, "() => document.querySelectorAll('#transcript p').length === 2",
                  timeout=6000),
            "assistant completed produced no counterpart row",
        )
        self.assertIn("Dana:", _rows(self.page)[1])
        self.assertTrue(
            _wait(self.page, "() => document.querySelectorAll('#coach-hints .coach-hint').length >= 1",
                  timeout=6000),
            "assistant completed produced no coach hint",
        )
        self.assertEqual(self.counts["hint"], 1)
        # A delta must not add a row or a second hint.
        _emit(self.page, _msg_event("assistant", DANA_TEXT, "item-dana-a",
                                    action="delta"))
        time.sleep(0.6)
        self.assertEqual(_row_count(self.page), 2)
        self.assertEqual(self.counts["hint"], 1)

    def test_assistant_before_user_is_reordered(self):
        _goto_practice(self.page)
        _emit(self.page, _msg_event("assistant", DANA_TEXT, "item-dana-first"))
        time.sleep(0.4)
        _emit(self.page, _msg_event("user", USER_TEXT, "item-user-second"))
        self.assertTrue(
            _wait(self.page, "() => document.querySelectorAll('#transcript p').length === 2",
                  timeout=6000),
            "buffered assistant turn was never rendered",
        )
        rows = _rows(self.page)
        self.assertIn("You:", rows[0])
        self.assertIn("Dana:", rows[1])

    def test_no_final_user_transcript_shows_visible_fallback(self):
        _goto_practice(self.page)
        _emit(self.page, {"event": "speech_stopped", "data": {}})
        self.assertTrue(
            _wait(
                self.page,
                "() => /live transcript unavailable[^]*type instead/i"
                ".test(document.body.innerText)",
                timeout=8000,
            ),
            "no visible 'Live transcript unavailable — type instead' fallback",
        )
        self.assertEqual(_hints(self.page), [],
                         "the unavailable fallback invented a coach hint")


class TestOfflinePracticeFallback(unittest.TestCase):
    """Without a live SDK, typed practice keeps POST /practice."""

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

    def test_offline_typed_turn_uses_practice_and_no_send_command(self):
        _goto_practice(self.page, live=False)
        self.page.fill("#practice-input", USER_TEXT)
        self.page.click("#send-utterance")
        self.assertTrue(
            _wait(self.page, "() => document.querySelectorAll('#transcript p').length >= 2",
                  timeout=10000),
            "offline practice did not render the persisted exchange",
        )
        practice_calls = [
            entry for entry in self.requests
            if entry[0] == "POST" and entry[1].endswith("/practice")
        ]
        self.assertEqual(len(practice_calls), 1,
                         "offline typed turn did not use POST /practice")
        self.assertEqual(self.page.evaluate("() => window.__sendCommands || []"), [],
                         "offline typed turn issued a live send_command")


class TestS16nCumulativeSubset(unittest.TestCase):
    """Relevant prior contracts stay green, without touching port 8000."""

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

    def test_relevant_prior_contracts_stay_green(self):
        for path in (
            S16M_CONTRACT,
            S16G_CONTRACT,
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
