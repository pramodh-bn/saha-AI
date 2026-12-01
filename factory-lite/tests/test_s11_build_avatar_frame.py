"""Builder unit tests for LITE-S11-BUILD-01 (two-avatar demo).

Complements the verifier's ``test_stage11_contract.py`` with checks on the
server-side agent-id mapping and the no-extra-turn guarantee inside the iframe
document. Runs in-process through the Flask test client.
"""
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
APP_DIR = REPO_ROOT / "app"

if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

import main  # noqa: E402

main.app.config.update(TESTING=True)
CLIENT = main.app.test_client()


def _frame(agent):
    return CLIENT.get("/avatar-frame?agent=%s" % agent)


def test_alex_frame_uses_alex_agent_id(monkeypatch):
    monkeypatch.setenv("NAPSTER_ALEX_AGENT_ID", "alex-agent-unit")
    monkeypatch.setenv("NAPSTER_AGENT_ID", "dana-agent-unit")
    page = _frame("alex").get_data(as_text=True)
    assert "alex-agent-unit" in page
    assert "dana-agent-unit" not in page


def test_dana_frame_uses_dana_agent_id(monkeypatch):
    monkeypatch.setenv("NAPSTER_ALEX_AGENT_ID", "alex-agent-unit")
    monkeypatch.setenv("NAPSTER_AGENT_ID", "dana-agent-unit")
    page = _frame("dana").get_data(as_text=True)
    assert "dana-agent-unit" in page
    assert "alex-agent-unit" not in page


def test_frame_speaks_without_extra_llm_turn():
    page = _frame("alex").get_data(as_text=True)
    assert "trigger_response: false" in page
    assert "trigger_response: true" not in page


def test_invalid_agent_is_rejected():
    assert _frame("").status_code == 400
    assert _frame("unknown").status_code == 400
