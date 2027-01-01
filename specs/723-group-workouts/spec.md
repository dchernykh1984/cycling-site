# Feature Specification: A workout together on the virtual ride

**Feature Branch**: `723-group-workouts`

**Created**: 2026-12-22

**Status**: Decided with the maintainer on 2026-12-22 and 2026-12-23; both scenarios built in this pull request -- the second
(a workout the creator sets for all, in shares of each rider's FTP) to follow in it once #712 is merged

**Input**: Issue #723 (task 2 of the maintainer's list). Besides a race and a ride together, a workout together:
everyone starts at once on one route, and each rides their own workout.

## What the code does now (main at 3adf36cbe)

- A group on the virtual ride is a ride together (`GroupRide.Kind.RIDE`, gathered in Free ride) or a race
  (`GroupRide.Kind.RACE`, gathered in Race). A page set to Workout gathers nothing: "In a workout everyone rides their
  own plan, so riding with friends does not work here".
- A workout alone rides the member's own plan (gears and cadence) or an intervals.icu workout, its steps from the start
  of the ride; a short route repeats in laps; past its last step the rider rides on freely.
- A ride together shares the road with the free riders on its route (`live.riders_beside`); a race, and a ride an
  invite-only or hidden event holds (#716), ride apart.
- The group schemas are the desktop app's protocol (`trainer/protocol.py`, version 1): a new kind changes them.

## Clarifications

### Session 2026-12-22

- Q: Whom do a workout together's riders see on the road? -> A: As a ride together: the free riders on the route
  too; one an invite-only or hidden event holds rides apart, as such a ride does.
- Q: How does a rider choose their workout? -> A: As for themselves, in Workout: the same choice as a workout alone
  (now their own plan or an intervals.icu workout; after #712 its list). The group sets only its route and start; the
  workout may be changed until the start.
- Q: When does each one's workout start, and may one join late? -> A: As a ride together: everyone starts at the
  group's start and the workout runs from it; a latecomer joins by a ride together's rules, their workout from when
  they ride.
- Q: The desktop app's older versions? -> A: They do not list workouts together (they would take one for a race);
  rides together and races ride on in them as before; a new app version comes with this change.
- Later, in this pull request, once #712 is merged: the creator sets one workout for all, in shares of each rider's FTP,
  with a cadence and, where the site keeps one, shares of the rider's maximum heart rate.

### Session 2026-12-23 (after #712 was merged)

- Q: Where does the creator take the workout for all from? -> A: The one the organizer points to -- the workout picked
  in block 2, theirs from Training or a ready one. One set in watts, not in shares of FTP, is warned of where it is
  gathered, in block 3; and block 3 is renamed from "With friends" to "Group rides".
- Q: A rider with no FTP, the workout in shares of it? -> A: Asked for their FTP in a window as they try to start; typed,
  it is kept; not typed, it is asked for again -- the workout does not start without one.
- Q: The creator edits their workout afterwards? -> A: The group rides the copy taken as it was gathered.
- Q: Who may set one workout for all? -> A: Anyone who gathers, as the workout together itself.
- The maximum heart rate: the site keeps none (#712 keeps a threshold heart rate), so no shares of it, as the
  maintainer said ("if not, no need").

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Friends ride their own workouts together (Priority: P1)

A member sets the virtual ride to Workout, picks their workout and gathers a workout together on a route at 19:00. Two
friends, each in Workout with a workout of their own, join it. At 19:00 all three start on the route together; each
rides their own steps, sees the others on the road and, past their last step, rides on freely until they end the ride.

**Independent Test**: a workout together is gathered in Workout, listed and joined; its riders' saved rides are
workouts with the group.

**Acceptance Scenarios**:

1. **Given** a page set to Workout, **When** its member gathers, **Then** the group is a workout together: no event,
   no time trial, no finish of its own.
2. **Given** a link to a workout together and a page set to another mode, **When** it opens, **Then** the page turns
   once to Workout.
3. **Given** a workout together under way, **When** a free rider rides its route, **Then** they see its riders and are
   seen by them; one an invite-only event holds rides apart.

### User Story 2 - An older desktop app is not misled (Priority: P2)

A member on an app built before this change opens the lobby: workouts together are not in it, and a link to one says
it is missing; rides together and races are listed and ridden as before.

### Edge Cases

- A late joiner's workout starts when they start riding, not from the group's start.
- A member whose workout cannot be ridden yet (an intervals.icu workout still loading) is told so at the start, as alone.
- Saved, a workout together's ride is a workout (`VirtualRide.Kind.PLAN`) with its group: it counts where a workout
  alone counts; no protocols, no places. Ridden on a workout for all, it is that workout ridden whatever the page sends:
  linked to the ready one it was copied from, the creator's own for the creator alone (no one else's ride is linked to
  it), and an FTP test's rule, as copied, proposing every rider's FTP (review, cycle 2).
- A workout together repeated (an event's, the desktop app's form) is gathered with its workout for all set again:
  block 3 on "All ride", block 2's pick on what the group was copied from (`workout_id`, `ready_id` in its
  `workout`); a workout no longer the creator's leaves block 3 asking for one.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A third kind of group, a workout together (`GroupRide.Kind.PLAN`, "plan"), is gathered on a page set to
  Workout. It starts everyone at once and has no event of its own and no time trial: the site refuses those (422).
- **FR-002**: Each member rides the workout they chose for themselves in Workout; the group sets only its route, its
  start and its wind.
- **FR-003**: Its start, joining and leaving are a ride together's: its riders start at its start, a latecomer joins
  by the same rules, and it has no finish -- it laps as long as they ride, ended from the pause.
- **FR-004**: On the road it is a ride together (`live.riders_beside`): its riders see each other and the free riders
  on its route and are seen by them; one an invite-only or hidden event holds rides apart (#716).
- **FR-005**: The lobby's card, its share line, the list of who is on the page and a saved ride's history name it a
  workout together in ru, kk and en.
- **FR-006**: The group schemas take the new kind, so the protocol moves to 2 (`protocol.CURRENT`, the pinned hash and
  the page's `js/protocol.js`), its oldest staying 1. `GET /api/v1/virtual-ride/groups` and `GET .../groups/{id}`
  leave workouts together out unless the request names `protocol` 2 or more, as the page does.
- **FR-007**: Through the API as on the page: `POST /api/v1/virtual-ride/groups` with `kind` "plan".
- **FR-008**: One workout for all (the second scenario): block 3 offers "Each rides their own" or "All ride the one
  picked in block 2" ("All ride the same one" since #786, the line under it naming it) -- the member's own workout from
  Training or a ready one (`workout_id` or `ready_id` in
  `POST /groups`, a workout together's alone, 422 otherwise; 404 for a workout not theirs). The group keeps a copy
  of its name and steps as gathered (`GroupRide.workout`); its card says "Everyone rides" and its name; each rider is
  given it in their own watts (`GroupOut.workout`: `training.steps.expand` with their FTP, `needs_ftp` when they have
  none, `in_watts` for a step in watts) and rides it, not their own. An intervals.icu workout -- its steps in the
  creator's watts -- and none picked set nothing: block 3 says so on the warning colour and gathers nothing; a
  workout in watts is warned of there too, everyone riding the same watts. A creator with no FTP sets one in shares
  of FTP too: block 2 lets a workout greyed for want of an FTP be picked while block 3 sets one for all (riding it
  alone, it waits for an FTP and says so), and the creator is asked for theirs at its line like anyone (review,
  cycle 3). Block 3's choice is kept with the member's settings, the account's copy too, as its other boxes are
  (review, cycle 4).
- **FR-009**: A rider with no FTP, the workout for all in shares of it, is asked for theirs in a window as they come
  to its line, by any way; typed (30 to 1000 W), it is kept as their accepted FTP (`POST /api/v1/virtual-ride/training/
  ftp`, `source` "typed": the one place an FTP is typed, #712's FTP rule bent by the maintainer -- and only by a
  rider with none: one with an FTP kept is refused, 409, and the window then rides by that one) and the group read
  again in their watts; closed, the workout does not start, the window coming again. "By any way" is Start too: Start
  rides a workout together before it weighs the rider's own workout, which a workout for all does not need. The window
  saves once however often pressed and gives the focus back to what opened it; it stays until the group is read
  again in the rider's watts -- the ride's own entry asking for nothing meanwhile -- and goes as a ride starts, a ride
  entered meanwhile never entered twice (review, cycle 3); closed while its save is out, it starts nothing, nor a ride
  already under way (review, cycle 4).
- **FR-010**: The setup page's third section is "Group rides" (`sec.friends` in the trainer's text files, its Russian
  and Kazakh there): it gathers rides, races and workouts together.

### Key Entities

- **GroupRide**: `kind` -- "ride", "race" or now "plan", a workout together; `workout` -- its one workout for all,
  copied as gathered, or none.
- **FtpValue** (#712): an accepted one with `source` "typed", the rider's own word (FR-009).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A workout together is gathered, joined and ridden from a page set to Workout, each rider on their own
  workout.
- **SC-002**: A request without `protocol` 2 lists no workout together.

## Assumptions

- The page keeps a workout alone as it is; a workout together reuses it, and the ride together's start and road.
- The coach watching their riders (#715) and the riders table's fields (#714) are not in this change.
