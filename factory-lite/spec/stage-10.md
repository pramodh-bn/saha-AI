# Stage 10: Persona images for Alex and Dana in demo and practice screens

Stage 10 replaces the placeholder letter-initials ("A" / "D") in the demo-screen avatar frames with the actual persona portrait photos provided by the product owner. The photos are embedded as base64 data-URI `<img>` elements so no new server routes or static-file directories are required. No backend changes.

## Background

The demo screen shows two avatar columns (Alex on the left, Dana on the right). Each column's `.avatar-frame` currently renders a `<span class="avatar-initials">` letter. The product owner has provided two portrait photographs:

| Persona | Jam artifact SHA | Description |
|---------|-----------------|-------------|
| Alex (candidate) | `a5b36d7248a2f644d55bef51cd6518ea7c1a2f4e222da74c03ce30e1d6c40c55` | Young man in leather jacket |
| Dana (hiring manager) | `6e6b85fc76d8b5457603b2d64397a86be263ece8fc44cb76aab7a822e454ce42` | Woman smiling, curly blonde hair |

Local paths (read-only; builder must embed them):
- Alex: `C:\Users\User\AppData\Local\jam\cfg\artifacts\a5b36d7248a2f644d55bef51cd6518ea7c1a2f4e222da74c03ce30e1d6c40c55\Screenshot-2026-11-28-202132.png`
- Dana: `C:\Users\User\AppData\Local\jam\cfg\artifacts\6e6b85fc76d8b5457603b2d64397a86be263ece8fc44cb76aab7a822e454ce42\Screenshot-2026-11-28-202114.png`

## Product requirements

### 1. Demo screen — Alex persona image

Replace the `<span class="avatar-initials">A</span>` in Alex's `.avatar-frame` on the demo screen with an `<img>` element carrying the Alex portrait:

```html
<img
  data-testid="alex-persona"
  src="data:image/png;base64,<ALEX_BASE64>"
  alt="Alex — Candidate"
  style="width:100%;height:100%;object-fit:cover;border-radius:inherit"
/>
```

The `<span class="avatar-initials">A</span>` is removed; the `<span class="avatar-live">` live badge is kept.

### 2. Demo screen — Dana persona image

Replace the `<span class="avatar-initials" style="color:...">D</span>` in Dana's `.avatar-frame` on the demo screen with an `<img>` element carrying the Dana portrait:

```html
<img
  data-testid="dana-persona"
  src="data:image/png;base64,<DANA_BASE64>"
  alt="Dana — Hiring Manager"
  style="width:100%;height:100%;object-fit:cover;border-radius:inherit"
/>
```

### 3. Practice screen — Dana persona image (optional, nice-to-have)

If the practice screen's `.practice-avatar` placeholder (the `<div class="avatar-frame">` shown before Napster connects) currently shows initials or an empty frame, replace it with the same Dana portrait. When Napster connects, the live avatar takes over as before. This change is additive; the Napster avatar slot behaviour is not altered.

### 4. Demo conversation — no regression

The existing canned `DEMO_SCRIPT` demo flow, the `DEMO_TURNS` constant, and the `avatarSendCommand` wiring from Stage 8 are all unchanged. Stage 6 browser contract tests assert the exact text content of `DEMO_SCRIPT` in `#demo-transcript`; that must continue to pass.

### 5. No regression — cumulative

Stage 5, 6, 7, and 8 contract tests all continue to pass on the same tree.

## Deliverables

- `app/ui.py` only — no backend changes, no new files.
- Builder reads the two PNG files at the local artifact paths above, encodes them as base64, and inlines the data URIs into the HTML template inside `ui.py`.
- Branch `lite/<role>/LITE-S10-PERSONA-01`, PR targeting `dev-v3`.
- Contract tests: `factory-lite/tests/test_stage10_contract.py`.
- Base SHA for contract branch: current `dev-v3` HEAD at assignment time (`dd8f9cb`).

## Contract must include at least

- `app/ui.py` source contains the string `data-testid="alex-persona"`.
- `app/ui.py` source contains the string `data-testid="dana-persona"`.
- `app/ui.py` source contains the string `data:image/png;base64,` (proving real base64 embedding, not a URL placeholder).
- The Alex base64 blob begins with `iVBORw0KGgo` (PNG magic, confirming the right file was read).
- The Dana base64 blob begins with `iVBORw0KGgo` (PNG magic).
- `<span class="avatar-initials">A</span>` does NOT appear in `app/ui.py` (removed from demo Alex column).
- Stage 5, 6, 7, and 8 contract modules still exit 0 on the same tree.

## Implementation notes

The builder must read the PNG files and produce the base64 string in Python before writing `ui.py`:

```python
import base64
with open(r"C:\Users\User\AppData\Local\jam\cfg\artifacts\a5b36d7...png", "rb") as f:
    ALEX_B64 = base64.b64encode(f.read()).decode()
with open(r"C:\Users\User\AppData\Local\jam\cfg\artifacts\6e6b85f...png", "rb") as f:
    DANA_B64 = base64.b64encode(f.read()).decode()
```

The base64 strings are then injected directly into the HTML string in `ui.py`. The images are ~72 KB and ~86 KB as base64 — acceptable for a development/demo app.

The `avatar-frame` CSS sets `aspect-ratio:.88/1` and `overflow:hidden`, so `object-fit:cover` on the `<img>` will crop to a portrait aspect ratio automatically.
