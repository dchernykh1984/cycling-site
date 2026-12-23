# Implementation Plan: Watching another rider through their eyes

**Branch**: `715-watching-riders` | **Date**: 2026-12-22, the HUD's own figures 2026-12-23 | **Spec**: [spec.md](spec.md)

## Summary

The site adds one flag to each rider `/presence` gives, `watchable`, decided by one rule in `trainer/live.py`. The
page makes a watchable rider's row of the table of riders nearby a button; pressing it puts the camera, the HUD and
what is counted from the rider (the riders drawn, the tags, the sounds) on that rider -- the "rider in view" -- until
"Back to me", the own row, or the rider going. Each rider's page sends what its own HUD shows with its presence; the
site keeps it with the rider and gives it to a member who may watch them alone, and the watched rider's HUD is drawn
from it as their own page draws theirs.

## Technical Context

Django 6 + django-ninja (`api/endpoints/virtual_ride.py`), the trainer page's plain scripts
(`trainer/static/trainer/virtual-ride/js/`), three.js; the desktop app loads the same page. Tests: Django `TestCase`,
Playwright (`tests/e2e/`). One migration: `LiveRider.watch`, a JSON field (0048).

## Constitution Check

- I (spec first): this folder, decided with the maintainer before the code.
- II (light and dark are the maintainer's): the trainer's HUD draws over the scene in its own colours; no skin changes.
- IV (three languages): the page's catalogues `text/ru.js`, `kk.js`, `en.js` get each new line.
- VI (nothing local or sport-specific): the rule names roles and ownership only.
- VII (API by default): the flag and the HUD are in `POST /api/v1/virtual-ride/presence`, which the page itself calls;
  tests pin them per role (`tests/test_role_matrix.py`, `tests/test_virtual_ride_watch.py`).
- Roles are compared in `accounts/roles.py` alone: `WATCH_ANY_RIDER = Role.ADMIN`.

## Design

### Site

- `accounts/roles.py`: `WATCH_ANY_RIDER`.
- `trainer/live.py`: `watchable_by(viewer, rows) -> set[int]` -- every row's member for an admin and up; else the
  members of rows whose ride the viewer hosts or an event of theirs holds (`_held_by` over their events not deleted):
  one query for the rows' rides.
- `api/endpoints/virtual_ride.py`: `RiderOut.watchable: bool = False`, set in `presence` from `watchable_by`; the
  grey riders (`_away_out`) keep false. `Watched` (with `WatchedPlan`, `WatchedStep`): the rider's HUD --
  `PresenceIn.watch`, dropped by a wrap validator where it is out of bounds so the presence still counts, and
  `RiderOut.watch`, given for the rider `PresenceIn.watching` names alone.
- `trainer/models.py`: `LiveRider.watch` (JSON, null), migration 0048.
- `trainer/live.py`: `figures_for(reader, rider, events, may_watch)` -- #714's one rule for a rider's figures -- adds
  the HUD for a reader who may watch, the pulse's zone only where the pulse goes.
- `trainer/protocol.py`: CURRENT 4 (#714's is 3), OLDEST 1, the new pin; `js/protocol.js` with it.

### Page

- `js/watch.js` (new, loaded after `group-ride.js`): `Watch` -- `who` (the bot watched, or null), `ask(b, keyed)`
  (a press: with a site, `asked` and the next call at once -- `mpSchedule(0)`, or `MP.askAgain` while one is out --,
  its row pressed meanwhile; without one, `start` at once), `answered(named)` (after each answer: the rider asked for
  watched once a call named them), `start(b)`, `stop(said)`, `check()` (the rider's state older than `WATCH_LOST_S`,
  grey or gone; the ride over; an asked rider gone, or `WATCH_WAIT_MS` without an answer) -- and `inView()`, the
  rider the camera and the counting follow. It toggles `#hud.watching` and fills `#watchBar`.
- `js/group-ride.js` `mpSyncRemotes(named)`: keeps `watchable`, `group_id` and the HUD (`b.hud`) on each remote rider,
  a rider the call did not name keeping theirs; `mpPoll` names `watching` (the rider asked for, else the one watched)
  and sends `watch: hudSent()` (`js/watch.js`: the time, climbing, pulse's zone, gear, lock, average and
  `planSent()`, a workout's dozen steps around the one ridden), each figure clamped to the site's bounds.
- `js/workout.js`: `drawPlan(v, ...)` draws a workout's plate and list from a view of it -- `ownPlan()` for one's own,
  `watchedPlan()` (`js/watch.js`) for the rider watched, whose words' room grows in `Watch.room`; `ownPlanShown()`
  draws one's own again, running or over, when watching ends; `planOver` leaves the watched panels alone.
- `js/hud.js` `drawBoard` and `js/board.js` `boardRows` (#714's table): each row written in place (a row rebuilt each
  tenth of a second lost the click begun on it), centred on the rider in view, the gaps theirs; a watchable row's
  `<button>`, its eye in a column after the figures; `watchedHUD` -- the rider in view's figures, plates, lock, average,
  workout, grade, wind, street, mini-map and profile.
- `js/camera.js`: the camera on `inView()`, with their size, cadence, sway and speed; the own figure posed on the road
  as any other while watching; the watched rider's figure hidden before the eyes in first person, as one's own is.
- `js/pack.js`, `js/tags.js`, `js/loop.js`, `audio/sound.js`, `desktop/page/sounds.js`: counted from `inView()`.
- `js/events.js`: the own ride's keys do nothing while watching.
- `js/race.js`: `startRace` ends a watching left over.
- `virtual-ride.html`: `#watchBar` in the column under the figures; `virtual-ride.css`: `#hud.watching` hides the own
  ride's controls and keeps the watched rider's lock steps and step buttons out of sight in their places; the row's
  button, a subgrid of #714's columns; the line drawn as the cool-down's.

## Tests

- `tests/test_virtual_ride_watch.py`: the rule through `/presence`; the HUD to a member who may watch alone.
- `tests/test_role_matrix.py`: "watch a free rider".
- `tests/test_virtual_ride_protocol.py`: the pin moved.
- `tests/e2e/test_virtual_ride_watch.py`: the page.
