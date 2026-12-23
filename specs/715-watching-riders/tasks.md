# Tasks: Watching another rider through their eyes

**Input**: [spec.md](spec.md), [plan.md](plan.md)

- [x] T001 The rule: `roles.WATCH_ANY_RIDER`, `live.watchable_by`, `RiderOut.watchable` in `/presence`, the protocol
  moved on (4 once #714 took 3); unit tests and the role matrix's row.
- [x] T002 The page: `js/watch.js`, the table's buttons, the camera and the HUD of the rider in view, the line with
  "Back to me", the own ride's controls and keys put away while watching, the rider gone; the three catalogues.
- [x] T003 What is counted from the rider: the riders drawn, the tags, the sounds, the blur.
- [x] T004 Playwright tests for the page.
- [x] T005 `specs/site/api.md` and `specs/site/site-shell.md` say what the site and the page now do.
- [x] T006 After #714 is merged: rebase on `main`, and show its fields (W/kg, the heart rate where the site gives it)
  while watching -- the table's chosen figures centred on the rider watched.
- [x] T007 The HUD's own figures (the maintainer, 2026-12-23): `PresenceIn.watch`/`RiderOut.watch`, `LiveRider.watch`,
  `live.figures_for(..., may_watch)`, the protocol on 4; the page sends its HUD (`hudSent`), and draws the watched
  rider's whole -- time, climbing, pulse and its zone, gear, lock, average, a workout's target and list (`drawPlan`).
- [x] T008 Unit and Playwright tests for T007; this folder and `specs/site/` say it.
