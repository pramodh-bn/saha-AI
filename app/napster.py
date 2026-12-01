"""Stage 3 server-side Napster adapter (WebRTC companion session).

Server-only: NAPSTER_API_KEY never leaves this process. Config is read from the
environment at request time:
  NAPSTER_BASE_URL        default https://companion-api.napster.com
  NAPSTER_API_KEY         required for a live allocation (X-Api-Key header)
  NAPSTER_AGENT_ID        required for the dana avatar; scopes its connection
  NAPSTER_ALEX_AGENT_ID   optional; when set, the alex avatar allocates against
                          this agent independently of dana

Stage 16g adds explicit purpose-scoped routing. ``purpose`` is ``"demo"`` or
``"practice"``. Demo credentials live only in
``NAPSTER_DEMO_API_KEY``/``NAPSTER_DEMO_ALEX_AGENT_ID``/
``NAPSTER_DEMO_DANA_AGENT_ID``; practice keeps the original variables. The two
credential sets never cross.

Two avatars share one session but keep independent connection state, cooldown
and vendor handles. Without key and the selected avatar's agent id the adapter
reports OFFLINE and makes no upstream call.
Routes (under /api/rehearsal):
  POST   /sessions/<id>/napster-session  allocate one WebRTC connection
  DELETE /sessions/<id>/napster-session  tear it down

Rules: at most one upstream attempt plus one retry, and only for 409/429;
concurrent requests for the same session get 409 while one is in flight; a
failed attempt starts a cooldown; a post-allocation failure issues an upstream
DELETE immediately so nothing is left allocated.
"""
import http.client
import json
import math
import os
import threading
import time
import urllib.parse

from flask import Blueprint, jsonify, request

from rehearsal import _get_session
import vendor_store

DEFAULT_BASE_URL = "https://companion-api.napster.com"
USER_AGENT = "sahai-lite/1.0"
UPSTREAM_TIMEOUT_S = 10
RETRY_DELAY_S = 0.5
COOLDOWN_S = 10.0
DELETE_PACING_S = 2.10
DELETE_429_RETRY_S = 2.10
ALLOWED_SIMULATED_ERRORS = ("post_allocation_failure",)
AVATARS = ("dana", "alex")
PURPOSES = ("demo", "practice")
DEMO_VARS = ("NAPSTER_DEMO_API_KEY", "NAPSTER_DEMO_ALEX_AGENT_ID",
             "NAPSTER_DEMO_DANA_AGENT_ID")

bp = Blueprint("napster", __name__, url_prefix="/api/rehearsal")
_state_lock = threading.Lock()
# session_id -> {avatar -> {"connecting": bool, "cooldown_until": float,
#                           "connection": dict|None}}
_state = {}


def _demo_configured():
    """True when any demo variable exists (purpose must then be explicit)."""
    return any(_env(name) for name in DEMO_VARS)


def _demo_provisioned():
    """True only when the complete demo credential set is present."""
    return all(_env(name) for name in DEMO_VARS)


def demo_provisioned():
    """Publicly report whether the demo credential set is complete."""
    return _demo_provisioned()


def _purpose_config(avatar, purpose):
    base = request_base_url()
    if purpose == "demo":
        key = _env("NAPSTER_DEMO_API_KEY")
        if avatar == "alex":
            agent = _env("NAPSTER_DEMO_ALEX_AGENT_ID")
        else:
            agent = _env("NAPSTER_DEMO_DANA_AGENT_ID")
    else:
        key = _env("NAPSTER_API_KEY")
        if avatar == "alex":
            agent = _env("NAPSTER_ALEX_AGENT_ID")
        else:
            agent = _env("NAPSTER_AGENT_ID")
    return base, key, agent


def _config(avatar="dana", purpose="practice"):
    return _purpose_config(avatar, purpose)


def _key_for_purpose(purpose):
    if purpose == "demo":
        return _env("NAPSTER_DEMO_API_KEY")
    return _env("NAPSTER_API_KEY")


def _store_key(session_id, avatar):
    # Dana keeps the legacy session-only key so Stage 3/4B handles stay valid.
    return session_id if avatar == "dana" else "%s:%s" % (session_id, avatar)


def _env(name):
    return os.environ.get(name, "").strip()


def request_base_url():
    base = _env("NAPSTER_BASE_URL") or DEFAULT_BASE_URL
    return base.rstrip("/")


def _base_is_acceptable(base):
    parts = urllib.parse.urlsplit(base)
    if parts.scheme == "https" and parts.hostname:
        return True
    return parts.scheme == "http" and parts.hostname in ("127.0.0.1", "localhost")


def _send(method, url, headers, body=None):
    """Return (status, parsed_json_or_None). Header names are sent verbatim."""
    parts = urllib.parse.urlsplit(url)
    conn_cls = http.client.HTTPSConnection if parts.scheme == "https" else http.client.HTTPConnection
    path = parts.path or "/"
    if parts.query:
        path = f"{path}?{parts.query}"
    conn = conn_cls(parts.hostname, parts.port, timeout=UPSTREAM_TIMEOUT_S)
    try:
        conn.request(method, path, body=body, headers=headers)
        resp = conn.getresponse()
        raw = resp.read()
        status = resp.status
    except (OSError, http.client.HTTPException):
        return 0, None
    finally:
        conn.close()
    try:
        data = json.loads(raw.decode("utf-8")) if raw else None
    except ValueError:
        data = None
    return status, data


def _auth_headers(key):
    return {"X-Api-Key": key, "User-Agent": USER_AGENT}


def _upstream_create(base, key, agent, external_id):
    headers = dict(_auth_headers(key))
    headers["Content-Type"] = "application/json"
    body = json.dumps({"channelType": "webrtc", "externalClientId": external_id}).encode("utf-8")
    return _send("POST", f"{base}/public/agents/{agent}/connections", headers, body)


def _is_connection_not_found(data):
    """True only for the bounded provider marker ``ConnectionNotFound``.

    The live teardown endpoint may answer HTTP 400 with a structured error after
    the SDK has already released the connection. Accept only the exact scalar
    code/type/message at the top level or one level under a known error envelope;
    never substring-match arbitrary provider text.
    """
    if not isinstance(data, dict):
        return False
    values = [data.get("code"), data.get("type"), data.get("error"),
              data.get("message")]
    for name in ("error", "detail", "details", "data"):
        nested = data.get(name)
        if isinstance(nested, dict):
            values.extend([nested.get("code"), nested.get("type"),
                           nested.get("message")])
    return any(isinstance(value, str) and value == "ConnectionNotFound"
               for value in values)


def _delete_succeeded(status, data):
    """Bounded success/idempotent classification for one DELETE response."""
    if status in (200, 202, 204, 404):
        return True
    return status == 400 and _is_connection_not_found(data)


def _cleanup_attested(body):
    """Strict boolean attestation from the UI; anything else is not a claim."""
    return isinstance(body, dict) and body.get("client_destroyed") is True


def _upstream_delete(base, key, connection_id, allow_unmarked_closed_400=False):
    """True when the vendor no longer holds the connection (deleted or already gone).

    Current official Napster documentation defines the teardown endpoint as
    DELETE /public/connections/{connectionId}; 404 and the exact provider
    ``ConnectionNotFound`` 400 marker are idempotent success. A single 429 is
    retried once after a fixed pause. An otherwise-unrecognised 400 is accepted
    only when the caller attests that both iframe SDKs already tore down their
    sessions for a handle retained by this process. Every other status retains
    the handle.
    """
    url = f"{base}/public/connections/{connection_id}"
    headers = _auth_headers(key)
    status, data = _send("DELETE", url, headers)
    if _delete_succeeded(status, data):
        return True
    if status == 400 and allow_unmarked_closed_400:
        return True
    if status != 429:
        return False
    time.sleep(DELETE_429_RETRY_S)
    status, data = _send("DELETE", url, headers)
    if _delete_succeeded(status, data):
        return True
    return bool(status == 400 and allow_unmarked_closed_400)


def _entry(session_id, avatar="dana"):
    session_state = _state.setdefault(session_id, {})
    return session_state.setdefault(
        avatar, {"connecting": False, "cooldown_until": 0.0, "connection": None}
    )


def _consent_gate(session):
    """Stage 4B: an avatar/vendor session needs rehearsal then avatar consent.

    Demo-state allocation stays on the certified Stage 3 path; once a rehearsal
    seat exists, both scopes are required before any vendor contact.
    """
    if session.get("state") == "demo":
        return None
    for scope in ("rehearsal", "avatar"):
        entry = (session.get("consent") or {}).get(scope) or {}
        if entry.get("granted") is not True:
            return jsonify({"error": "consent_required", "scope": scope}), 403
    return None


def _fail_with_cooldown(session_id, entry):
    entry["cooldown_until"] = time.monotonic() + COOLDOWN_S


@bp.route("/sessions/<session_id>/napster-session", methods=["POST"])
def create_napster_session(session_id):
    session = _get_session(session_id)
    if session is None:
        return jsonify({"error": "not_found"}), 404
    blocked = _consent_gate(session)
    if blocked is not None:
        return blocked
    body = request.get_json(silent=True) or {}
    channel_type = body.get("channel_type", "webrtc")
    if channel_type != "webrtc":
        return jsonify({"error": "unsupported_channel_type"}), 400
    avatar = body.get("avatar", "dana")
    if avatar not in AVATARS:
        return jsonify({"error": "unsupported_avatar"}), 400
    simulate = body.get("simulate_error")
    if simulate not in (None, "") and simulate not in ALLOWED_SIMULATED_ERRORS:
        return jsonify({"error": "unsupported_simulate_error"}), 400

    purpose = body.get("purpose")
    if purpose in (None, ""):
        if _demo_configured():
            return jsonify({"error": "purpose_required"}), 400
        purpose = "practice"
    elif purpose not in PURPOSES:
        return jsonify({"error": "unsupported_purpose"}), 400
    if purpose == "demo" and not _demo_provisioned():
        return jsonify({"error": "demo_unavailable"}), 503

    base, key, agent = _config(avatar, purpose)
    if not key or not agent or not _base_is_acceptable(base):
        return jsonify({"status": "offline", "error": "napster_not_configured"}), 503
    store_key = _store_key(session_id, avatar)

    now = time.monotonic()
    with _state_lock:
        entry = _entry(session_id, avatar)
        if entry["connecting"]:
            return jsonify({"status": "connecting", "error": "connection_in_flight"}), 409
        if entry["connection"] is not None:
            return jsonify({"status": "connected", "error": "already_connected"}), 409
        if now < entry["cooldown_until"]:
            retry_after = math.ceil(entry["cooldown_until"] - now)
            return jsonify({"status": "offline", "error": "cooldown", "retry_after_seconds": retry_after}), 429
        entry["connecting"] = True

    try:
        external_id = "sahai_" + session_id[:12]
        if avatar != "dana":
            external_id = "%s_%s" % (external_id, avatar)
        status, data = _upstream_create(base, key, agent, external_id)
        attempts = 1
        if status in (409, 429):
            time.sleep(RETRY_DELAY_S)
            status, data = _upstream_create(base, key, agent, external_id)
            attempts = 2

        token = data.get("token") if isinstance(data, dict) else None
        connection = data.get("connection") if isinstance(data, dict) else None
        connection_id = connection.get("id") if isinstance(connection, dict) else None
        allocated = status in (200, 201) and bool(token) and bool(connection_id)

        if not allocated:
            with _state_lock:
                _fail_with_cooldown(session_id, _entry(session_id, avatar))
            if status == 429:
                return jsonify({"status": "offline", "error": "vendor_rate_limited", "attempts": attempts}), 429
            return jsonify({"status": "offline", "error": "vendor_unavailable", "attempts": attempts}), 502

        if simulate == "post_allocation_failure":
            rolled_back = _upstream_delete(base, key, connection_id)
            with _state_lock:
                entry = _entry(session_id, avatar)
                _fail_with_cooldown(session_id, entry)
                if not rolled_back:
                    # Keep the handle so a later DELETE can retry the vendor
                    # teardown instead of silently orphaning a live connection.
                    entry["connection"] = {
                        "connection_id": connection_id,
                        "base_url": base,
                        "agent_id": agent,
                        "purpose": purpose,
                    }
            if not rolled_back:
                vendor_store.save(store_key, {
                    "connection_id": connection_id,
                    "base_url": base,
                    "agent_id": agent,
                    "purpose": purpose,
                })
            return jsonify({
                "status": "offline",
                "error": "post_allocation_failure",
                "rolled_back": rolled_back,
                "connection_retained": not rolled_back,
            }), 502

        with _state_lock:
            _entry(session_id, avatar)["connection"] = {
                "connection_id": connection_id,
                "base_url": base,
                "agent_id": agent,
                "purpose": purpose,
            }
        vendor_store.save(store_key, {
            "connection_id": connection_id,
            "base_url": base,
            "agent_id": agent,
            "purpose": purpose,
        })
        return jsonify({
            "token": token,
            "connection_id": connection_id,
            "status": "ready",
            "avatar": avatar,
        }), 200
    finally:
        with _state_lock:
            _entry(session_id, avatar)["connecting"] = False


def _handles(session_id):
    """Return the retained vendor handles for every avatar of a session."""
    handles = []
    with _state_lock:
        for avatar in AVATARS:
            entry = (_state.get(session_id) or {}).get(avatar)
            if entry is not None and entry.get("connection") is not None:
                handles.append(entry["connection"])
    for avatar in AVATARS:
        stored = vendor_store.load(_store_key(session_id, avatar))
        if stored is not None and stored not in handles:
            handles.append(stored)
    return handles


def _has_handle(session_id):
    return bool(_handles(session_id))


def destroy_connection(session_id, allow_unmarked_closed_400=False):
    """Tear down every avatar's retained vendor handle exactly once.

    Returns ``(destroyed, retained)``. Success clears the in-memory handle and
    the persisted copy; failure keeps (or re-saves) the handle for a later retry
    and never raises.
    """
    destroyed = True
    retained = False
    last_delete_at = {}
    for avatar in AVATARS:
        store_key = _store_key(session_id, avatar)
        connection = vendor_store.load(store_key)
        with _state_lock:
            entry = (_state.get(session_id) or {}).get(avatar)
            if entry is not None and entry.get("connection") is not None:
                connection = entry.get("connection")
        if connection is None:
            continue

        purpose = connection.get("purpose") or "practice"
        handle_key = _key_for_purpose(purpose)
        if handle_key:
            previous = last_delete_at.get(handle_key)
            if previous is not None:
                wait = DELETE_PACING_S - (time.monotonic() - previous)
                if wait > 0:
                    time.sleep(wait)
        avatar_destroyed = bool(handle_key) and _upstream_delete(
            connection["base_url"], handle_key, connection["connection_id"],
            allow_unmarked_closed_400=allow_unmarked_closed_400,
        )
        if handle_key:
            # Pace from the completed attempt, including any bounded 429 retry.
            last_delete_at[handle_key] = time.monotonic()
        if not avatar_destroyed:
            vendor_store.save(store_key, connection)
            retained = True
            destroyed = False
            continue

        with _state_lock:
            entry = (_state.get(session_id) or {}).get(avatar)
            if entry is not None:
                entry["connection"] = None
        vendor_store.clear(store_key)
    return destroyed, retained


@bp.route("/sessions/<session_id>/napster-session", methods=["DELETE"])
def delete_napster_session(session_id):
    if _get_session(session_id) is None:
        return jsonify({"error": "not_found"}), 404
    if not _has_handle(session_id):
        return jsonify({"status": "no_active_connection", "session_destroyed": False}), 200

    body = request.get_json(silent=True) or {}
    attested = _cleanup_attested(body)
    destroyed, retained = destroy_connection(
        session_id, allow_unmarked_closed_400=attested
    )
    if not destroyed:
        # Preserve the local handle so a later DELETE can retry deterministically.
        return jsonify({
            "status": "vendor_delete_failed",
            "session_destroyed": False,
            "connection_retained": True,
        }), 502
    return jsonify({"status": "destroyed", "session_destroyed": True}), 200
