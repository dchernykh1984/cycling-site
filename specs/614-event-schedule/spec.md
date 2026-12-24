# Feature Specification: An optional schedule for an event

**Feature Branch**: `614-event-schedule`

**Created**: 2026-12-07

**Status**: Draft -- the maintainer answered its questions on 2026-12-08; no code until they approve
this and the plan

**Input**: Issue #614, "An event: an optional schedule, its first row the start" (retitled on
2026-12-07, when a schedule was agreed with the maintainer in place of a separate "Start time"
field). An event carries only its days and its times are written in its description, so the entry a
phone's calendar gets lasts the whole day -- #398 recorded that as the maintainer's choice -- while
under announcements in chats the question asked most is "what time?". The issue asks for an optional
schedule: rows of a time and a short text; the first row labelled "Start" in advance, so that a ride
needs only its time; a race's items added with a plus (05:00 the start at Halyk Arena, 09:00 the shop
in Tuganbai, 12:00 the expected finish); the first row's time on the event's page, right under its dates,
in the ready text for a chat and in the phone's calendar, in the zone of the event's place (#344);
whole days without a schedule; the agents filling it only with what their source says; in the API an
optional field older programs do not notice (principle XI).

## Decisions taken (the maintainer, 2026-12-07)

- **#398's choice is revisited**: an event may carry its times (the `interface` skill's "Time first
  for a ride" records the same old choice).
- **A schedule rather than one time**: an optional section of rows, each a time and a short line,
  added with a plus. The first row comes ready as the start, so a ride gives one time, or none; a race
  adds rows.
- **The row marked "Start" is the start**: the form's first row comes marked; that row's time and
  text are what the event's page shows under its dates and what the ready text for a chat (issue
  #613) gives, while the phone's calendar entry begins at the earliest row. An event without a
  schedule stays whole days, as now.
- **The events agents fill the schedule too**, with what their source says and nothing more
  (principle I).
- **Virtual rides count too**: an event made on the virtual ride page comes with its ride and that
  ride's Discord room, which only that page makes; copying such an event and adding a schedule must
  take them into account (Stories 7 and 8).

From the maintainer's review of this spec, the same day:

- **Where and when**: the schedule is there so that everyone at the start knows where and when to be
  -- lifting an event from "we meet at ten under the oak" to a plan, rather than sparing its organizer
  a field. So a row may say where (Story 9), and an event without a start stands out (Story 10).
- **One rule for the start**: the start is the row marked so, with its own text; the calendar entry
  begins at the earliest row, since a meeting before the start is also when to come.
- **An event held in virtual rides takes from them all that their times decide**: its days, the
  starts of all its rides and of their categories, the line a chat shows under its link, the start in
  its description and its picture; its forms show these fixed (Stories 7 and 8).
- **A cancelled ride promises no start**: until a ride is gathered in its place, its row says it is
  cancelled, and neither the calendar entry nor the ready text gives a time.
- **A virtual ride's riders join from anywhere**: every row of its event also gives their own time.
- **One list in the API**: a ride's rows are in `schedule`, marked as the ride's and only read.
- **The admin pages no longer change a ride's start.**

From the maintainer's answers and second review, 2026-12-08:

- **The four questions are answered** (Clarifications): the calendar entry runs from the earliest
  row to the latest; a row names its day; a row's text is in three languages, as the title is; a
  missing start is marked on the event's own page for whoever may edit it, not in a setup hint.
- **Live content is not changed by a migration in the repository**: the events held in virtual rides
  made before this change are brought into step after the deploy by a one-off command, only on the
  maintainer's word -- listed and tried without writing first, their old values kept outside the
  repository for rollback (FR-014).

## Clarifications

### Session 2026-12-07

Put to the maintainer on 2026-12-07 and answered by them on 2026-12-08.

- Q1: How long should the phone's calendar entry be? It decides what a phone shows and what the tests
  pin. -> A: as proposed -- from the earliest row to the latest; with one row, a one-day event's entry
  is the moment of its start and a multi-day event's runs to the end of its last day. One fixed
  length for every event would be an invented end.
- Q2: For an event over several days, does a row name its day? It decides whether a stage race can
  have a schedule for each day. -> A: yes -- one of the event's days, the first unless chosen; a ride
  that ends after midnight puts its finish on the next day. Races over several days and virtual
  races' stages on different days need it.
- Q3: Is a row's text one line as its author writes it, like a material's caption, or three
  languages, like the title? It decides how heavy each row is on a phone. -> A: three languages, like
  the title: what a reader reads is in the three by default, and it asks nothing more of an
  organizer -- the form gives one field, the Kazakh and the English folded under it and optional; an
  empty one shows the Russian; the agents and the assistant fill the three, as they fill the title.
- Q4: Should the setup hint (issue #319) put an organizer's coming event without a start to them? It
  decides whether a missing start reaches the one who can fix it beyond the form and the moderators.
  -> A: no -- setup hints are about setting up the site, one at a time, and a line that changes with
  every event would be closed unread. Besides the form's words and the moderators' mark, the event's
  own page shows "No start time" to whoever may edit it: the page the form opens when saved (Story
  10).

## User Scenarios & Testing

### User Story 1 - A reader sees when it starts and what happens when (Priority: P1)

A rider opens an event's page from a chat and sees its start and the rest of its schedule without
reading the description.

**Why this priority**: "what time?" is the question asked most under announcements (issue #614).

**Independent Test**: one event with a schedule of three rows and one without; the first page shows
the schedule with its start under the dates, on a phone as on a desktop; the second is as today.

**Acceptance Scenarios**:

1. **Given** an event with a schedule, **When** a reader opens its page, **Then** the schedule stands
   right under the line of dates, its rows in order of day and time, each its time and its text, the
   start's marked. Whether the start is on a phone's first screen depends on what stands over it -- the line
   that asks to sign in, the title's length, the chips -- and is not promised (the maintainer, 2026-12-24).
2. **Given** the schedule, **Then** it says once that its times are the local time at the event's
   place, with that zone's UTC offset ("UTC+5").
3. **Given** a reader whose browser has told the site its zone, **When** its offset differs from the
   place's at the start, **Then** the start's row also gives it in the reader's time, with the
   day when that is another day -- the rule the registration deadline follows (issue #344); so does
   every row of an event held in virtual rides (Story 7).
4. **Given** an event without a schedule, **Then** its page is exactly as today.

---

### User Story 2 - An organizer gives the times once (Priority: P1)

**Why this priority**: nothing can show a time nobody entered.

**Independent Test**: add an event with a one-row schedule, then one with four rows; edit, copy and
clear them; each page and each form shows what was saved.

**Acceptance Scenarios**:

1. **Given** anyone who may add or edit an event, **Then** the form has an optional "Schedule" after
   the dates, saying its times are the local time at the event's place and what its start is for
   (Story 10): one row ready -- its time empty, "Start" in place of its text, marked as the start --
   and a plus that adds a row. Each row has its day -- for an event over several days, the first
   unless another is chosen --, a time in hours and minutes, a short text -- one field, its Kazakh and
   English folded under it and optional --, its place (Story 9) and the mark of the start, which one
   row holds at a time, and goes with its "x".
2. **Given** the ready row left without a time, **Then** it is left out: with no other row the event
   has no schedule, with others it has no start.
3. **Given** a row with a time, **Then** it is kept, with or without a text; the start without one
   reads "Start", in the reader's language.
4. **Given** a row with a text and no time, a time that is not a time of day, more than 20 rows or a
   text over 100 characters in any language, **Then** the form comes back with a translated error
   beside the row and keeps everything entered.
5. **Given** rows written in any order, **Then** they are kept and shown in order of day and time; the
   start is the row marked so, wherever it stands.
6. **Given** a saved schedule, **Then** moving the event to other days moves its rows with it, each
   keeping its time and its day within the event; moving it to a place in another zone reads the same
   times there; a saved row taken out with its "x" can be brought back until the form is saved, as a
   material can.
7. **Given** an event copied -- "copy" today, the quick repeat of issue #613 -- **Then** the copy keeps
   the schedule as the event's page shows it, the starts of its virtual rides among its rows (Story
   7); the dates are what the organizer changes.
8. **Given** the event assistant (issue #353), **When** the organizer tells it the times, **Then** it
   fills the schedule -- each row's day, time, text and place --, as it fills the dates and the
   event's place.

---

### User Story 3 - The calendar entry begins at the schedule's earliest time (Priority: P2)

**Why this priority**: what the issue asks of the calendar; a whole-day entry does not say when to be
there, and a meeting before the start is also when to come.

**Independent Test**: the calendar file of an event with a schedule and of one without, read in
calendars set to the place's zone and to others.

**Acceptance Scenarios**:

1. **Given** an event with a schedule, **When** a reader adds it with "Add to calendar", **Then** the
   entry begins at the earliest row's moment, marked as the start or not -- its time at the place, in
   the place's zone -- which the reader's calendar shows in the reader's own zone; it ends at the
   latest row's moment, and with one row a one-day event's entry is that moment and a multi-day
   event's runs to the end of its last day at the place.
2. **Given** an event without a schedule, **Then** the entry is whole days, exactly as today; so is
   one whose every virtual ride is cancelled (Story 7).
3. **Given** the calendar subscription and the API's file of the event
   (`GET /api/v1/competitions/{id}/ics`), **Then** they carry the same entry as the event's own file:
   one builder makes all three (issue #398).

---

### User Story 4 - The ready text for a chat names the start (Priority: P2)

**Why this priority**: the text goes where the question is asked.

**Independent Test**: the ready text of an event with a schedule and of one without.

**Acceptance Scenarios**:

1. **Given** the ready text for a chat that issue #613 adds, **When** the event has a start,
   **Then** the text names the start row's time and text; **when** it has none -- no schedule, no row
   marked, or every virtual ride cancelled --, **Then** the text has no time rather than an empty one.
   The wording and the order are #613's.

---

### User Story 5 - The events agents fill the schedule from their source (Priority: P2)

**Why this priority**: the maintainer asked for it with the schedule itself (2026-12-07).

**Independent Test**: the agents read recorded announcements -- one naming a meeting time and a
start, one naming no time -- with the model's answers recorded too; no agent runs against the live
sources or the model provider, since every run costs money.

**Acceptance Scenarios**:

1. **Given** a source that names times -- a meeting at 06:45, a start at 07:00 --, **Then** the event
   the agent proposes carries them as rows, in the source's words in the three languages, as it gives
   the title, the one it calls the start marked so; a source naming one time only -- "we meet at ten"
   -- gives that time as the start.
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
   a create or a patch -- carries `schedule`: every row the page shows, in order, each its day, its
   time at the place, its text in the three languages, whether it is the start and its place (Story
   9), a virtual ride's row marked as the ride's (Story 7); an empty list when there is none. It
   carries `start_at` too: the moment the event starts, with its place's UTC offset, or null when it
   has none.
2. **Given** a client creating or patching an event, **Then** it may send `schedule`, the event's own
   rows: a patch's list replaces them, a patch without one leaves them as they were, and an empty list
   removes them; rows marked as a ride's are passed over, as is `start_at`, which is only read.
3. **Given** a client written before this change, **Then** it sends and gets what it did, with one
   field more that it ignores, and its patches never touch the schedule (principle XI).
4. **Given** a row without a time, a time finer than a minute or with a zone, a text over 100
   characters in any language, a day the event does not have, more than 20 rows, two rows marked as
   the start -- or one in an event held in virtual rides --, or a place that is not one venue the
   client may choose or one point on the earth, **Then** the answer is a 422 naming the row and the
   field.
5. **Given** an event held in virtual rides, **When** a patch sends its days or the line a chat shows
   under its link, **Then** the values it has pass and others are a 422 naming the field: they follow
   its rides (Story 8).

---

### User Story 7 - A virtual event's schedule comes from its rides (Priority: P2)

**Why this priority**: an event made on the virtual ride page, or holding rides gathered for it there,
has its starts set once in its rides, with their Discord rooms, made only there (the maintainer,
2026-12-07); the event should neither ask for them again (principle XIII) nor keep copies that drift
(principle VIII). An event may hold several rides -- categories at different times, stages on
different days, a repeat for another time zone (the maintainer's review).

**Independent Test**: gather for one event a race whose two categories start apart and a time trial;
then cancel the race, and gather another; the form, the page, the calendar file, the ready text and
the API follow each step; a repeat of the event is made on the virtual ride page, with a ride of
its own (issue #613).

**Acceptance Scenarios**:

1. **Given** an event held in virtual rides -- made on the virtual ride page, or holding rides
   gathered for it there (`specs/site/events.md` Story 1.6) --, **Then** each of its rides that is
   not cancelled gives its rows, read from the ride and kept nowhere else, each on its day with a text
   naming its route, and a category's its category: a ride, or a race starting everyone at once, its
   start; a group race whose categories start apart, each category's start -- the race's, later by
   the category's place in the event's order times the gap between them; a time trial, its first
   start and its last rider's. They are starts but for a time trial's last, and the earliest is the
   event's start.
2. **Given** the event form opened from the virtual ride page, or such an event's edit form, **Then**
   the rides' rows stand fixed, saying they are the virtual rides' and that another start comes only
   with another ride gathered on that page; the organizer's own rows -- the Discord room opening, a
   warm-up, the awards --, added with the plus, stand with them in order of time, and none of them is
   the start.
3. **Given** a reader whose zone's offset differs from the place's, **Then** every row of such an
   event also gives the reader's time -- the event's place is a point in the virtual world, and its
   riders join from anywhere.
4. **Given** every ride of the event cancelled and none gathered in its place, **Then** the start row
   of the one its page opens stays, saying the ride is cancelled, and the event has no start: the
   ready text names no time, the calendar entry is whole days and the API's `start_at` is null. A ride
   gathered for it brings its own start, and the cancelled one's row goes.
5. **Given** a repeat of such an event, **Then** it is made on the virtual ride page, with a ride of
   its own -- a ride and its Discord room are gathered only there --, whose starts are its start rows
   (issue #613).

---

### User Story 8 - A virtual event's days and words follow its rides (Priority: P2)

**Why this priority**: the virtual ride page writes the start's day and time into the event's dates,
the line a chat shows under its link, its description and its picture; when the ride is cancelled
and another gathered for another day, the ride moves and those stay (the maintainer's review).

**Independent Test**: gather a race for the 13th with the calendar box ticked, cancel it and gather
another for the 20th; the event's dates and its place in the calendar, the list and the map, the line
under its link, its description and its picture all give the 20th, and the form offers none of them to
change.

**Acceptance Scenarios**:

1. **Given** an event held in virtual rides, **Then** its days are its rides' -- from the day of the
   earliest start to the day of the latest, at the event's place, or to the day of its own latest row
   when that is later -- and follow them whenever a ride is gathered for it or cancelled; the
   calendar, the list, the map and the API list it on those days. With every ride cancelled, its days
   stay. The form shows the dates fixed, saying why.
2. **Given** such an event, **Then** the line a chat shows under its link is built from its schedule
   when shown -- its title, and the start's day and time at the event's place -- rather than kept as
   text; with every ride cancelled it names no time. The form shows it fixed.
3. **Given** such an event, **Then** its description carries no start of its own: the schedule's
   start row, which links to its ride on the virtual ride page, is the start. The virtual ride page
   writes the rest of the description as now -- the route, the finish, how to take part --, and that
   stays its organizer's.
4. **Given** such an event with the picture the site drew for it, **Then** the picture gives the
   start's day and time at the event's place and is drawn again whenever the start changes; with
   every ride cancelled it says the ride is cancelled. The form shows the picture fixed.
5. **Given** the site's admin pages, **Then** a ride's start is shown there and not changed, as
   everywhere: another start is another ride; their other changes to a ride -- cancelling it, tying
   it to an event -- are followed by its event as the virtual ride page's are, and an event moved
   there, its own rows changed or its race given or relieved of a category takes its days as its edit
   page would give them.

---

### User Story 9 - A row says where (Priority: P2)

**Why this priority**: in the issue's own example -- 05:00 the start at Halyk Arena, 09:00 the shop in
Tuganbai, 12:00 the finish -- the place is half of each row, and a place in free text does not open
on a map (the maintainer's review).

**Independent Test**: an event with its start at its venue, a row at another venue and one at a
point, and an event at its city's "Other location"; each page names the places and opens them on the
site's map, and the API gives them; the assistant fills a row's place from the organizer's words.

**Acceptance Scenarios**:

1. **Given** anyone editing a schedule, **Then** each row may name its place -- a venue of the site's
   places, chosen as the event's own place is, or a point on the map --; the start row comes with the
   event's venue, which it follows until given a place of its own.
2. **Given** a row with a place, **Then** the page names it beside the row's time and links it to the
   site's map: a venue to its place there (`/{lang}/map/?location=<id>`), a point to that point.
3. **Given** an event at its city's "Other location" -- a place nobody named -- whose start row names
   no place of its own, **Then** the page says beside the start's time that its place is not given.
4. **Given** the event assistant, **When** the organizer says where a time happens -- "we meet at 6:45
   at Halyk Arena" --, **Then** the row gets that place as the event gets its own: a venue of the
   site's places, or a point when the organizer wrote its numbers; a spot the site does not have is
   left for the organizer to choose, and the assistant says so. The agents fill no row's place.

---

### User Story 10 - A missing start stands out (Priority: P2)

**Why this priority**: an optional schedule is one most will leave empty, and an event without a start
time is the "we meet at ten under the oak" the schedule is there to end (the maintainer's review).

**Independent Test**: two events waiting for review, one with a start and one without; the form, the
moderators' queue and each event's page as its organizer, a moderator and a reader see it.

**Acceptance Scenarios**:

1. **Given** the event form, **Then** the schedule says beside it what the start's time is for -- the
   event's page, the ready text for a chat and the phone's calendar -- and that without it they give
   no time.
2. **Given** an event waiting for review without a start, **Then** the moderators' queue and the
   approve button on its page mark it "No start time"; one with a start is not marked.
3. **Given** an event without a start that is not over, **Then** its own page shows the same "No
   start time" to whoever may edit it -- its organizer, the moderators -- and to nobody else; it is
   the page the form opens when saved, so its organizer sees it at once. No setup hint (issue #319)
   names it.

---

### Edge Cases

- A place without coordinates anywhere up its chain, or no place: the times are read in UTC, as the
  deadline is (issue #344), and the page says "UTC".
- A time the clocks skip at the place that day (they move forward) is read with the offset before the
  jump, so "02:30" begins at 03:30 by the new clock; a time the clocks pass twice (they move back) is
  the first of the two.
- An event's dates shortened past a row's day are refused with an error naming the row, rather than
  the row dropped; an event held in virtual rides, whose days follow its rides, keeps them long
  enough for its own rows (Story 8).
- Registration without a deadline still closes at the end of the event's last day at its place: a
  schedule changes nothing in registration.
- A hidden, invite-only or pending event: its schedule goes wherever the event goes and nowhere else.
- A row taken out of the form is erased when the form is saved; a deleted event keeps its rows with
  it, hidden as it is.
- An event on the road that its organizer also gathers a virtual race for takes its rides' days from
  then on, as any event held in virtual rides does; a race is gathered for an event only by its
  organizer, on the virtual ride page.
- A category added, taken out or moved in the event's order moves its rides' rows, read on each use,
  as it moves the race's own start list; a group race whose categories start together, or ride apart,
  gives one row; a time trial's last start moves as riders join it.
- A ride gathered in place of another on another route, or with other gaps, leaves the rest of the
  description -- the route, the finish, how riders start -- to its organizer; the rows name each
  ride's route.
- An event stored before this change has no schedule: its page, its calendar entry and its API
  answers stay as they are, apart from the new fields, empty -- unless it is held in virtual rides:
  it shows its rides' starts at once, and after the deploy, only on the maintainer's word, a one-off
  command moves it to its rides' days, takes the start's line out of its description and draws its
  picture again (Story 8, FR-014).

## Requirements

### Functional Requirements

- **FR-001**: An event may carry an optional schedule of up to 20 rows of its own; a row is its day
  within the event -- the first unless chosen --, a time of day -- hours and minutes, the clock at the
  event's place --, a text of up to 100 characters in Russian, Kazakh and English, as the title is, an
  empty one showing the Russian, whether it is the start, and, if given, its place (FR-018). No zone
  is stored: it is worked out from the place on every use (principle VIII, issue #344).
- **FR-002**: The rows are ordered by day and time. The event's start is its earliest row marked as
  the start: the ready row comes marked, one of the event's own rows at most holds the mark, and none
  in an event held in virtual rides, whose rides' starts hold it (FR-011). The calendar entry begins at
  the earliest row, marked or not.
- **FR-003**: Whoever may add or edit an event may set, change and remove its schedule, on the site and
  through the API, under the rules that hold for its dates.
- **FR-004**: The event's page shows the schedule right under its dates, the start row marked,
  its times at the place with the zone's UTC offset said once, and the start also in the reader's
  zone when the offsets differ -- every row, for an event held in virtual rides (issue #344's rule for
  a time bound to an event).
- **FR-005**: The event's calendar entry -- its own file, the subscription and the API's file, all from
  one builder -- runs from the earliest row's moment to the latest's when there is a schedule; with
  one row, a one-day event's entry is that moment and a multi-day event's runs to the end of its last
  day. It is whole days when there is no schedule, or when every ride of an event held in virtual
  rides is cancelled.
- **FR-006**: The full form of a repeat starts with the event's own schedule rows, the start marked,
  which its organizer may change. An event held in virtual rides is repeated on the virtual ride page,
  with a ride of its own (issue #613): its starts are that ride's, and it does not take the line under
  the link the old rides built.
- **FR-007**: The ready text for a chat (issue #613) takes the start's time and text from the start
  row, and leaves the time out when there is none -- every ride cancelled included.
- **FR-008**: The API carries the schedule as the optional field `schedule` in every event it returns
  -- every row the page shows, a ride's row marked as the ride's and only read --, and takes the
  event's own rows in a create and a patch, passing over rows marked as a ride's; a wrong row is a 422
  naming the row and the field. Every event it returns also carries `start_at`, which is only read:
  the moment the event starts, or null. For an event held in virtual rides, a patch may send its days
  and the line under its link as they are, and other values are a 422 naming the field (FR-015,
  FR-016). Nothing else in v1 changes (principle XI).
- **FR-009**: The events agents fill the schedule only with the times their source states, in its
  words, the texts in the three languages as they give the title, marking as the start the time it
  calls the start, or its one time when it states only one; a time is never guessed (principle I);
  they change no event already on the site (principle II).
- **FR-010**: The event assistant fills the schedule when the organizer names times -- each row's day,
  its text in the three languages as it fills the title, and its place as it fills the event's
  (FR-018) --, marking the start as the agents do.
- **FR-011**: An event held in virtual rides -- the one its page opens (`virtual_ride`) and every ride
  or race gathered for it -- has their starts among its rows, read from the rides on every use and
  stored nowhere else (principles VIII and XIII): each ride not cancelled gives its start; a group
  race whose categories start apart, each category's; a time trial, its first start and its last
  rider's. Its forms show these rows fixed; another start comes only with another ride gathered on the
  virtual ride page. While every ride is cancelled and none is gathered in its place, the start row of
  the one its page opens stays, marked cancelled, and the event has no start (FR-005, FR-007).
- **FR-012**: Every word the feature adds -- the section's name and hint, the ready row's "Start", the
  mark of the start, the place's words, the cancelled ride's, the fixed fields' explanations, "No
  start time", the buttons, the errors -- reads in Russian, Kazakh and English (principle IV).
- **FR-013**: Every control has an accessible name -- each row's time, text, place and mark of the
  start, the plus, each "x" -- and is reached by keyboard and, on a phone, by a tap across 44 px; the
  schedule on the page is a list a screen reader reads as one (principle XII).
- **FR-014**: Events stored before the change are not altered by it: no schedule is made for them or
  read out of their descriptions, and no migration rewrites them (principles I and IX). Those held in
  virtual rides are brought into step with their rides (FR-015, FR-016) after the deploy, only on the
  maintainer's word, by a one-off command: it first lists them with what would change and writes
  nothing; it keeps their old description, dates and picture outside the repository for rollback, which
  puts them back with the event's own rows keeping their dates -- its old days reaching a row that lies
  further --; and it leaves as it is a picture their organizer put in place of the one the site drew.
- **FR-015**: The days of an event held in virtual rides are its rides' -- from the earliest start's
  day to the latest's, at its place, reaching its own rows' days, which keep their dates as the first
  day moves --, written by one function whenever one of its rides is gathered or cancelled, and shown
  fixed in its forms; the rides are the source (principle VIII). While a ride is still to be ridden,
  its own rows may stand to the day after its rides' last (a finish after midnight), no further (the
  maintainer, 2026-12-09).
- **FR-016**: The line a chat shows under the link of an event held in virtual rides is built from its
  schedule when shown and kept nowhere; its description carries no start of its own, the schedule's
  start row linking to its ride; the picture the site drew for it gives the start at its place and is
  drawn again whenever the start changes. Its forms show the line and the picture fixed.
- **FR-017**: A ride's start is not changed in the site's admin pages -- another start is another ride
  --, and their other changes to a ride are followed by its event as the virtual ride page's are; so
  are an event's place, its own rows and its race's categories changed there, as on its edit page.
- **FR-018**: A row may name its place -- a venue of the site's places, chosen as the event's own place
  is, or a point --, and the page links it to the site's map; the start row comes with the event's
  venue; an event at its city's "Other location" whose start row names no place of its own says beside
  the start's time that its place is not given. The event assistant fills a row's place as it fills
  the event's; the agents fill none: a row's place is not guessed from a source.
- **FR-019**: An event without a start stands out: the form says beside the schedule what the start's
  time is for; the moderators' queue and the approve button on a waiting event's page mark one
  without a start "No start time"; and its page, which the form opens when saved, shows the same to
  whoever may edit it, while it is not over, and to nobody else. No setup hint names it.

### Key Entities

- **Event** (existing, `specs/site/events.md`): may carry a schedule. Its days stay its dates, its zone
  its place's; held in virtual rides, its days, its starts and the words bound to them are its rides'.
- **Virtual ride or race** (existing, `specs/site/site-shell.md`): gathered on the virtual ride page
  with a start that never changes, how its categories or riders start, and, for an organizer, a
  Discord room; an event's are the one its page opens and those gathered for it, and their starts
  are rows of its schedule.
- **Schedule row** (new): belongs to one event -- its day within the event, a time of day, a short
  text in three languages, whether it is the start, and, if given, its place: a venue or a point;
  ordered by day and time. Taken out of the form, a row is erased; it stays with its event while the
  event exists, deleted or not.

## Success Criteria

### Measurable Outcomes

- **SC-001**: On every browser and device the browser tests run on, phones included, a reader sees an
  event's start without scrolling.
- **SC-002**: An event with a schedule, added to calendars set to three zones -- the place's, one east
  of it and one west -- begins at the same moment in each.
- **SC-003**: A ride's organizer gives its start by filling one field: the ready row's time.
- **SC-004**: Every event stored before the change has the same page, calendar entry and API answer as
  before, but for an empty schedule -- and, for one held in virtual rides, what follows its rides.
- **SC-005**: A program that worked with the API before the change works unchanged.
- **SC-006**: Given recorded announcements with and without times, the events the agents propose carry
  exactly the times the texts state, and none where they state none.
- **SC-007**: After every ride gathered for an event or cancelled, the event gives -- on its page, in
  the calendar, the list and the map, in its calendar entry, the line under its link, its picture,
  the ready text and the API -- the days and starts its rides have; no form or request sets others.
- **SC-008**: Every row that names a place opens it on the site's map in one tap.
- **SC-009**: A moderator sees which waiting events have no start without opening any of them, and an
  organizer sees that theirs has none on the page that opens when its form is saved.

## Assumptions

- The start is the row marked so, whatever it says; later starts of the event's own (categories or
  distances starting apart) are rows of their own, unmarked.
- Not in this change, each able to follow on its own: the list, the grid, the map and the phone's list
  show no time and do not sort by it; the line a chat shows under a pasted link and the page's meta
  description keep their date and place, but for an event held in virtual rides (Story 8); search
  engines' structured data keep the day; the calendar entry's own description keeps its summary; the
  agents fill no row's place; a time trial's riders' own starts are not rows.
- Issue #613 adds the ready text and the quick repeat; whichever of the two lands second joins them.
  A repeat of an event held in virtual rides is made on the virtual ride page, with a ride of its own
  (FR-006).
- The virtual ride page stops writing the start into its event's words; the site draws the picture's
  day and time at the event's place, as the schedule gives them (Story 8).
- How the phones' calendars show the entry is not tried on real devices yet, as #398's own file was
  not.
