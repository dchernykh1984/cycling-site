# Tasks: Training (#712)

Order of work; each line is one commit or a few. [P] parts can go in any order inside their phase.

## Phase 1 -- the app and its data
- T001 `training` app, its models and migration (Workout, ReadyWorkout, FtpValue, ThresholdHr, WeightEntry, ServiceRide,
  OwnPlanMoved);
  `accounts.ManagedMember.training_told` (false for every row at the release, waiting requests included)
- T002 VirtualRide: `workout`, `ready_workout`, `peak_20m_hr`, `started_at`, `ridden_on` (the page posts its local
  date), `work_kj` (the track's power summed, as `trainer/strava.py` sums it, so Progress never reads tracks); written
  on save with the peaks
- T003 `training/access.py`: whose training a reader sees and changes (the member and their mentor, nobody else); role matrix
- T004 `training/steps.py`: validation, repeats, % FTP to watts, limits; unit tests
- T005 [P] `zwo_out.py` and `fit_out.py` (a ramp as one step a minute in .fit); round-trip tests
- T006 [P] `estimates.py`: CP fit, test rules, threshold HR and its five zones, proposals; tests; research R2 (the
  threshold heart rate factor, the zones) and R5 (W' bounds) settled first, their sources in the plan
- T007 [P] `calories.py`; tests
- T008 the first ready workouts (data migration); modeltranslation for names and descriptions; cue texts per
  language inside the steps' JSON (`text_ru`, `text_kk`, `text_en`)

## Phase 2 -- the API
- T009 the step format completed from training_plan_generator (decision 20): parts, names, ranges, heart rate,
  metres and open steps in `steps.py`, `fit_out.py`, `zwo_out.py`; a workout's description; TSS; tests
- T010 `/api/v1/training/` workouts, copy-to, files; tests
- T011 ready workouts (read; owner writes; take); tests
- T012 FTP, threshold HR, weight; `POST /notice/seen`; tests
- T013 progress and records; tests
- T015 a training_plan_generator plan file taken in (`training/plan_file.py`, `POST /workouts/import`, the page's
  button); tests
- T014 `/api/v1/virtual-ride/training/` reads for the ride; the ride's save takes
  workout / ready ids (one not the member's, or gone, dropped and the ride still saved; a test), writes `started_at`,
  `ridden_on` and `peak_20m_hr`, marks a synced service ride that is its
  twin (FR-712-062), runs estimates; the ride's results say why a test proposed no FTP

## Phase 3 -- intervals.icu
- T020 sync: the week and the history a year a request (sums, peaks; cycling types only, `CYCLING`; Strava skipped;
  FR-712-065's limits, each year once an hour), dedup; a synced ride paired with an FTP test proposes an
  FTP by the test's rule (twins skipped); a sync that brought measured-power rides runs the estimate at its end;
  recorded answers in tests
- T021 send a workout (.zwo; `?date=` required for an undated one, becoming its date -- a test; a new event by uid
  upsert, a workout with an event already updating that event in place)
  and fetch one, dated by the event's `start_date_local` (a test) (a .zwo's steps kept as it gives them: shares of FTP, or watts where it names its own FTP in
  `ftpOverride`; the event's id kept); research R4 (does intervals.icu
  honour `ftpOverride`) settled before the send of workouts with watts ships
- T022 intervals.icu FTP as the starting value; other services' FTP points within 10%

## Phase 4 -- the page
- T030 menu item; `/<lang>/training/` with Plan, Progress, Records; coach's member switch; the one-time notice
- T031 Plan: the list, statuses, the editor (steps, repeats, cues), take a ready workout, copy to a member, services row
- T031b the owner's editor of ready workouts: the same editor with group, test rule and three languages for name,
  description and cue texts; hide and show
- T032 Progress: FTP W and W/kg with proposals and accept, threshold HR, weight with its form, weekly volume, calories;
  "Fetch the whole history" with its line about the past years' curves
- T033 Records: route bests, peaks, year curves 2D and 3D, tables
- T034 profile: the virtual ride section becomes a summary with a link; mentorship texts; the mentor notice beside
  the mentor, closed there or on Training

## Phase 5 -- the virtual ride
- T040 plan screen: site workouts, "Ready workouts" grouped, guests ready only; intervals.icu events that are site
  workouts left out of its list; every workout rides with the one FTP of FR-712-034
- T044 the ride's engine (`js/ride.js` Work) rides FR-712-036's steps: a range's middle and the range shown, cadence
  and heart-rate ranges coloured, a distance step ended by its metres, an open step until the rider presses on, cues
  by their step, the part and the name on the step's plate; the .zwo the ride brings from intervals.icu read the same
  way; e2e
- T041 own plan editor leaves the ride; `training/own_plan.py` converts a kept plan into "My plan" once per member
  (`OwnPlanMoved`), called by Training and both lists; the example's steps move there; gears stay
- T042 weight: the settings' copy written from the log; a change logged; the first push to an account with no kept
  copy kept with the log's mass and answered not accepted, so the page takes it; the settings read with no row carries
  `weight_kg`, which a page with no settings of its own takes (a test); only an accepted push logs; the ride's mass
  field takes tenths
  (`step="0.1"`, `inputmode="decimal"` so a phone's keypad has the point), as the log keeps them
- T043 records window links to Training; the app keeps copies of the training reads (`copies.js`), rides offline;
  `APP_FEATURES` gains `training` and the app hides the site's workouts where the site lacks it; desktop tests

## Phase 6 -- words, specs, tests
- T050 ru / kk / en for the page, the ride, the notices
- T051 specs/site/training.md; accounts.md, site-shell.md, api.md
- T052 e2e: page on phone and desktop, coach, ride plan screen, a guest riding a ready workout (the ready reads open
  without signing in, a signed-in member and the app's token still read as themselves; the role matrix pins both)
