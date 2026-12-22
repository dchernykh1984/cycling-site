# Feature Specification: A workout together on the virtual ride

**Feature Branch**: `723-group-workouts`

**Created**: 2026-12-22

**Status**: Decided with the maintainer on 2026-12-22; the main scenario built in this pull request, the second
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
  alone counts; no protocols, no places.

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

### Key Entities

- **GroupRide**: `kind` -- "ride", "race" or now "plan", a workout together.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A workout together is gathered, joined and ridden from a page set to Workout, each rider on their own
  workout.
- **SC-002**: A request without `protocol` 2 lists no workout together.

## Assumptions

- The page keeps a workout alone as it is; a workout together reuses it, and the ride together's start and road.
- The coach watching their riders (#715) and the riders table's fields (#714) are not in this change.
