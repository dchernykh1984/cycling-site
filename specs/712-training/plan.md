# Implementation Plan: Training -- workouts, ready workouts, progress and records

**Branch**: `712-training` | **Date**: 2026-12-22 | **Spec**: [spec.md](spec.md)

## Summary

A new Django app, `training`, owns the member's workouts, the ready workouts, FTP and threshold heart rate values,
the weight log and the sums of rides read from intervals.icu, and works out progress and records from them and from
the virtual ride's saved rides (`trainer.VirtualRide`). A page at `/<lang>/training/` -- Plan, Progress, Records --
serves the member and, for the members they manage, their coach. `/api/v1/training/` carries the same, and the
virtual ride reads what it rides under `/api/v1/virtual-ride/training/`. The ride's own plan editor leaves the ride;
its plan becomes a workout.

## Technical Context

- Django 6, Wagtail 7, Ninja API (`api/endpoints/*.py`), PostgreSQL, Bootstrap 5.3 (skins), translations by gettext
  and django-modeltranslation (ready workouts), the virtual ride's own text tables (`text/*.js`).
- The virtual ride page: `trainer/static/trainer/virtual-ride/js/` (`workouts.js` the plan screen, `gears.js` the own
  plan and the bike's gears, `ride.js` the workout engine `Work`, `site.js` the settings kept on the site,
  `records.js` the records window); the desktop app loads the same page and calls the site only under
  `/api/v1/virtual-ride/` (`desktop/lib/rules.js`).
- intervals.icu (verified on its OpenAPI description, `https://intervals.icu/api/v1/docs`, 2026-12-22):
  - `GET /athlete/{id}/activities?oldest&newest&fields=...` -- sums per activity: `id`, `start_date` (UTC), `type`,
    `moving_time`, `elapsed_time`, `distance`, `total_elevation_gain`, `icu_joules`, `calories`,
    `average_heartrate`, `max_heartrate`, `device_watts`, `source`, `strava_id`, `external_id`, `icu_pm_ftp`,
    `paired_event_id` (the planned workout intervals.icu paired the activity with), `start_date_local` (its local day);
  - `GET /athlete/{id}/activity-power-curves?oldest&newest&secs=5,10,...&type=Ride` -- for every matching activity
    its best watts at each of the given lengths, in one answer (`curves[{id, start_date_local, watts[]}]`);
  - `POST /athlete/{id}/events?upsertOnUid=true` -- a planned workout from `file_contents` + `filename` (.zwo),
    `category=WORKOUT`, `type=Ride`, `start_date_local`, `name`, `uid` (one event per workout, sent again in place);
    a workout that has an `intervals_event_id` already -- fetched from intervals.icu, or sent before -- updates that
    event (`PUT /athlete/{id}/events/{eventId}`) and keeps its id, so a fetched, edited and sent workout is still one
    event and lists once in the ride (FR-712-030); an event deleted in intervals.icu meanwhile (the PUT answers 404)
    is made again by uid upsert and its new id kept. Fetching an event already fetched updates that workout rather
    than adding a second: (`owner`, `intervals_event_id`) is unique;
  - `GET /athlete/{id}/events/{eventId}/download.zwo` -- already read by the ride (`trainer/intervals.py`);
  - activities that came from Strava come back as stubs and `GET /activity/{id}/file` refuses them: `source ==
    "STRAVA"` is skipped.
- Limits: the virtual ride's workout engine already caps 6 hours and 500 steps (`trainer/zwo.py`); the same caps
  hold for a saved workout.

## Constitution Check

| Principle | How the plan keeps it |
| --- | --- |
| I Facts from their source | FTP, threshold heart rate and calories are computed by stated formulas from recorded rides; nothing is invented for the weight chart before the release (spec FR-712-051) |
| II Maintainer's decisions | not merged by the agent; decisions recorded in spec |
| III Tests | unit tests for models, rules, formulas, sync, files and the API; e2e for the page on phone and desktop, the coach, the ride's plan screen |
| IV Languages | menu, page, e-mails none, ride texts in ru/kk/en; ready workouts' names and descriptions per language (modeltranslation) and cue texts per language inside their steps' JSON; a member's own workout name is their words in one language (recorded exception, as a comment is) |
| V Small commits | one commit per change; review cycles per the maintainer's loop |
| VI Anyone, anywhere | the sport is data (`calendar_app.DisciplineCategory`); services listed from what is connected; no city, unit or provider written in as a default |
| VII API | `/api/v1/training/` for every member and coach action; the owner's ready-workout editing too |
| VIII One fact, one home | weight: the log is the source, the ride's settings carry a copy written from it (FR-712-050); FTP: the accepted value is the source for the ride; peaks: the site's rides keep theirs (`VirtualRide`), imported rides theirs |
| IX Nothing lost | the own plan converted, never dropped while the member is signed in; imported rides deleted only with the account; ready workouts soft-deleted (`active`) |
| X Privacy, inputs | a member's training answers 404 to anyone but them and their mentor -- no role, admins and owners included, reads another member's training; every input bounded; Strava data never read |
| XI API grows | new endpoints only; the virtual ride's existing ones keep their answers |
| XII Every screen | phone first; tabs; every chart with its table; 44 px targets; keyboard |
| XIII Consent | **Exception** by the maintainer's decision (spec decision 3): the mentor's consent covers training; members are told once and may end it |
| XIV Explain | the services row says what each button does and needs; the FTP card says how it is estimated and that the site only proposes |
| XV Priorities | a participant's page: simple first screen (today's workout, the FTP, the week) |

## Project Structure

```text
training/                     new app
  models.py                   Workout, ReadyWorkout, FtpValue, ThresholdHr, WeightEntry, ServiceRide, OwnPlanMoved
  steps.py                    steps: validation, expansion of repeats, % FTP to watts, reading a ZWO into steps
  own_plan.py                 the own plan's example and its conversion into "My plan" (FR-712-033)
  zwo_out.py                  a workout as .zwo
  fit_out.py                  a workout as a FIT workout file (reuses trainer/fit.py's encoder)
  estimates.py                critical power fit, test rules, threshold heart rate, proposals
  calories.py                 work, the source's count, Keytel
  sync.py                     intervals.icu: rides' sums and peaks, dedup, send and fetch workouts
  progress.py                 volume by weeks and months, charts' series, records, year curves, a ride's own facts
  display.py                  how a member likes Training shown: the period, the curves, the tables (FR-712-074)
  signals.py                  a ride deleted: its copies stand for it in its numbers (FR-712-083)
  access.py                   whose training a reader sees and may change (on accounts.managing)
  views.py, urls.py, templates/training/*.html, static/training/{training.js,curve3d.js}
  migrations/0001..           the tables; 000x the first ready workouts (data)
api/endpoints/training.py     /api/v1/training/
api/endpoints/virtual_ride.py  + /training/... reads for the ride
accounts/                      texts of the mentorship; the one-time notice
trainer/                       VirtualRide + workout, ready_workout, peak_20m_hr, started_at, ridden_on; settings weight
                               <-> the log
trainer/static/trainer/virtual-ride/js/  workouts.js plan screen; gears.js own plan editor removed
tests/test_training_*.py, tests/e2e/test_training_*.py
specs/site/training.md (new), accounts.md, site-shell.md, api.md updated
```

## Data Model

- **Workout**: `owner` FK user (cascade), `author` FK user (set null), `changed_by` FK user (set null), `changed_at`,
  `created_at`, `name` (120), `date` (null), `sport` FK `DisciplineCategory` (null, protect), `steps` JSON (cues in
  their steps), `source` (composed / ready / intervals / own_plan), `ready` FK ReadyWorkout (null, set null),
  `intervals_event_id` (null), `uid` (UUID, the intervals.icu event's uid), `test_rule` (copied from a ready FTP test,
  cleared when the steps change). Index (`owner`, `date`); unique (`owner`) where `source = own_plan`; unique
  (`owner`, `intervals_event_id`) where the id is set. A copy -- copy-to a member, take a ready workout -- is a new
  workout: source composed (or ready), a fresh `uid`, no event id, so it neither meets those constraints nor points at
  the other's intervals.icu event.
- **ReadyWorkout**: `group` (ftp_test / base / cadence_gears), `name` ru/kk/en, `description` ru/kk/en, `steps` JSON
  (cues in their steps, each cue's text as `text_ru`, `text_kk`, `text_en`), `test_rule` (none / ramp_1m_75 /
  twenty_95 / two_by_eight_90), `order`, `active`.
- **FtpValue**: `user`, `at`, `watts`, `kind` (estimate / test / service / accepted), `source` (site / intervals),
  `ride` FK VirtualRide (null) or `service_ride` FK ServiceRide (null), `proposed` bool (an estimate or test awaiting
  a press), `accepted_by` FK user (null).
- **ThresholdHr**: `user`, `at`, `bpm`, `ride` (the site's own: service rides never count, FR-712-043).
- **FtpValue** and **ThresholdHr** alike: `made_of` JSON, the names of the rides whose efforts the number is of, kept
  once a ride is deleted (an estimate's, and the copies of a ride deleted; a test's own ride and a threshold's are their
  `ride` or `service_ride`), and `hidden_by` JSON, those of them whose power does not count: the number is seen while
  there are none (FR-712-083).
- **WeightEntry**: `user`, `day` (unique with the user: one a day), `kg` (decimal 4.1, 10 to 160), `where` (ride /
  training / api); deleted by the member.
- **ServiceRide**: `user`, `service` (intervals), `external_id` (unique with user and service), `started_at` (UTC),
  `elapsed_s`, `duration_s`, `distance_m`, `climb_m`, `work_kj`, `calories`, `avg_hr`, `max_hr`, `measured_power`,
  14 peak fields as on VirtualRide; `duplicate_of_ride` FK VirtualRide (null) or `duplicate_of` FK ServiceRide (null) --
  a duplicate is kept, marked, and left out of every sum and curve, its `power_counts` that of the ride kept
  (FR-712-083); `paired_event_id` (null) as intervals.icu gives it;
  `ridden_on` (the date of its `start_date_local`).
- **OwnPlanMoved**: `user` (one-to-one) and `at`: the own plan's conversion ran for this member (FR-712-033).
- **VirtualRide** (existing) gains `workout` FK (null, set null), `ready_workout` FK (null, set null), `peak_20m_hr`
  (mean heart rate over the best 20 minutes of power, written with the peaks), `started_at` (UTC, from the track's
  span on save; null for older rides, read as `finished_at - duration_s`), `ridden_on` (the rider's local date of the
  start, as the page posts it; null for older rides), `work_kj` (the work on the pedals summed from the track on save,
  as `trainer/strava.py` sums it for the services; null for older rides, worked out from `avg_power_w x duration_s`).

Steps JSON (one list, the ride's own vocabulary kept): `{"kind": "power", "min": 3, "w": 250}` or `{"pct": 105}`;
`{"kind": "ramp", "min": 10, "from": {"w": 120}, "to": {"pct": 75}}`; `{"kind": "free", "min": 5}`;
`{"kind": "gear", "min": 5, "f": 1, "r": 3, "cad": 85}`; `{"kind": "repeat", "times": 5, "steps": [...]}` (one level);
any step `cad`; any step `cues`: `[{"at_s": 30, "text": "..."}]`, seconds into that step -- a block's steps repeat
their cues with them, and an edited step's length moves only its own cues (a .zwo `textevent` is per element too). The
200-cue limit is counted after the repeats are expanded. From training_plan_generator (decision 20): a step's length is
one of `min`, `dist_m` (metres) and `open: true` (a ramp takes `min`); a power step's range `w`..`w_hi` or
`pct`..`pct_hi`; any step `cad_hi` with `cad`, `hr` and `hr_hi` (bpm), `role` (`warmup`, `interval`, `rest`,
`cooldown`) and `name` (`name_ru`/`_kk`/`_en` in a ready workout). The ride's expanded step (`training.steps.expand`)
holds a range at its middle as `w`/`w2` and shows it as `w_lo`/`w_hi`, carries `dist_m`/`open`, `cad_hi`, `hr`,
`hr_hi`, `role`, `name`, and its own `cues` with seconds into it -- a length in metres or an open one puts no later cue
at a second of the whole. `training.steps.tss` sums each timed power or ramp step's seconds times its share of FTP
squared (a range's middle; a straight ramp's mean square `(a^2 + ab + b^2) / 3`), / 36.

## API (`/api/v1/training/`, `ApiTokenAuth` or session; `?member=<id>` for a coach)

| Operation | Who |
| --- | --- |
| `GET/POST /workouts`, `GET/PUT/DELETE /workouts/{id}` | owner of the training, their mentor |
| `POST /workouts/{id}/copy-to/{member}?date=` (the copy, dated, keeps a test rule until its steps change) | a mentor, from their own workout |
| `GET /workouts/{id}/file.zwo`, `/file.fit` | as reading |
| `POST /workouts/import` (`?member=`; a training_plan_generator plan file, one workout or a list) | owner of the training, their mentor |
| `GET /intervals/workouts` (the member's planned ones, to fetch from), `POST /intervals/fetch/{eventId}` (the workout dated by the event's `start_date_local`) | the member (their key), the coach for them through the member's connection |
| `POST /workouts/{id}/intervals?date=` (send; the date required for an undated workout, and it becomes its date) | the member alone (the maintainer, 2026-12-22): a coach's send is 403 |
| `GET /ready`, `GET /ready/{id}`; `POST/PUT/DELETE` | everyone signed in reads; the owner changes |
| `POST /ready/{id}/take` (`?member=` and `?date=` for a coach; `?lang=` ru/kk/en the copy's words, else the reader's language) | a member, a mentor for them |
| `GET /ftp`, `POST /ftp/{id}/accept` | member, mentor |
| `GET /threshold-hr` | member, mentor |
| `GET/POST /weight`, `DELETE /weight/{id}` | member, mentor |
| `POST /sync/week`, `POST /sync/year/{year}` (the whole history read a year a request, so no request runs long) | member, mentor for them |
| `GET /progress`, `GET /records` | member, mentor |
| `POST /notice/seen` | the member (closes the mentor notice, FR-712-004) |

Ride side (`/api/v1/virtual-ride/training/`, `virtual_ride_auth`, the app token reaches it): `GET /workouts` (the
dated ones from yesterday to today + 8 by the site's own date -- every rider's eight days fall inside it -- and the 100
undated ones changed last, each with its steps expanded and in watts and the FTP used, so a copy of the list rides
offline; a coach's months ahead stay out of it; with no FTP at all, a step that needs one is flagged so and the page
greys that workout, as for the ready ones), `GET /workouts/{id}` (the same for one),
`GET /ready` (with every ready workout's steps, expanded by the server as a member's are: in watts with the reader's
FTP for a signed-in member, in shares for a guest -- a step needing an FTP the reader has not flagged so, and the
page greys that workout; the page converts nothing), `GET /ready/{id}` -- these two open to guests too, with the reader read when there is one: the `/me`
pattern (`auth=[AppTokenAuth(), OptionalApiTokenAuth()]`, `api/endpoints/virtual_ride.py`) and the session, so the
desktop app's member and a signed-in page get their watts and a guest gets in with shares (ready workouts are the
site's, no one's data) --, `GET /ftp`. The list
takes no date: it answers that window and the undated ones, and the page picks today's eight days by
the rider's own calendar -- so its address is the same every day and the app's copy of it serves offline. The app keeps
copies of these reads (`desktop/lib/copies.js` `COPIED` grows `training/...`), and `trainer/protocol.py`
`APP_FEATURES` gains `training`.

## Algorithms

- **Critical power (FR-712-040)**: for each of 180, 240, 300, 480, 600, 900, 1200 s the best measured peak over the
  last 90 days, from hard rides only -- site rides with `power_source = measured`, service rides with
  `measured_power`, whose peak 20 min >= 0.85 x the reference FTP or peak 5 min >= 1.0 x it (the reference: the
  accepted FTP, else intervals.icu's starting value; with neither, no estimate); with at least three lengths, least
  squares of P = W'/t + CP over (1/t, P); kept only when W' is 80 to 800 J/kg of the weight logged at that date (2 to
  60 kJ with none) -- bounds by body weight, so a child's few kJ count (research R5 checks them against published
  values) -- and the fit's coefficient of determination is at least 0.95; the estimate is CP, rounded
  to the watt. Made after every measured ride and on opening Training (the window moves with the days), kept once a
  day, a later estimate that day replacing the earlier; the hard ride that raised a best is named as the reason.
- **Test rules (FR-712-031)**: ramp 0.75 x peak 1 min; twenty 0.95 x peak 20 min; two by eight 0.90 x peak 8 min, read
  from the test ride's own peaks -- only a test ridden with measured power; on estimated power or in demo mode it
  proposes nothing and the results say why.
- **Proposals (FR-712-041)**: proposed when |new - reference| / reference > 1% (the reference: accepted, else the
  starting value); a test's result with nothing accepted is proposed as it is; accepting writes an `accepted` value. A
  recomputation that no new ride fed proposes nothing; a waiting test result is replaced only by a later test, or by an
  estimate a ride after the test changed.
- **Threshold heart rate (FR-712-043)**: 0.95 x mean HR over the best 20 minutes of power (`VirtualRide.peak_20m_hr`,
  worked out from the ride's track on save), when that 20-minute power is at least 0.9 x the reference FTP (the one
  FR-712-041 measures against: accepted, else the starting value; with neither, no estimate); the site's own rides only -- a service ride's sums have no heart rate over a stretch, and no stream is
  read. Research R2 checks the factor against the published 20-minute test practice before it ships. Zones: Coggan's
  five by share of the threshold heart rate, each bound the next zone's start (< 68, 68-<84, 84-<95, 95-<106,
  >= 106%), R2 checking them with the factor.
- **Calories (FR-712-071)**: measured power: kJ as kcal; a site ride on estimated power: its estimated kJ, marked an
  estimate (as `js/strava.js` already sends it); else the source's `calories`; else Keytel (2005) with heart rate, age
  (profile birth date), sex (profile gender) and weight (log at the ride's date), marked an estimate; else none. Demo
  rides count for nothing (`trainer.records.counted_rides`).
- **Dedup (FR-712-062)**: a service ride is the site's own when its id is in `trainer.IntervalsUpload`; else two rides
  are one when their UTC starts are within 5 min and their lengths within 10% (the maintainer's rule, 8.32): a site
  ride's start is `VirtualRide.started_at` (written on save as `finished_at` less the track's last point's time --
  pauses included -- and `finished_at - duration_s` for older rides), its length that span; a service ride's start
  `start_date`, its length `elapsed_time`. Among the site's rides and the service rides alike; the one kept: the site's
  ride, else the one with measured power, else the longer; the other is marked (`duplicate_of_ride` / `duplicate_of`)
  and left out of every sum and curve.
- **Days**: every day here is the member's own calendar day -- a ride's `ridden_on` (both kinds of ride), a weight
  entry's `day` and an estimate's day as the page or the ride gives its local date (the site's date only when none is
  given); weeks of the weekly volume run Monday to Sunday over `ridden_on`, and years are `ridden_on`'s.
- **Year curves (FR-712-081)**: for each calendar year of `ridden_on` the best of each peak over counted rides whose
  power counts (`power_counts` of both kinds of ride, FR-712-083), deduplicated.
- **A workout's status (FR-712-013)**, worked out on every read, nothing stored: done when a VirtualRide has it as its
  `workout` or a ServiceRide's `paired_event_id` is its `intervals_event_id` -- "early" or "late" beside done when that
  ride's day (the ride's start in the member's own calendar: a site ride's `ridden_on`, the local date the page posts
  with it -- `finished_at` alone, in UTC, would put an evening ride in the Americas or a 1 a.m. ride in Almaty on the
  wrong day --, a service ride's `ridden_on`, from its
  `start_date_local`) is before or after the workout's date; missed when the reader's `today` (sent by the Training
  page; the ride's list takes none and its page works the status out by the rider's own calendar from the dates it
  gets; the site's date when none is sent) is past the workout's date and it is not done; else planned. Undated: the count of
  rides with it.

## Integration

- **The ride's plan screen (FR-712-030)**: the list reads `/virtual-ride/training/workouts` beside the intervals.icu
  list; "Ready workouts" opens a grouped list; the own plan's editor (`renderPlanEditor`) and its controls leave the
  menu; the bike's chainrings and cassette controls stay where the bike's settings are.
- **The own plan (FR-712-033)**: the site converts it (`training/own_plan.py`), so it is there however Training is
  first reached: opening Training (the member's or their coach's), `GET /api/v1/training/workouts` and the ride's
  `GET /virtual-ride/training/workouts` call `convert(member)` first. It reads `TrainerSettings.data["plan"]["steps"]`;
  steps other than the built-in example's -- whose one home moves to `own_plan.EXAMPLE` with the editor gone (a test
  pins it to the page's old `defaultPlan()` steps; the page keeps only the chainrings' and cassette's defaults) --
  become "My plan" (source own_plan, unique per owner) -- each value clamped to the old editor's bounds (cadence 40 to
  140, minutes 0.5 to 60, gears 1 to the bike's), a malformed step skipped, the whole cut at FR-712-012's limits, and
  "My plan" saying what was changed; with nothing readable left, Training says the kept plan could not be read --
  never dropped unsaid (constitution IX) --, and `training.OwnPlanMoved(user)` records that it ran, so a
  deleted "My plan" is never made again and the settings blob is never written. The page never removes
  `settings.plan.steps` -- they are the conversion's source, read whenever it runs. The chainrings and the cassette
  stay in `settings.plan`. A guest's plan is not converted (a guest has no training).
- **Weight (FR-712-050)**: `GET /virtual-ride/settings` with no row answers `weight_kg` (the log's latest) beside the
  empty settings, and a page with no settings of its own sets its mass from it, pushing and logging nothing. An
  accepted `PUT /virtual-ride/settings` -- only an accepted one -- whose `mass` differs from the kept copy's appends (or
  replaces that day's) `WeightEntry` -- a first save carrying the page's default 75 kg with no kept copy logs nothing;
  Training's form writes the entry, `TrainerSettings.data["mass"]` and a new `saved_at`, so the page takes the copy
  (`js/site.js` takes a newer `saved_at`) -- only where a copy is kept: with none, the entry alone, and the page's
  first push (`base` 0) is kept with its `mass` set from the log's latest entry, not logged as a change, and answered
  `accepted: false` with that copy, so `takeSettings` adopts it with no change to the page (tests: a member who rode
  signed out keeps their bike, wheel, gears and height after typing their weight on Training, and the ride shows that
  weight and logs nothing new).
- **Saving a ride**: the ride posts `workout_id` / `ready_id`; the server keeps them -- an id that is not the member's,
  or no longer exists (a workout deleted while an offline desktop ride waited), is dropped and the ride saved without
  it, never refused: a refused ride would stay on the computer as refused --, writes `peak_20m_hr` with the
  peaks, marks any service ride already synced that is this ride's twin (FR-712-062: an offline desktop ride saved
  late, a head unit recording the same session), then runs estimates (FTP, threshold HR, test rule) in the same
  request. A sync marks twins the same way as rides arrive: the dedup runs on every save and every sync, both ways.
- **Coach notice (FR-712-004)**: `ManagedMember.training_told` -- false for every row the release finds, requests still
  waiting for the manager included (their consent never named training), true for requests made after it, whose
  consent page names training; shown on Training and in the profile while any of the member's accepted links is false (a request still waiting
  has no mentor yet: it stays false and shows once accepted); closing
  it in either place, or `POST /notice/seen`, sets all the member's links true.

## Research

- **R1** (done 2026-12-22): intervals.icu endpoints above verified on its OpenAPI description.
- **R2**: the threshold heart rate factor (0.95 of the 20-minute test's mean) -- confirm against a published source,
  else drop the line to "mean heart rate of the best 20 minutes" without a factor.
- **R3** (done): the own plan's example moves to one home, `training/own_plan.py`; the site converts.
- **R5**: the W' bounds by body weight (80 to 800 J/kg) against published values for adults and children, before the
  estimate ships; the bounds move to what they show.
- **R4**: whether intervals.icu honours a .zwo's `ftpOverride` when it imports a planned workout (R1 checked endpoints,
  not the ZWO import): sent workouts with steps in watts are checked against a test athlete's calendar before the send
  ships; if it does not, those go as an .erg file (absolute watts by minute, which intervals.icu also hands out) or with
  their shares only, and the spec's FR-712-015 says which.

## Testing

- Unit: steps validation and expansion; % FTP to watts; ZWO and FIT output (round trip through `trainer/zwo.py`);
  CP fit on known curves; test rules; proposals; calories; dedup; sync with recorded intervals.icu answers (no network);
  access rules (owner, mentor, stranger, ended mentorship); API per operation; the own plan conversion; weight sync.
- e2e: Training on 360 px and desktop in ru/kk/en; the coach switch; a workout composed and saved; ready workouts;
  the ride's plan screen lists and rides a site workout and a ready one; a guest sees ready workouts only.
- `tests/test_role_matrix.py` grows the training rules.

## Delivery

One branch and PR; commits per change (models, steps, files, estimates, sync, API, page parts, ride changes, texts,
specs/site). The 100th commit starts a PR on this branch; reviews compare the last PR with main.

After the deploy that brings Training, `manage.py training_from_rides` (dry run first: `--dry-run`) gives the rides
saved before it what a ride saved now gets -- its start, work and heart rate over its best 20 minutes from its track --
reads intervals.icu's FTP for every member who connected it, and makes each member with a starting value their FTP
history: an estimate a day ridden and the threshold heart rate, today's estimate alone proposing. Run again, it writes
the same: a member who gets a starting value later gets their history from the next run.

## Complexity Tracking

| Choice | Why | Simpler option rejected because |
| --- | --- | --- |
| A new app | training is the site's, not the virtual ride's (runs one day) | putting it in `trainer` would tie it to the ride |
| Sums only of service rides | disk (the maintainer, 8.33) | tracks would fill the disk |
