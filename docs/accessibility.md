# Accessibility and layout

What was checked, what was fixed, and what remains. Checked with recorded replays only: no model is called.

## How it is checked

`scripts/a11y_check.mjs` is a development-only check and is not part of the deployed app. It replays a recorded run through the real page in headless Edge or Chrome. The `/api/sample` answer is swapped for the given replay and every stage request is refused; the list of samples (`/api/samples`) is the app's own. It first checks the start page as it loads, with the sample chooser, then starts the replay from the first sample card (or from "Watch the sample run" when no samples are listed). It then visits the start page again, the proposal team, the client board, the revisions, the report and the client view, each at 390, 768 and 1280 px wide. On every view it:

- runs [axe-core](https://github.com/dequelabs/axe-core) with its default rules;
- checks that nothing scrolls sideways;
- checks that no button, chip, tag or table cell clips its text;
- counts the visible h1 headings (there must be exactly one).

It then walks the whole flow with the keyboard at 1280 px:

1. Tab to the first sample card (or "Watch the sample run") and start it with Enter.
2. Check that focus is on the report's heading when the report appears.
3. Tab to "Proposal for the client (PDF)" and open it with Space.
4. Check that focus moves into the client view.
5. Check that focus keeps moving when tabbing on (no trap).
6. Throughout, check that every control that receives focus shows a visible outline.

axe-core is not a dependency of the app and is not in the repo. Install it once, outside the repo:

```sh
npm install --no-save --prefix <a folder outside the repo> axe-core@4
node scripts/a11y_check.mjs <app_url> <browser.exe> <folder>/node_modules/axe-core/axe.min.js <replay.json>
```

The script exits 1 on a serious or critical axe violation, a sideways scroll, clipped text, or a failed keyboard step. The deployed bundle does not change: nothing in `requirements.txt` changed, and the script is never imported by the app.

## Results

Replays of the second recorded Meridian run and of a recorded Brightwater run. axe-core 4.14.1, Edge 158.

| View (each at 390, 768, 1280 px) | Before | After |
|---|---|---|
| Start page | clean | clean |
| Proposal team | color-contrast (serious, 23 nodes), heading-order (moderate) | clean |
| Client board | color-contrast (serious, 5), scrollable-region-focusable (serious) | clean |
| Revisions | color-contrast (serious, 6), scrollable-region-focusable (serious, narrow widths) | clean |
| Report | color-contrast (serious, 39), scrollable-region-focusable (serious, narrow widths) | clean |
| Client view | landmark-one-main (moderate) | clean |

There was no sideways scroll and no clipped text at any width, before or after; "Needs your decision" in the objections table is not clipped. Exactly one h1 is visible on every view. After the fixes, all six keyboard steps pass and every focused control shows its outline.

## What was fixed

- **Contrast.** Statement ids (S1, S2, …) were light grey (#98a2b3, 2.6:1 on white). They now use the muted text colour (#5d6675, about 6:1). Every other chip and message box passed axe's contrast rule: the amber, green, purple and grey chips and the red boxes.
- **Scrolling tables.** Wide tables scroll sideways on narrow screens: the board scoreboard, the objections log, the objections and changes table, the board decision memo and the requirements table. Each is now a named region with `tabindex="0"`, so keyboard users can reach and scroll it.
- **Heading order.** The Business Analyst card's block headings were h3 under the page's h1. They are now h2.
- **Landmarks.** The client view is a `<main>` landmark while it is open, and focus moves into it.
- **Focus after a stage change.** Focus moves to the new stage's heading after each stage change, and to the report's heading once the report is drawn.
- **Rail toggle.** "Agent activity" now reports `aria-expanded` (it shows or hides the rail) instead of `aria-pressed`.
- **Reduced motion.** Smooth scrolling is used only when the user has not asked for reduced motion. The one animation (cards appearing) already ran only under `prefers-reduced-motion: no-preference`.

## Already in place, and confirmed

- Every input and button has a label.
- Status lines use `aria-live="polite"`: the brief and box messages, "Read from your brief", the upload message, the busy notice and the Start line. Failure screens use `role="alert"`.
- The disabled Start uses `aria-disabled` with its reason in `aria-describedby`.
- Tables have header cells.
- Focus is visible everywhere (a 3 px outline on `:focus-visible`).
- The requirements table's toggle uses `aria-expanded`.

## What remains

- **Screen readers.** No real screen reader (NVDA, VoiceOver, JAWS) was used; the checks are automated plus a scripted keyboard walk.
- **Contrast of states.** axe checks the colours on the page as rendered. Hover and pressed states were not checked separately.
- **Print dialog.** The keyboard walk opens the client view; the browser's own print dialog was not driven.
- **Other browsers.** Only Edge (Chromium) was used, not Firefox or Safari.
