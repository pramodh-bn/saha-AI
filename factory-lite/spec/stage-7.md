# Stage 7: Live AI counterpart — Dana responds via Fireworks AI

Stage 7 replaces the scripted `_counterpart_reply` function in the practice engine with a live Fireworks AI call. Dana, the hiring manager counterpart, will give contextually varied responses based on what the user actually says, making every negotiation practice session dynamic and realistic.

## Background

The Stage 5/6 practice engine uses a fully deterministic `_counterpart_reply` function (`app/rehearsal.py:40–48`) that always returns one of three hard-coded strings. The function never reads the user's utterance content — it only checks for two probe keyword sets. Users correctly perceive this as "stock" conversation that never adapts to what they say.

The coach-whisper feature already calls Fireworks AI successfully (`app/coach.py`). Stage 7 applies the same provider to the counterpart response path.

## Product requirements

1. **Live Dana response.** When the user submits an utterance in the practice screen, the backend calls Fireworks AI with Dana's persona and the full conversation history to generate her reply. Dana's response must reflect the content of what the user actually said.

2. **Dana persona.** Dana is a hiring manager conducting a salary negotiation. She has a hard budget ceiling (not disclosed upfront) and flexibility on a sign-on bonus. She is professional, concise, and realistic. Each reply is 1–3 sentences, never a lecture. She asks at most one question per turn.

3. **Conversation history context.** The Fireworks call includes all prior turns (user utterances and Dana replies) as the message history so Dana maintains continuity across turns.

4. **Hidden-need probe preserved.** The existing probe keyword detection (`_is_probe`, `BUDGET_TRIGGERS`, `SIGN_ON_TRIGGERS`) remains in place. When a probe is detected and the hidden need has not yet been revealed, Dana's AI response must include or be supplemented by the existing disclosure text so the structured game mechanic is not lost. (Simplest implementation: inject a system note into the prompt telling Dana to disclose budget/sign-on when the user asks directly.)

5. **Graceful degradation.** If `FIREWORKS_API_KEY` is absent or the API call fails (non-2xx, timeout, malformed response), the backend falls back to the existing scripted reply and returns an additional field `"ai_reply": false` in the response. The UI must not crash or block.

6. **No new credentials or routes.** The same `FIREWORKS_API_KEY` and base URL logic from `coach.py` are reused. No new backend routes. No changes to the frontend except the display of Dana's reply (which already works).

7. **No regression.** All existing Stage 5 and Stage 6 contract tests continue to pass. The practice route signature (`POST /sessions/<id>/practice`, request/response shape) must not change.

8. **Cost bound.** Each Dana reply call: `max_tokens: 120`, `temperature: 0.6`. Model: same as coach (`accounts/fireworks/models/llama-v3p1-8b-instruct`).

## Deliverables

- `app/rehearsal.py` — replace `_counterpart_reply` with a Fireworks AI call; add `"ai_reply": bool` field to the practice response.
- No other files changed.
- Branch `lite/<role>/LITE-S7-DANA-AI-01`, PR targeting `dev-v3`.
- Contract tests: `factory-lite/tests/test_stage7_contract.py`.
- Base SHA for contract branch: current `dev-v3` HEAD at assignment time.

## Contract must include at least

- Dana's reply varies between two distinct utterances (not identical to a fixed string).
- `ai_reply: true` when API key present and call succeeds.
- `ai_reply: false` and a valid scripted fallback when API key absent.
- Practice route still returns 200 and correct shape (no regression).
- Stage 5 and Stage 6 cumulative guard still exits 0 on the same tree.
