"""Builder static guard for LITE-P0-TRIGGER-RESPONSE-01.

Task: LITE-P0-TRIGGER-RESPONSE-01. Base: ``dd8f9cb`` (``dev-v3``).
Change: ``app/ui.py`` passes ``trigger_response: false`` in the
``avatarSendCommand`` Napster ``sendCommand`` payload, so Dana's avatar speaks
the committed line and stops instead of generating an extra LLM turn.

These are static source assertions only. They do not start a server and do not
touch any verifier-authored contract module.

Run with::

    python -m pytest factory-lite/tests/test_p0_trigger_response_static.py -v
"""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
UI_PY = REPO_ROOT / "app" / "ui.py"


def _ui_source():
    return UI_PY.read_text(encoding="utf-8")


def test_trigger_response_false_present():
    """The sendCommand payload must set trigger_response: false."""
    source = _ui_source()
    assert "trigger_response: false" in source, (
        "app/ui.py must contain 'trigger_response: false' so the avatar does "
        "not generate an extra LLM response after speaking the line"
    )


def test_trigger_response_true_absent():
    """No sendCommand payload may still ask the avatar for a response."""
    source = _ui_source()
    assert "trigger_response: true" not in source, (
        "app/ui.py still contains 'trigger_response: true'; the avatar would "
        "improvise on top of Dana's committed reply"
    )


def test_avatar_send_command_helper_intact():
    """The helper must still send a system-role send_message to the avatar."""
    source = _ui_source()
    assert "function avatarSendCommand(text)" in source
    assert "type: \"send_message\"" in source
    assert "role: \"system\"" in source
