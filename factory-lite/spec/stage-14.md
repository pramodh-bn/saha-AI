# Stage 14: Mute demo avatar iframes — avatars speak but cannot hear

The two Napster avatar iframes on the demo screen are fully puppeted: all speech
is delivered via `sendCommand({type:"send_message", role:"system", …})`. The
mic permission is still required by the SDK (the session does not start without it),
but the avatars must not listen to or respond to the user's voice during the demo.

## Background

The Napster Web SDK's `init()` requires microphone access unconditionally before
calling `getToken`. Once a session is live, `instance.muteMic()` disables the local
audio track (`track.enabled = false`), preventing the agent from hearing the user.
This is the minimal fix recommended by the Napster Specialist for demo iframes that
are speak-only.

## Requirement

In `AVATAR_FRAME_PAGE` (the HTML served by `GET /avatar-frame`), call
`avatar.muteMic()` in two places:

1. Immediately after `SDK.init()` resolves (the `avatar = await SDK.init(…)` line
   in the `connect()` function).
2. Inside `onAvatarReady(true)` to re-assert mute when the avatar video feed connects.

Both calls go inside the `AVATAR_FRAME_PAGE` template in `app/ui.py`. No change to
the main practice-screen avatar (`#napster-avatar`) — that session is used for
typed practice and must remain unmuted.

```javascript
// In connect(), after SDK.init():
avatar = await SDK.init(getAvatarToken, { … });
if (typeof avatar.muteMic === "function") avatar.muteMic();   // speak-only

// In onAvatarReady callback:
onAvatarReady: function (isReady) {
  if (isReady === true) {
    if (typeof avatar.muteMic === "function") avatar.muteMic();  // re-assert
    hideFallback();
    reportReady();
  }
},
```

## Contract must include at least

1. `AVATAR_FRAME_PAGE` (the string in `app/ui.py`) contains `muteMic`.
2. `muteMic` appears in the same script block as `SDK.init` (or `avatar.muteMic`
   is called inside the `connect` function scope).
3. The main practice-screen `avatarInstance` wiring does NOT contain `muteMic`
   (the practice avatar stays unmuted — search the non-iframe JS portion of
   `app/ui.py`).
4. Stage 5, 6, 7, 8, 11, 12, 13 cumulative guard passes (skip if port 8000 in use).

## Deliverables

- `app/ui.py` only.
- Branch `lite/<role>/LITE-S14-MUTE-DEMO-01`, PR targeting `dev-v3`.
- Contract tests: `factory-lite/tests/test_stage14_contract.py`.
- Base SHA: current `dev-v3` HEAD at assignment time.
