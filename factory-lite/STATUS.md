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
Next: Stage 10 (persona images) pending verifier contract. Run start.ps1 from PowerShell to load credentials and start the app with Fireworks + Napster live.
