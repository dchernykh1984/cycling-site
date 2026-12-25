# Feature Specification: Online judge -- timing by the riders' phone tracks

**Feature Branch**: `447-online-judge`

**Created**: 2026-12-14

**Status**: Draft. A specification only. The maintainer, 2026-12-14: "we only analyse, clarify and write the
specification now; then a plan, and only then the building. Do not go on to building without my direct word."

**Input**: Issue [#447](https://github.com/dchernykh1984/cycling-site/issues/447) with its comments of 2026-11-06,
2026-12-07 and 2026-12-14, the maintainer's request of 2026-12-14 and their answers of the same day to three
rounds of questions.

**This specification is the site's part.** Its companions: the rider's phone app that records and sends the track
(a repository of its own, not made yet), FinishProtocolGenerator's use of the sources' priorities and its delay
(its repository's `specs/002-source-priorities/`), and the timing programs' own priority setting (their
repositories).

## The maintainer's scenarios (2026-12-14)

Examples of use, not the feature's limits; each must work.

1. **A brevet judged with the fewest people**: nobody stands at control points and nobody counts results by
   hand; riders run the app, and where everyone rides is seen online.
2. **A race of several days**: the organizers watch over the riders' safety and protocols are made on the way.
3. **A backup for an ordinary race's timing**: riders are offered to run the app; where a chip failed or a judge
   missed a rider at a control point, the result has the track's mark, and says it came from a track.
4. **An experimental start**: the finish is judged by a judge alone; riders who ran the app get their control
   point times, the others read "unknown" there.

## Decisions taken (the maintainer's answers, 2026-12-14)

- **The phone app only sends**: positions, the track and a call for help. It knows nothing of gates. The site
  counts the crossings.
- **Only raw data.** Where no data came, nothing is filled in or supposed; what is needed beyond that will be
  seen after the first events.
- **Before the start and after the finish** a rider may pass a gate. The gate's direction is one guard; the
  protocol generator's checks -- crossings too many, before the group's start, closer than the least lap -- are
  the other, and stay where they are. The site writes every crossing it finds.
- **Gates are of three kinds**: a line passed either way, a line passed one way, and "was within N metres". A
  line passed either way is one timing point, or two -- one for each direction, each with its own number: of
  two such gates on an out-and-back road one is control points 1 and 4, the other 2 and 3.
- **A gate may give the starts of groups.** An event has as many gates as it needs: its groups may start at
  different places (children ride a children's course).
- **Priorities.** Every source's priority is set by the organizer or judge, a smaller number the more trusted,
  each with a default: the tracks' on the event's page on the site, every other source's in the program that
  makes its marks. Equal priorities work as today. Which source is trusted more is the user's to say -- chips may
  be poor and positioning exact.
- **Who sees where the riders are** is the event's setting, one of: everyone; those who may edit the event;
  the event's riders and their mentors; those who opened a link with a secret key, as an invite-only event is
  opened -- once opened, seen from then on.
- **What a rider's mark on the map says** is the organizer's choice among the fields the registration took.
- **A rider's track file is uploaded by those who may edit the event** -- an administrator, the event's owner --
  for one of its riders, from the list of the registered. A rider uploads none: an unchecked file may hold
  anything, a drive by car to another country. A file that differs much from the track held for the same time
  (the app's track in one city, the file in another) is refused with a question -- the old track will be
  replaced, are you sure? --; one that does not overlap the track held, or runs beside it, only adds to it.
- **A rider silent for long** is marked on the map with an exclamation mark and how long nothing has come.
- **A rider's call for help** comes from a button in the app.
- **Tracks are kept without a limit**, as the virtual rides' tracks are.
- **Riders without an account** are left out at this stage, so as not to complicate it (second round; the
  first answer had them ride too).
- **With a thin link** the newest position goes first, then the track from its earliest missing piece on; until
  the track reaches a position, the map shows the positions received as points.
- **Its own page of settings**: once timing by tracks is on, the event has a page for all of it. For an event of
  several days and for adventure races the event assistant asks the organizer whether they want it, and
  switches it on if so; the organizer sets the rest by hand.
- **No protocol is made by the site**: FinishProtocolGenerator makes it, as today; with no data yet it makes an
  empty one.

Second round, the same day:

- **Defaults of the priorities**: one number for every timing program, a larger one for the tracks (50 and 90).
- **A group's start from a gate** is the first crossing of the first burst, as proposed (FR-021).
- **A break in a track is told as a break**, as track files tell it -- a position says whether it follows the one
  before or comes after a break --, and the site then knows it for one.
- **A position a second**; the disk is dealt with when it fills: one such event is planned for the next year.
- **Readers see the map late.** Those who may edit the event see everything at once; everyone else with the
  delay the event sets, if it sets one. As an option of its own the delay counts only the time a rider moves: a
  position wandering within 100 metres of one place -- a tent where the satellites are heard badly -- is no
  movement, so a camp is not shown while the rider is in it.
- **Readers see a rider's track between their start and their finish only**, from the moment the rider comes
  within 500 metres of their start -- a fix may jump there. The app has its buttons to start and to end the
  recording.
- **A new secret link** shuts out those who came by the old one too.
- **A call for help**: a banner on the site for the organizers, and on the map an exclamation mark at the rider
  with the words that a call for help came -- for everyone who sees the rider. Those who see the map late are
  told that the place shown is not where the rider is now, and asked to tell the organizers: "better the
  organizers are flooded than help does not come".
- **The delay of the protocol generator** is counted from a mark's own moment, in UTC on both sides: some races
  cross several time zones.

Third round, the same day:

- **The way into the app** is the one proposed (FR-011): "it suits; we will put it right by what real use shows".
- **After a rider's finish** everything of theirs up to the finish is shown, marks and protocols alike.
- **No time zone is added to marks.** The timing programs go on writing local time, and the protocol generator
  takes every mark as written in its own computer's zone: a zone bolted onto the marks now could break
  everything, and UTC would confuse the organizers of events within one zone, who are nearly all of them.
- **A call for help also goes by e-mail to the event's organizers**; messengers are not connected to the site,
  so none is used.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A rider's track reaches the site whole over a bad link (Priority: P1)

A rider of an event rides with the app. The app sends the track in small numbered pieces whenever a link
appears; the site keeps each piece once, answers which pieces it holds, and takes them in any order and any
number of times. The newest position travels with every request.

**Why this priority**: Everything else is built from the tracks.

**Independent Test**: Send a track's pieces out of order, some twice, some after a day's silence, cutting requests
in the middle: the site ends with the whole track once, and at every moment names the pieces it lacks.

**Acceptance Scenarios**:

1. **Given** an event with timing by tracks on and one of its riders, **When** the app sends piece 7 before
   piece 3, **Then** both are kept and the answer says pieces 1-2 and 4-6 are missing.
2. **Given** a piece the site holds, **When** it arrives again, **Then** nothing changes and the answer is the
   same as the first time.
3. **Given** a request cut by the link half-way, **Then** nothing of that piece is kept, and its next sending
   succeeds.
4. **Given** someone who is not a rider of the event, an event with timing by tracks off, or a moment outside
   the event's days, **Then** the site takes no piece and says why.
5. **Given** the newest position sent ahead of the track, **Then** the map has it at once, and the track's
   pieces fill the way to it as they come.

---

### User Story 2 - The organizer switches timing by tracks on and sets the gates (Priority: P1)

On the event's page the organizer switches timing by tracks on (off by default, for every event) and gets its
page of settings: the map with the route's track, where the gates are set -- each one's kind, place, name, the
timing points it stands for, the groups it serves, whether it starts groups --, the tracks' priority, who sees
the riders, what a rider's mark says.

**Why this priority**: Without gates a track is only a line on a map.

**Independent Test**: On an event of one's own switch it on; set a start gate for the adults and another for
the children, two either-way gates on an out-and-back road numbered 1/4 and 2/3, a "within 50 m" gate at a
cafe, and a finish gate; another organizer's event offers none of it.

**Acceptance Scenarios**:

1. **Given** an event, **When** one who may edit it switches timing by tracks on, **Then** its settings page
   opens; **Given** it is off, **Then** no piece is taken for the event.
2. **Given** a one-way gate, **When** a rider passes it against its direction, **Then** no crossing.
3. **Given** an either-way gate numbered 1 one way and 4 the other, **When** a rider passes it out and later
   back, **Then** the first pass is point 1's crossing and the second point 4's.
4. **Given** a "within N metres" gate, **When** a rider's track comes within N metres of it, **Then** one
   crossing, at the first position within reach.
5. **Given** a gate serving some groups only, **Then** a rider of another group passing it has no crossing.
6. **Given** the same through the API by one who may edit the event, **Then** the settings and the gates are
   read and changed as on the page.

---

### User Story 3 - The site turns tracks into the marks a protocol is made from (Priority: P1)

As pieces arrive the site finds where and when a track passes a gate and writes the crossing into the event's
timing streams as a timing device of its own, in the timing programs' format, with the tracks' priority:
FinishProtocolGenerator reads it as it reads a chronometer.

**Why this priority**: It is what makes the tracks a judge.

**Independent Test**: A track that passes a start gate, a control gate and the finish gate gives three marks of
the rider's bib in the event's streams at the moments the track passed them; the same pieces sent again give no
fourth.

**Acceptance Scenarios**:

1. **Given** a rider with a bib the start list gave, **When** their track passes a gate, **Then** the mark is
   in the stream of the gate's point, of the online judge's device, within a minute of the piece's arrival.
2. **Given** a rider with no bib yet, **Then** their crossings are kept and written once the bib is given.
3. **Given** a rider passing gates before their start and after their finish, **Then** those crossings are
   written like any other: the protocol generator's checks deal with them.
4. **Given** no track of a rider, **Then** nothing is written for them and nothing supposed.
5. **Given** the event has no upload token, **Then** nothing is written while it has none.

---

### User Story 4 - Where everyone rides, on the event's map (Priority: P2)

The event's map shows, to those the event's setting lets see them, each rider at their last known place with
the fields the organizer chose and how long ago that was; a rider silent for long carries an exclamation mark
with that time. A button opens the map over the whole screen.

**Why this priority**: The broadcast and the safety watch need it; the judging does not.

**Independent Test**: With three riders sending, the map shows three marks that move; one stops sending, its
age grows and past the event's limit it gets its exclamation mark; the full-screen button fills a phone's
screen and gives it back; a reader the setting does not let in sees the event's map as today.

**Acceptance Scenarios**:

1. **Given** each of the four settings of who sees the riders, **Then** exactly those readers see them.
2. **Given** a secret link opened once by a signed-in reader, **Then** that reader sees the riders from then
   on; **Given** the key replaced, **Then** the old link opens nothing.
3. **Given** a rider silent longer than the event's limit, **Then** their mark carries the exclamation mark
   and "nothing for N minutes".
4. **Given** a delay of an hour, **Then** one who may edit the event sees the riders where they are now, and
   any other reader where they were an hour ago.
5. **Given** the delay counting only movement, a rider who rode till 21:00 and has camped since, and the clock
   at 23:00, **Then** a reader sees the rider where they were an hour of riding before the camp, not at it.
6. **Given** a rider who started the app at home, **Then** a reader sees nothing of them until they are within
   500 metres of their start, and nothing after their finish gate but that they finished.
7. **Given** a phone 360 px wide, **Then** the full-screen button is big enough to tap and the map keeps its
   controls inside the screen.

---

### User Story 5 - A rider calls for help (Priority: P2)

A rider presses the app's help button. The site keeps the call with the rider's newest position. Those who may
edit the event get a banner on the site's pages; everyone who sees the rider on the map sees an exclamation mark
at them with the words that a call for help came -- and, where the map is shown late, that the place is not
where the rider is now and that the organizers should be told. It stays until one who may edit the event marks
it answered.

**Why this priority**: On a ride of days in wild places it may be the only word a rider can send.

**Independent Test**: A call sent for a rider puts a banner before the organizer on any page of the site and a
mark on the map for the organizer and for a reader alike; the reader's mark says the place is late and asks to
tell the organizers; marked answered, both go.

**Acceptance Scenarios**:

1. **Given** a call for help, **Then** every one who may edit the event sees a banner with the rider, the place
   and the time on the site's pages, and the call above everything else on the tracks' page; the event's
   organizers get it by e-mail as well.
2. **Given** a reader who sees the rider late, **Then** the mark of the call is at the place they are shown,
   with the words that it is not where the rider is now and a request to tell the organizers.
3. **Given** the call sent twice by a link that repeats, **Then** it is one call.
4. **Given** one who may edit the event marks it answered, **Then** the banner and the mark go, and the call
   stays in the event's record with who answered and when.

---

### User Story 6 - The organizer uploads a rider's track file (Priority: P2)

One who may edit the event uploads a file for a rider from the list of the registered: the track of a phone
that drowned, taken off its storage, or of a bike computer. The site adds it to what it holds of that rider.

**Why this priority**: The last way for a track the app could not send.

**Independent Test**: For a rider with no track a file gives their crossings as pieces would; a file for the
same hours in another city is refused until confirmed, and then replaces the track.

**Acceptance Scenarios**:

1. **Given** a rider with no track, **Then** the file is their track.
2. **Given** a file that does not overlap the track held in time, or runs beside it, **Then** it adds what the
   track lacks and replaces nothing.
3. **Given** a file far from the track held at the same moments, **Then** the site refuses it and asks; on a
   yes the file replaces the track for the time it covers.
4. **Given** a rider, or anyone who may not edit the event, **Then** no upload is offered or taken.

---

### User Story 7 - The organizer sees who is silent and whose track has holes (Priority: P2)

The tracks' page lists every rider with the app: when their last piece came, how old their last position is,
the pieces missing, the phone's battery when the app tells it; the silent first.

**Why this priority**: On a ride of days it is the safety watch; at a finish it says whose result is not whole.

**Independent Test**: One rider sending, one silent for an hour, one with a missing piece: the list says so for
each.

**Acceptance Scenarios**:

1. **Given** a rider silent longer than the event's limit, **Then** the list marks them, as the map does.
2. **Given** a track with missing pieces, **Then** the list says which stretch of time is not there.

---

### User Story 8 - The event assistant offers timing by tracks (Priority: P3)

Making an event of several days, or an adventure race, with the assistant, the organizer is asked whether they
want timing by tracks; on a yes the assistant switches it on and says where its settings are.

**Why this priority**: It is how an organizer learns the option is there; everything works without it.

**Independent Test**: An event of three days made with the assistant gets the question; a one-day road race
does not.

**Acceptance Scenarios**:

1. **Given** an event of several days, **When** the assistant has its dates, **Then** it asks once.
2. **Given** a yes, **Then** timing by tracks is on for the event and the assistant names its page.

### Edge Cases

- Two phones send for one rider at once.
- A phone's clock is wrong; its positions carry the satellites' time and its own.
- A bad fix throws a track a kilometre off for a second; the app reports a mocked position.
- A rider stands on a gate, or rides to and fro across it: by the gate's least pause between crossings.
- A lap race: one gate crossed many times, each a mark.
- A gate drawn where the route passes twice in the same direction.
- A break in a track over a gate: no crossing.
- The event's bibs or groups change after crossings were written.
- A group with one rider sending, or none: its start from a gate.
- The disk is nearly full.
- The event is deleted or hidden while riders send.
- A rider who never comes near their start, or never passes their finish gate.
- A rider who wanders within 100 metres for an hour on a climb: movement or a stop.
- A phone that died for hours and came back: its pieces from before and after.

## Requirements *(mandatory)*

### Functional Requirements

**The switch and its page**

- **FR-001**: Timing by tracks MUST be off for every event until one who may edit it switches it on; an event
  with an upload token has none of it by that alone.
- **FR-002**: An event with it on MUST have a page of its settings for those who may edit it, and the same
  through the API: the gates, the tracks' priority, who sees the riders, a mark's fields, the limit of a
  rider's silence, the margin round the event's days.
- **FR-003**: The site MUST take tracks only for an event with it on, only for a rider registered for it and
  not rejected, and only within the event's days and the margin.
- **FR-004**: The event assistant MUST ask an organizer making an event of several days, or of a kind the
  site's data marks for it, whether they want timing by tracks, and tick its box on the event's form at a yes;
  the form has that box for everyone, the same switch as the event's page.

**Tracks**

- **FR-005**: A track MUST be taken in numbered pieces, each kept once: a piece sent again changes nothing, and
  pieces arrive in any order.
- **FR-006**: Every answer MUST name the pieces the site holds and lacks for that track.
- **FR-007**: A piece MUST be either kept whole and for good before the site answers that it has it, or not kept.
- **FR-008**: A piece MUST be small enough to pass a very slow link in one short request; the site MUST refuse a
  larger one with a reason.
- **FR-009**: Every request MUST be able to carry the rider's newest position apart from the piece it sends, and
  the site MUST show it at once.
- **FR-010**: A position MUST carry its time by the satellites, where the phone has it, its accuracy, whether
  the phone reported it as mocked, and whether it follows the position before it or comes after a break in the
  recording.
- **FR-011**: A phone MUST be tied to its rider through the rider's account on the site, and hold only a key
  of its own that sends that rider's positions, tracks and calls and that the rider can take back on the site.
  The ways in: a button on the event's page, "Link the phone to the entry" -- on the rider's own phone, signed in to
  the site, one tap opens the app tied to that event; for another phone the page shows a code the app scans;
  and in the app a "Sign in" that opens the site's sign-in, for a rider who starts from the app. Nothing is
  typed but the site's own sign-in.
- **FR-012**: Tracks MUST be kept without a limit of time, and removed with their rider's account.
- **FR-013**: The site MUST refuse pieces, with a reason, rather than fill the disk it shares with the events'
  other files, and tell the administrators before that.

**A track file**

- **FR-014**: One who may edit the event MUST be able to upload a track file for one of its riders, from the
  list of the registered and through the API, in the formats the site reads for route tracks that carry the
  positions' times, and the app's own file; nobody else may.
- **FR-015**: A file that does not overlap the track held in time, or runs beside it where they overlap, MUST
  only add to the track.
- **FR-016**: A file far from the track held at the same moments MUST be refused with the question whether to
  replace the track for that time, and replace it only at a yes.

**Gates**

- **FR-017**: A gate MUST be one of: a line passed either way, a line passed one way, a circle "within N
  metres".
- **FR-018**: A gate MUST carry a name in each language, the timing point it stands for -- the finish line or a
  control point's number --, the groups it serves (all by default) and the least pause between two crossings by
  one rider.
- **FR-019**: A line passed either way MUST be one timing point, or two -- a number for each direction.
- **FR-020**: A gate MAY give the starts of the groups it serves; an event MAY have several such gates.
- **FR-021**: A group's start from a gate MUST be the first crossing of the first burst -- a stretch of W
  seconds in which at least P per cent of the group's riders with the app passed the gate --, W and P the
  gate's settings: a rider warming up through it starts no group, and the start is the first rider's. Where the
  editor says every day is a stage, a race of days starts its groups every day: the burst is found on the one of the
  event's own days in its zone that is being raced, and the streams carry that day alone (`specs/site/tracking.md`,
  Story 4.6); a reader's window is a day's too, from the
  rider's first position that day within 500 m of a start gate to their finish, on the event's own days alone (issue
  #680). Off, as it is unless set, the event is one race through midnight -- a
  brevet, a race of 24 hours --: one start, one window, one finish (the maintainer, 2026-12-19: the site cannot tell
  the two from the dates).
- **FR-022**: Gates MUST be set, changed and removed on the event's map by those who may edit the event, and
  through the API.

**Crossings**

- **FR-023**: The site MUST find each crossing's moment between the two positions either side of a line, and
  for a circle where it is entered -- a circle its groups start at, where it is left, for their start (the
  maintainer, 2026-12-24) --; two positions with a break between them make no crossing.
- **FR-024**: Crossings MUST be written into the event's timing streams as a timing device of their own, in the
  timing programs' format -- the finish gate as the finish line, the others as control points, a start gate's
  group starts as group starts -- only while the event has its upload token, which never leaves the site.
- **FR-025**: Every crossing the tracks show MUST be written, those before a rider's start and after their
  finish too; a crossing MUST be written once, whatever is sent again or counted again.
- **FR-026**: A crossing of a rider without a bib MUST wait for the bib and be written when it is given.
- **FR-027**: Nothing MUST be written that the tracks do not show: no crossing supposed, none filled in.
- **FR-028**: A change of gates, of bibs, of groups or of a track MUST count the event's crossings again from
  the tracks; the tracks stay the source, the crossings what is read from them.

**Priorities**

- **FR-029**: The tracks' priority MUST be a setting of the event, a smaller number the more trusted, 90 by
  default.
- **FR-030**: A timing program's upload MUST be able to say its own priority, and the site MUST keep it with
  that device's stream; an upload that says none has the timing programs' default, 50.
- **FR-031**: The streams' answers MUST carry each device's priority; a program that ignores it MUST read the
  streams as before. No time zone is added to the marks or to the streams.

**Load**

- **FR-032**: A piece's arrival MUST cost the site only the work of that piece's positions against the event's
  gates; a recount of an event MUST run in the background, one event at a time, and yield to the site's pages.

**The map and the watch**

- **FR-033**: Who sees the riders' positions, tracks and gates MUST be the event's setting, one of: everyone;
  those who may edit the event; the event's riders and their mentors, with those who may edit it; those who
  opened a link with a secret key while signed in, from then on. Those who may edit the event always see them.
- **FR-034**: The secret key MUST be replaceable; the old link then opens nothing, and those who came by it
  see the riders no more.
- **FR-035**: A rider's mark MUST show the fields the organizer chose among those the event's registration
  takes, and how long ago the position was.
- **FR-036**: The map MUST move the marks without a reload, and draw a rider's track from the pieces held, the
  positions ahead of it as points and a break as a gap.
- **FR-043**: Those who may edit the event MUST see every rider's whole track and newest position at once;
  every other reader MUST see them with the delay the event sets, none by default.
- **FR-044**: As a setting of its own the delay MUST count only the time a rider moves, a position that stays
  within 100 metres of one place being no movement.
- **FR-045**: Readers who may not edit the event MUST see a rider's track and position only from the moment
  the rider is within 500 metres of a start gate of their group to their crossing of their finish gate.
- **FR-037**: A rider silent longer than the event's limit MUST carry an exclamation mark on the map and in the
  organizer's list, with how long nothing has come.
- **FR-038**: The event's map MUST have a button that opens it over the whole screen and gives the screen back.
- **FR-039**: Those who may edit the event MUST see, on the tracks' page and through the API, every rider with
  the app: the last piece's time, the last position's age, the stretches of time missing, the battery when told.
- **FR-040**: Answers that carry positions MUST go only to those the setting lets see them and be kept by no
  cache between.

**A call for help**

- **FR-041**: The site MUST take a rider's call for help with their newest position, once however often it is
  sent, and keep it open until one who may edit the event marks it answered or its rider calls it off; the
  record of it stays.
- **FR-042**: A call for help MUST show as a banner on the site's pages to those who may edit the event, and on
  the map as an exclamation mark at the rider, with the words that a call for help came, to everyone who sees
  the rider; a reader who sees the map late MUST be told that the place is not where the rider is now and
  asked to tell the organizers.
- **FR-046**: A call for help MUST also be sent by e-mail to the event's organizers, with the rider, the place
  and the time, once for a call.

### Key Entities

- **Timing by tracks of an event**: on or off, the tracks' priority, who sees the riders, the secret key, a
  mark's fields, the readers' delay and whether it counts movement only, the limit of a rider's silence, the
  margin round the event's days.
- **Track**: one rider's ride in one event; its pieces from a phone, its stretches from a file, its newest
  position.
- **Piece**: a numbered run of positions of a track.
- **Position**: a place, its time, its accuracy, whether mocked, whether after a break.
- **Gate**: its kind, its place, its names, its timing point or two, its groups, its least pause, whether it
  starts groups.
- **Crossing**: a rider, a gate, a direction, a moment; read from the tracks, written to the timing streams.
- **Call for help**: a rider, a place, a moment, who answered and when.
- **A phone's tie to a rider**: which rider's key a phone holds, for which event.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: A ten-hour track sent over a link that is there one minute in twenty, with requests cut at random,
  is whole on the site within ten minutes of the last piece being sent, with no position twice.
- **SC-002**: The same pieces sent a hundred times leave the same track and the same crossings as sent once.
- **SC-003**: For a track with a position a second at 36 km/h, a crossing's time is within one second of the
  moment the rider's positions pass the gate's line.
- **SC-004**: On an out-and-back course with two either-way gates numbered 1/4 and 2/3, every rider has the four
  control points in order.
- **SC-005**: A crossing is in the event's timing streams within a minute of its piece's arrival, with 300
  riders sending.
- **SC-006**: With 300 riders sending and 300 readers on the map, the site's other pages answer as fast as with
  nobody sending, within a tenth.
- **SC-007**: A reader the event's setting keeps out learns nothing of where a rider is from any page or answer
  of the site that this feature adds.
- **SC-008**: A call for help is before an organizer who has any page of the site open within a minute of
  reaching the site.
- **SC-010**: A reader who may not edit the event never sees a rider nearer in time than the event's delay, and
  with the delay counting movement only never sees a camp while its rider is in it.
- **SC-009**: An organizer names every rider silent for more than the limit without leaving the page.

## Assumptions

Each stands until the maintainer confirms it.

- **What a break is** for the app to say: the recording was off -- the phone, the app, the satellites -- for
  longer than a few positions' time.
- **Movement** is leaving a circle of 100 metres round where the rider has been; the radius is fixed, not the
  event's setting.
- **After the finish gate** a reader sees the rider as finished, at the gate, not where they go next.
- **A mark's fields** are chosen among the name, the bib, the group, the team and the city; contact details and
  the date of birth are not offered.
- **The default of who sees the riders** is those who may edit the event.
- **"Movement only" needs a delay of at least five minutes**, the least length of a stay: with less, the first
  minutes of a camp would count as riding and be shown.
- **A reader who sees the riders late** is not told how long a rider has been silent, nor, where the delay
  counts movement only, the moment of the place shown: either would say what the rider is doing now.
- **A rider whose group has no start gate** is not shown to readers; a start gate may be set for that alone,
  giving no group starts.
- **A track whose entry is deleted** is kept, as every track is until its rider's account goes: written to no
  timing stream and shown to no reader.
- **A rider taken off the readers' map by an editor** -- one who left the course and rides home with the app
  on -- is not shown to readers until put back.
- **The rider's live statistics by bib**, which a watch reads without signing in, stay open as they are: the
  protocol generator sends them late, by its own delay.
- **One timing device** stands for the online judge of an event, whatever the number of gates and phones.
- **The window** in which two sources' marks are one crossing is the protocol generator's "Minimal lap time",
  as today.
- **The online judge's marks are written in the event's time zone**, as the virtual race's are; the protocol
  generator takes every mark in its own computer's zone, so its computer is set to the event's zone.
- **The phone's satellite link** is an example of a bad link, not a thing the site knows: the site is built for
  any slow and unstable link (constitution, principle VI).
- **Mocked positions** are told to the organizer, not refused (the issue, 2026-12-07).
