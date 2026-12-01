"""LITE-S16r-VERIFY-DEMO-AUDIO-DISCLOSURE-01 — demo audio disclosure contract.

Task: LITE-S16r-VERIFY-DEMO-AUDIO-DISCLOSURE-01. Base:
``4736317213164a97a8d88b5558aa120f461c0835`` (``dev-v3`` after PR #160).
Deliberately-red, offline contract for the release-blocking stale demo copy.

Contract
--------
1. With ``DEMO_PROVISIONED=true`` the demo disclosure visibly and accessibly
   states exactly **Live Napster avatars with Napster speech.** and contains
   none of ``visual only``, ``browser narration``, ``not Napster speech``.
2. With ``DEMO_PROVISIONED=false`` it states exactly
   **Stand-in avatars. Audio uses browser narration, not Napster speech.**
   and never claims live Napster speech.
3. The choice is baked into server-rendered HTML from the provisioning state,
   so there is no post-paint swap and never both disclosures at once.
4. S16o split:false demo, S16p connection UX, fallback narration and prior
   behaviour are preserved.

Run with::

    python -m pytest factory-lite/tests/test_s16r_demo_audio_disclosure.py -v
"""
import os
import re
import subprocess
import sys
import threading
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"
TESTS_DIR = REPO_ROOT / "factory-lite" / "tests"

S16O_CONTRACT = TESTS_DIR / "test_s16o_demo_split_contract.py"
S16P_CONTRACT = TESTS_DIR / "test_s16p_practice_connect_ux.py"
S16N_CONTRACT = TESTS_DIR / "test_s16n_practice_transcript_contract.py"
S16M_CONTRACT = TESTS_DIR / "test_s16i_delete_pacing.py"
S16G_CONTRACT = TESTS_DIR / "test_s16g_puppeteer_contract.py"

PROVISIONED_TEXT = "Live Napster avatars with Napster speech."
UNPROVISIONED_TEXT = "Stand-in avatars. Audio uses browser narration, not Napster speech."
FORBIDDEN_WHEN_PROVISIONED = ("visual only", "browser narration", "not Napster speech")

DEMO_KEYS = ("NAPSTER_DEMO_API_KEY", "NAPSTER_DEMO_ALEX_AGENT_ID",
             "NAPSTER_DEMO_DANA_AGENT_ID")
DEMO_VALUES = {
    "NAPSTER_DEMO_API_KEY": "demo-key-S16r-SENTINEL",
    "NAPSTER_DEMO_ALEX_AGENT_ID": "demo-alex-S16r-SENTINEL",
    "NAPSTER_DEMO_DANA_AGENT_ID": "demo-dana-S16r-SENTINEL",
}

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


def _norm(text):
    return re.sub(r"\s+", " ", (text or "")).strip()


def _html_disclosure(html):
    match = re.search(r'id="demo-mode-note"[^>]*>(.*?)</p>', html, re.S)
    if match is None:
        match = re.search(r'role="(?:note|status)"[^>]*>(.*?)</p>', html, re.S)
    if match is None:
        return ""
    return _norm(re.sub(r"<[^>]+>", " ", match.group(1)))


def _browser_disclosure(page):
    demo = page.locator("#demo")
    for selector in ("#demo-mode-note", "[role=note]", "[role=status]"):
        locator = demo.locator(selector)
        for index in range(locator.count()):
            element = locator.nth(index)
            text = _norm(element.inner_text())
            if text and ("avatar" in text.lower() or "audio" in text.lower()):
                return element
    return None


def _disclosure_is_accessible(element):
    role = (element.get_attribute("role") or "").lower()
    return role in ("note", "status") or bool(element.get_attribute("aria-live"))


def _goto_demo(page):
    page.goto(_HARNESS.base_url + "/")
    page.click("#start-demo")
    page.wait_for_function(
        "() => !document.getElementById('demo').hidden", timeout=15000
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
            "NAPSTER_API_KEY": "practice-key-S16r-SENTINEL",
            "NAPSTER_AGENT_ID": "practice-dana-S16r-SENTINEL",
            "NAPSTER_ALEX_AGENT_ID": "practice-alex-S16r-SENTINEL",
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


class ProvisionEnvMixin(unittest.TestCase):
    def setUp(self):
        self._saved = {key: os.environ.get(key) for key in DEMO_KEYS}

    def tearDown(self):
        for key, value in self._saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def provision(self):
        os.environ.update(DEMO_VALUES)

    def unprovision(self):
        for key in DEMO_KEYS:
            os.environ.pop(key, None)


class TestServerRenderedDisclosure(ProvisionEnvMixin):
    def _html(self):
        response = _HARNESS.client().get("/")
        self.assertEqual(response.status_code, 200)
        return response.get_data(as_text=True)

    def test_provisioned_html_has_truthful_disclosure(self):
        self.provision()
        text = _html_disclosure(self._html())
        self.assertEqual(text, PROVISIONED_TEXT,
                         "provisioned disclosure is not the required sentence")
        for forbidden in FORBIDDEN_WHEN_PROVISIONED:
            self.assertNotIn(forbidden, text.lower(),
                             "provisioned disclosure still says %r" % forbidden)
        self.assertNotIn(UNPROVISIONED_TEXT, text)

    def test_unprovisioned_html_has_honest_fallback_disclosure(self):
        self.unprovision()
        text = _html_disclosure(self._html())
        self.assertEqual(text, UNPROVISIONED_TEXT,
                         "unprovisioned disclosure is not the required sentence")
        self.assertNotIn(PROVISIONED_TEXT, text)
        self.assertNotIn("live napster", text.lower())

    def test_only_one_disclosure_is_present(self):
        self.provision()
        html = self._html()
        self.assertEqual(html.count(PROVISIONED_TEXT), 1,
                         "provisioned sentence must appear exactly once")
        self.assertNotIn(UNPROVISIONED_TEXT, html)
        self.unprovision()
        html = self._html()
        self.assertEqual(html.count(UNPROVISIONED_TEXT), 1,
                         "unprovisioned sentence must appear exactly once")
        self.assertNotIn(PROVISIONED_TEXT, html)


class TestBrowserDisclosure(ProvisionEnvMixin):
    def setUp(self):
        super().setUp()
        self.context = _HARNESS.context()
        self.page = self.context.new_page()

    def tearDown(self):
        self.context.close()
        super().tearDown()

    def test_provisioned_demo_shows_live_speech_disclosure(self):
        self.provision()
        _goto_demo(self.page)
        element = _browser_disclosure(self.page)
        self.assertIsNotNone(element, "no demo disclosure element found")
        self.assertTrue(element.is_visible(), "provisioned disclosure is not visible")
        self.assertTrue(_disclosure_is_accessible(element),
                        "provisioned disclosure has no accessible role/aria-live")
        text = _norm(element.inner_text())
        self.assertEqual(text, PROVISIONED_TEXT,
                         "provisioned browser disclosure is stale: %r" % text)
        for forbidden in FORBIDDEN_WHEN_PROVISIONED:
            self.assertNotIn(forbidden, text.lower())

    def test_unprovisioned_demo_shows_standin_narration_disclosure(self):
        self.unprovision()
        _goto_demo(self.page)
        element = _browser_disclosure(self.page)
        self.assertIsNotNone(element, "no demo disclosure element found")
        self.assertTrue(element.is_visible())
        self.assertTrue(_disclosure_is_accessible(element),
                        "unprovisioned disclosure has no accessible role/aria-live")
        text = _norm(element.inner_text())
        self.assertEqual(text, UNPROVISIONED_TEXT,
                         "unprovisioned browser disclosure is wrong: %r" % text)
        self.assertNotIn("live napster", text.lower())


class TestS16rCumulativeSubset(unittest.TestCase):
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
        for path in (S16O_CONTRACT, S16P_CONTRACT, S16N_CONTRACT,
                     S16M_CONTRACT, S16G_CONTRACT):
            self._run(path)


if __name__ == "__main__":
    unittest.main()
