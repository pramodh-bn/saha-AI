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
Next: Restart app with credentials to test Stage 8 live. Verifier mandate updated to produce Playwright screenshot gallery after each UI review.
