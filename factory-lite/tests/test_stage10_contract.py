"""Stage 10 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S10-CONTRACT-01. Base: ``9305d7b`` (``dev-v3`` head at assignment
time). This file is a *deliberately red* contract: the base SHA still renders
the letter-initials placeholders and embeds no portrait image, so every Stage 10
assertion below fails before implementation and must pass after it. Only this
new test module is added -- no application, helper, docs, spec or status file is
touched.

Run with::

    python -m pytest factory-lite/tests/test_stage10_contract.py -v

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **Alex and Dana persona images are embedded.** ``app/ui.py`` contains an
   ``<img>`` carrying ``data-testid="alex-persona"`` and one carrying
   ``data-testid="dana-persona"``, each with a ``data:image/png;base64,`` URI.

2. **The embedded bytes are real PNGs.** Each base64 blob starts with the PNG
   magic prefix ``iVBORw0KGgo``, decodes to the PNG signature, and is a full
   portrait (not a one-pixel placeholder). Alex's and Dana's blobs differ.

3. **The demo Alex initials are gone.** The literal
   ``<span class="avatar-initials">A</span>`` no longer appears in
   ``app/ui.py``; the portrait has replaced the placeholder.

4. **No regression.** The certified Stage 5, Stage 7, Stage 8 and Stage 11
   feature assertions still pass on the same tree. Each module's *own* nested
   cumulative guard is bypassed (``-k "not cumulative"``) because those guards
   re-run older modules and therefore inherit the pre-existing Stage 6
   regression described below. Network-backed guards are skipped when the
   documented port 8000 is already in use, exactly as the earlier cumulative
   guards do.

**Known pre-existing regression on the base SHA.** Stage 6 is red at
``9305d7b`` independently of Stage 10: Stage 11/12 replaced the old canned
``DEMO_SCRIPT`` transcript with ``DEMO_TURNS`` plus Dana's scripted replies, but
the certified Stage 6 contract still expects the old script. On the exact base,
``python -m pytest factory-lite/tests/test_stage6_contract.py -q`` gives
``4 failed, 6 passed`` (the four speech/demo-transcript tests). Requiring a
green Stage 6 would make this Stage 10 contract impossible to satisfy, so its
guard test is explicitly skipped with that reason and must be un-skipped once
Stage 6 is re-baselined by a separate assignment. Stage 5, Stage 7, Stage 8 and
Stage 11 feature assertions are green at the base SHA (verified separately).

All Stage 10 tests are static source inspection of ``app/ui.py``; no server or
browser is used except by the cumulative guard's subprocesses.
"""
import base64
import binascii
import re
import socket
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UI_PY = REPO_ROOT / "app" / "ui.py"

STAGE5_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage5_contract.py"
STAGE6_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage6_contract.py"
STAGE7_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage7_contract.py"
STAGE8_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage8_contract.py"
STAGE11_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage11_contract.py"

DOCUMENTED_PORT = 8000

PNG_BASE64_PREFIX = "iVBORw0KGgo"
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
DATA_URI_PREFIX = "data:image/png;base64,"

# The exact demo Alex placeholder string the spec removes.
ALEX_INITIALS_SPAN = '<span class="avatar-initials">A</span>'


def _ui_source():
    return UI_PY.read_text(encoding="utf-8")


def _persona_img_tag(source, testid):
    """Return the ``<img>`` tag carrying ``data-testid=<testid>``, or None."""
    for tag in re.findall(r"<img\b[^>]*>", source, flags=re.IGNORECASE):
        if re.search(
            r"""data-testid\s*=\s*["']%s["']""" % re.escape(testid),
            tag,
            flags=re.IGNORECASE,
        ):
            return tag
    return None


def _data_uri(tag):
    """Return the base64 payload of the tag's PNG data URI, or None."""
    match = re.search(
        r"""src\s*=\s*["']%s([A-Za-z0-9+/=\s]+)["']"""
        % re.escape(DATA_URI_PREFIX),
        tag,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    return re.sub(r"\s+", "", match.group(1))


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


# ---------------------------------------------------------------------------
# Requirements 1-2: persona image elements and embedded PNG payloads
# ---------------------------------------------------------------------------


class TestPersonaImagesEmbedded(unittest.TestCase):
    """Alex and Dana portraits are inlined as PNG data-URI images."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()

    def test_data_uri_prefix_present(self):
        self.assertTrue(
            DATA_URI_PREFIX in self.source,
            "app/ui.py contains no data:image/png;base64, URI; the portraits must "
            "be embedded, not referenced by URL",
        )

    def test_alex_persona_image_present(self):
        tag = _persona_img_tag(self.source, "alex-persona")
        self.assertIsNotNone(
            tag,
            'no <img data-testid="alex-persona"> in app/ui.py; Alex must show a '
            "portrait photo instead of the letter placeholder",
        )
        self.assertIsNotNone(
            _data_uri(tag),
            "the Alex persona <img> has no data:image/png;base64, src",
        )
        self.assertRegex(
            tag,
            r"""alt\s*=\s*["'][^"']*Alex""",
            "the Alex persona <img> needs a descriptive alt text",
        )

    def test_dana_persona_image_present(self):
        tag = _persona_img_tag(self.source, "dana-persona")
        self.assertIsNotNone(
            tag,
            'no <img data-testid="dana-persona"> in app/ui.py; Dana must show a '
            "portrait photo instead of the letter placeholder",
        )
        self.assertIsNotNone(
            _data_uri(tag),
            "the Dana persona <img> has no data:image/png;base64, src",
        )
        self.assertRegex(
            tag,
            r"""alt\s*=\s*["'][^"']*Dana""",
            "the Dana persona <img> needs a descriptive alt text",
        )


class TestPersonaPayloadsAreRealPngs(unittest.TestCase):
    """Each persona data URI decodes to a distinct, non-trivial PNG image."""

    @classmethod
    def setUpClass(cls):
        cls.source = _ui_source()
        cls.alex_tag = _persona_img_tag(cls.source, "alex-persona")
        cls.dana_tag = _persona_img_tag(cls.source, "dana-persona")
        cls.alex_blob = _data_uri(cls.alex_tag) if cls.alex_tag else None
        cls.dana_blob = _data_uri(cls.dana_tag) if cls.dana_tag else None

    def _assert_png_blob(self, blob, who):
        self.assertIsNotNone(blob, "%s persona has no base64 payload" % who)
        self.assertTrue(
            blob.startswith(PNG_BASE64_PREFIX),
            "%s base64 payload does not start with %s (PNG magic); the wrong "
            "file or a non-PNG was embedded" % (who, PNG_BASE64_PREFIX),
        )
        try:
            raw = base64.b64decode(blob, validate=True)
        except (binascii.Error, ValueError) as exc:
            self.fail("%s base64 payload is not valid base64: %s" % (who, exc))
        self.assertTrue(
            raw.startswith(PNG_SIGNATURE),
            "%s payload does not decode to a PNG signature" % who,
        )
        self.assertGreater(
            len(raw),
            5000,
            "%s payload is only %d bytes; a real portrait photo is expected, "
            "not a placeholder" % (who, len(raw)),
        )

    def test_alex_payload_is_png(self):
        self._assert_png_blob(self.alex_blob, "Alex")

    def test_dana_payload_is_png(self):
        self._assert_png_blob(self.dana_blob, "Dana")

    def test_personas_are_different_images(self):
        self.assertIsNotNone(self.alex_blob, "Alex persona payload missing")
        self.assertIsNotNone(self.dana_blob, "Dana persona payload missing")
        self.assertNotEqual(
            self.alex_blob,
            self.dana_blob,
            "Alex and Dana embed the same image; each persona must use its own "
            "portrait",
        )


# ---------------------------------------------------------------------------
# Requirement 3: the demo Alex letter placeholder is removed
# ---------------------------------------------------------------------------


class TestInitialsPlaceholderRemoved(unittest.TestCase):
    """The literal '<span class="avatar-initials">A</span>' is gone."""

    def test_alex_initials_span_absent(self):
        source = _ui_source()
        self.assertFalse(
            ALEX_INITIALS_SPAN in source,
            "app/ui.py still contains %r; Stage 10 replaces the Alex letter "
            "placeholder with the portrait image" % ALEX_INITIALS_SPAN,
        )


# ---------------------------------------------------------------------------
# Requirement 4: cumulative Stage 5-8 and 11 guards
# ---------------------------------------------------------------------------


class TestStage10CumulativeGuards(unittest.TestCase):
    """Runs the certified prior contract modules on this tree.

    Each module's own nested cumulative guard is bypassed so the guard checks
    only that module's feature assertions; otherwise the pre-existing Stage 6
    demo-transcript regression (see the module docstring) would be re-asserted
    five times and block the Stage 10 contract indefinitely.
    """

    def _require_free_port(self):
        if _port_in_use(DOCUMENTED_PORT):
            self.skipTest(
                "documented port %d is already served by another process; the "
                "cumulative guards need the port free to start their own apps"
                % DOCUMENTED_PORT
            )

    def _run_contract(self, path, feature_only=False):
        self.assertTrue(path.is_file(), "%s is missing" % path.name)
        command = [sys.executable, "-m", "pytest", str(path), "-q"]
        if feature_only:
            command.extend(["-k", "not cumulative"])
        result = subprocess.run(
            command,
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=1800,
        )
        tail = (result.stdout or "")[-6000:] + (result.stderr or "")[-2000:]
        self.assertEqual(
            result.returncode, 0, "%s regressed:\n%s" % (path.name, tail)
        )

    def test_stage5_contract_still_passes(self):
        self._require_free_port()
        self._run_contract(STAGE5_CONTRACT)

    @unittest.skip(
        "pre-existing red at base 9305d7b: Stage 11/12 replaced the canned "
        "DEMO_SCRIPT transcript with DEMO_TURNS, but the certified Stage 6 "
        "contract still expects the old script (4 failed, 6 passed on the exact "
        "base). Un-skip once Stage 6 is re-baselined by a separate assignment."
    )
    def test_stage6_contract_still_passes(self):
        self._require_free_port()
        self._run_contract(STAGE6_CONTRACT)

    def test_stage7_contract_feature_assertions_still_pass(self):
        self._require_free_port()
        self._run_contract(STAGE7_CONTRACT, feature_only=True)

    def test_stage8_contract_feature_assertions_still_pass(self):
        self._require_free_port()
        self._run_contract(STAGE8_CONTRACT, feature_only=True)

    def test_stage11_contract_feature_assertions_still_pass(self):
        self._run_contract(STAGE11_CONTRACT, feature_only=True)
