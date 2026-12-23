# Feature Specification: Watching another rider through their eyes on the virtual ride

**Feature Branch**: `715-watching-riders`

**Created**: 2026-12-22

**Status**: Decided with the maintainer on 2026-12-22; built in the same pull request

**Input**: Issue #715, and the maintainer's own words for it, which win where the two differ: "the event's creator
and admins and above can click another participant in the table of riders nearby and see the ride through their eyes;
the views can be switched, but the lock and the other controls cannot be worked -- watching only." Later the same day:
"there must be a control that brings the view back to oneself, and it must be plain that this is not the watcher's own
ride but watching another member -- and whom."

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
- Q: The watcher's own ride? -> A: It goes on as it was -- their trainer, their power, their ride saved as always; the
  lock's and the gears' controls are hidden while watching, and a lock that holds keeps holding.
- Q: A phone? -> A: Only where the table shows: wider than 640 px and taller than 520 px. Nothing changes on a phone.
- Q: The way back, and a watched rider who goes? -> A: A line "You are watching: Name" with a button "Back to me";
  one's own row in the table goes back too. The watched rider gone or grey: the camera comes back by itself, saying
  "Name: no connection".
- Q: An admin in the desktop app? -> A: The app's token gives a participant's powers (FR-DSK-010): an admin there
  watches the riders of their own events and rides alone; everyone only on the site. No exception.
- Q: Stop for a review of this spec before the code? -> A: No: the spec and the code in one pull request.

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
2. **Given** a watchable rider's row clicked, **Then** the camera follows that rider in the view chosen; the HUD shows
   their speed, power, cadence and distance; the table is centred on them; a line in the column under the figures says
   "You are watching: Name" and holds "Back to me".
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
- A free rider watched may have started anywhere on the route: their distance is their place on the lap, which the site
  knows; a rider of the watcher's own ride or race is shown their distance from its start, as the watcher's own.
- The watcher's own lock on: it keeps holding. E, + and -, the gears' [ and ], the demo's W, S and arrows and a
  workout's arrows do nothing while watching; V, P and Space work as always.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The site decides who may watch whom (`trainer/live.py`, `watchable_by`): an admin and up
  (`roles.WATCH_ANY_RIDER`) any rider they see; anyone else the riders of a ride or race they host, or that an event of
  theirs (`submitted_by`, not deleted) holds -- the event it is raced for, or the one whose page opens it. A free rider
  is watched by admins alone.
- **FR-002**: `POST /presence` says of each rider it gives whether the asking member may watch them (`watchable`); a
  grey rider (`away`) never. The presence schemas are the desktop app's protocol: it moves to CURRENT 2, OLDEST 1 --
  an older app rides on, never watching.
- **FR-003**: Through the desktop app's token a member has a participant's powers (FR-DSK-010): the host's and the
  author's riders alone.
- **FR-004**: On the page, a watchable rider's row of the table is a button, marked by an eye in a column of its own,
  the eye said in words over the table ("watch their ride") while one shows in its rows; pressing it
  watches the rider the press began on, let go anywhere over the table, however the rows move meanwhile; let go off
  the table, or a touch the browser takes for a pan, it watches nobody and leaves no row in focus. While watching, the watcher's own row is a
  button back. Pressed by the keyboard, the focus goes on to "Back to me", and back to the rider's row.
- **FR-005**: Watching, the camera follows the watched rider in the view chosen, the four views and V going round them;
  the HUD shows their speed, power, cadence and distance -- from the start of the watcher's ride or race for one of its
  riders, else their place on the lap --, the grade, the wind and the street where they are; the time and the metres
  climbed read a dash; the table is centred on them, its gaps theirs; the mini-map and the profile mark them.
- **FR-006**: While watching, the controls of the watcher's own ride are hidden and their keys do nothing: the lock and
  its steps, the gears, the demo's power, a workout's target and steps, the search for devices; the heart rate's and
  the gear's plates, the power's devices and the own ride's average go too, with the own ride's cool-down line and a
  kids' map's own count of stars; the own lap, checkpoints and lines crossed, the own segments' and laps' results and
  the sights beside the own road are neither said nor heard, the results and the timing kept all the same. Back from watching, the own figures shown as their mean
  over the last seconds begin anew. The view, the snapshot and the pause stay.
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
- **FR-010**: The watched rider is not told, and nothing new about them leaves the site.
- **FR-011**: Nothing changes on a phone (the table is not shown there).

### Key Entities

- **Rider in view**: the watched rider, else the page's own (`js/watch.js`, `inView()`).
- **`RiderOut.watchable`**: the site's word, each answer, that the asking member may watch the rider.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Unit tests pin `watchable` for a ride's host, an event's author through both of the event's links, an
  admin, a participant, the desktop app's token, a grey rider and a deleted event; `tests/test_role_matrix.py` has the
  admin's row.
- **SC-002**: Playwright tests: a watchable row moves the camera and names the rider; "Back to me" and the own row go
  back; a row not watchable is no button; the own ride's keys do nothing while watching; a rider whose state stops
  coming brings the camera back with its line.

## Assumptions

- Issue #714 (another pull request) adds W/kg and, to some, the heart rate to `/presence`; once it is merged this
  pull request is rebased on it and shows them while watching.
- A workout together (#723, merged) rides the road as a ride together does: its host -- the coach who gathered it --
  watches its riders as a ride's host does (`tests/test_virtual_ride_watch.py`). While watching, the watcher's own
  workout's target and steps are put away (FR-006); whether a coach should see the watched rider's step, and whether
  the watcher's own step cues should be said over the watched ride, are open questions for the maintainer.
- No key goes back to one's own view: watching begins with a click, and the button sits where the pointer is.
