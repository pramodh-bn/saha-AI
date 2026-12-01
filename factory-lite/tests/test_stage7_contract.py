"""Stage 7 acceptance contract (Verifier-authored, for Lead review).

Task: LITE-S7-CONTRACT-01. Base: ``13d9c0b`` (``dev-v3`` head after the Stage 7
spec merge). This file is a *deliberately red* contract: every behavioural test
below asserts observable Stage 7 behaviour that does not exist at the base SHA
(the counterpart reply is still a fixed scripted string and no upstream call is
made), so the module fails before implementation and must pass after it. Only
this new test module is added -- no application, helper, docs, spec or status
file is touched.

Run with::

    python -m pytest factory-lite/tests/test_stage7_contract.py -v

Conventions fixed by this contract (flag in review before dispatching the
Builder; changing them after implementation needs separate rationale per
``factory-lite/PROTOCOL.md``):

1. **Live Dana reply.** ``POST /api/rehearsal/sessions/<id>/practice`` calls the
   Fireworks chat-completions endpoint
   (``/inference/v1/chat/completions`` on ``FIREWORKS_BASE_URL``) and returns
   the model's reply as ``counterpart_reply``. Two different user utterances
   must be able to produce two different replies; the reply reflects the
   content of what the user actually said (observed through a loopback fake
   that echoes the latest user message).
2. **Persona and conversation history.** The upstream payload carries a
   non-empty system message (Dana's hiring-manager persona) and the full prior
   conversation: the earlier user utterance and Dana's earlier reply both
   appear in the message history of the next call.
3. **Cost bound.** The upstream payload uses the coach's model
   (``accounts/fireworks/models/llama-v3p1-8b-instruct``), ``max_tokens`` 120
   and ``temperature`` 0.6, and authenticates with
   ``Authorization: Bearer <FIREWORKS_API_KEY>``.
4. **Success flag.** A successful call returns ``200`` with
   ``"ai_reply": true`` and the model's text as ``counterpart_reply``.
5. **Graceful degradation.** With ``FIREWORKS_API_KEY`` absent, the route still
   returns ``200``, makes **no** upstream call, returns ``"ai_reply": false``
   and the existing scripted fallback string for that turn. A non-2xx or
   malformed upstream response also returns ``200`` with ``"ai_reply": false``
   and a non-empty scripted fallback, never an error.
6. **No regression.** The practice route keeps its Stage 2-6 shape
   (``counterpart_reply`` non-empty string, ``hidden_need_revealed`` bool,
   ``200``), a direct hidden-need probe still reveals the hidden need, and the
   certified Stage 5 and Stage 6 contract modules still exit 0 on the same
   tree.

No live or paid calls, no credentials: every test starts the documented local
app and points ``FIREWORKS_BASE_URL`` at a loopback fake on an ephemeral port.
The fake key is synthetic and never leaves localhost.
"""
import json
import os
import shlex
import socket
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from s2_helpers import (  # noqa: E402
    git_head_sha,
    post_json,
    startup_command,
    wait_for_health,
)
from s4c_helpers import start_app  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
STAGE5_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage5_contract.py"
STAGE6_CONTRACT = REPO_ROOT / "factory-lite" / "tests" / "test_stage6_contract.py"
DOCUMENTED_PORT = 8000

FIREWORKS_KEY = "stage7-fake-fireworks-key"
FIREWORKS_PATH = "/inference/v1/chat/completions"
EXPECTED_MODEL = "accounts/fireworks/models/llama-v3p1-8b-instruct"
SCRIPTED_FALLBACK_FIRST_TURN = "Thanks. What would you need to see to move this forward?"

# Keys the contract owns: stripped from the inherited environment and then set
# explicitly per test class so ambient developer configuration cannot leak in.
CONTRACT_ENV_KEYS = (
    "FIREWORKS_API_KEY",
    "FIREWORKS_BASE_URL",
)


# ---------------------------------------------------------------------------
# Loopback Fireworks fake
# ---------------------------------------------------------------------------

def _latest_user_content(record):
    try:
        body = json.loads(record["body"]) if record["body"] else {}
    except ValueError:
        return ""
    messages = body.get("messages") if isinstance(body, dict) else None
    if not isinstance(messages, list):
        return ""
    for message in reversed(messages):
        if isinstance(message, dict) and message.get("role") == "user":
            content = message.get("content")
            return content if isinstance(content, str) else ""
    return ""


def _echo_responder(record):
    """Return a reply that visibly reflects the latest user utterance."""
    if record["method"] != "POST":
        return 404, {"error": "not_found"}
    utterance = _latest_user_content(record).strip()
    return 200, {
        "id": "chatcmpl-stage7-fake",
        "object": "chat.completion",
        "model": EXPECTED_MODEL,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": "Dana heard: %s. Let's talk through what that means here." % utterance,
                },
                "finish_reason": "stop",
            }
        ],
    }


def _failing_responder(record):
    return 500, {"error": "upstream_failure"}


def _malformed_responder(record):
    return 200, {"id": "chatcmpl-stage7-fake", "choices": []}


class _FakeHandler(BaseHTTPRequestHandler):
    recorder = None
    responder = None

    def _handle(self, method):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b""
        record = {
            "method": method,
            "path": self.path,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": raw.decode("utf-8", errors="replace"),
        }
        self.recorder.append(record)
        status, payload = self.responder(record)
        data = b"" if payload is None else json.dumps(payload).encode("utf-8")
        self.send_response(status)
        if data:
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if data:
            self.wfile.write(data)

    def do_GET(self):
        self._handle("GET")

    def do_POST(self):
        self._handle("POST")

    def log_message(self, *args):  # keep test output clean
        pass


def _start_fake(responder):
    """Start a loopback HTTP fake and return (server, recorded_requests, base_url)."""
    recorder = []

    class Handler(_FakeHandler):
        pass

    Handler.recorder = recorder
    Handler.responder = staticmethod(responder)
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = "http://127.0.0.1:%d" % server.server_address[1]
    return server, recorder, base


def _stop_fake(server):
    server.shutdown()
    server.server_close()


def _port_in_use(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        return sock.connect_ex(("127.0.0.1", port)) == 0


# ---------------------------------------------------------------------------
# App lifecycle with an isolated environment
# ---------------------------------------------------------------------------

def _app_env(overrides):
    env = os.environ.copy()
    for name in CONTRACT_ENV_KEYS:
        env.pop(name, None)
    env.update({key: str(value) for key, value in overrides.items()})
    return env


def _start_contract_app(overrides):
    """Start the documented app with an isolated, explicit environment."""
    proc = subprocess.Popen(
        shlex.split(startup_command()), cwd=str(REPO_ROOT), env=_app_env(overrides)
    )
    try:
        wait_for_health(git_head_sha(), timeout_s=30)
    except Exception:
        proc.terminate()
        raise
    return proc


def _stop_contract_app(proc):
    if proc is None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()


# ---------------------------------------------------------------------------
# Small API helpers (localhost only, via the certified helper base URL)
# ---------------------------------------------------------------------------

def _create_session():
    status, body = post_json("/api/rehearsal/sessions", {})
    assert status == 201, "session creation failed: %r %r" % (status, body)
    return body["session_id"]


def _to_practice(session_id):
    first, body = post_json(
        "/api/rehearsal/sessions/%s/advance" % session_id, {"to": "take_my_seat"}
    )
    assert first == 200, "demo->take_my_seat failed: %r %r" % (first, body)
    second, body = post_json(
        "/api/rehearsal/sessions/%s/advance" % session_id, {"to": "practice"}
    )
    assert second == 200, "take_my_seat->practice failed: %r %r" % (second, body)


def _practice(session_id, utterance):
    status, body = post_json(
        "/api/rehearsal/sessions/%s/practice" % session_id, {"utterance": utterance}
    )
    assert status == 200, "practice turn failed: %r %r" % (status, body)
    return body


def _upstream_calls(requests):
    return [record for record in requests if record["path"] == FIREWORKS_PATH]


# ---------------------------------------------------------------------------
# Requirements 1, 2, 3 and 4: successful live reply
# ---------------------------------------------------------------------------

class TestStage7LiveDanaReply(unittest.TestCase):
    app = None
    fake = None

    @classmethod
    def setUpClass(cls):
        cls.fake, cls.requests, fake_base = _start_fake(_echo_responder)
        cls.app = _start_contract_app({
            "FIREWORKS_API_KEY": FIREWORKS_KEY,
            "FIREWORKS_BASE_URL": fake_base,
        })

    @classmethod
    def tearDownClass(cls):
        _stop_contract_app(cls.app)
        _stop_fake(cls.fake)

    def setUp(self):
        self.session_id = _create_session()
        _to_practice(self.session_id)

    def test_reply_varies_with_what_the_user_says(self):
        first_text = "Could you tell me about the team I would be joining?"
        second_text = "I care a lot about the product direction and ownership."

        first = _practice(self.session_id, first_text)
        second = _practice(self.session_id, second_text)

        first_reply = first.get("counterpart_reply")
        second_reply = second.get("counterpart_reply")
        self.assertIsInstance(first_reply, str)
        self.assertIsInstance(second_reply, str)
        self.assertTrue(first_reply.strip() and second_reply.strip())
        self.assertNotEqual(
            first_reply,
            second_reply,
            "Dana returned the same fixed reply to two different utterances; "
            "the counterpart must respond to what the user says",
        )
        self.assertIn(
            first_text,
            first_reply,
            "the first reply does not reflect the first user utterance: %r" % (first_reply,),
        )
        self.assertIn(
            second_text,
            second_reply,
            "the second reply does not reflect the second user utterance: %r" % (second_reply,),
        )

    def test_successful_call_sets_ai_reply_true_and_returns_model_text(self):
        utterance = "What does success look like in the first ninety days?"
        body = _practice(self.session_id, utterance)

        self.assertIs(body.get("ai_reply"), True, "successful AI reply must set ai_reply true: %r" % (body,))
        reply = body.get("counterpart_reply")
        self.assertIsInstance(reply, str)
        self.assertIn(utterance, reply, "counterpart_reply is not the model's text: %r" % (reply,))

        calls = _upstream_calls(self.requests)
        self.assertTrue(calls, "practice did not call the Fireworks chat-completions endpoint")
        call = calls[-1]
        self.assertEqual(
            call["headers"].get("authorization"),
            "Bearer " + FIREWORKS_KEY,
            "upstream call is not authenticated with the configured key",
        )

    def test_upstream_payload_carries_persona_history_and_cost_bound(self):
        first_text = "I have led two platform launches end to end."
        first = _practice(self.session_id, first_text)
        first_reply = first["counterpart_reply"]
        second_text = "How would you describe the team's working style?"
        _practice(self.session_id, second_text)

        calls = _upstream_calls(self.requests)
        self.assertGreaterEqual(len(calls), 2, "expected one upstream call per practice turn")
        record = calls[-1]
        payload = json.loads(record["body"])

        self.assertEqual(payload.get("model"), EXPECTED_MODEL, "wrong Fireworks model")
        self.assertEqual(payload.get("max_tokens"), 120, "max_tokens must be 120")
        self.assertEqual(payload.get("temperature"), 0.6, "temperature must be 0.6")

        messages = payload.get("messages")
        self.assertIsInstance(messages, list)
        system = [m for m in messages if isinstance(m, dict) and m.get("role") == "system"]
        self.assertTrue(system, "upstream payload has no system persona message")
        self.assertTrue(system[0].get("content", "").strip(), "system persona message is empty")

        history = "\n".join(
            m.get("content", "") for m in messages
            if isinstance(m, dict) and isinstance(m.get("content"), str)
        )
        self.assertIn(
            first_text, history,
            "conversation history does not include the earlier user utterance",
        )
        self.assertIn(
            first_reply, history,
            "conversation history does not include Dana's earlier reply",
        )

    def test_practice_route_keeps_its_shape_and_reveals_hidden_need(self):
        body = _practice(self.session_id, "What budget range is workable for you?")
        self.assertIsInstance(body.get("counterpart_reply"), str)
        self.assertTrue(body["counterpart_reply"].strip())
        self.assertIs(body.get("hidden_need_revealed"), True)


# ---------------------------------------------------------------------------
# Requirement 5: graceful degradation
# ---------------------------------------------------------------------------

class TestStage7UpstreamFailureFallsBack(unittest.TestCase):
    app = None
    fake = None
    responder = None

    @classmethod
    def setUpClass(cls):
        cls.fake, cls.requests, fake_base = _start_fake(cls.responder)
        cls.app = _start_contract_app({
            "FIREWORKS_API_KEY": FIREWORKS_KEY,
            "FIREWORKS_BASE_URL": fake_base,
        })

    @classmethod
    def tearDownClass(cls):
        _stop_contract_app(cls.app)
        _stop_fake(cls.fake)

    def _assert_scripted_fallback(self, body):
        self.assertIs(body.get("ai_reply"), False, "failed call must report ai_reply false: %r" % (body,))
        reply = body.get("counterpart_reply")
        self.assertIsInstance(reply, str)
        self.assertTrue(reply.strip(), "failed call returned no scripted fallback")

    def test_non_2xx_upstream_falls_back_to_scripted_reply(self):
        self.session_id = _create_session()
        _to_practice(self.session_id)
        body = _practice(self.session_id, "I am excited to get started.")
        self._assert_scripted_fallback(body)
        self.assertEqual(
            body["counterpart_reply"],
            SCRIPTED_FALLBACK_FIRST_TURN,
            "a failed call must return the existing scripted fallback",
        )


class TestStage7MalformedUpstreamFallsBack(TestStage7UpstreamFailureFallsBack):
    responder = staticmethod(_malformed_responder)

    def test_non_2xx_upstream_falls_back_to_scripted_reply(self):
        self.session_id = _create_session()
        _to_practice(self.session_id)
        body = _practice(self.session_id, "I am excited to get started.")
        self._assert_scripted_fallback(body)
        self.assertEqual(
            body["counterpart_reply"],
            SCRIPTED_FALLBACK_FIRST_TURN,
            "a malformed response must return the existing scripted fallback",
        )


class TestStage7MissingKeyFallsBack(unittest.TestCase):
    app = None
    fake = None

    @classmethod
    def setUpClass(cls):
        # The base URL is set, but the key is deliberately absent; a correct
        # implementation makes no upstream call at all.
        cls.fake, cls.requests, fake_base = _start_fake(_echo_responder)
        cls.app = _start_contract_app({"FIREWORKS_BASE_URL": fake_base})

    @classmethod
    def tearDownClass(cls):
        _stop_contract_app(cls.app)
        _stop_fake(cls.fake)

    def test_missing_key_returns_scripted_fallback_without_upstream_call(self):
        session_id = _create_session()
        _to_practice(session_id)
        body = _practice(session_id, "I am excited to get started.")

        self.assertIs(body.get("ai_reply"), False, "missing key must report ai_reply false: %r" % (body,))
        self.assertEqual(
            body.get("counterpart_reply"),
            SCRIPTED_FALLBACK_FIRST_TURN,
            "missing key must return the existing scripted fallback",
        )
        self.assertEqual(
            _upstream_calls(self.requests),
            [],
            "no Fireworks call may be made when the key is absent",
        )


# ---------------------------------------------------------------------------
# Requirement 6: cumulative Stage 5 and Stage 6 guards
# ---------------------------------------------------------------------------

class TestStage7CumulativeGuards(unittest.TestCase):
    """Runs the certified Stage 5 and Stage 6 contracts on the same tree."""

    def _run_contract(self, path):
        self.assertTrue(path.is_file(), "%s is missing" % path.name)
        result = subprocess.run(
            [sys.executable, "-m", "pytest", str(path), "-q"],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=1800,
        )
        tail = (result.stdout or "")[-6000:] + (result.stderr or "")[-2000:]
        self.assertEqual(result.returncode, 0, "%s regressed:\n%s" % (path.name, tail))

    def test_stage5_and_stage6_contracts_still_pass(self):
        if _port_in_use(DOCUMENTED_PORT):
            self.skipTest(
                "documented port %d is already served by another process; the "
                "cumulative guards need the port free to start their own apps"
                % DOCUMENTED_PORT
            )
        self._run_contract(STAGE5_CONTRACT)
        self._run_contract(STAGE6_CONTRACT)
