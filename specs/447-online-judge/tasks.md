# Tasks: Online judge -- timing by the riders' phone tracks

**Input**: [plan.md](plan.md) (the order of work: eight slices), [spec.md](spec.md), [research.md](research.md),
[data-model.md](data-model.md), [contracts/](contracts/).

Made on the maintainer's word of 2026-12-15 ("start implementing here too"). Every slice is built in this pull
request, one commit a task, each with its tests and its API operations; a slice's tasks are split finer when
the slice begins, here, before its first commit. `specs/site/` files change with the slice that changes their
area. Tests: `.venv/bin/python -m pytest -n 10 -q --ignore=tests/e2e`; Playwright for what a person sees.

## Slice 1 -- priority on the timing streams (FR-030, FR-031; R8; contracts/timing-streams.md)

- [x] T001 `protocols/models.py` + migration: `priority` (small int, 1..99, 50 by default) on the three timing
  streams; tests.
- [x] T002 `api/endpoints/timings.py`: `priority` optional in the three uploads (1..99, else 422), 50 when an upload
  names none; a newer revision carries it, a same-revision re-send changes nothing; every answer's device carries
  it; the device id `online-judge` refused with 400; tests in `api/tests.py`.
- [x] T003 `specs/site/protocols.md` (and `api.md` where it lists the exchange), the protocols skill's part on the
  timing exchange in `.claude/skills` and `.agents/skills`: the field, its default, the reserved id.

## Slice 2 -- the switch, its settings page and API, the phone's key (US2 part; FR-001-003, FR-011; R1, R2)

- [x] T004 `tracking/` app: `EventTracking`, `TrackerKey`, `TrackerCode` (data-model), admin, migrations.
- [x] T005 the switch and the settings on a page of its own, linked from the event page's timing-token block, and
  through the API (contracts/event-tracking-api.md); its editor is `can_manage_or_own`. The secret link and its
  `POST /link` come with slice 6, `recount` with slice 4, the form's box with slice 8 (FR-004).
- [x] T006 the phone's key (R2): the code, its exchange, sign-in for the tracker, revoking, the cabinet's list;
  `TrackerKeyAuth`; `/.well-known/assetlinks.json` from settings.
- [x] T007 translations (ru/kk/en), `specs/site/` (tracking.md new, events.md, accounts.md, api.md).

## Slice 3 -- tracks: pieces in, ranges out (US1; FR-005-010, FR-012-013; R3, R4, R15, R16)

- [x] T008 `Track`, `TrackSource`, `Piece` (`LinePoint` comes with the maps, T018); `tracking/store.py` (append-only files on the private
  disk, `TRACKS_DIR`, the disk reserve), `tracking/pieces.py` (decode, check, ranges held).
- [x] T009 `api/endpoints/tracker.py`: a piece in, the ranges held out, the newest position; limits (R15);
  `no-store`; tests with pieces out of order, repeated, too large, outside the event's window.

## Slice 4 -- gates, crossings, the online judge's streams, recount (US2, US3; FR-017-020, FR-022-029; R5, R6, R14)

- [x] T010 `Gate` and its checks (a line's ends, a circle's radius, `point_back` only for a line passed either way,
  no timing point shared by two gates for one group, no category given starts by two gates), `GET`/`POST`/`PATCH`/
  `DELETE .../tracking/gates` (event-tracking-api.md); a gate's change asks a recount; tests.
- [x] T011 `tracking/geometry.py`: a step between two positions crossing a line (its direction) or entering a circle,
  at the moment between them; tests.
- [x] T012 `Crossing`, `StreamChange`; `tracking/crossings.py`: a held piece's crossings inside it and across its
  seams with the same source's neighbours once both are held, never across a break or a hole (R5); passings by the
  gate's pause and the one that counts by the sources' ranks; the points marked changed in the piece's transaction
  (R6); tests.
- [x] T013 `protocols/streams.py`: `clock`, the stream's replace and the writing rule, moved from `trainer/race.py`
  for both; `tracking/streams.py`: a marked point's lines from its counted crossings and the riders' bibs, the
  device `online-judge` at the event's tracks' priority, a change of the priority written with a raised revision;
  tests.
- [x] T014 `tracking/recount.py`: the background thread beside `trainer/sending.py`'s (`gunicorn.conf.py`) writing
  the marked points every few seconds and counting tracks again where asked (`POST .../tracking/recount`, a gate's
  change, the event's days, margin or place); the marks a bib change, a deleted entry or account and a category
  change leave; tests.
- [x] T015 the gates on the settings page's map (`static/tracking/gates-editor.js`, Leaflet as `route_track.js`);
  Playwright at 360 px.

## Slice 5 -- groups' starts from gates (FR-020, FR-021; R7)

- [x] T016 `GroupStart`, `tracking/starts.py` (the burst), its lines in the group-times stream; tests.

## Slice 6 -- the riders' map (US4, US7; FR-033-040, FR-043-045; R9, R10, R11, R17)

- [x] T017 `tracking/access.py`: who sees the riders of an event -- editor, reader or none -- and a reader's delay and
  whether by movement (R9); `TrackingInvite`; the secret link's page `/<lang>/calendar/<id>/tracking/open/<key>/` and
  `POST .../tracking/link`; tests.
- [x] T018 `LinePoint`: a track thinned as its pieces are held -- a point every 250 m or five minutes and at each break
  or hole (R10); tests.
- [x] T019 the analysis (R10, R14): a track's stays, its window -- opened near a start gate of its group, closed at its
  finish (its start from its group's start and its own start delay, its laps), the word of its phones or the event's
  end --, `analysed_to` with `analysis_version` and its set-backs; tests.
- [x] T020 `ShownMarks`, `tracking/shown.py`: what each level of reader is given, built by the thread; `GET
  .../tracking/positions` and `GET .../tracking/tracks/{registration}`; tests.
- [x] T021 the riders' layer on the event's map (`static/tracking/tracking-map.js`): marks polled every 15 s, a
  rider's track on a tap, full screen; Playwright at 360 px.
- [x] T022 the watch (US7): `GET .../tracking/riders` (the silent first, holes, battery, phones, mocked), hiding a
  rider from readers, an editor taking a phone's key back; its section on the settings page; tests.

## Slice 7 -- calls for help (US5; FR-041-042, FR-046; R12)

- [x] T023 `HelpCall`; a call taken in the exchange once for its own id whenever the key is good -- timing by tracks
  off, outside the days, the event closed --, called off by its rider; `/tracker/state` gives the phone's calls; tests.
- [x] T024 the calls for an event's editor: `GET .../tracking/help`, `POST .../tracking/help/{call}/answer`, on the
  settings page; the banner on every page of one who may edit an event whose keys can still bring a call, asking
  `GET /api/v1/tracking/help/open` every 30 s; tests, Playwright.
- [x] T025 the call on the map: the rider's mark with its words for everyone who sees the rider, a late reader told
  the place is not where the rider is now; in the watch; tests.
- [x] T026 the e-mail to the event's author in their language, once a call, sent by the thread until it goes; tests.

## Slice 8 -- a rider's track file; the assistant's question (US6, US8; FR-004, FR-014-016; R13, R18)

- [x] T027 `tracking/files.py` and `calendar_app/tracks.py` readers keeping times: add or replace a track after
  asking; API; tests.
- [x] T028 the event form's "Timing by tracks" box, the same switch as the settings page; `Discipline.suggests_tracking`,
  the assistant's question (`assistant/skills/event/`, prompt, fields).

## After the tracker's plan review (2026-12-16)

- [x] T029 a call keeps the newest place its requests tell, with its time on the settings page, in the API and in
  the mail; one more mail when the first told no place or an old one; tests.
- [x] T030 the app's own sign-in takes its `state` and gives it back in the return link; tests.

## Done when

pre-commit and the unit suite pass (coverage 90% or more), the e2e tests of the pages touched pass,
`makemigrations --check` is clean, quickstart.md's checks hold, and `specs/site/` says what the site does.
