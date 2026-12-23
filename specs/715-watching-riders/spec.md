# Feature Specification: Watching another rider through their eyes on the virtual ride

**Feature Branch**: `715-watching-riders`

**Created**: 2026-12-22

**Status**: Decided with the maintainer on 2026-12-22 and 2026-12-23; built in the same pull request

**Input**: Issue #715, and the maintainer's own words for it, which win where the two differ: "the event's creator
and admins and above can click another participant in the table of riders nearby and see the ride through their eyes;
the views can be switched, but the lock and the other controls cannot be worked -- watching only." Later the same day:
"there must be a control that brings the view back to oneself, and it must be plain that this is not the watcher's own
ride but watching another member -- and whom." Once issue #714's figures were merged (2026-12-23): "make every field
visible; whatever is still not built, build it."

## What the code did (main at 3adf36cbe)

- While riding, the page sends its rider's state about once a second (`POST /api/v1/virtual-ride/presence`, a
  `LiveRider` row) and gets back the riders it sees on the road (`trainer/live.py`, `riders_beside`): route, mode,
  metres, speed, cadence, power, lane, finish, drag area, height, kit, headlight, bib. No heart rate, weight or gear.
- The table of riders nearby (`#board`, `js/hud.js`) lists the rider and up to six around them, with the gap in
  seconds and the power each rides at; it is hidden on a phone (up to 640 px wide, or up to 520 px tall) and while no
  one else rides. Its rows are not controls.
- The camera follows the page's own rider alone (`js/camera.js`). The riders drawn (`js/pack.js`, within 220 m), the
  gaps on their name tags (`js/tags.js`), the sounds of a place and of the tyres and the speed's blur are counted from
  the own rider.

## Clarifications

### Session 2026-12-22

- Q: Where is a rider watched from? -> A: From one's own ride, as the task says: the watcher rides -- or stands in the
  demo at 0 W -- and clicks a row of their own table of riders nearby. No spectator without a ride of their own, no list
  of who rides now, no consent box, no secret links: the issue's larger design is not built.
- Q: Who may watch whom? -> A: The author of the calendar event that holds a ride or race, whatever their role, its
  riders; the host of a ride or race, its riders; admins and the owner, anyone in their table, free riders too. A
  mentor (#315) as such does not. Bots are never watched.
- Q: Does the watched rider know? -> A: No. Nothing new about them leaves the site: the watcher gets what anyone on
  that road gets.
- Q: What does the HUD show? -> A: Only what the site already sends of the rider: their speed, power, cadence and
  distance, the table of riders nearby centred on them; the heart rate's, the gear's and the lock's plates hidden. The
  fields issue #714 adds (W/kg; the heart rate, to some) come into watching in this pull request once #714 is merged.
  (Superseded on 2026-12-23: see below.)
- Q: The watcher's own ride? -> A: It goes on as it was -- their trainer, their power, their ride saved as always; the
  lock's and the gears' controls are hidden while watching, and a lock that holds keeps holding.
- Q: A phone? -> A: Only where the table shows: wider than 640 px and taller than 520 px. Nothing changes on a phone.
- Q: The way back, and a watched rider who goes? -> A: A line "You are watching: Name" with a button "Back to me";
  one's own row in the table goes back too. The watched rider gone or grey: the camera comes back by itself, saying
  "Name: no connection".
- Q: An admin in the desktop app? -> A: The app's token gives a participant's powers (FR-DSK-010): an admin there
  watches the riders of their own events and rides alone; everyone only on the site. No exception.
- Q: Stop for a review of this spec before the code? -> A: No: the spec and the code in one pull request.

### Session 2026-12-23

- Q: With #714 merged, what does the HUD show? -> A: Every field, and what the site did not send yet is built: the
  watched rider's HUD is theirs -- speed, power, cadence, distance, time, climbing, the pulse and its zone, the gear,
  the lock, the average under the power, a workout's step's target and its list of steps --, the table of riders
  nearby with the figures the watcher chose in it (#714), centred on them.
- Q: A coach watching a trainee in a workout together: are the coach's own step cues said over the watched ride? ->
  A: Yes: "the coach rides his own plan like everyone else".
- Q: The watched rider's step target? -> A: Shown.
- Q: The pulse? -> A: By #714's rule: only to a rider of the same event, never in a free ride without one; the
  watcher sees it where the table would show it to them, and the zone with it.
- Q: The list of steps, the lock, the average, the pulse's zone? -> A: All shown; the lock to see, never to press.
- Q: Who gets the new figures (the time, the climbing, the gear, the lock, a workout's step and its target)? -> A: Only
  a member who may watch the rider: a step's target in watts with its share of the threshold power tells the threshold
  power, and nobody else's page shows them.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - An event's author watches a rider of its ride (Priority: P1)

An organizer rides in the ride together their event holds. In the table of riders nearby they click one of its riders:
the camera rides with that rider, the HUD shows that rider's figures, and a line says whom they watch, with "Back to
me" beside it.

**Why this priority**: it is the feature: an organizer or a coach looks at how their riders ride.

**Independent Test**: two members on one ride's road, the event's author and a rider of the ride; the author's
`/presence` names the rider `watchable`; on the page, clicking their row moves the camera to them and names them.

**Acceptance Scenarios**:

1. **Given** the author of the event that holds a ride, riding where its riders ride, **When** `/presence` answers,
   **Then** each of the ride's riders it gives is `watchable`.
2. **Given** a watchable rider's row clicked, **Then** the camera follows that rider in the view chosen; the HUD is
   theirs as their own page shows it -- speed, power, cadence, distance, time, climbing, the pulse and its zone where
   the site gives the pulse, the gear, the lock, the average, a workout's target and list --, nothing of it to press;
   the table is centred on them; a line in the column under the figures says "You are watching: Name" and holds "Back
   to me".
3. **Given** "Back to me" pressed, or the watcher's own row clicked, **Then** the camera is on the watcher's own rider
   again and the HUD is theirs.
4. **Given** the view button or V while watching, **Then** the four views go round the watched rider.

---

### User Story 2 - An admin watches anyone on their road (Priority: P1)

An admin riding free on a route sees free riders and rides together on it: each of them is watchable.

**Independent Test**: an admin and a participant riding free on one route; the admin's `/presence` names the
participant watchable, the participant's names the admin not.

**Acceptance Scenarios**:

1. **Given** an admin riding free beside a free rider, **Then** that rider is `watchable` for them.
2. **Given** the same admin through the desktop app's token, **Then** they are not: the app gives a participant's
   powers.

---

### User Story 3 - Nobody else watches (Priority: P1)

A participant riding beside others, who hosts nothing and wrote no event of theirs, watches no one: no row of theirs is
a control, and the site says `watchable: false` of everyone.

**Acceptance Scenarios**:

1. **Given** a participant beside a free rider or a stranger's ride, **Then** nobody is `watchable` for them.
2. **Given** a ride's rider whose page went off (grey, `away`), or a bot, **Then** they are never watchable.

---

### User Story 4 - The watched rider goes (Priority: P2)

**Acceptance Scenarios**:

1. **Given** the watched rider's page closed, their state older than 6 s, or them grey or gone from the road, **Then**
   the camera is back on the watcher's rider and a line says "Name: no connection".
2. **Given** the watcher's own ride ending -- its results, or the menu --, **Then** watching ends with it.

### Edge Cases

- A watched rider finishes a race and cools down: still watched. One who saves and leaves goes from the road: back.
- A watched rider far along the route: the riders drawn, the name tags' gaps, the sounds of the place and the tyres and
  the speed's blur are those of the rider in view.
- A window narrowed to a phone's size while watching: the table goes, the line and its button stay.
- A free rider watched may have started anywhere on the route: their distance is the one their page counts from their
  own start (`ridden_m`, #714), their place on the lap from an older page; a rider of the watcher's own ride or race is
  shown their distance from its start, as the watcher's own.
- A watched rider on an older page or app sends no HUD of their own: their time and climbing read a dash, their pulse's
  zone, gear, lock, average and workout are not shown.
- A watched rider's workout: the dozen steps its list shows come with each presence, from three before the step ridden
  on; its target's plate keeps the widest words of the steps seen while watched, so the plates beside it stay put.
  Ridden to its end, its list stays as it ended, the target put away, as on their own screen.
- The watched rider's pulse and gear plates stay, a dash, while their strap and shifter are on and silent, and their
  lock keeps its room wherever their own plate keeps it: nothing moves as their devices drop out or their lock opens.
- The watcher's own lock on: it keeps holding. E, + and -, the gears' [ and ], the demo's W, S and arrows and a
  workout's arrows do nothing while watching; V, P and Space work as always.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The site decides who may watch whom (`trainer/live.py`, `watchable_by`): an admin and up
  (`roles.WATCH_ANY_RIDER`) any rider they see; anyone else the riders of a ride or race they host, or that an event of
  theirs (`submitted_by`, not deleted) holds -- the event it is raced for, or the one whose page opens it. A free rider
  is watched by admins alone.
- **FR-002**: `POST /presence` says of each rider it gives whether the asking member may watch them (`watchable`); a
  grey rider (`away`) never. The presence schemas are the desktop app's protocol: it moves to CURRENT 4 (3 is #714's),
  OLDEST 1 -- an older app rides on, never watching, its riders watched with what the table shows of them.
- **FR-003**: Through the desktop app's token a member has a participant's powers (FR-DSK-010): the host's and the
  author's riders alone.
- **FR-004**: On the page, a watchable rider's row of the table is a button, marked by an eye in a column of its own,
  the eye said in words over the table ("watch their ride") while one shows in its rows; pressing it
  watches the rider the press began on, let go anywhere over the table, however the rows move meanwhile; let go off
  the table, or a touch the browser takes for a pan, it watches nobody and leaves no row in focus. A press asks the site
  at once for the rider's HUD, naming them watched (FR-012), and the camera and the HUD go over to them together once
  its answer comes -- at once with no site to ask, and after 3 s without an answer --, so the HUD is theirs whole from
  its first frame. While watching, the watcher's own row is a button back. Pressed by the keyboard, the focus goes on
  to "Back to me", and back to the rider's row.
- **FR-005**: Watching, the camera follows the watched rider in the view chosen, the four views and V going round them;
  the HUD is theirs: their speed, power and cadence; their distance -- from the start of the watcher's ride or race for
  one of its riders, else from their own start as their page counts it --; their ride's time and metres climbed; their
  pulse where the site gives it (#714: a rider of the same event) with its zone; the gear they ride; their lock shut
  while their trainer holds a power, coloured by how it keeps it, the power held under it in a ride; the line under the
  power (the ride's average power, a workout step's average cadence); a workout's plate -- the step's target, the
  cadence and pulse it asks, what is left of it and the next -- and its list of steps, the figures coloured against the
  target; the grade, the wind and the street where they are. What their page does not send reads a dash, its plate put
  away. The table, with the figures the watcher chose (#714), is centred on them, its gaps theirs; the mini-map and the
  profile mark them.
- **FR-006**: While watching, the controls of the watcher's own ride are hidden and their keys do nothing: the lock and
  its steps, the gears, the demo's power, a workout's steps (the watched rider's lock steps and step buttons are put
  away, their places kept), the search for devices; the power's devices go too, with the own ride's cool-down line and
  a kids' map's own count of stars; the own workout's step cues are still said, the coach riding their own plan; the
  own lap, checkpoints and lines crossed, the own segments' and laps' results and the sights beside the own road are
  neither said nor heard, the results and the timing kept all the same. Back from watching, the own figures shown as
  their mean over the last seconds begin anew, and the own workout's plate and list, running or over, are drawn as
  the own ride has them. The view, the snapshot and the pause stay.
- **FR-007**: A line in the column under the ride's figures, as the cool-down's is drawn, says "You are watching:
  Name" and holds "Back to me"; the watched rider's row is the table's marked one.
- **FR-008**: Watching ends by "Back to me" or the watcher's own row; by itself when the watched rider's state is older
  than 6 s, or they are grey or gone ("Name: no connection"); when the site no longer names them watchable; at the
  watcher's own race's finish, its result said in their own view; and with the watcher's ride, at its results or the
  menu.
- **FR-009**: The riders drawn, the name tags' gaps, the sounds of the place and the tyres, the speed's blur, a kids'
  map's animals, its stars drawn taken and heard, and in the desktop app the sun's shadows and the far shade count from
  the rider in view; a time trial's ghost watched is drawn whole; the watched rider's own name tag is not drawn; in the desktop app
  their beam lights the road on medium and high.
- **FR-010**: The watched rider is not told. Nothing about them beyond what the road already shows reaches a member
  who may not watch them; the site keeps no record of who watches whom.
- **FR-011**: Nothing changes on a phone (the table is not shown there).
- **FR-012**: A rider's page sends what its HUD shows with its presence (`PresenceIn.watch`: the time, the climbing,
  the pulse's zone and whether a strap is on, the gear ridden -- all unknown while a shifter tells none --, the lock as
  its plate shows it (its room, open, shut), the power a ride's lock holds and the plate's colour, the ride's average
  power, and in a workout -- under way or over -- the dozen steps its list shows with where the rider is in the step
  and the workout, a step's name cut to 80 letters), each figure within the site's bounds; the site keeps it with the
  rider (`LiveRider.watch`) and gives it back (`RiderOut.watch`) only to a member who may watch them and watches them
  now -- the watcher's page names whom (`PresenceIn.watching`) --, the pulse's zone and its strap only where the pulse
  goes too (`live.figures_for` with `watchable_by`). A HUD the site cannot take is dropped and the rest of the presence
  kept; a page that sends none leaves none from before.

### Key Entities

- **Rider in view**: the watched rider, else the page's own (`js/watch.js`, `inView()`).
- **`RiderOut.watchable`**: the site's word, each answer, that the asking member may watch the rider.
- **`Watched`** (`api/endpoints/virtual_ride.py`): a rider's HUD as their page sends it and a member who may watch them
  gets it; `WatchedPlan` and `WatchedStep` within it.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Unit tests pin `watchable` for a ride's host, an event's author through both of the event's links, an
  admin, a participant, the desktop app's token, a grey rider and a deleted event; `tests/test_role_matrix.py` has the
  admin's row.
- **SC-002**: Playwright tests: a watchable row moves the camera and names the rider; "Back to me" and the own row go
  back; a row not watchable is no button; the own ride's keys do nothing while watching; a rider whose state stops
  coming brings the camera back with its line.
- **SC-003**: Unit tests pin the HUD to a member who may watch alone, the pulse's zone where the pulse goes, a HUD the
  site cannot take dropped with the presence kept; Playwright tests the HUD shown whole and nothing of it to press, a
  watched workout's target and list, the own workout shown again running or over, and what the page sends.

## Assumptions

- Issue #714 (merged) gives W/kg, the distance ridden and, to a rider of the same event, the heart rate in
  `/presence`, by one rule (`live.figures_for`); watching takes them through the same rule.
- A workout together (#723, merged) rides the road as a ride together does: its host -- the coach who gathered it --
  watches its riders as a ride's host does (`tests/test_virtual_ride_watch.py`), each rider's step and its target on
  the coach's screen, the coach's own step cues said as they ride their own plan.
- No key goes back to one's own view: watching begins with a click, and the button sits where the pointer is.
