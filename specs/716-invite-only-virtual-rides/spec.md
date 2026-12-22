# Feature Specification: A closed event's virtual rides and races stay with the people it is open to

**Feature Branch**: `716-invite-only-virtual-rides`

**Created**: 2026-12-22

**Status**: Decided with the maintainer on 2026-12-22; built in the same pull request

**Input**: Issue #716. Check that the virtual rides and races of invite-only events are seen only by the people
who may open the event, not by everyone; where that is not so, fix it.

## What the code did (main at 74f97f16d)

- A race with protocols (`GroupRide.competition`) followed its event already: `_shown` in
  `api/endpoints/virtual_ride.py` kept the lobby's list, a link, joining, leaving, cancelling, the wind, the start
  line and the results to whoever may open the event, the race's host and its riders
  (`tests/test_virtual_race.py`). Protocols follow their event as well (`protocols/access.py`, `shows_protocols`).
- A ride or race an event's page opens (`Competition.virtual_ride`: an event made from a ride gathered on the
  trainer page, a quick repeat's ride) was everybody's: `_shown` read `GroupRide.competition` alone, and a ride
  together has none. An invite-only event's ride was listed in every member's lobby, opened by its link and joined
  by anyone.
- The lobby's list of who is on the page (`online` of `POST /api/v1/virtual-ride/presence`) told every member each
  rider's ride or race -- its id, kind and mode --, a closed one's too: "Group race: Granfondo".
- A ride together rides with the free riders on its route (`trainer/live.py`, `riders_beside`): an invite-only
  event's ride was seen on the road, and drafted, by anyone riding free there.
- The participants' rating counts invite-only events (decided in #436), and a person's card named each race's event,
  with its link, to everyone: the closed event's title, its day, the place and the field.
- An invite-only event took no race with protocols: `race.can_tie` asked for a public event, and
  `GET /api/v1/virtual-ride/events` listed public ones.

## Clarifications

### Session 2026-12-22

- Q: The participants' rating counts invite-only events, and a card names them to everyone. -> A: They count as
  before; a card names such a race's event only to a reader who may open it. Anyone else reads "A closed event",
  with no link; the day, the place in the field and the score stay.
- Q: A closed event's ride together rides with everyone on its route. -> A: Apart, as a race does: its riders see
  one another alone, and nobody else sees them.
- Q: A race with protocols for an invite-only event? -> A: Yes, in this change. Its organizer makes one (an admin
  for any); only the people the event is open to see it.
- Q: Why no Discord room for it? -> A (later the same day): a closed event is not a secret one, it is only not shown
  to everybody. Its race gets its room when asked; the site shows the room's link only to the people the event is
  open to, and tells its organizer that the room itself is open to everyone on the club's server.
- Q: The list of who is on the page shows a closed ride's riders to everyone, only not naming the ride. -> A: Nobody
  outside the ride should see them in the virtual ride: the list leaves them out for whom the ride is not shown to.
- Q: Why may several calendar events point at one virtual ride? -> A: No reason to: one ride, one event at most; an
  event keeps several rides (a multi-day one, #614). Production checked: no ride had two events.
- Q: What of a ride whose event was deleted, or an event whose ride was cancelled? -> A: A ride and its event are one
  pair. A ride may live without an event; one added to it is linked once. Deleting the event cancels its rides;
  cancelling the event's last ride still on deletes the event -- the trainer page warns first, a warning is enough.
  A cancelled ride is nobody's: nobody sees it. A ride or race that has started is not cancelled. An event rejected in
  review is not deleted: its ride stays.
- Q: Deleting an event cancels its rides that have taken place too? -> A: Yes, all go with the event; its page's
  delete says so. Q: The admin and Wagtail delete events and cancel rides past these rules? -> A: They obey the same
  rules: any deletion of an event takes its rides, and the admin cancels no ride (only the site does, asking first).
- Q: A ride removed for good -- its host's account deleted, the admin's delete -- took its event and its protocols?
  -> A (later the same day): No. An event that is over is deleted only by an admin -- its riders took part, and their
  protocols and photos stay --, and then everything goes with it, its virtual rides too. A removal for good, the
  account's or the admin's, deletes no event: an admin deletes those by hand first. Q: The admin may tie a race to
  another event, or untie it? -> A: No: read only there. Q: "Over" from its last day gone, or from its first day? ->
  A: From its last day gone at its place. Q: A host's account deleted still takes their races, the races' own
  results and bibs with them? -> A: Not any more, in this change: the event's author takes such a race on, or nobody.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - A closed event's ride is not in a stranger's lobby (Priority: P1)

An organizer gathers a ride together on the trainer page and makes an invite-only event from it, for their own
riders. A member the event is not open to must not find the ride.

**Independent Test**: a ride an invite-only event's page opens; a member not let into the event asks for the
lobby, the ride's link, joining it, its line and its results.

**Acceptance Scenarios**:

1. **Given** a ride an invite-only event's page opens, **When** a member the event is not open to opens the
   lobby (`GET /groups`, `groups` of `POST /presence`), **Then** the ride is not listed.
2. **Given** the same member, **When** they open the ride's link, join it, step onto its line, leave it or read
   its results, **Then** each answers 404, as for a ride that is not there.
3. **Given** the ride's host, a rider in it, the event's organizer, an admin, or a member let into the event (its
   invitation link opened, or registered for it), **Then** they see and join the ride as before.
4. **Given** the event is made invite-only after the ride was gathered, **Then** the next answer already leaves
   the ride out for a stranger; made open again, the ride is everybody's again.

---

### User Story 2 - The list of who is on the page keeps a closed ride to itself (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a member riding a closed ride or race, **When** a member it is not shown to reads who is on the
   page, **Then** the rider is not in the list (nor counted among the others on the page).
2. **Given** a member it is shown to, **Then** the list names the rider and their ride as before.
3. **Given** the same rider in the lobby, or riding free after leaving the ride, **Then** everybody's list has them.

---

### User Story 3 - A closed ride together rides apart (Priority: P1)

**Acceptance Scenarios**:

1. **Given** a closed ride together on a route and a member riding free on the same route, **Then** neither sees
   the other on the road.
2. **Given** two riders of the closed ride, **Then** they see one another.
3. **Given** a ride together no closed event holds, **Then** it rides with the free riders on its route as before.

---

### User Story 4 - An organizer makes a race with protocols for their invite-only event (Priority: P2)

**Acceptance Scenarios**:

1. **Given** an organizer's invite-only event, published, not over and registering on the site, **Then** the API
   offers it (`GET /events`) and makes a race for it (`POST /groups` with `competition_id`), and an invite-only
   event made on the site from a race gathered on the trainer page holds that race (the event form's draft).
2. **Given** that race, **Then** only its host, its riders and the people the event is open to see it (Story 1).
3. **Given** "Create a Discord room" ticked for it, **Then** the race gets its room; its link stands only on the
   race's card and the event's page, which only the people the event is open to see; the event's page says to who
   may edit it: "The Discord room is open to everyone on the club's server: the site only hides its link from those
   the event is closed to" -- the page the event form opens after saving.
4. **Given** a hidden event, **Then** it still takes no race.

---

### User Story 5 - A person's card names a closed race only to who may open it (Priority: P2)

**Acceptance Scenarios**:

1. **Given** a person rated from an invite-only event's race, **When** a reader the event is not open to reads
   their card (`/ratings/participants/<key>/`), **Then** that race is "A closed event": its day, its place of the
   field and its score, no title and no link.
2. **Given** the same through the API (`GET /api/v1/ratings/participants/{key}`, `/participants/mine`), **Then**
   its `competition_id` is null.
3. **Given** a reader the event is open to, **Then** the card names it and links it as before.

### Edge Cases

- A ride has one event at most (FR-010): the event form's draft of a ride that has its event opens that event's
  page instead, saying so, and a save meeting one made meanwhile in another tab does the same.
- Restoring a deleted event by hand (the admin) while another event opens its ride fails on the database's rule.
- An event made from a ride before this change and left with every ride cancelled stays on the site, as it was.
- A multi-day event loses one day's ride and keeps the others: only its last ride still on, cancelled, takes it with
  it; a ride removed for good takes none, its events taking their other rides' days.
- An event that is over is deleted by an admin alone (FR-015), so its author cannot take its riders' protocols away;
  the last ride of such an event is not cancelled by its author either, as that would delete it.
- A closed event not published yet (pending, rejected) shows its ride to its host and riders alone, as a race of
  an unpublished event is shown today.
- A hidden event closes its ride as an invite-only one does: only the people who may see a hidden event (admins)
  see it.
- A deleted event's rides are cancelled with it (FR-012), so none is left to anyone without its event.
- A replaced invitation link: who opened the old one stays let in (the event's own rule, `CompetitionInvite`), and
  so sees its ride.
- A Discord room is a channel on the club's server, which a closed event does not hide: its organizer is told so.
- The rating's filter of places lists the places of closed events' races: they count. Not in scope.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The event that holds a ride or race -- one at most (FR-010) -- is the one it is raced for
  (`GroupRide.competition`), else the one whose page opens it (`Competition.virtual_ride`), not deleted. A ride or
  race is **closed** when that event is invite-only or hidden (`trainer/live.py`: `closed_rides`, `is_closed`).
- **FR-002**: A ride or race is shown to its host and its riders; else a race with protocols to whoever may see the
  event it is raced for published (approved, not deleted, `can_see`); a closed ride to whoever may see its event;
  any other ride to everyone (`_shown`).
- **FR-003**: Shown covers the lobby's list, a link, joining, leaving, cancelling, the wind, the start line and the
  results: a member it is not shown to gets 404 for each, as for a ride that is not there.
- **FR-004**: The list of who is on the page (`online` of `POST /presence`) leaves out, for a member, the riders
  of a ride or race not shown to them; the others it names as before.
- **FR-005**: A closed ride together rides apart: its riders see their ride alone, and a free rider sees no closed
  ride's riders.
- **FR-006**: A race with protocols may be tied to an event approved, not deleted and not hidden -- an invite-only
  one too -- not over and registering on the site, by its organizer or an admin (`race.can_tie`);
  `GET /api/v1/virtual-ride/events` lists such events.
- **FR-007**: A closed race's Discord room is opened when asked, as any other; its link reaches only the people the
  race is shown to. The event's page tells who may edit it that the room itself is open to everyone on the club's
  server -- the trainer page ties no event to what it gathers: the event form does, and opens the event's page;
  through the API an invite-only event's `discord_room_url` says the same. The group schemas stay as they were: they
  are the desktop app's protocol (trainer/protocol.py).
- **FR-008**: The participants' rating counts invite-only events as before. A person's card names a race's event
  -- its title and link -- only to a reader who may see it in a listing (`listed_for`); anyone else reads
  "A closed event". The API gives such a race's `competition_id` as null.
- **FR-009**: Each check is made when asked: closing or opening an event changes the next answer.
- **FR-010**: A virtual ride or race has one calendar event at most, its deleted ones aside: the database refuses
  a second (`competition_one_event_a_ride`), and the event form's draft of a ride that has its event opens that
  event's page, saying "This ride already has its event" -- the virtual ride's page for an author who may not open
  it (one an admin hid). An event may hold several rides (#614).
- **FR-011**: The link from an event to the ride its page opens (`Competition.virtual_ride`) is set once and never
  moved. Its page's "Go to the virtual ride", the API's `virtual_ride_url` and its Discord room open that ride,
  unless it is cancelled or a race the event does not hold while the event holds a race still on: then the first of
  those (`calendar_app.schedule.page_ride`); none when its ride is cancelled or gone and it holds none still on. Its
  edit page links the same ride (`Competition.page_ride`).
- **FR-012**: Deleting an event cancels its rides -- the one its page opens and the races it holds, past ones too --
  however it is deleted: the site's button and API, the admin's and Wagtail's forms, a removal for good
  (`trainer/pairs.py`); its page's and the cabinet's delete say so. Cancelling the event's last ride still on deletes
  the event: the cancel answers 428 naming the event until `?delete_event=true` says yes, the trainer page putting the
  question; only who may delete the event may (403 for anyone else, FR-015). A race made for the event locks its row
  and asks again, so one made as the event is deleted is refused rather than left on. A ride removed for good -- the admin's
  delete, its host's account deleted -- deletes no event: the events it was held in take their other rides' days.
- **FR-013**: A ride or race that has started is not cancelled (409): what was ridden in it stays. Its card offers its
  host no Cancel then, and its host leaving it alone leaves it be. The admin cancels no ride and ties a saved one to
  no other event, nor unties it (`cancelled` and `competition` read only there).
  The question before a cancel deletes the event comes in the page's language (X-Page-Language), and the event's row
  is locked while a ride of it is cancelled, so two cancels of its last two rides at once still take it.
- **FR-014**: A cancelled ride or race is nobody's: its link, its results and every action on it answer 404 to
  everyone, its host too.
- **FR-015**: An event that is over -- its last day gone at its place (`Competition.is_over`) -- is deleted by an
  admin and up alone (`roles.DELETE_PAST_EVENTS`, `calendar_app.visibility.can_delete`): its author below that gets
  no Delete on its page, which says who deletes it, nor in the cabinet, and 403 from the site and the API
  (`DELETE /api/v1/competitions/{id}`). Before that day is gone its author deletes it as before. Nor does an edit
  below an admin make it ahead again -- its days or its place moved, or its own rows stretching the days its rides
  give it --, which would let its author delete it after all: its days are asked once the edit has moved them all,
  the edit page says so under its first day, `PATCH` answers 403 (`visibility.moves_over_event_ahead`). Its days
  mended within the past stay its author's.
- **FR-016**: A member's account deleted leaves the rides and races they hosted, their riders' places and results
  with them: the author of an event one is held in takes it on when that is somebody else, and the rest keep no host
  (`GroupRide.host` null): nobody but an admin runs them, the API names their host as user 0 with no name and their
  card says "A ride without a host" or "A race without a host" (`trainer/pairs.py`).

### Key Entities

- **GroupRide**: a ride together or a race on the trainer; `competition` -- the event a race with protocols is
  raced for.
- **Competition**: `invite_only`, `is_hidden`, `virtual_ride` -- the ride its page opens.
- **LiveRider**: a member on the trainer page; `group` -- the ride or race they are in.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Each of FR-002 to FR-008 and FR-010 has a test that fails without its change
  (`tests/test_closed_virtual_rides.py`, `tests/test_virtual_race.py`, `tests/test_event_draft.py`,
  `tests/test_discord_room.py`, `tests/test_ratings_participant_pages.py`, `tests/test_ratings_participants_api.py`).
- **SC-002**: The role matrix (`tests/test_role_matrix.py`) pins who finds an invite-only event's ride in the lobby.
- **SC-003**: `specs/site/site-shell.md` and `specs/site/ratings.md` say what the code does.

## Assumptions

- An event's invitation is its own rule (`calendar_app/visibility.py`): opening its link or being registered
  lets a member in; this change reads it and does not change it.
- Watching another member ride (#715) and the riders' table (#714) come later and read the same rule.
