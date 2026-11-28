"""Stage 6 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S6-CONTRACT-01. Base: ``44b4f4e`` (``dev-v3`` head after the Stage 6
spec merge). This file is a *deliberately red* contract: every behavioural test
below asserts observable Stage 6 behaviour that does not exist at the base SHA,
so the module fails before implementation and must pass after it. Only this new
test module is added -- no application, helper, docs, spec or status file is
touched.

Run with::

    python -m pytest factory-lite/tests/test_stage6_contract.py -v

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **Opt-in narration.** The demo screen (``#demo``, reached with the existing
   "Watch the demo" button) shows a real, visible toggle button
   ``[data-testid="demo-speak-toggle"]`` in its header area -- above the
   two-avatar/transcript grid. Its visible label says "Speak off" while
   narration is off and "Speak on" while it is on. Speaking is off by default:
   loading the demo must make no ``speechSynthesis.speak`` call.
2. **Per-line narration.** With the toggle on, every demo line that appears
   after enabling is spoken exactly once, in script order, through
   ``window.speechSynthesis`` using ``SpeechSynthesisUtterance``. Lines that
   appeared before enabling may optionally be re-spoken; they are not required.
   A demo line is never spoken twice.
3. **Distinguishable speakers.** Dana's and Alex's utterances carry different
   audible parameters (voice and/or pitch and/or rate); one consistent
   signature per speaker, and the two signatures differ.
4. **Interrupt-safe.** Leaving the demo screen through the existing "Back"
   control (``#back-to-lobby``) or "Take Alex's seat"
   (``[data-testid="take-my-seat"]``) calls ``speechSynthesis.cancel()``
   immediately and produces no further utterances for lines that would have
   appeared later.
5. **Silent degradation.** When ``window.speechSynthesis`` is unavailable, the
   demo still renders all four scripted lines and raises no uncaught page error.
   The toggle may stay visible (clicking is a no-op) or be omitted; both satisfy
   the spec.
6. **Cumulative guard.** The 14 Stage 5 contract tests still exit 0 on the same
   tree. The guard runs the stage 5 module in a subprocess and is skipped when
   the documented port 8000 is already served by another process, because the
   documented startup command cannot own that port in that situation.

No live or paid calls, no credentials: every assertion runs against the local
app on the documented localhost URL and an injected in-page speech mock.
"""
import socket
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from s4c_helpers import (  # noqa: E402
    goto_home,
    new_context,
    start_app,
    start_demo,
    take_my_seat,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
STAGE5_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage5_contract.py"
DOCUMENTED_PORT = 8000

TOGGLE = '[data-testid="demo-speak-toggle"]'
BACK = "#back-to-lobby"

# The unchanged Stage 5 demo script, asserted as observable product behaviour.
DEMO_SCRIPT = (
    ("Dana", "We’re excited to offer you $142,000 base, plus a 10% annual bonus."),
    (
        "Alex",
        "Thank you — I’m really energised about the team. Could you share how you "
        "arrived at that base range?",
    ),
    ("Dana", "We benchmarked against the market and your experience. Is there a number you had in mind?"),
    (
        "Alex",
        "Based on the scope and my experience leading similar launches, I was hoping "
        "for closer to $160k. How much flexibility is there?",
    ),
)

SPEAKER_OF = {text: who for who, text in DEMO_SCRIPT}

# Injected before any page script runs. Replaces window.speechSynthesis with a
# recorder so tests observe calls without producing audio (headless Chromium has
# no voices) and without touching a vendor.
SPEECH_MOCK = """
(() => {
  const log = { speak: [], cancel: 0 };
  class MockUtterance {
    constructor(text) {
      this.text = String(text == null ? "" : text);
      this.voice = null;
      this.pitch = 1;
      this.rate = 1;
      this.lang = "";
      this.volume = 1;
      this.onstart = null;
      this.onend = null;
      this.onerror = null;
    }
  }
  const synth = {
    speak(utterance) {
      log.speak.push({
        text: utterance && utterance.text != null ? String(utterance.text) : "",
        voice: utterance && utterance.voice
          ? String(utterance.voice.name || utterance.voice.voiceURI || "")
          : "",
        pitch: utterance ? utterance.pitch : null,
        rate: utterance ? utterance.rate : null,
        lang: utterance ? utterance.lang : "",
      });
      if (utterance && typeof utterance.onstart === "function") utterance.onstart({});
      if (utterance && typeof utterance.onend === "function") utterance.onend({});
    },
    cancel() { log.cancel += 1; },
    pause() {},
    resume() {},
    getVoices() {
      return [
        { name: "Mock Alex", voiceURI: "mock-alex", lang: "en-US", default: true, localService: true },
        { name: "Mock Dana", voiceURI: "mock-dana", lang: "en-GB", default: false, localService: true },
      ];
    },
    addEventListener() {},
    removeEventListener() {},
    speaking: false,
    pending: false,
    paused: false,
    onvoiceschanged: null,
  };
  try {
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      enumerable: true,
      get: () => synth,
    });
  } catch (error) {
    window.speechSynthesis = synth;
  }
  window.SpeechSynthesisUtterance = MockUtterance;
  window.__speechLog = log;
})();
"""

# Models the "Web Speech API unavailable" browser: the global is present but
# undefined, which is how feature detection normally reads it.
SPEECH_ABSENT = """
(() => {
  try {
    Object.defineProperty(window, "speechSynthesis", {
      configurable: true,
      enumerable: true,
      get: () => undefined,
    });
  } catch (error) {
    window.speechSynthesis = undefined;
  }
  try { window.SpeechSynthesisUtterance = undefined; } catch (error) {}
})();
"""


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


# ---------------------------------------------------------------------------
# Requirement 6: cumulative Stage 5 guard
# ---------------------------------------------------------------------------

class TestStage6CumulativeStage5Guard(unittest.TestCase):
    """Runs the certified Stage 5 contract on the same tree."""

    def test_stage5_contract_suite_still_passes(self):
        self.assertTrue(STAGE5_CONTRACT.is_file(), "Stage 5 contract file is missing")
        if _port_in_use(DOCUMENTED_PORT):
            self.skipTest(
                "documented port %d is already served by another process; the "
                "cumulative Stage 5 guard needs the port free to start its own "
                "apps" % DOCUMENTED_PORT
            )
        result = subprocess.run(
            [sys.executable, "-m", "pytest", str(STAGE5_CONTRACT), "-q"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=900,
        )
        tail = (result.stdout or "")[-4000:] + (result.stderr or "")[-2000:]
        self.assertEqual(result.returncode, 0, "Stage 5 contract regressed:\n" + tail)


# ---------------------------------------------------------------------------
# Requirements 1-4: opt-in narration on the demo screen
# ---------------------------------------------------------------------------

class TestStage6SpeakingDemo(unittest.TestCase):
    app = None
    playwright = None
    browser = None

    @classmethod
    def setUpClass(cls):
        cls.app = start_app()
        from playwright.sync_api import sync_playwright

        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        if cls.browser is not None:
            cls.browser.close()
        if cls.playwright is not None:
            cls.playwright.stop()
        if cls.app is not None:
            cls.app.stop()

    def setUp(self):
        self.context = new_context(self.browser, "desktop")
        self.context.add_init_script(SPEECH_MOCK)
        self.page = self.context.new_page()
        self.page.set_default_timeout(5000)
        self.page_errors = []
        self.page.on("pageerror", lambda exc: self.page_errors.append(str(exc)))
        goto_home(self.page)

    def tearDown(self):
        if self.page is not None:
            self.page.close()
        if self.context is not None:
            self.context.close()

    # -- helpers -----------------------------------------------------------

    def _open_demo(self):
        start_demo(self.page)

    def _require_toggle(self):
        toggle = self.page.locator(TOGGLE)
        if not toggle.is_visible():
            self.fail("demo screen has no visible demo-speak-toggle")
        return toggle

    def _toggle(self):
        self._require_toggle().click()

    def _toggle_text(self):
        return self._require_toggle().inner_text().strip().lower()

    def _row_count(self):
        return self.page.locator("#demo-transcript .message-row").count()

    def _wait_for_rows(self, count, timeout=15000):
        self.page.wait_for_function(
            "(n) => document.querySelectorAll('#demo-transcript .message-row').length >= n",
            arg=count,
            timeout=timeout,
        )

    def _log(self):
        return self.page.evaluate("() => window.__speechLog || { speak: [], cancel: 0 }")

    def _spoken_texts(self):
        return [record["text"] for record in self._log()["speak"]]

    # -- tests -------------------------------------------------------------

    def test_toggle_is_visible_in_demo_header_only(self):
        self.assertFalse(
            self.page.locator(TOGGLE).is_visible(),
            "the speak toggle must not be shown on the landing screen",
        )

        self._open_demo()
        toggle = self.page.locator(TOGGLE)
        self.assertTrue(toggle.is_visible(), "demo screen has no visible demo-speak-toggle")
        self.assertFalse(
            toggle.evaluate("(el) => Boolean(el.hidden)"),
            "demo-speak-toggle is marked hidden on the demo screen",
        )

        toggle_box = toggle.bounding_box()
        self.assertIsNotNone(toggle_box, "demo-speak-toggle has no layout box")
        grid_box = self.page.locator("#demo .transcript-panel").bounding_box()
        self.assertIsNotNone(grid_box, "demo transcript panel has no layout box")
        self.assertLessEqual(
            toggle_box["y"] + toggle_box["height"],
            grid_box["y"] + 1,
            "demo-speak-toggle is not in the demo header area: toggle=%r grid=%r"
            % (toggle_box, grid_box),
        )
        self.assertIn("off", self._toggle_text(), "toggle does not show its off state")

    def test_demo_is_silent_by_default(self):
        self._open_demo()
        self.assertTrue(
            self.page.locator(TOGGLE).is_visible(),
            "demo screen has no visible demo-speak-toggle",
        )
        self._wait_for_rows(4)

        self.assertEqual(
            self._log()["speak"],
            [],
            "demo must stay silent until the user opts in; spoke %r" % (self._log()["speak"],),
        )
        self.assertIn("off", self._toggle_text(), "toggle default state is not 'Speak off'")
        bubbles = [text.strip() for text in self.page.locator("#demo-transcript .bubble").all_inner_texts()]
        self.assertEqual(
            bubbles,
            [text for _, text in DEMO_SCRIPT],
            "the scripted demo transcript changed",
        )

    def test_toggle_turns_speaking_on_and_off(self):
        self._open_demo()
        self.assertIn("off", self._toggle_text())

        self._toggle()
        self.assertIn("on", self._toggle_text(), "clicking the toggle did not show 'Speak on'")
        self.assertNotIn("off", self._toggle_text(), "label still shows off after enabling")

        self._toggle()
        self.assertIn("off", self._toggle_text(), "clicking again did not return to 'Speak off'")

    def test_enabled_demo_speaks_each_new_line_exactly_once(self):
        self._open_demo()
        self._toggle()
        rows_at_toggle = self._row_count()
        self.assertLessEqual(rows_at_toggle, 2, "could not enable narration before the demo advanced")

        spoken = self._spoken_texts()
        for index in range(rows_at_toggle + 1, len(DEMO_SCRIPT) + 1):
            self._wait_for_rows(index)
            line = DEMO_SCRIPT[index - 1][1]
            spoken = self._spoken_texts()
            self.assertIn(
                line,
                spoken,
                "demo line %d was not spoken after narration was enabled: %r" % (index, spoken),
            )

        self.assertEqual(
            len(spoken),
            len(set(spoken)),
            "a demo line was spoken more than once: %r" % (spoken,),
        )
        script_texts = {text for _, text in DEMO_SCRIPT}
        for text in spoken:
            self.assertIn(text, script_texts, "spoken text is not a demo line: %r" % (text,))

    def test_speakers_are_audibly_distinguishable(self):
        self._open_demo()
        self._toggle()
        self._wait_for_rows(4)

        signatures = {}
        for record in self._log()["speak"]:
            who = SPEAKER_OF.get(record["text"])
            if who is None:
                continue
            signature = (record["voice"], record["pitch"], record["rate"], record["lang"])
            signatures.setdefault(who, set()).add(signature)

        self.assertIn("Dana", signatures, "no Dana line was spoken: %r" % (signatures,))
        self.assertIn("Alex", signatures, "no Alex line was spoken: %r" % (signatures,))
        for who, values in signatures.items():
            self.assertEqual(
                len(values),
                1,
                "%s's lines use inconsistent speech parameters: %r" % (who, values),
            )
        dana = next(iter(signatures["Dana"]))
        alex = next(iter(signatures["Alex"]))
        self.assertNotEqual(
            dana,
            alex,
            "Dana and Alex use the same voice/pitch/rate/lang (%r); they must be "
            "audibly distinguishable" % (dana,),
        )

    def test_turning_narration_off_stops_further_speech(self):
        self._open_demo()
        self._toggle()
        self._wait_for_rows(2)
        spoken_before = len(self._spoken_texts())

        self._toggle()
        self.assertIn("off", self._toggle_text())
        self._wait_for_rows(4)
        self.assertEqual(
            len(self._spoken_texts()),
            spoken_before,
            "lines were spoken after narration was switched off: %r" % (self._spoken_texts(),),
        )

    def test_back_to_lobby_cancels_and_stops_speech(self):
        self._open_demo()
        self._toggle()
        self._wait_for_rows(2)
        cancel_before = self._log()["cancel"]

        self.page.locator(BACK).click()
        self.page.wait_for_function(
            "(base) => (window.__speechLog.cancel > base)", arg=cancel_before, timeout=2000
        )
        self.assertTrue(
            self.page.locator('[data-testid="start-demo"]').is_visible(),
            "Back did not return to the landing screen",
        )

        spoken_at_leave = len(self._spoken_texts())
        self.page.wait_for_timeout(2500)
        self.assertEqual(
            len(self._spoken_texts()),
            spoken_at_leave,
            "speech continued after leaving the demo screen: %r" % (self._spoken_texts(),),
        )

    def test_take_my_seat_cancels_and_stops_speech(self):
        self._open_demo()
        self._toggle()
        self._wait_for_rows(2)
        cancel_before = self._log()["cancel"]

        take_my_seat(self.page)
        self.page.wait_for_function(
            "(base) => (window.__speechLog.cancel > base)", arg=cancel_before, timeout=2000
        )
        self.assertTrue(
            self.page.locator('[data-testid="practice-input"]').is_visible(),
            "take-my-seat did not reach practice",
        )

        spoken_at_leave = len(self._spoken_texts())
        self.page.wait_for_timeout(2500)
        self.assertEqual(
            len(self._spoken_texts()),
            spoken_at_leave,
            "speech continued after leaving the demo screen: %r" % (self._spoken_texts(),),
        )
        self.assertFalse(
            self.page.locator(TOGGLE).is_visible(),
            "the demo speak toggle is still visible on the practice screen",
        )


# ---------------------------------------------------------------------------
# Requirement 5: silent degradation when the Web Speech API is unavailable
# ---------------------------------------------------------------------------

class TestStage6SpeechUnavailable(unittest.TestCase):
    app = None
    playwright = None
    browser = None

    @classmethod
    def setUpClass(cls):
        cls.app = start_app()
        from playwright.sync_api import sync_playwright

        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        if cls.browser is not None:
            cls.browser.close()
        if cls.playwright is not None:
            cls.playwright.stop()
        if cls.app is not None:
            cls.app.stop()

    def test_missing_speech_api_degrades_silently(self):
        context = new_context(self.browser, "desktop")
        page = None
        try:
            context.add_init_script(SPEECH_ABSENT)
            page = context.new_page()
            page.set_default_timeout(5000)
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            goto_home(page)
            start_demo(page)

            # The toggle may stay visible (clicking is a no-op) or be omitted;
            # either is acceptable as long as the demo itself keeps working.
            toggle = page.locator(TOGGLE)
            if toggle.is_visible():
                toggle.click()
            page.wait_for_function(
                "() => document.querySelectorAll('#demo-transcript .message-row').length >= 4",
                timeout=15000,
            )
            bubbles = [text.strip() for text in page.locator("#demo-transcript .bubble").all_inner_texts()]
            self.assertEqual(
                bubbles,
                [text for _, text in DEMO_SCRIPT],
                "the demo transcript did not complete with speechSynthesis unavailable",
            )
            self.assertEqual(
                errors,
                [],
                "the demo raised uncaught errors when speechSynthesis was unavailable: %r"
                % (errors,),
            )
        finally:
            if page is not None:
                page.close()
            context.close()
