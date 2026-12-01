# Saha AI

**AI-powered salary negotiation rehearsal with live Napster Companion video avatars and server-side Fireworks AI coaching.**

Most candidates leave money on the table in salary negotiations not because they do not know what they want, but because they have never practiced saying it out loud under pressure. **Saha AI** is a private, synthetic negotiation rehearsal space where you watch a body double navigate a job-offer conversation, step into their seat to practice against a live hiring manager, and leave with concrete coaching and scripts for your next attempt.

For the concise 500-word contest overview, see [project_writeup.md](project_writeup.md).

---

## The Four-Agent Experience

Saha AI coordinates four specialized AI roles across demo and practice so every part of the rehearsal has a clear boundary:

| Agent | Role | Platform & Mode | Behavior |
|---|---|---|---|
| **Demo Alex** | Candidate body double | Napster Companion API — Puppeteer (`demo` credentials) | Speaks six scripted candidate lines in an isolated iframe (`muteMic()` enforced) to model anchoring, discovery, and trade-offs. |
| **Demo Dana** | Hiring manager (demo) | Napster Companion API — Puppeteer (`demo` credentials) | Delivers six paired hiring-manager replies in a second isolated iframe, serialized turn-by-turn with Demo Alex. |
| **Practice Dana** | Hiring manager (live practice) | Napster Companion API — Conversation (`practice` credentials) | Connects on explicit user opt-in (**Connect Dana**) for live voice/video and typed rehearsal over WebRTC; falls back to Fireworks AI or a deterministic stand-in in text-only mode. |
| **Coach** | Negotiation coach & debrief | Fireworks AI (server-side) | Watches the practice session to deliver pre-send/live whisper nudges, post-exchange coaching tips, a coach summary, and a structured end-of-session debrief, with deterministic offline fallbacks. |

Demo and practice Napster credentials are strictly purpose-isolated (`purpose: "demo"` vs. `purpose: "practice"`) and never cross.

---

## Demo-to-Practice Flow

1. **Lobby** — Introduces Alex (your synthetic body double) and Dana (the synthetic hiring manager). No live avatar connects on page load; the mode banner honestly states the offline deterministic stand-in baseline.
2. **Watch the Demo** — Opens two isolated `/avatar-frame` iframes (`Alex` and `Dana`) alongside a live transcript panel:
   - When all demo Napster credentials are configured, both avatars connect in speak-only Puppeteer mode (`muteMic()`), and the parent orchestrates serialized `talk` commands (`split: false`) across six paired exchanges. Each transcript line reveals on matching `started`, waits for `ended`, and pauses 650 ms before the next speaker.
   - When demo Napster credentials are not configured, the demo runs using browser `SpeechSynthesis` narration with a toggle (`Narration on` / `Narration off`) and explicit retry, continue, or skip controls if speech is paused or unsupported.
3. **Take Alex's Seat** — Cancels any active demo line, disconnects both demo iframe SDKs, awaits client teardown confirmation, and issues one attested server-side `DELETE /api/rehearsal/sessions/{id}/napster-session` before advancing the session to practice. If teardown fails, practice does not start and the user can retry cleanup.
4. **Practice (3-Column Workspace)** — Places **Dana** (employer) on the left, **You** (optional local webcam, microphone check, text input, and live transcript) in the center, and one gold private-suggestion column titled **Words you could say (Dana hasn't heard these)** on the right:
   - **Live avatar opt-in:** Clicking **Connect Dana** records explicit `rehearsal` and `avatar` consent, allocates a single Practice Dana WebRTC session with a single-attempt in-flight guard, and transitions cleanly between `Connecting Dana…`, `Dana connected`, and `Dana is not connected` with **Try again** on failure.
   - **Live voice & typed transcript:** When Practice Dana is connected, spoken utterances and typed `send_message` turns are reconciled from finalized SDK `message_received` events and recorded idempotently via `POST /api/rehearsal/sessions/{id}/transcript-record` without duplicating turns or exposing raw provider frames.
   - **Text-only practice:** Without a live avatar connection, typed utterances go to `POST /api/rehearsal/sessions/{id}/practice`, where Fireworks AI (or the deterministic fallback) generates Dana's reply while tracking discovery of Dana's hidden budget and sign-on constraint.
5. **Debrief, Evidence Feedback, and Retry** —
   - After six turns in text practice, **Alex's Debrief** (`GET /api/rehearsal/sessions/{id}/debrief`) automatically presents a structured summary, two strengths, two areas to improve, and 2–3 exact scripts to try next time, plus a **Practice again** button to reset the attempt.
   - Clicking **End practice** (or sending an empty message) opens **Evidence Feedback** (`POST /api/rehearsal/sessions/{id}/feedback`), showing an evidence score tied to exact utterances, followed by **Coach Summary** (`GET /api/rehearsal/sessions/{id}/coach-summary`) and a **Retry** button (`POST /api/rehearsal/sessions/{id}/retry`) that restores the immutable practice pivot.
6. **End & Delete Session** — Pressing **End & delete session** calls `DELETE /api/rehearsal/sessions/{id}`, stops local camera streams, tears down any retained vendor connections, removes local session data, and renders a redacted cleanup confirmation.

---

## Architecture

Saha AI is a self-contained Python 3.12 + Flask application (`app/main.py`) with a vanilla HTML/CSS/JS frontend; long-lived API keys stay strictly server-side.

```text
Browser (Single-Page UI at "/")
  ├── Demo Screen: two isolated same-origin iframes (/avatar-frame?agent=alex|dana)
  │     └── Vendored Napster Web SDK 2.0.0 (SHA-256 verified, 1 widget per window)
  │           <-- postMessage talk/cancel/disconnect -->
  ├── Practice Screen: Practice Dana inline SDK mount + optional local webcam
  └── Fetch JSON API (/api/rehearsal/*, /api/personas/profiles)
            │
            ▼
Flask Backend (app/main.py)
  ├── ui.py          Single-page UI + /avatar-frame iframe harness
  ├── rehearsal.py   Session state machine, hidden-need gating, /practice,
  │                  /transcript-record, /coach-hint, /debrief, /feedback, /retry
  ├── coach.py       Server-side Fireworks coach (/coach-whisper, /coach-summary)
  ├── napster.py     Purpose-scoped WebRTC session create/delete, cooldown,
  │                  delete pacing (2.1s), bounded 429 retry, attested cleanup
  ├── vendor_store.py Retained vendor handle persistence (ids/URLs only, no keys)
  ├── consent.py     Six-scope sah.consent.v1 gating + DELETE /sessions/{id}
  └── core.py, persona.py, policy.py
                     Strict sah.persona.v1 compiler, allowlisted projections,
                     server-authoritative sah.turn.v1, E-01..E-08 policy refusals,
                     append-only sah.evidence.v1 log, and sah.fidelity.v1 report
            │                                   │
            ▼ (X-Api-Key, server-side only)     ▼ (Bearer key, server-side only)
  Napster Companion API                   Fireworks AI Chat Completions
  POST /public/agents/{id}/connections    POST /inference/v1/chat/completions
  DELETE /public/connections/{id}
```

### Napster Companion API vs. Fireworks AI Roles

| Capability | Napster Companion API | Fireworks AI | Local Saha AI Backend |
|---|---|---|---|
| **Two-avatar scripted demo** | Live WebRTC video/voice for Demo Alex & Demo Dana via Puppeteer `talk` commands (`split: false`) | — | Two-iframe isolation, serialized turn timing, browser `SpeechSynthesis` fallback, attested teardown |
| **Live practice counterpart** | Practice Dana real-time WebRTC Conversation avatar (voice, video, and typed input) | Text-mode Dana replies when live avatar is not connected | Session state, hidden-need probe tracking, idempotent `/transcript-record`, deterministic fallback |
| **Real-time coaching & debrief** | — | Coach whispers (`/coach-whisper`), post-exchange hints (`/coach-hint`), structured 6-turn debrief (`/debrief`) | Reasoning-content stripping, truncation guard, deterministic local hint & debrief fallbacks |
| **Safety, consent & evidence** | Platform-level moderation; WebRTC token issuance | — | Six-scope consent gates, synthetic persona compiler, A2 authority refusals, append-only evidence log, cleanup receipts |

### Vendored Web SDK Provenance

Saha AI serves an unmodified copy of `@touchcastllc/napster-companion-api@2.0.0` same-origin from `/vendor/napster-companion-api/2.0.0/bundle.js` only after explicit user opt-in, verifying its SHA-256 digest in the browser before execution. See [app/vendor/napster-companion-api/2.0.0/PROVENANCE.md](app/vendor/napster-companion-api/2.0.0/PROVENANCE.md).

---

## Run

### Prerequisites

- **Python 3.12**
- **Flask 3.0.0** (pinned in [app/requirements.txt](app/requirements.txt) and [app/requirements.lock](app/requirements.lock))
- Optional for browser end-to-end tests: **Playwright** with **Chromium**

### Local Quick Start (Offline Default — No Credentials Required)

```bash
python -m pip install -r app/requirements.txt
python app/main.py
```

Then open:

- Application UI: <http://localhost:8000/>
- Health endpoint: <http://localhost:8000/health> (returns `{"status": "ok", "version": "<git-sha>"}`)

See [app/RUN.md](app/RUN.md) for the canonical startup contract.

### Docker (Non-Root Container)

```bash
docker build -t saha-ai -f app/Dockerfile app
docker run --rm -p 8000:8000 saha-ai
```

To enable live Napster avatars or Fireworks coaching in Docker, pass the desired environment variable names via `-e` or `--env-file` at runtime (never bake credentials into images or committed files).

---

## Environment Variables

Long-lived Napster and Fireworks API keys are read server-side at request time and never reach the browser or logs; only bounded, short-lived WebRTC session tokens and non-secret connection metadata needed by the Napster Web SDK are returned to the client, and they are never logged or persisted. **No credentials are required to run the offline mode.**

| Variable Name | Scope | Required For | Purpose |
|---|---|---|---|
| `NAPSTER_DEMO_API_KEY` | Demo | Live Puppeteer demo | Server-side Napster API key for the isolated demo agent set. |
| `NAPSTER_DEMO_ALEX_AGENT_ID` | Demo | Live Puppeteer demo | Napster agent ID for **Demo Alex**. |
| `NAPSTER_DEMO_DANA_AGENT_ID` | Demo | Live Puppeteer demo | Napster agent ID for **Demo Dana**. |
| `NAPSTER_API_KEY` | Practice | Live Practice Dana | Server-side Napster API key for practice WebRTC allocation. |
| `NAPSTER_AGENT_ID` | Practice | Live Practice Dana | Napster agent ID for **Practice Dana**. |
| `NAPSTER_ALEX_AGENT_ID` | Practice (optional) | Legacy/fallback Alex slot | Optional Napster agent ID for Alex when demo credentials are not provisioned. |
| `NAPSTER_BASE_URL` | Napster (optional) | Custom origin / test fake | Overrides the Napster API origin (defaults to `https://companion-api.napster.com`; loopback HTTP allowed for local test fakes). |
| `FIREWORKS_API_KEY` | Coach & Text Practice | Live Fireworks AI | Server-side Fireworks API key for Coach whispers, hints, debrief, and text-mode Dana replies. |
| `FIREWORKS_MODEL` | Coach & Text Practice (optional) | Model selection | Overrides the Fireworks model ID (defaults to `accounts/fireworks/models/deepseek-v4p1-flash-1017`). |
| `FIREWORKS_BASE_URL` | Coach & Text Practice (optional) | Custom origin / test fake | Overrides the Fireworks API origin (defaults to `https://api.fireworks.ai`; loopback HTTP allowed for local test fakes). |
| `BUILD_SHA` | Operational (optional) | Health metadata | Explicit version SHA returned by `GET /health` when `.git` is absent. |
| `SAH_STATE_DIR` | Operational (optional) | Restart teardown recovery | Directory for persisting minimal retained Napster connection handles (`connection_id`, `base_url`, `agent_id` only) across restarts. |
| `SAH_TURN_TEST_DELAY_MS` | Testing (optional) | Concurrency contract tests | Artificial millisecond delay on `POST /api/rehearsal/sessions/{id}/turns` for single-flight conflict testing. |

> **Credential isolation rule:** Live demo Puppeteer voices activate only when all three `NAPSTER_DEMO_*` variables are set. Whenever any `NAPSTER_DEMO_*` variable is present, `POST /api/rehearsal/sessions/{id}/napster-session` requires an explicit `purpose` (`"demo"` or `"practice"`) so demo and practice credentials never mix.

---

## Privacy, Consent, and Safety

- **Synthetic identity and honest disclosure:** All rehearsal personas are explicitly synthetic stand-ins. The Stage 4A persona compiler (`app/persona.py`) validates `sah.persona.v1` profiles against a strict allowlist, seals them with a canonical SHA-256 hash, rejects real-person references, public figures, voice/face biometric clones, and prompt-injection patterns with typed `P-xx` codes (echoing zero submitted content).
- **Bounded A2 authority:** Policy enforcement (`app/policy.py`, rules `E-01`–`E-08`) refuses requests to sign, pay, make external commitments, contact third parties, join real meetings, impersonate real people/public figures, clone biometrics, or reveal internal instructions/hidden state before a turn commits.
- **Granular consent (`sah.consent.v1`):** Every session tracks six separate scopes (`rehearsal`, `avatar`, `mic`, `transcript_save`, `research`, and `subject_consent`, which is marked non-applicable for synthetic-only sessions), all denied by default. Ungranted operations return a typed `403`, and withdrawing a scope takes effect immediately (tearing down active vendor connections, deleting saved transcripts, or ending the session).
- **Data retention and deletion:** By default, sessions live only in process memory and store nothing durable. Opt-in saved transcripts (`transcript_save`) carry a 24-hour retention policy, and opt-in `research` export is de-identified and aggregate only. `DELETE /api/rehearsal/sessions/{id}` removes local session data, tears down active vendor handles, and returns a redacted `sah.cleanup.v1` receipt bound only by a SHA-256 `session_hash`.
- **Zero secret or utterance logging:** Long-lived API keys, raw provider error payloads, and user utterances are never written to application logs or returned to the browser; bounded, short-lived Napster WebRTC session tokens needed by the SDK are never logged or persisted. Coach diagnostics log bounded metadata counts only.
- **Optional media permissions:** Camera and microphone access are never required to practice; denying either leaves text practice fully usable.

---

## Real vs. Mock and Tests

The application code, UI state machine, consent gates, vendor lifecycle adapter, Fireworks coach client, persona compiler, policy engine, append-only `sah.evidence.v1` log, fidelity report (`sah.fidelity.v1`), and cleanup receipts are real application behavior. In the automated test suite and default offline mode, external Napster and Fireworks services are exercised against deterministic stand-ins and local loopback fake servers so tests run with zero credentials and zero paid API calls. See [docs/REAL_MOCK_MATRIX.md](docs/REAL_MOCK_MATRIX.md) for the Stage 4C component-level breakdown.

### Running the Offline Test Suite

```bash
# Windows (Python 3.12 launcher)
py -3.12 -m unittest discover -s factory-lite/tests -p "test_*.py" -v

# macOS / Linux
python3 -m unittest discover -s factory-lite/tests -p "test_*.py" -v
```

The repository includes **58 test modules** covering startup and non-root Docker packaging, secret scanning, the Stage 2 rehearsal engine, Stage 3 Napster adapter contract and SDK provenance, Stage 4A persona compiler/projections/turns/authority/evidence/fidelity, Stage 4B consent/vendor lifecycle/deletion, Stage 4C responsive browser journeys and packaging, and Stages 5–16 features (two-avatar demo iframes, embedded persona portraits, Enter-key submission, demo mic muting, Fireworks coach/debrief hardening, browser narration fallback, Puppeteer serialization with `split: false`, paced/attested connection teardown, live practice transcript reconciliation, and practice connection-state UX). Browser-based tests require Playwright and Chromium; all tests run offline without making live vendor calls.

---

## Limitations, Fallbacks, and Current Release Behavior

- **Demo fallback without `NAPSTER_DEMO_*`:** If the demo credential set is incomplete or absent, the demo frames display embedded synthetic portraits and fall back to browser `SpeechSynthesis` narration (with explicit retry/continue/skip recovery if narration is paused, unsupported, or interrupted).
- **Practice fallback without `NAPSTER_API_KEY` / `NAPSTER_AGENT_ID`:** Clicking **Connect Dana** honestly reports `Dana is not connected` (`offline fallback`) and never fabricates a live connection. Text practice remains immediately available.
- **Coach and text-reply fallback without `FIREWORKS_API_KEY`:** If Fireworks is unconfigured, unreachable, or returns empty/truncated output (`finish_reason == "length"` or reasoning-only content), `POST /coach-whisper` returns typed `503`/`502` or local fallback hints, `GET /coach-hint` and `GET /debrief` fall back to deterministic offline coaching tips and structured debrief content, and `POST /practice` falls back to the deterministic hiring-manager stand-in.
- **Demo-to-practice teardown bounds:** Because Napster enforces per-organization concurrency and rate limits, teardown between demo and practice paces sequential deletes (`2.1s`), retries a single `429`, recognizes exact `ConnectionNotFound` responses, and accepts an unmarked `400` only when the browser attests `client_destroyed: true`. Failed vendor deletes retain the handle locally for retry instead of silently orphaning a live session.
- **Session persistence:** Rehearsal sessions are held in single-process memory (not a shared database); restarting the server clears active sessions, while optional `SAH_STATE_DIR` retains only vendor teardown handles.
- **Automated verification boundary:** Automated CI/local test runs validate offline contracts against loopback fakes; live WebRTC video/audio quality and live LLM latency depend on runtime Napster and Fireworks credentials, network conditions, and browser autoplay/WebRTC permissions.
