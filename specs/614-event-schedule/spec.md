# Feature Specification: An optional schedule for an event

**Feature Branch**: `614-event-schedule`

**Created**: 2026-12-07

**Status**: Draft -- the questions below wait for the maintainer; no code until they approve this and the plan

**Input**: Issue #614, "An event: an optional schedule, its first row the start" (retitled on
2026-12-07, when a schedule was agreed with the maintainer in place of a separate "Start time"
field). An event carries only its days and its times are written in its description, so the entry a
phone's calendar gets lasts the whole day -- #398 recorded that as the maintainer's choice -- while
under announcements in chats the question asked most is "what time?". The issue asks for an optional
schedule: rows of a time and a short text; the first row labelled "Start" in advance, so that a ride
needs only its time; a race's items added with a plus (05:00 the start at Halyk Arena, 09:00 the shop
in Tuganbai, 12:00 the expected finish); the first row's time on the first screen of the event's page,
in the ready text for a chat and in the phone's calendar, in the zone of the event's place (#344);
whole days without a schedule; the agents filling it only with what their source says; in the API an
optional field older programs do not notice (principle XI).

## Decisions taken (the maintainer, 2026-12-07)

- **#398's choice is revisited**: an event may carry its times (the `interface` skill's "Time first
  for a ride" records the same old choice).
- **A schedule rather than one time**: an optional section of rows, each a time and a short line,
  added with a plus. The first row comes ready as the start, so a ride gives one time, or none; a race
  adds rows.
- **The first row is the start**: its time is what the event's page shows on its first screen, what
  the ready text for a chat (issue #613) gives, and where the phone's calendar entry begins. An event
  without a schedule stays whole days, as now.
- **The events agents fill the schedule too**, with what their source says and nothing more
  (principle I).
- **Virtual rides count too**: an event made on the virtual ride page comes with its ride and that
  ride's Discord room, which only that page makes; copying such an event and adding a schedule must
  take them into account, the schedule's start coming from that page as the event's other fields do
  (Story 7).

## Clarifications

### Session 2026-12-07

Put to the maintainer and not answered yet; each waits with the option proposed.

- Q1: How long should the phone's calendar entry be? It decides what a phone shows and what the tests
  pin. -> A: [NEEDS CLARIFICATION]. Proposed: from the first row to the last; with one row, a one-day
  event's entry is the moment of its start and a multi-day event's runs to the end of its last day.
  Other options: always the moment of the start; one fixed length for every event.
- Q2: For an event over several days, does a row name its day? It decides whether a stage race can
  have a schedule for each day. -> A: [NEEDS CLARIFICATION]. Proposed: yes -- one of the event's
  days, the first unless chosen; a ride that ends after midnight puts its finish on the next day.
  Other option: every row is on the first day, and other days' times stay in the description.
- Q3: Is a row's text one line as its author writes it, like a material's caption (an exception to
  principle IV, to be recorded in `specs/site/events.md`), or three languages, like the title? It decides
  how heavy each row is on a phone. -> A: [NEEDS CLARIFICATION]. Proposed: one line as written.

## User Scenarios & Testing

### User Story 1 - A reader sees when it starts and what happens when (Priority: P1)

A rider opens an event's page from a chat and sees its start and the rest of its schedule without
reading the description.

**Why this priority**: "what time?" is the question asked most under announcements (issue #614).

**Independent Test**: one event with a schedule of three rows and one without; the first page shows
the schedule with its start on the first screen, on a phone as on a desktop; the second is as today.

**Acceptance Scenarios**:

1. **Given** an event with a schedule, **When** a reader opens its page, **Then** the schedule stands
   right under the line of dates, its rows in order of day and time, each its time and its text; its
   first row is on the page's first screen, a phone's as a desktop's.
2. **Given** the schedule, **Then** it says once that its times are the local time at the event's
   place, with that zone's UTC offset ("UTC+5").
3. **Given** a reader whose browser has told the site its zone, **When** its offset differs from the
   place's at the start, **Then** the start's row also gives it in the reader's time, with the
   day when that is another day -- the rule the registration deadline follows (issue #344).
4. **Given** an event without a schedule, **Then** its page is exactly as today.

---

### User Story 2 - An organizer gives the times once (Priority: P1)

**Why this priority**: nothing can show a time nobody entered.

**Independent Test**: add an event with a one-row schedule, then one with four rows; edit, copy and
clear them; each page and each form shows what was saved.

**Acceptance Scenarios**:

1. **Given** anyone who may add or edit an event, **Then** the form has an optional "Schedule" after
   the dates, saying its times are the local time at the event's place and that the first row is the
   start: one row ready -- its time empty, "Start" in place of its text -- and a plus that adds a row.
   Each row has a time in hours and minutes and a short text, and goes with its "x".
2. **Given** the ready row left without a time, **Then** the event has no schedule.
3. **Given** a row with a time, **Then** it is kept, with or without a text; the start without one
   reads "Start", in the reader's language.
4. **Given** a row with a text and no time, a time that is not a time of day, more than 20 rows or a
   text over 100 characters, **Then** the form comes back with a translated error beside the row and
   keeps everything entered.
5. **Given** rows written in any order, **Then** they are kept and shown in order of day and time; the
   first is the start.
6. **Given** a saved schedule, **Then** moving the event to other days moves its rows with it, each
   keeping its time and its day within the event; moving it to a place in another zone reads the same
   times there; a saved row taken out with its "x" can be brought back until the form is saved, as a
   material can.
7. **Given** an event copied -- "copy" today, the quick repeat of issue #613 -- **Then** the copy keeps
   the schedule as the event's page shows it, a virtual ride's start among its rows (Story 7); the
   dates are what the organizer changes.
8. **Given** the event assistant (issue #353), **When** the organizer tells it the times, **Then** it
   fills the schedule, as it fills the dates.

---

### User Story 3 - The calendar entry begins at the start (Priority: P2)

**Why this priority**: what the issue asks of the calendar; a whole-day entry does not say when to be
there.

**Independent Test**: the calendar file of an event with a schedule and of one without, read in
calendars set to the place's zone and to others.

**Acceptance Scenarios**:

1. **Given** an event with a schedule, **When** a reader adds it with "Add to calendar", **Then** the
   entry begins at the first row's moment -- its time at the place, in the place's zone -- which the
   reader's calendar shows in the reader's own zone; it ends as Q1 decides.
2. **Given** an event without a schedule, **Then** the entry is whole days, exactly as today.
3. **Given** the calendar subscription and the API's file of the event
   (`GET /api/v1/competitions/{id}/ics`), **Then** they carry the same entry as the event's own file:
   one builder makes all three (issue #398).

---

### User Story 4 - The ready text for a chat names the start (Priority: P2)

**Why this priority**: the text goes where the question is asked.

**Independent Test**: the ready text of an event with a schedule and of one without.

**Acceptance Scenarios**:

1. **Given** the ready text for a chat that issue #613 adds, **When** the event has a schedule,
   **Then** the text names the start's time; **when** it has none, **Then** the text has no time rather
   than an empty one. The wording and the order are #613's.

---

### User Story 5 - The events agents fill the schedule from their source (Priority: P2)

**Why this priority**: the maintainer asked for it with the schedule itself (2026-12-07).

**Independent Test**: the agents read recorded announcements -- one naming a meeting time and a
start, one naming no time -- with the model's answers recorded too; no agent runs against the live
sources or the model provider, since every run costs money.

**Acceptance Scenarios**:

1. **Given** a source that names times -- a meeting at 06:45, a start at 07:00 --, **Then** the event
   the agent proposes carries them as rows, in the source's words.
2. **Given** a source that names no time, **Then** the event has no schedule: a time is never guessed
   from the kind of event or from last week's.
3. **Given** an event the agents propose, **Then** it waits for review as now; the agents change no
   event already on the site.

---

### User Story 6 - A program reads and writes the schedule (Priority: P2)

**Why this priority**: what an organizer does on the site, a program can do through the API
(principle VII).

**Independent Test**: create, read, replace and clear a schedule through the API; repeat the requests
of a client that does not know the field.

**Acceptance Scenarios**:

1. **Given** an API client, **Then** every event the API returns -- the list, the detail, the answer to
   a create or a patch -- carries `schedule`: its rows in order, each its time at the place and its
   text (and its day, Q2); an empty list when there is none. It carries `start_at` too: the moment the
   event starts, with its place's UTC offset -- its first row's, or its virtual ride's (Story 7) --,
   or null when it has none.
2. **Given** a client creating or patching an event, **Then** it may send `schedule`; a patch's
   schedule replaces the whole list, a patch without one leaves it as it was, and an empty list
   removes it. `start_at` is only read.
3. **Given** a client written before this change, **Then** it sends and gets what it did, with one
   field more that it ignores, and its patches never touch the schedule (principle XI).
4. **Given** a row without a time, a time finer than a minute or with a zone, a text over 100
   characters or more than 20 rows, **Then** the answer is a 422 naming the row and the field.

---

### User Story 7 - A virtual ride's event starts when its ride does (Priority: P2)

**Why this priority**: an event made on the virtual ride page comes with its ride and the ride's
Discord room, made only there (the maintainer, 2026-12-07); the ride's start is set there once, and
the event should neither ask for it again (principle XIII) nor keep a copy of it that could drift
(principle VIII).

**Independent Test**: gather a race at a date and time with the calendar box ticked; the event form
shows the race's start, fixed; saved, the event's page, its calendar file, the ready text and the API
give that start; another race gathered for the event moves it; a copy of the event keeps it as a row
of its own.

**Acceptance Scenarios**:

1. **Given** an event ridden in a virtual ride or race -- made on the virtual ride page, or holding a
   race gathered for it there (`specs/site/events.md` Story 1.6) --, **Then** it starts at the ride's
   start, read from the ride and kept nowhere else: the event's page, its calendar entry, the ready
   text for a chat and the API give the ride's moment, its time at the event's place.
2. **Given** the event form opened from the virtual ride page, or such an event's edit form, **Then**
   in place of the ready row the schedule shows the ride's start as its row "Start", fixed, saying
   that it is the virtual ride's and that another start comes only with another ride gathered on that
   page -- a ride's start never changes once gathered; the organizer's rows, added with the plus,
   stand with it in order of time.
3. **Given** the ride cancelled, **Then** the event still starts at its start, as its page still opens
   it; a race gathered for the event in its place brings its own start.
4. **Given** a copy of such an event, **Then** the copy is ridden in no ride -- a ride and its Discord
   room are gathered only on the virtual ride page --: the start it keeps is a row of its own, which
   its organizer may change.

---

### Edge Cases

- A place without coordinates anywhere up its chain, or no place: the times are read in UTC, as the
  deadline is (issue #344), and the page says "UTC".
- A time the clocks skip at the place that day (they move forward) is read with the offset before the
  jump, so "02:30" begins at 03:30 by the new clock; a time the clocks pass twice (they move back) is
  the first of the two.
- With days on rows (Q2): an event's dates shortened past a row's day are refused with an error
  naming the row, rather than the row dropped.
- Registration without a deadline still closes at the end of the event's last day at its place: a
  schedule changes nothing in registration.
- A hidden, invite-only or pending event: its schedule goes wherever the event goes and nowhere else.
- A row taken out of the form is erased when the form is saved; a deleted event keeps its rows with
  it, hidden as it is.
- An event whose dates leave out its virtual ride's day -- moved since, or holding a race gathered
  for another day -- still starts at the ride's start; the page names that day beside its time.
- An event stored before this change has no schedule: its page, its calendar entry and its API
  answers stay as they are, apart from the new fields, empty -- unless it is ridden in a virtual ride,
  whose start it now shows (Story 7). Nothing stored changes either way.

## Requirements

### Functional Requirements

- **FR-001**: An event may carry an optional schedule of up to 20 rows; a row is a time of day -- hours
  and minutes, the clock at the event's place --, a text of up to 100 characters (as Q3 decides), and
  its day within the event (as Q2 decides). No zone is stored: it is worked out from the place on
  every use (principle VIII, issue #344).
- **FR-002**: The rows are ordered by day and time; the first is the event's start, unless the event
  is ridden in a virtual ride (FR-011).
- **FR-003**: Whoever may add or edit an event may set, change and remove its schedule, on the site and
  through the API, under the rules that hold for its dates.
- **FR-004**: The event's page shows the schedule under its dates, the first row on the first screen,
  its times at the place with the zone's UTC offset said once, and the start also in the reader's
  zone when the offsets differ (issue #344's rule for a time bound to an event).
- **FR-005**: The event's calendar entry -- its own file, the subscription and the API's file, all from
  one builder -- begins at the first row's moment when there is a schedule and is whole days when there
  is none; with a schedule, it ends as Q1 decides.
- **FR-006**: A copy of an event keeps its schedule as the event's page shows it: the start of one
  ridden in a virtual ride becomes a row of the copy's own, since a copy is ridden in no ride.
- **FR-007**: The ready text for a chat (issue #613) takes the start's time from the schedule, and
  leaves the time out when there is none.
- **FR-008**: The API carries the schedule as the optional field `schedule` in every event it returns,
  and takes it in a create and a patch; a wrong row is a 422 naming the row and the field. Every
  event it returns also carries `start_at`, which is only read: the moment the event starts, or null.
  Nothing else in v1 changes (principle XI).
- **FR-009**: The events agents fill the schedule only with the times their source states, in its
  words; a time is never guessed (principle I); they change no event already on the site (principle
  II).
- **FR-010**: The event assistant fills the schedule when the organizer names times.
- **FR-011**: An event ridden in a virtual ride or race starts at the ride's start, read from the
  ride on every use and stored nowhere else (principles VIII and XIII); its forms show it as the
  schedule's row "Start", fixed, and another start comes only with another ride gathered on the
  virtual ride page. A cancelled ride still gives its event its start; a race gathered for the event
  in its place gives its own.
- **FR-012**: Every word the feature adds -- the section's name and hint, the ready row's "Start", the
  buttons, the errors -- reads in Russian, Kazakh and English (principle IV).
- **FR-013**: Every control has an accessible name -- each row's time and text, the plus, each "x" --
  and is reached by keyboard and, on a phone, by a tap across 44 px; the schedule on the page is a list
  a screen reader reads as one (principle XII).
- **FR-014**: Events stored before the change are not altered: no schedule is made for them or read out
  of their descriptions (principles I and IX); one ridden in a virtual ride shows its ride's start,
  read from the ride (FR-011).

### Key Entities

- **Event** (existing, `specs/site/events.md`): may carry a schedule. Its days stay its dates, its zone
  its place's; ridden in a virtual ride, its start is the ride's.
- **Virtual ride or race** (existing, `specs/site/site-shell.md`): gathered on the virtual ride page
  with a start that never changes and, for an organizer, a Discord room; the event ridden in it starts
  at its start.
- **Schedule row** (new): belongs to one event -- a time of day, a short text and, as Q2 decides, its
  day within the event; ordered by day and time. Taken out of the form, a row is erased; it stays with
  its event while the event exists, deleted or not.

## Success Criteria

### Measurable Outcomes

- **SC-001**: On every browser and device the browser tests run on, phones included, a reader sees an
  event's start without scrolling.
- **SC-002**: An event with a schedule, added to calendars set to three zones -- the place's, one east
  of it and one west -- begins at the same moment in each.
- **SC-003**: A ride's organizer gives its start by filling one field: the ready row's time.
- **SC-004**: Every event stored before the change has the same page, calendar entry and API answer as
  before, but for an empty schedule -- and, for one ridden in a virtual ride, its ride's start.
- **SC-005**: A program that worked with the API before the change works unchanged.
- **SC-006**: Given recorded announcements with and without times, the events the agents propose carry
  exactly the times the texts state, and none where they state none.
- **SC-007**: Every event ridden in a virtual ride starts -- on its page, in its calendar entry, in
  the ready text and through the API -- at the moment its ride starts; no form or request sets
  another.

## Assumptions

- The first row is the start whatever it says -- the meeting before the start, or the start itself, as
  the organizer writes it; later starts (categories or distances starting apart) are rows of their own.
- Not in this change, each able to follow on its own: the list, the grid, the map and the phone's list
  show no time and do not sort by it; the line a chat shows under a pasted link and the page's meta
  description keep their date and place; search engines' structured data keep the day; the calendar
  entry's own description keeps its summary.
- Issue #613 adds the ready text and the quick repeat; whichever of the two lands second joins them.
  What a repeat of an event ridden in a virtual ride offers is #613's to say; whatever it is, a copy
  is ridden in no ride (FR-006).
- The words the virtual ride page writes into its event -- the description and the picture's line --
  keep naming the start on the host's clock with its offset, as today; the schedule gives the same
  moment at the event's place.
- How the phones' calendars show the entry is not tried on real devices yet, as #398's own file was
  not.
