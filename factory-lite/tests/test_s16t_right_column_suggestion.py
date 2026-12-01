"""LITE-S16t-VERIFY-RIGHT-COLUMN-SUGGESTION-01 — right-column suggestion UX.

Task: LITE-S16t-VERIFY-RIGHT-COLUMN-SUGGESTION-01. Base:
``bcd005d5fd1216a5af4c0df2e247c8653993cf42`` (``dev-v3`` after PR #164).
Deliberately-red, offline browser contract for the superseding practice layout.

Contract
--------
1. Practice is a three-area workspace: Dana, the user camera/input/transcript,
   and the private suggestion area. The former Alex reference portrait/card is
   absent from practice; landing/demo role copy is unchanged.
2. The right practice column itself is the single gold/private suggestion
   surface titled exactly **Words you could say (Dana hasn't heard these)**.
   There is no second/bottom/floating panel and no visible Alex card or Coach
   panel in practice.
3. Idle state shows a restrained placeholder in that same column; a suggestion
   replaces it with the direct candidate words plus explicit **Use this** /
   **Send mine** actions; dismiss returns the same column to idle. Exactly one
   suggestion surface exists at every step, including narrow viewports.
4. The suggestion stays private: it never enters Dana's transcript or a live
   ``send_message`` unless the user explicitly uses/sends it; ordinary own-text
   send still works.
5. Dana connection states, user camera/text input, transcript, normalization,
   split demo, cleanup, disclosure, debrief/feedback and accessibility remain.
6. Persistence: a pending right-column suggestion keeps its exact text and DOM
   surface through transcript/coach/status/speech/responsive events and a
   second coach response; only explicit Dismiss/Use this/Send mine or an
   explicit practice reset clears it; reading/speaking never auto-sends.
7. Coach prompt: both ``/coach-whisper`` and ``/coach-hint`` send the owner's
   verbatim direct-suggestion system message; ``/debrief`` keeps its separate
   structured-JSON prompt; noncompliant provider output is normalised to bare
   first-person words.

Run with::

    python -m pytest factory-lite/tests/test_s16t_right_column_suggestion.py -v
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

S16S_CONTRACT = TESTS_DIR / "test_s16s_user_coaching_ux.py"
S16R_CONTRACT = TESTS_DIR / "test_s16r_demo_audio_disclosure.py"
S16P_CONTRACT = TESTS_DIR / "test_s16p_practice_connect_ux.py"
S16O_CONTRACT = TESTS_DIR / "test_s16o_demo_split_contract.py"
S16N_CONTRACT = TESTS_DIR / "test_s16n_practice_transcript_contract.py"
S16M_CONTRACT = TESTS_DIR / "test_s16i_delete_pacing.py"
S16G_CONTRACT = TESTS_DIR / "test_s16g_puppeteer_contract.py"

SUGGESTION_TITLE = "Words you could say (Dana hasn't heard these)"
CLEAN_REPLY = "I can be flexible on sign-on."
PREFIXED_REPLY = 'Suggestion: "I can be flexible on sign-on."'
EXACT_COACH_PROMPT = (
    "You are a negotiation coach for a job candidate in a live salary call. "
    "Reply with only the exact words the candidate should say next, in the "
    "first person, to the employer. No introduction, no quotation marks, "
    "no advice"
)
ROLE_LINES = (
    "YOU are Alex, the candidate: get more money",
    "Dana, the employer: wants to pay less",
)
OWN_TEXT = "I would like to understand the budget range."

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
        raw = self.rfile.read(length) if length else b""
        try:
            parsed = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            parsed = {}
        self.server.requests.append(parsed)
        replies = getattr(self.server, "replies", [])
        content = replies.pop(0) if replies else PREFIXED_REPLY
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

    def reset_requests(self):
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
            "NAPSTER_API_KEY": "practice-key-S16t-SENTINEL",
            "NAPSTER_AGENT_ID": "practice-dana-S16t-SENTINEL",
            "NAPSTER_ALEX_AGENT_ID": "practice-alex-S16t-SENTINEL",
            "FIREWORKS_API_KEY": "fake-fireworks-S16t",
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

    def client(self):
        import main

        return main.app.test_client()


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


def _rows(page):
    return [text.strip() for text in page.locator("#transcript p").all_inner_texts()]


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
    return session_id


def _suggestion_column(page):
    cards = page.locator(".practice-grid > *")
    for index in range(cards.count()):
        card = cards.nth(index)
        if card.is_visible() and SUGGESTION_TITLE in (card.inner_text() or ""):
            return card
    return None


def _visible_title_count(page):
    locator = page.get_by_text(SUGGESTION_TITLE, exact=False)
    return sum(1 for i in range(locator.count()) if locator.nth(i).is_visible())


class TestPracticeLayout(unittest.TestCase):
    def setUp(self):
        _HARNESS.fireworks.set_replies([])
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

    def _practice_posts(self):
        return [entry for entry in self.requests
                if entry[0] == "POST" and entry[1].endswith("/practice")]

    def _show_suggestion(self, page, text=OWN_TEXT):
        page.fill("#practice-input", text)
        page.click("#send-utterance")
        self.assertTrue(
            _wait(page, "() => { var el = document.getElementById('whisper-text');"
                        " return !!el && el.textContent.trim() === %r; }" % CLEAN_REPLY,
                  timeout=10000),
            "suggestion did not appear",
        )
        return page.locator("#whisper-text").inner_text()

    def test_three_areas_no_alex_card_and_role_copy_unchanged(self):
        self.page.goto(_HARNESS.base_url + "/")
        for screen in ("landing", "demo"):
            self.page.evaluate("(name) => show(name)", screen)
            text = re.sub(r"\s+", " ", self.page.inner_text("body"))
            for line in ROLE_LINES:
                self.assertIn(line, text,
                              "%s lost role copy %r" % (screen, line))
        self.page.evaluate("() => show('practice')")
        cards = self.page.locator(".practice-grid > *")
        visible = [cards.nth(i) for i in range(cards.count()) if cards.nth(i).is_visible()]
        self.assertEqual(len(visible), 3,
                         "practice is not a three-area workspace (found %d)" % len(visible))
        texts = [card.inner_text() or "" for card in visible]
        self.assertTrue(any("Dana" in text for text in texts), "Dana column missing")
        self.assertTrue(any("What would you say to Dana?" in text for text in texts),
                        "user camera/input column missing")
        self.assertTrue(any(SUGGESTION_TITLE in text for text in texts),
                        "right suggestion column missing")
        alex = self.page.locator("#alex-col, [data-testid=alex-avatar]")
        for index in range(alex.count()):
            self.assertFalse(alex.nth(index).is_visible(),
                             "the former Alex reference card is still visible")
        practice_text = (self.page.inner_text("#practice") or "").upper()
        self.assertNotIn("ALEX MIGHT SAY", practice_text)
        self.assertNotIn("COACH ALEX", practice_text)
        dana_text = next(text for text in texts if "Dana" in text)
        self.assertIn("EMPLOYER", dana_text.upper(),
                      "Dana is not identified as the employer")

    def test_right_column_is_the_single_surface_desktop_and_mobile(self):
        _goto_practice(self.page)
        column = _suggestion_column(self.page)
        self.assertIsNotNone(column, "no right-column suggestion surface")
        self.assertEqual(_visible_title_count(self.page), 1,
                         "more than one suggestion surface is visible")
        self.assertNotEqual(
            column.evaluate("(el) => getComputedStyle(el).position"), "fixed",
            "the right-column surface is a floating panel",
        )
        marker = column.evaluate(
            "(el) => el.id || el.getAttribute('data-testid') || el.className"
        )
        self.page.set_viewport_size({"width": 375, "height": 667})
        self.assertEqual(_visible_title_count(self.page), 1,
                         "narrow layout duplicates the suggestion surface")
        stacked = _suggestion_column(self.page)
        self.assertIsNotNone(stacked, "right column disappeared when stacked")
        self.assertEqual(
            stacked.evaluate("(el) => el.id || el.getAttribute('data-testid') || el.className"),
            marker,
            "narrow layout swapped in a different suggestion surface",
        )

    def test_idle_placeholder_and_dismiss_returns_to_idle(self):
        _goto_practice(self.page)
        column = _suggestion_column(self.page)
        self.assertIsNotNone(column)
        idle_text = column.inner_text() or ""
        self.assertGreater(len(re.sub(r"\s+", " ", idle_text).strip()), len(SUGGESTION_TITLE),
                           "idle surface has no placeholder text")
        actions = self.page.get_by_role("button", name=re.compile(r"Use this|Send mine"))
        visible_actions = [actions.nth(i) for i in range(actions.count())
                           if actions.nth(i).is_visible()]
        self.assertEqual(visible_actions, [],
                         "suggestion actions are visible in the idle state")

        self.page.fill("#practice-input", OWN_TEXT)
        self.page.click("#send-utterance")
        self.assertTrue(
            _wait(self.page, "() => document.getElementById('practice').innerText"
                            ".includes(%r)" % CLEAN_REPLY, timeout=10000),
            "suggestion did not appear in the right column",
        )
        self.assertEqual(_visible_title_count(self.page), 1,
                         "a second suggestion surface appeared with the suggestion")
        actions = self.page.get_by_role("button", name=re.compile(r"Use this|Send mine"))
        visible_actions = [actions.nth(i) for i in range(actions.count())
                           if actions.nth(i).is_visible()]
        self.assertEqual(len(visible_actions), 2,
                         "explicit suggestion actions are missing")
        self.page.click("#whisper-dismiss")
        self.assertTrue(
            _wait(self.page, "() => { var t = document.getElementById('practice')"
                            ".innerText; return !t.includes(%r); }" % CLEAN_REPLY,
                  timeout=6000),
            "dismiss did not clear the suggestion",
        )
        self.assertEqual(_visible_title_count(self.page), 1)
        idle_again = _suggestion_column(self.page)
        self.assertIsNotNone(idle_again)
        self.assertGreater(len(re.sub(r"\s+", " ", idle_again.inner_text()).strip()),
                           len(SUGGESTION_TITLE),
                           "dismiss did not restore the idle placeholder")

    def test_suggestion_is_private_until_explicitly_sent(self):
        session_id = _goto_practice(self.page)
        self.page.fill("#practice-input", OWN_TEXT)
        self.page.click("#send-utterance")
        self.assertTrue(
            _wait(self.page, "() => document.getElementById('practice').innerText"
                            ".includes(%r)" % CLEAN_REPLY, timeout=10000),
        )
        snapshot = self.page.request.get(
            _HARNESS.base_url + "/api/rehearsal/sessions/%s" % session_id
        ).json()
        self.assertEqual(snapshot["transcript"], [],
                         "the private suggestion reached Dana's transcript unasked")
        self.assertEqual(self.page.evaluate("() => window.__sendCommands || []"), [],
                         "the private suggestion was sent to the live avatar unasked")

        self.page.get_by_role("button", name="Send mine").click()
        self.assertTrue(
            _wait(self.page, "() => document.querySelectorAll('#transcript p').length >= 2",
                  timeout=10000),
            "explicit own-text send did not reach practice",
        )
        rows = " ".join(_rows(self.page))
        self.assertIn(OWN_TEXT, rows, "own words were not sent")
        snapshot = self.page.request.get(
            _HARNESS.base_url + "/api/rehearsal/sessions/%s" % session_id
        ).json()
        user_turns = [entry["utterance"] for entry in snapshot["transcript"]
                      if entry.get("speaker") == "user"]
        self.assertEqual(user_turns, [OWN_TEXT],
                         "the suggestion leaked into the user transcript")


    def test_active_suggestion_persists_through_events_and_timer(self):
        _goto_practice(self.page)
        text = self._show_suggestion(self.page)
        self.assertEqual(_visible_title_count(self.page), 1)
        self.assertEqual(self._practice_posts(), [],
                         "showing a suggestion sent it without a click")
        time.sleep(3.2)
        self.assertEqual(
            self.page.locator("#whisper-text").inner_text().strip(), text.strip(),
            "the suggestion changed or expired on a timer",
        )
        self.page.evaluate(
            "() => renderTranscript([{speaker:'counterpart', utterance:'Dana line'}])"
        )
        self.page.evaluate("() => renderCoachHint(1, 'A coach tip')")
        self.page.evaluate("() => setStatus('Dana connected')")
        self.page.evaluate("() => handlePracticeData({event:'speech_stopped', data:{}})")
        self.page.evaluate(
            "() => handlePracticeData({event:'message_received', data:{message:"
            "{role:'assistant', action:'completed', content:'Dana completes a turn',"
            " item_id:'dana-1'}}})"
        )
        self.page.set_viewport_size({"width": 375, "height": 667})
        time.sleep(0.2)
        self.page.set_viewport_size({"width": 1280, "height": 800})
        time.sleep(0.2)
        self.assertEqual(
            self.page.locator("#whisper-text").inner_text().strip(), text.strip(),
            "an unrelated event hid or replaced the pending suggestion",
        )
        self.assertEqual(_visible_title_count(self.page), 1,
                         "an unrelated event duplicated the suggestion surface")
        self.assertEqual(self._practice_posts(), [],
                         "reading/speaking auto-sent the suggestion")

    def test_pending_suggestion_is_stable_against_all_non_user_events(self):
        _goto_practice(self.page)
        text = self._show_suggestion(self.page)
        surface = self.page.locator("#whisper-panel").first
        surface.evaluate("(el) => el.setAttribute('data-s16t-surface', 'pending')")
        self.assertEqual(_visible_title_count(self.page), 1)

        # Connection/status change after the suggestion is pending.
        self.page.click("#practice-connect")
        self.assertTrue(
            _wait(self.page,
                  "() => document.querySelector('#practice-connect-status')"
                  ".textContent.trim() === 'Dana connected'",
                  timeout=15000),
            "practice did not reach the connected state",
        )

        # Representative non-user-clear events that must not write rows.
        self.page.evaluate("() => setStatus('Dana connected')")
        for event in ("speech_started", "speech_stopped", "speech_final"):
            self.page.evaluate(
                "(name) => handlePracticeData({event: name, data: {}})", event
            )

        self.assertEqual(
            self.page.locator("#whisper-text").inner_text().strip(), text.strip(),
            "a non-user event replaced the pending suggestion",
        )
        self.assertEqual(
            self.page.evaluate(
                "() => document.getElementById('whisper-panel')"
                ".getAttribute('data-s16t-surface')"
            ),
            "pending",
            "a non-user event swapped in a different suggestion surface",
        )
        self.assertEqual(_visible_title_count(self.page), 1,
                         "a non-user event created a second surface")
        self.assertEqual(self.page.locator("#transcript p").count(), 0,
                         "merely reading/speaking the suggestion wrote a transcript row")
        self.assertEqual(self.page.evaluate("() => window.__sendCommands || []"), [],
                         "merely reading/speaking the suggestion sent a live command")

        # Rendering/coach/Dana-completion events may change the transcript but
        # must not touch the pending suggestion.
        self.page.evaluate(
            "() => renderTranscript([{speaker:'counterpart', utterance:'Dana line'}])"
        )
        self.page.evaluate("() => renderCoachHint(1, 'A coach tip')")
        self.page.evaluate(
            "() => handlePracticeData({event:'message_received', data:{message:"
            "{role:'assistant', action:'completed', content:'Dana completes a turn',"
            " item_id:'dana-1'}}})"
        )
        self.page.set_viewport_size({"width": 375, "height": 667})
        time.sleep(0.2)
        self.page.set_viewport_size({"width": 1280, "height": 800})
        time.sleep(0.2)
        self.assertEqual(
            self.page.locator("#whisper-text").inner_text().strip(), text.strip(),
            "transcript/coach/responsive events replaced the pending suggestion",
        )
        self.assertEqual(_visible_title_count(self.page), 1)

        # A second coach response must not overwrite the pending line.
        second = "Let us revisit the base range."
        _HARNESS.fireworks.set_replies(['Suggestion: "%s"' % second])
        self.page.evaluate(
            "async () => { const s = await fetchWhisper('second');"
            " if (s) showWhisper(s, 'second'); }"
        )
        time.sleep(0.8)
        self.assertEqual(
            self.page.locator("#whisper-text").inner_text().strip(), text.strip(),
            "a second coach response overwrote the pending suggestion",
        )
        self.assertNotIn(second, self.page.inner_text("#practice"),
                         "the second response renders a competing suggestion")
        self.assertEqual(_visible_title_count(self.page), 1)

        # Explicit Dismiss is still allowed to restore idle.
        self.page.click("#whisper-dismiss")
        self.assertTrue(
            _wait(self.page,
                  "() => document.getElementById('whisper-text').textContent.trim() === ''",
                  timeout=6000),
            "Dismiss did not restore the idle surface",
        )
        self.assertEqual(self._practice_posts(), [],
                         "Dismiss sent the suggestion instead of clearing it")

    def test_second_coach_response_does_not_overwrite_pending(self):
        second = "Let us revisit the base range."
        _HARNESS.fireworks.set_replies([
            PREFIXED_REPLY,
            'Suggestion: "%s"' % second,
        ])
        _goto_practice(self.page)
        first_text = self._show_suggestion(self.page)
        self.page.fill("#practice-input", "A different line while pending")
        self.page.click("#send-utterance")
        time.sleep(1.2)
        self.assertEqual(
            self.page.locator("#whisper-text").inner_text().strip(),
            first_text.strip(),
            "a second coach response overwrote the pending suggestion",
        )
        self.assertNotIn(second, self.page.inner_text("#practice"),
                         "the deferred second suggestion is rendering simultaneously")
        self.assertEqual(_visible_title_count(self.page), 1)
        self.assertEqual(self._practice_posts(), [])

    def test_use_and_send_deliver_exactly_once_on_explicit_click(self):
        _goto_practice(self.page)
        self._show_suggestion(self.page)
        self.page.get_by_role("button", name=re.compile(r"^.*Use this$")).click()
        self.assertTrue(
            _wait(self.page,
                  "() => document.querySelectorAll('#transcript p').length >= 1",
                  timeout=10000),
            "Use this did not send the suggestion",
        )
        posts = self._practice_posts()
        self.assertEqual(len(posts), 1, "Use this delivered more than once")
        self.assertEqual(json.loads(posts[0][2])["utterance"], CLEAN_REPLY)
        self.assertEqual(self.page.locator("#whisper-text").inner_text().strip(), "",
                         "Use this did not return the surface to idle")

        before = len(self._practice_posts())
        self._show_suggestion(self.page)
        self.page.get_by_role("button", name=re.compile(r"^Send mine$")).click()
        self.assertTrue(
            _wait(self.page,
                  "() => document.querySelectorAll('#transcript p').length >= 3",
                  timeout=10000),
            "Send mine did not send the user's own words",
        )
        posts = self._practice_posts()
        self.assertEqual(len(posts), before + 1, "Send mine delivered more than once")
        self.assertEqual(json.loads(posts[-1][2])["utterance"], OWN_TEXT)


def _practice_session(client):
    created = client.post("/api/rehearsal/sessions", json={})
    session_id = created.get_json()["session_id"]
    for target in ("take_my_seat", "practice"):
        client.post("/api/rehearsal/sessions/%s/advance" % session_id,
                    json={"to": target})
    return session_id


class TestCoachPromptContract(unittest.TestCase):
    """Both direct-suggestion paths use the owner's exact coach prompt."""

    def setUp(self):
        self.client = _HARNESS.client()
        self.session_id = _practice_session(self.client)
        self._saved = {
            "FIREWORKS_API_KEY": os.environ.get("FIREWORKS_API_KEY"),
            "FIREWORKS_BASE_URL": os.environ.get("FIREWORKS_BASE_URL"),
        }
        os.environ["FIREWORKS_API_KEY"] = "fake-fireworks-S16t"
        os.environ["FIREWORKS_BASE_URL"] = _HARNESS.fireworks.base_url
        _HARNESS.fireworks.set_replies([])
        _HARNESS.fireworks.reset_requests()

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def _system_prompts(self):
        prompts = []
        for payload in _HARNESS.fireworks.requests:
            messages = payload.get("messages") or []
            if messages and messages[0].get("role") == "system":
                prompts.append(messages[0].get("content"))
        return prompts

    def test_coach_whisper_sends_exact_system_message(self):
        response = self.client.post(
            "/api/rehearsal/sessions/%s/coach-whisper" % self.session_id,
            json={"utterance": "Can you improve the base?"},
        )
        self.assertEqual(response.status_code, 200)
        prompts = self._system_prompts()
        self.assertTrue(prompts, "coach-whisper made no Fireworks request")
        self.assertEqual(prompts[0], EXACT_COACH_PROMPT,
                         "coach-whisper did not send the exact system prompt")

    def test_coach_hint_sends_same_exact_system_message(self):
        response = self.client.get(
            "/api/rehearsal/sessions/%s/coach-hint" % self.session_id
        )
        self.assertEqual(response.status_code, 200)
        prompts = self._system_prompts()
        self.assertTrue(prompts, "coach-hint made no Fireworks request")
        self.assertEqual(prompts[-1], EXACT_COACH_PROMPT,
                         "coach-hint did not send the exact system prompt")

    def test_debrief_prompt_is_unchanged_structured_prompt(self):
        for turn in range(6):
            self.client.post(
                "/api/rehearsal/sessions/%s/practice" % self.session_id,
                json={"utterance": "Discovery turn %d" % turn},
            )
        response = self.client.get(
            "/api/rehearsal/sessions/%s/debrief" % self.session_id
        )
        self.assertEqual(response.status_code, 200)
        debrief = [p for p in self._system_prompts()
                   if p and "JSON object" in p]
        self.assertTrue(debrief, "debrief made no structured Fireworks request")
        prompt = debrief[-1]
        self.assertNotEqual(prompt, EXACT_COACH_PROMPT,
                            "debrief reused the direct-suggestion prompt")
        for key in ('"summary"', '"strengths"', '"improvements"', '"scripts"',
                    "valid JSON only"):
            self.assertIn(key, prompt,
                          "debrief prompt lost its structured key %r" % key)

    def test_noncompliant_provider_output_renders_bare_utterance(self):
        _HARNESS.fireworks.set_replies([
            'Try saying: "I need a higher base to say yes." Also, you should pause.'
        ])
        response = self.client.post(
            "/api/rehearsal/sessions/%s/coach-whisper" % self.session_id,
            json={"utterance": "Can you improve the base?"},
        )
        self.assertEqual(response.status_code, 200)
        suggestion = (response.get_json() or {}).get("suggestion", "")
        self.assertEqual(suggestion, "I need a higher base to say yes.")
        self.assertNotIn('"', suggestion)
        self.assertNotIn("\u201c", suggestion)
        self.assertIsNone(
            re.match(r"^(suggestion|try saying|try responding|if they deflect|"
                     r"alex should|consider|good start|also)\b",
                     suggestion, re.IGNORECASE),
            "rendered suggestion still carries advice/meta-coaching",
        )


class TestS16tCumulativeSubset(unittest.TestCase):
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
        for path in (S16S_CONTRACT, S16R_CONTRACT, S16P_CONTRACT, S16O_CONTRACT,
                     S16N_CONTRACT, S16M_CONTRACT, S16G_CONTRACT):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
