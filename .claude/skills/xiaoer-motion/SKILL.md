---
name: xiaoer-motion
description: Motion and polish rules for the XiaoEr AI Reel Studio React UI (frontend/src). Use when adding or changing any transition, animation, loading state, press feedback, popover, toast, or the boot splash. Based on emilkowalski/skills (emil-design-eng, ui-cheatsheet, performance-cheatsheet).
---

# XiaoEr motion rules

Source of truth: emilkowalski/skills (`emil-design-eng`, `ui-cheatsheet.md`, `performance-cheatsheet.md`).
Apply these in `frontend/src/styles/*.css`, `frontend/public/index.html` and the React components.

## Before animating
1. Frequency: keyboard-triggered or many-times-a-day actions get no animation. Search (Ctrl+K) and the command palette stay instant.
2. Purpose: animate only for feedback, state change, spatial continuity, or to prevent a jarring jump.
3. Easing: enter/exit uses `var(--ease-out)` (`cubic-bezier(0.23, 1, 0.32, 1)`, defined in `styles/tokens.css`). Never `ease-in` on UI. `--ease-drawer` is for sheets and the mobile sidebar.
4. Duration: UI 120–250ms. Modals, drawers and toasts may go up to 400–500ms. Exit is faster than enter.

## Rules
- List exact properties. Never `transition: all`.
- Animate only `transform` and `opacity`. `width` and `height` are allowed only where a meter or collapse needs them, and then with an explicit easing.
- Press feedback: `transform: scale(0.97)` on `:active` (already in `styles/kit.css`). Never animate from `scale(0)`; start at `scale(0.95)` with `opacity: 0`.
- Popovers and dropdowns scale from their trigger (`transform-origin`). Modals stay centered.
- Use CSS transitions for anything that can be interrupted. Use keyframes only for looping indicators (spinners, pulses, progress).
- Hover effects go inside `@media (hover: hover) and (pointer: fine)`.
- `prefers-reduced-motion`: remove movement, keep fades. The global reduced-motion block lives in `styles/base.css`.
- Numbers that change use `font-variant-numeric: tabular-nums`.

## Loading
- The boot splash in `frontend/public/index.html` is English, fades in after 120ms, and is replaced when React mounts. Keep it CSS-only so it paints before `app.js` loads.
- Login check: `LoginGate` in `frontend/src/shell/Login.jsx` shows `Spinner` while `/auth/me` runs.
- Page transitions: `.page` fades with `opacity 180ms var(--ease-out)`.

## Language
- UI is English by default (`frontend/src/i18n.jsx`). Khmer applies only when the user has chosen it (saved under `xiaoer.uiLang`).
- Every new label needs an English and a Khmer key (`frontend/src/locales/{en,km}`). `npm test` enforces matching keys.

## Verify
- `cd frontend && npm run build` (writes `frontend/dist`, which FastAPI serves).
- `cd frontend && npm test` (23 unit tests, including locale checks).
- Check motion by eye in the running app at `http://localhost:8090` or the native port (see the project memory on the Windows setup).
