# Feature Specification: Online judge -- timing by the riders' phone tracks

**Feature Branch**: `447-online-judge`

**Created**: 2026-12-14

**Status**: Draft. A specification only: nothing is built until the maintainer says so (2026-12-14: "for now we
only discuss and think it through").

**Input**: Issue [#447](https://github.com/dchernykh1984/cycling-site/issues/447) with its comments of 2026-11-06,
2026-12-07 and 2026-12-14, and the maintainer's request of 2026-12-14: a rider's phone sends its track in chunks
whenever it can, and every chunk must reach the site though the link is very slow and unstable for most of a race
(a phone's satellite link, where there is no ground network); gates are set on a map, each with the direction it
is passed in, since a course may run out and back along one road; the crossings count as coming from a timing
device of their own, like the timing programs' `device_id`; every timing source has a priority the user sets, a
smaller number the more trusted -- a light beam above chips, chips above tracks; timing by tracks is switched on
for an event on its page, not given to every event with a token; counting must not load the site; where everyone
is shows on the event's map, which gets a full-screen button.

**This specification is the site's part.** Its companions: the phone app that records and sends the track (a
repository of its own, not made yet), and FinishProtocolGenerator's use of the sources' priorities (its own
repository's specification).

## The maintainer's scenarios (2026-12-14)

They are examples of use, not the feature's limits; each must work.

1. **A brevet judged with the least means**, and where everyone rides shown as it happens.
2. **A race of several days**: the organizers watch over the riders' safety and protocols are made on the way.
3. **A backup for an ordinary race's timing**: riders are offered to run the app; where a chip failed or a judge
   missed a rider at a control point, the result is completed from the track, and says the mark came from a track.
4. **An experimental start**: the finish is judged by a judge alone; riders who ran the app get their control
   point times, the others read "unknown" there.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A rider's track reaches the site whole over a bad link (Priority: P1)

A rider registered for an event rides with the app. The app sends the track in small numbered pieces whenever a
link appears; the site keeps each piece once, answers which pieces it holds, and takes them in any order and any
number of times. The newest position travels with every request, so the map and the organizers do not wait for
the history to arrive.

**Why this priority**: Everything else is built from the tracks; a track with a hole judges nobody.

**Independent Test**: Send a track's pieces out of order, some twice, some after a day's silence, cutting requests
in the middle: the site ends with the whole track once, and at every moment names the pieces it lacks.

**Acceptance Scenarios**:

1. **Given** an event with timing by tracks on and a registered rider, **When** the app sends piece 7 before
   piece 3, **Then** both are kept and the answer says pieces 1-2 and 4-6 are missing.
2. **Given** a piece the site holds, **When** it arrives again, **Then** nothing changes and the answer is the
   same as the first time.
3. **Given** a request cut by the link half-way, **Then** nothing of that piece is kept, and its next sending
   succeeds.
4. **Given** a rider not registered for the event, an event with timing by tracks off, or a moment outside the
   event's days, **Then** the site takes no piece and says why.
5. **Given** a track marked finished by the app with N pieces, **Then** the site says whether it holds all N.

---

### User Story 2 - The organizer switches timing by tracks on and sets the gates (Priority: P1)

On the event's page the organizer switches timing by tracks on (off by default, for every event), opens the map
with the route's track and sets gates: where each stands, the direction it is passed in, its name, and which
timing point of the protocol it is -- the finish line or a control point.

**Why this priority**: Without gates a track is only a line on a map.

**Independent Test**: On an event of one's own switch it on, set a start gate, two control gates on an
out-and-back road (one each way at the same place) and a finish gate; another organizer's event offers none of it.

**Acceptance Scenarios**:

1. **Given** an event with its upload token, **When** its organizer switches timing by tracks on, **Then** the
   page offers the gates' map; **Given** it is off, **Then** no rider's app is offered the event and no piece is
   taken.
2. **Given** two gates at one place with opposite directions, **When** a rider passes there out and later back,
   **Then** each pass crosses its own gate and neither crosses the other's.
3. **Given** a gate moved or its direction changed, **Then** the crossings of the event's tracks are counted
   again from the tracks.
4. **Given** the same through the API with the organizer's token, **Then** the gates are read, made, changed and
   removed as on the page.

---

### User Story 3 - The site turns tracks into the crossings a protocol is made from (Priority: P1)

As pieces arrive, the site finds where a track crosses a gate in the gate's direction and when, and writes the
crossing into the event's timing streams as one more timing device, in the timing programs' own format:
FinishProtocolGenerator reads it as it reads a chronometer, and makes the protocols as it does today.

**Why this priority**: It is what makes the tracks a judge.

**Independent Test**: A track that passes the start gate, a control gate and the finish gate gives three marks
of the rider's bib in the event's streams -- the finish line's and the control point's -- at the moments the
track passed them; the same pieces sent again give no fourth.

**Acceptance Scenarios**:

1. **Given** a rider with a bib the start list gave, **When** their track crosses a gate, **Then** the mark is
   in the stream of the gate's point, of the online judge's device, within a minute of the piece's arrival.
2. **Given** a rider with no bib yet, **Then** their crossings are kept and written once the bib is given.
3. **Given** a track passing a gate against its direction, or along it without crossing, **Then** no mark.
4. **Given** a hole in the track over a gate, **Then** the crossing is marked as estimated, and one whose hole
   is longer than the event's limit gives no time.
5. **Given** the event loses its upload token, **Then** nothing is written while it has none.

---

### User Story 4 - Where everyone rides, on the event's map (Priority: P2)

The event's map shows the riders the reader may see: each at their last known place, named, with how long ago
that was. A button opens the map over the whole screen. A rider out of reach stays where they were last heard
from, the age growing.

**Why this priority**: The broadcast and the safety watch need it; the judging does not.

**Independent Test**: With three riders sending, the map shows three marks that move; one stops sending and its
age grows; the full-screen button fills the screen on a phone and gives it back.

**Acceptance Scenarios**:

1. **Given** riders sending, **When** a reader allowed to see them opens the event, **Then** the map shows
   them and moves them without a reload.
2. **Given** a reader not allowed to see positions, **Then** the map is the event's map as today.
3. **Given** a phone 360 px wide, **Then** the button is big enough to tap and the full-screen map keeps its
   controls inside the screen.

---

### User Story 5 - The organizer says which timing source to trust first (Priority: P2)

The event's timing page lists the devices that sent data -- chronometers, the virtual race, the online judge --
and the organizer gives each a priority, a smaller number the more trusted; the online judge's is the largest
until changed. The streams the protocol generator reads carry each device's priority, so that of two marks of
one rider close together the generator keeps the more trusted.

**Why this priority**: The backup scenario needs it; a race judged by tracks alone does not.

**Independent Test**: Give a chronometer 1 and the online judge 9: the streams' answer names both numbers with
their devices; a device never set has the default of its kind.

**Acceptance Scenarios**:

1. **Given** devices that sent data, **Then** the page lists each with when it last sent and its priority.
2. **Given** a priority changed, **Then** the next reading of the streams gives the new number.
3. **Given** a program that does not know priorities, **Then** it reads the streams as today.

---

### User Story 6 - The organizer sees who is silent and whose track has holes (Priority: P2)

A page for the organizer lists every rider with the app: when their last piece came, how old their last position
is, the pieces missing, the phone's battery when the app tells it.

**Why this priority**: On a ride of days it is the safety watch; at a finish it says whose result is not whole.

**Independent Test**: One rider sending, one silent for an hour, one with a missing piece: the list says so for
each, the silent first.

**Acceptance Scenarios**:

1. **Given** a rider silent longer than the event's limit, **Then** the list marks them.
2. **Given** a track with missing pieces after its rider finished, **Then** the list says the result is not whole.

---

### User Story 7 - A track file given by hand when the app could not send (Priority: P3)

A rider, or the organizer for them, uploads the ride's file after the finish -- the app's own export or a bike
computer's -- and it counts as that rider's track.

**Why this priority**: A second way for the same data; needed only where the first failed.

**Independent Test**: Upload a file for a rider with no track: their crossings appear as from pieces.

**Acceptance Scenarios**:

1. **Given** a file in a format the site reads for route tracks, **Then** it is taken as the rider's track.
2. **Given** a rider with pieces already, **Then** the file fills the time the pieces lack and replaces none.

### Edge Cases

- Two phones send for one rider at once.
- A phone's clock is wrong; its positions carry satellite time and its own.
- A track jumps a kilometre in a second (a bad fix), or the app reports a mocked position.
- A rider stands on a gate, or rides to and fro across it: one crossing, by the gate's own pause.
- A lap race: one gate crossed many times, each a mark, the pause between them the gate's.
- A gate drawn where the route passes twice in the same direction (a figure of eight).
- The event's bibs change after crossings were written.
- The disk is nearly full: the site refuses pieces with a reason rather than lose another event's files.
- The event is deleted or hidden while riders send.
- A rider withdraws their consent to be shown mid-ride.
- A rider rides on after their finish, back through the gates: no mark of it may reach the protocol.

## Requirements *(mandatory)*

### Functional Requirements

**The switch**

- **FR-001**: Timing by tracks MUST be off for every event until its organizer, or an administrator, switches it
  on for that event; an event with an upload token has none of it by that alone.
- **FR-002**: The site MUST take tracks only for an event with it on, only from a rider registered for the event
  and not rejected, and only within the event's days and a margin before and after them.

**Tracks**

- **FR-003**: A track MUST be taken in numbered pieces, each kept once: a piece sent again changes nothing, and
  pieces arrive in any order.
- **FR-004**: Every answer MUST name the pieces the site holds and lacks for that track, so a sender resumes from
  any state.
- **FR-005**: A piece MUST be either kept whole and for good before the site answers that it has it, or not kept.
- **FR-006**: A piece MUST be small enough to pass a very slow link in one short request; the site MUST refuse a
  larger one with a reason.
- **FR-007**: Every request MUST be able to carry the rider's newest position apart from the piece it sends.
- **FR-008**: A position MUST carry its time by satellite, where the phone has it, its accuracy, and whether the
  phone reported it as mocked.
- **FR-009**: A rider MUST be able to see, through the API, what the site holds of their track.
- **FR-010**: A track file uploaded by hand MUST count as its rider's track, in the formats the site reads for
  route tracks.

**Gates**

- **FR-011**: The organizer MUST be able to set, change and remove an event's gates on its map and through the
  API: a line of two points, the direction it is passed in, a name in each language, the timing point it stands
  for, and the least pause between two crossings by one rider.
- **FR-012**: A gate MUST count only a pass in its direction; two gates at one place with opposite directions
  MUST tell out from back.
- **FR-013**: A gate MAY be a circle -- "was within N metres" -- for a control point off the road.
- **FR-014**: A start gate's crossing MUST be usable as a rider's own start, for an event started at will.

**Crossings**

- **FR-015**: The site MUST find each crossing's time between the two positions either side of the gate.
- **FR-016**: A crossing MUST say how sure it is: exact, or estimated across a hole in the track; a hole longer
  than the event's limit gives no time.
- **FR-017**: Crossings MUST be written into the event's timing streams as a timing device of their own, in the
  timing programs' format, the finish gate as the finish line and the others as control points -- only while the
  event has its upload token, which never leaves the site.
- **FR-018**: A crossing MUST be written once: pieces sent again, a recount, or two phones of one rider add none.
- **FR-019**: A crossing of a rider without a bib MUST wait for the bib and be written when it is given.
- **FR-020**: A change of gates, of bibs or of a track MUST count the event's crossings again from the tracks;
  the tracks stay the source, the crossings what is read from them.
- **FR-033**: A rider's crossings after their ride is over -- the app said so, or the laps of their start line
  are done at the finish gate -- MUST NOT be written: a rider riding home through a gate adds no lap.

**Sources' priorities**

- **FR-021**: The organizer MUST be able to give each timing device of an event a priority, a smaller number the
  more trusted, and a name of their own to tell it from the others -- a device names itself by an id nobody
  reads --, on the event's timing page and through the API.
- **FR-022**: The streams' answers MUST carry each device's priority; a program that ignores it MUST read them
  as before.
- **FR-023**: The online judge's device MUST have the largest priority number until the organizer changes it.

**Load**

- **FR-024**: A piece's arrival MUST cost the site only the work of that piece's positions against the event's
  gates; a recount of an event MUST run in the background, one event at a time, and yield to the site's pages.
- **FR-025**: The site MUST refuse pieces, with a reason, rather than fill the disk it shares with the events'
  other files.

**The map**

- **FR-026**: The event's map MUST show the riders the reader may see at their last known places, each with a
  name and how long ago it was, and move them without a reload.
- **FR-027**: The event's map MUST have a button that opens it over the whole screen and gives the screen back.
- **FR-028**: The organizer MUST see, on a page and through the API, every rider with the app: the last piece's
  time, the last position's age, the missing pieces, the battery when told; riders silent longer than the
  event's limit marked.

**People**

- **FR-029**: A rider MUST agree to be tracked and shown before the first piece is taken, in words that say who
  will see them; withdrawing it stops the showing at once.
- **FR-030**: Who sees the riders' positions MUST be [NEEDS CLARIFICATION: everyone, the event's riders and
  organizers, or the organizers alone -- or the organizer's choice for the event? Assumed: the organizer's
  choice, the riders and organizers by default].
- **FR-031**: Tracks MUST be kept [NEEDS CLARIFICATION: for how long after the event, and is a thinned track
  kept after that? Assumed: 30 days whole, then removed], and removed with their rider's account.
- **FR-032**: Priorities MUST belong to [NEEDS CLARIFICATION: a device, or a kind of source -- by hand, light
  beam, chips, tracks -- which the timing programs would then have to name with every mark? Assumed: a device].

### Key Entities

- **Timing by tracks of an event**: whether it is on, the margin round the event's days, the limits of a hole
  and of a rider's silence, who sees positions.
- **Track**: one rider's ride in one event from one phone or file; its pieces, whether its app called it
  finished, its newest position.
- **Piece**: a numbered run of positions of a track.
- **Position**: a place, its time, its accuracy, whether mocked.
- **Gate**: a line or a circle on the event's map, its direction, its names, its timing point, its pause.
- **Crossing**: a rider, a gate, a moment, how sure; read from the tracks, written to the timing streams.
- **Device's priority**: a timing device of the event and its number.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A ten-hour track sent over a link that is there one minute in twenty, with requests cut at random,
  is whole on the site within ten minutes of the last piece being sent, with no position twice.
- **SC-002**: The same pieces sent a hundred times leave the same track and the same crossings as sent once.
- **SC-003**: For a track with a position a second at 36 km/h, a crossing's time is within one second of the
  moment the rider's positions pass the gate's line.
- **SC-004**: An out-and-back course with two gates at one place gives every rider one crossing of each, in the
  right order, and none of the other direction's.
- **SC-005**: A crossing is in the event's timing streams within a minute of its piece's arrival, with 300
  riders sending.
- **SC-006**: With 300 riders sending and 300 readers on the map, the site's other pages answer as fast as with
  nobody sending, within a tenth.
- **SC-007**: A reader finds the full-screen button and a rider on the map within ten seconds on a phone.
- **SC-008**: An organizer names every rider silent for more than the limit without leaving the page.

## Assumptions

Each stands until the maintainer answers its question (asked 2026-12-14).

- The site counts the crossings (the issue's comment of 2026-12-07), not a program on a judge's computer as the
  issue's first text has it for a first stage.
- Protocols are still made by FinishProtocolGenerator on someone's computer; the site makes none itself. A
  brevet's positions show without it, its protocol does not.
- One timing device stands for the online judge of an event, whatever the number of gates and phones.
- A mass start's time comes from a judge, as today; a start gate gives each rider's own start only where the
  event is started at will.
- An event of several days has one set of gates; a gate may be given the days it counts on.
- A crossing across a hole is counted and marked estimated; the limit of the hole is the event's setting.
- The window in which two sources' marks are one crossing is the generator's to set; the site only carries the
  priorities.
- A rider signs the app in through the site, as the desktop app does, and rides as themselves; riders without an
  account are out of this specification.
- Positions shown to readers carry the rider's name and bib.
- The phone's satellite link is an example of a bad link, not a thing the site knows: the site is built for any
  slow and unstable link (constitution, principle VI).
- Mocked positions are told to the organizer, not refused: the app runs on the rider's own phone, and a prize
  worth cheating for needs other means of checking (the issue, 2026-12-07).
