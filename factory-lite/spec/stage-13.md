# Stage 13: UX polish — Enter key submits practice message

Stage 13 adds two small quality-of-life improvements to `app/ui.py` with no backend changes.

## Requirement 1: Enter key submits in practice chat

Currently the practice input requires the user to click the "Send →" button. Pressing Enter in the `#practice-input` text field should fire the same send action.

Add a `keydown` listener on `#practice-input`:

```javascript
$("practice-input").addEventListener("keydown", function (e) {
  if (e.key === "Enter" && !e.shiftKey && !e.ctrlKey && !e.metaKey) {
    e.preventDefault();
    $("send-utterance").click();
  }
});
```

This matches the UX expectation of any chat-style input: Enter sends, Shift+Enter would be a soft line break (though the input is single-line so Shift+Enter has no visible effect and is excluded to avoid confusion).

The `$("send-utterance").click()` call reuses the existing click handler exactly, including the whisper/coach flow.

## Contract must include at least

1. `app/ui.py` source contains a `keydown` listener on `practice-input` or `send-utterance` or the equivalent (`addEventListener("keydown"` near `practice-input`).
2. The `keydown` handler checks `e.key === "Enter"` (or `event.key === "Enter"`).
3. Stage 5, 6, 7, 8, 11, 12 cumulative guard passes (skip if port 8000 in use).

## Deliverables

- `app/ui.py` only.
- Branch `lite/<role>/LITE-S13-ENTER-KEY-01`, PR targeting `dev-v3`.
- Contract tests: `factory-lite/tests/test_stage13_contract.py`.
- Base SHA: current `dev-v3` HEAD at assignment time.
