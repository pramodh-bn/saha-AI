# Status
Stage: 8
Cycle: 1 (shipped 2026-11-29)
Task: LITE-S8-AVATAR-SPEECH-01
Owner: lead-3
Coordinator: lead-3
State: S8_SHIPPED
Base SHA: 3adf000 (dev-v3 head before Stage 8 work)
Evidence: Stage 8 avatar speech + demo conversation shipped 2026-11-29. Spec PR #112 (lead-3, factory-lite/spec/stage-8.md). Contract PR #113 (sah-stage8-verifier, LITE-S8-CONTRACT-01, 16 tests, 13 deliberately red on base). Build PR #114 (sah-builder-s8, LITE-S8-AVATAR-SPEECH-01, app/ui.py only: avatarSendCommand helper, sendCommand wired to Dana avatar in practice, 6-turn DEMO_TURNS loop, skip-demo button, save-evidence-snap button). 16/16 static tests passed. dev-v3 HEAD: fec0cd8.
Stage 7 evidence (archived): Live AI Dana replies shipped 2026-11-29. PRs #108/#109/#110. 8/8 tests. dev-v3 HEAD was df6a513.
Stage 6 evidence (archived): Speaking demo shipped 2026-11-28. PRs #98/#100/#102. 9/10 tests. dev-v3 HEAD was 61d5b63.
Stage 5 evidence (archived): On 2026-11-28 Stage 5 two-avatar negotiation practice app was independently certified. PRs #93/#94/#95. 14/14 tests exit 0.
Note (2026-11-28): PR #97 merged by Lead directly — protocol deviation, flagged.
Post-S8 fixes shipped 2026-11-29:
- PR #116: camera stage height 163px→220px (less-cropped webcam view). dev-v3 dd8f9cb.
- PR #117: Stage 10 spec (persona portrait images for Alex/Dana). Verifier dispatched LITE-S10-CONTRACT-01.
- PR #118: P0 fix — avatarSendCommand trigger_response:true→false (avatar was generating extra LLM turn after committed text, causing transcript/audio divergence). dev-v3 f2affdf.
- PR #119: Stage 8 contract test corrected to match P0 ruling (trigger_response:false). dev-v3 HEAD 37381c8.
- PR #121: Stage 11 spec (two live Napster avatars — Alex and Dana speak to each other in demo, two-iframe architecture). dev-v3 base: 6efed01.
- PR #122: Stage 11 contract tests (LITE-S11-CONTRACT-01, 18 tests, 15 deliberately red on base). Builder dispatched.
- PR #123: Stage 11 build SHIPPED (LITE-S11-BUILD-01). /avatar-frame route added, demo screen iframes for Alex + Dana, postMessage wiring. 17/18 tests pass (1 skip: cumulative guard when port 8000 occupied). dev-v3 HEAD: 2dcbc2b.
Stage 11 shipped 2026-11-29. Demo screen now has two live Napster avatar iframes — Alex on the left (NAPSTER_ALEX_AGENT_ID), Dana on the right (NAPSTER_AGENT_ID). Both speak their demo lines via postMessage/sendCommand. No stock phrases; dynamic conversation via LLM personas.
P1 fix shipped 2026-11-29 (Stage 12):
- PR #125: Stage 12 contract tests (LITE-S12-DEMO-FIX-01, 7 deliberately-red on base fe3b2e5, 8 tests total). dev-v3 HEAD: fe3b2e5.
- PR #126: Stage 12 build SHIPPED (LITE-S12-BUILD-01). DANA_DEMO_REPLIES array added alongside DEMO_TURNS; demo loop /practice call replaced with DANA_DEMO_REPLIES[i] directly. Dana now speaks all 6 paired replies in the demo. 8/8 tests passed (1 skip: cumulative port guard). dev-v3 HEAD: 7dafb42.
Post-Stage-12 pipeline (2026-11-29):
- PR #128: Stage 10 spec (rebased, merged). PR #117 closed (merge conflict in original).
- PR #129: Stage 13 spec (Enter key submit for practice chat). Verifier dispatched LITE-S13-ENTER-KEY-01.
- PR #130: Stage 14 spec (muteMic on demo iframes — avatars speak, can't hear user). Verifier dispatched LITE-S14-MUTE-DEMO-01.
- PR #131: Stage 10 contract tests (LITE-S10-CONTRACT-01, 7 deliberately-red on base). dev-v3 HEAD: 2e8ac8b.
  Known regression: Stage 6 contract now fails (old DEMO_SCRIPT text, post Stage-11/12 demo changes). Stage 10 contract guard explicitly skips Stage 6 pending LITE-S6-REBASELINE-01.
  Builder dispatched LITE-S10-BUILD-01.
- PR #132: Stage 10 build SHIPPED (LITE-S10-BUILD-01). Alex and Dana portraits embedded in AVATAR_FRAME_PAGE as base64 data-URIs. 8/8 tests passed. dev-v3 HEAD: 623a00d.
- PR #133: Stage 13 contract tests MERGED (LITE-S13-ENTER-KEY-01, sah-stage4a-verifier). 5 Stage 13 assertions deliberately red on base 5a67168; Stage 5 full + Stage 7/8/11/12 guards pass; Stage 6 guard skipped (pre-existing DEMO_SCRIPT regression). dev-v3 HEAD: 1c8084c.
- PR #134: Stage 13 build SHIPPED (LITE-S13-BUILD-01). keydown listener on #practice-input — Enter submits; Shift/Ctrl/Meta+Enter excluded. 7 passed, 4 skipped. dev-v3 HEAD: bc362d8.
Stage 13 shipped 2026-11-29. Enter key now submits in the practice chat.
- PR #135: Stage 14 contract tests MERGED (LITE-S14-MUTE-DEMO-01, sah-stage4a-verifier). 4/6 Stage 14 mute assertions deliberately red; 2 Stage 14 passes are intentional safeguards. Stage 5 full + Stage 7/8/11/12 guards pass; Stage 6 guard skipped; Stage 13 guard conditional (now active). dev-v3 HEAD: bc205f8.
- PR #136: Stage 14 build SHIPPED (LITE-S14-BUILD-01). muteMic() added in AVATAR_FRAME_PAGE at two sites: after SDK.init() resolves + re-asserted in onAvatarReady. Practice-screen avatarInstance untouched. 12 passed, 1 skipped. dev-v3 HEAD: 6b66ac5.
Stage 14 shipped 2026-11-29. Demo avatar iframes now speak-only — mic muted after SDK init, cannot hear user.
Stages 13–15 shipped 2026-11-29/30. See individual entries above.
P0 patches shipped 2026-11-30:
- PR #140: Staggered Napster iframe init (dana delays 4 s) + beforeunload disconnect on demo iframes and practice avatar. Prevents concurrent getToken() vendor_rate_limited / cooldown errors and ghost-session already_connected errors on reload. dev-v3 HEAD: merged.
- PR #141 (pending): Add autoplay permission to demo iframes (LITE-S16b-AUTOPLAY-01). Browser autoplay policy blocks SDK's separate <audio autoplay> element in iframes lacking allow="autoplay". muted <video> (live face) autoplays fine; unmuted audio rejected → silence. Fix: add autoplay to both demo iframes. muteMic() calls preserved (input-only, confirmed by Napster Specialist from SDK source).
Pending (housekeeping, not user-visible): LITE-S6-REBASELINE-01 — Stage 6 contract tests reference old DEMO_SCRIPT text removed by Stage 11/12.
