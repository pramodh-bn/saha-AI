# Stage 6: Speaking demo — avatars narrate scripted dialogue

Stage 6 extends the Stage 5 two-avatar practice app so that the demo screen (Screen 1 / "Watch the demo") narrates each scripted line aloud as it appears, using both avatar columns as visual anchors. No new server credentials or backend routes are required.

## Background

The Stage 5 demo renders four scripted lines in a transcript panel one-by-one with an 1800 ms interval. Alex and Dana are shown as placeholder gradient frames with initials. Neither speaks. Users who arrive at the demo screen see text appearing but hear nothing. This stage adds audio narration to the demo without changing the demo script, the transcript rendering logic, or the backend.

## Product requirements

1. **Narrated lines.** Each DEMO_SCRIPT line is spoken aloud by the browser when it appears. Alex's lines use one voice or pitch; Dana's use another, distinguishable at a glance without looking at the screen.

2. **Browser-native TTS.** Use `window.speechSynthesis` (Web Speech API). No new server routes, no new credentials, no paid provider. The feature degrades silently when the API is unavailable (e.g. some headless browsers).

3. **Interrupt-safe.** Navigating away from the demo screen (back button, take-my-seat) cancels any in-progress or queued utterance immediately via `speechSynthesis.cancel()`.

4. **Opt-in only.** A "Speak aloud" toggle button (testid: `demo-speak-toggle`) appears in the demo screen header area. Speaking is off by default and activates only after the user clicks it. The toggle shows current state ("Speak off" / "Speak on"). This preserves the existing silent behaviour for users in environments where speaking would be disruptive.

5. **No regression.** All 14 Stage 5 contract tests continue to pass. The speaking feature must not alter any existing testid, layout, or API behaviour. Tests that check the demo path must still work in the default (speak-off) state.

6. **Testable.** The contract must include at least:
   - Toggle present and hidden=false in demo screen (testid: `demo-speak-toggle`)
   - speechSynthesis.speak called per demo line when toggle is on (mockable via page.evaluate injection)
   - speechSynthesis.cancel called when leaving demo screen
   - Stage 5 contract tests still exit 0 on the same tree (cumulative guard)

## Deliverable

`app/ui.py` only. No backend changes. Branch `lite/<role>/LITE-S6-BUILD-01`, PR targeting `dev-v3`.

Contract tests: `factory-lite/tests/test_stage6_contract.py`. Base SHA for contract branch: current `dev-v3` HEAD at assignment time.
