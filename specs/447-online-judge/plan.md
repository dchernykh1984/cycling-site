# Implementation Plan: Online judge -- timing by the riders' phone tracks

**Branch**: `447-online-judge` | **Date**: 2026-12-14 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/447-online-judge/spec.md`

**Status**: Made at the maintainer's word of 2026-12-14; built in this pull request on their word of 2026-12-15,
slice by slice ([tasks.md](tasks.md)).

## Summary

Riders' phones send positions, tracks and calls for help to the site; the site keeps the tracks whole, finds
where they pass the gates an organizer set on the event's map, and writes those crossings into the event's timing
streams as one more timing device, each device now carrying a priority. FinishProtocolGenerator goes on making the
protocols. The event's map shows where the riders are to those the event lets see them, late for all but those
who may edit the event.

The approach: a new Django app, `tracking`, beside the existing ones. Tracks are kept as append-only files on
the private media disk with a row a track and a row a piece in the database (the file's index); crossings and
group starts are rows read from the tracks and mirrored into the timing streams the way `trainer/race.py` mirrors a
virtual race; one rule module answers who sees what and how late; a background thread of the site's own process
does the recounts, as `trainer/sending.py` does the sending. Decisions and their reasons are in
[research.md](research.md), the entities in [data-model.md](data-model.md), the exchanges in
[contracts/](contracts/), the proofs in [quickstart.md](quickstart.md).

## Technical Context

**Language/Version**: Python 3.13, Django 6, django-ninja (the site as it is); JavaScript without a build step on
the event's page, Leaflet as already used by `calendar_app/static/calendar_app/route_track.js`.

**Primary Dependencies**: none new. Track files of bike computers are read by the site's own readers
(`calendar_app/tracks.py`), extended to keep the positions' times.

**Storage**: PostgreSQL for settings, gates, track rows, crossings, calls, keys; files on the private media disk
for the tracks themselves (the maintainer's rule of 2026-12-06: tracks on the disk, not in the database).

**Testing**: pytest with xdist for units and the API; Playwright (`tests/e2e/`) for the gates' map, the riders'
map, the full-screen button and the banner; the timing streams checked against FinishProtocolGenerator's reading
of them by its own tests in its repository.

**Target Platform**: the site's one process on Render (gunicorn, one worker, four threads) behind Cloudflare.

**Project Type**: web service with server-rendered pages and a JSON API.

**Performance Goals**: 300 riders sending and 300 readers on the map with the site's other pages no slower than
a tenth (SC-006); a crossing in the timing streams within a minute of its piece (SC-005).

**Constraints**: a piece must pass a link of a few kilobits a second in one short request (FR-008): at most 16
KB of body, 600 positions; one process, so no work that holds a thread for long; the media disk is about 1 GB
and shared (FR-013).

**Scale/Scope**: one event of this kind planned for the next year (the maintainer, 2026-12-14); sized for 300
riders, 10 hours, a position a second -- about 11 million positions an event.

## Constitution Check

*GATE: passed before Phase 0; re-checked after Phase 1 -- no violations.*

| Principle | How the plan keeps it |
| --- | --- |
| I. Facts come from their source | Crossings and group starts are read from the tracks and gates and can be counted again at any time (FR-028); nothing is supposed (FR-027). |
| II. Some decisions belong to the maintainer | Every choice of the spec is theirs (three rounds, 2026-12-14); the assumptions are listed for their word; no code without it. |
| III. Every change carries its tests | Each slice below names its tests; the exchanges have contract tests. |
| IV. The reader's language | Gates' names in ru/kk/en; every new word in the three catalogues; pages under the language prefix, the API without. |
| V. Small, complete, reviewable changes | Eight slices, each a pull request that works by itself (below). |
| VI. Anywhere, any activity | No sport, place, operator or satellite named in code; the bad link is only a design load; distances and limits are settings or constants with units. |
| VII. API by default | Every page action has its API operation ([contracts/event-tracking-api.md](contracts/event-tracking-api.md)); none is listed as a gap. |
| VIII. One fact, one home | Tracks are the home; crossings, shown places and streams' lines are derived. Who sees what is one module. |
| IX. Nothing is lost by accident | A piece is on the disk before it is acknowledged; a file upload that would replace a track asks first; a recount never deletes a track. |
| X. Inputs checked, data private | Sizes, counts, times and coordinates bounded; positions go only to those the event's setting lets see; answers `no-store`. |
| XI. The API keeps its promises | The timing streams gain optional fields only; older timing programs read and write as before. |
| XII. Usable on any screen | The maps and the settings page are built phone first and measured at 360 px. |
| XIII. Ask once, reuse | The rider's mark takes its fields from the registration; nothing is asked again. |
| XIV. Explain where met | The app's agreement names who will see the rider; the settings page says what each choice shows to whom. |
| XV. Simple for riders, quality for organizers, accuracy for judges | The rider taps once; the organizer has one page; the judge gets raw crossings and the priorities. |

## Project Structure

### Documentation (this feature)

```text
specs/447-online-judge/
  spec.md
  plan.md               this file
  research.md           decisions and their reasons
  data-model.md         entities, fields, rules
  quickstart.md         how to prove it works
  contracts/
    tracker-api.md          the phone's exchange with the site
    event-tracking-api.md   the organizer's and the reader's operations
    timing-streams.md       what changes in the timing programs' exchange
  checklists/requirements.md
  tasks.md              the slices' tasks, made on the maintainer's word of 2026-12-15
```

### Source Code (repository root)

```text
tracking/                       new app
  models.py                     EventTracking, Gate, StreamChange, Track, TrackSource, Piece, Crossing,
                                GroupStart, ShownMarks, LinePoint, HelpCall, TrackerKey, TrackerCode,
                                TrackingInvite
  store.py                      a track's file: append a piece, read positions, sizes, disk reserve
  pieces.py                     a piece's format: decode, check, ranges held
  geometry.py                   line and circle crossings, distances, stays
  crossings.py                  from positions to Crossing rows; the gate's least pause
  starts.py                     a group's start from a start gate (the burst)
  streams.py                    Crossing and GroupStart rows -> the event's timing streams
  recount.py                    the background thread and its queue
  access.py                     who sees the riders, how late, from where to where; the secret key
  shown.py                      what a reader is shown: delayed position, track, marks
  keys.py                       the phone's key: code, exchange, revoke; the app link's assetlinks.json
  files.py                      a rider's track file: read, compare with the track held, add or replace
  help.py                       calls for help: take, banner, mail, answer
  admin.py, apps.py, migrations/
  templates/tracking/           settings page, riders' watch, banner, the event page's map part
  static/tracking/              tracking-map.js (riders' layer, full screen), gates-editor.js
api/endpoints/tracker.py        the phone's operations (TrackerKeyAuth)
api/endpoints/event_tracking.py the organizer's and the reader's operations
api/endpoints/timings.py        + priority (optional in, always out); the device id `online-judge` refused; a
                                group-times upload marks its groups' tracks for the analysis to be set back (R14)
protocols/models.py             + priority on the timing streams
protocols/streams.py            new: `clock`, `_replace` and the writing rule, moved from trainer/race.py for both;
                                the set-back of the tracks a start list or group times changed, for every writer
                                (the uploads and the virtual race's `write_start`; R10, R14)
trainer/race.py                 uses protocols/streams.py
gunicorn.conf.py                + the tracking thread started beside trainer/sending.py's
cycling_site/settings/base.py   + TRACKS_DIR; the app's package and signing certificate for assetlinks.json
cycling_site/urls.py            + /.well-known/assetlinks.json; the tracker's open and sign-in pages; the secret link
event_photos/bindings.py        + a change of the event's bibs marks its points as changed (R6); the parser reads a
                                line's time shift too (R10)
api/endpoints/start_list.py     + an upload sets back the tracks of the riders whose start it changed (R10, R14)
registrations/, calendar_app/   + a rider's category, a category's laps and name, the event's days, its place:
                                the analysis set back, a recount asked where R14 says; an entry or an account
                                deleted, or the event's place (its zone) changed: the event's points marked changed
accounts/ (the cabinet)         + the member's phones' keys, each to take back
calendar_app/tracks.py          + readers that keep the positions' times
calendar_app/forms.py, models.py + the form's "Timing by tracks" box; Discipline.suggests_tracking
assistant/skills/event/         + the question for events of several days and of the marked disciplines
assistant/prompt.py, fields.py  + the form's new box among the fields the assistant may set
tests/test_tracking_*.py, tests/e2e/test_tracking_*.py
specs/site/                     protocols.md, events.md, api.md, operations.md, assistant.md, accounts.md,
                                registrations.md updated; tracking.md new
.claude/skills, .agents/skills  a skill for timing by tracks; the protocols skill's part on the timing
                                exchange (both copies of each)
```

**Structure Decision**: one new app holds the feature; the existing apps change only where the feature joins
them -- the timing streams (`protocols`, `api/endpoints/timings.py`), the event's page and map (`calendar_app`),
the assistant. Nothing moves out of where it is.

## The order of work

Each slice is a pull request that leaves the site working; the companion programs join where named.

| # | Slice (site) | Proves | Companion programs can start |
| --- | --- | --- | --- |
| 1 | Priority on the timing streams: optional in uploads, given in answers ([contracts/timing-streams.md](contracts/timing-streams.md)) | US3 part, FR-030, FR-031 | Chronometers send it; FinishProtocolGenerator reads and applies it; PhotoFinish uploads |
| 2 | The switch, its settings page and API, the phone's key (button, code, sign-in, the app link's file) | US2 part, FR-001-003, FR-011 | The rider's app: signing in |
| 3 | Tracks: pieces in, ranges out, the newest position, limits, disk reserve | US1, FR-005-010, FR-012-013 | The rider's app: recording and sending; field tests of the satellite link |
| 4 | Gates on the map and by API; crossings; the online judge's streams; recount | US2, US3, FR-017-020, FR-022-029 | FinishProtocolGenerator end to end with tracks alone (a brevet) |
| 5 | Groups' starts from gates | FR-020, FR-021 | -- |
| 6 | The riders' map: who sees, the delay, movement, start to finish, the silent, full screen; the organizer's watch list | US4, US7, FR-033-040, FR-043-045 | -- |
| 7 | Calls for help: take, banner, map mark, e-mail, answer | US5, FR-041-042, FR-046 | The rider's app: the help button |
| 8 | A rider's track file by the organizer; the assistant's question | US6, US8, FR-004, FR-014-016 | -- |

Slice 1 is useful by itself: a backup chronometer stops doubling crossings once FinishProtocolGenerator applies
priorities. Slices 2-4 are the first thing that can be tried in the field: a ride with phones and a protocol
from tracks alone. The generator's delay and "latest gate" guards (its `specs/002-source-priorities/`) are
needed before an event with a delay publishes live protocols from the online judge's streams -- from slice 4,
whose control points' times tell where a rider is -- and before an event is shown to readers (slice 6).

## Complexity Tracking

No violations to justify.
