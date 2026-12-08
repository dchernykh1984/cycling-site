# Feature Specification: Repeat a regular event in a few taps, and a ready text for the chat

**Feature Branch**: `613-quick-repeat`

**Created**: 2026-12-07

**Status**: Draft, for the maintainer's review before any code is written

**Input**: Issue #613. A regular event -- a weekly ride, a Wednesday run -- is repeated today through
"Clone": find last week's event, scroll its page to the bottom, clone it, find the date in the form,
save at the bottom of the form, and the calendar opens rather than the new event. The picture and
the files are not copied, and only who may edit an event may clone it. "Share" hands over the title
and the link alone. The issue asks for a "Repeat" list at the top of the calendar's add page -- the
member's last few distinct events -- and "Repeat" beside an event's title; a repeat filled in as last
time, its day the nearest same weekday, "Publish" opening the new event's page; everything copied,
the picture, the files and the registration included, from one's own event and from someone else's;
hidden and invite-only events not offered to others; "Share" handing over the day, the time, the
place, the title and the link, and copying that text on a computer; the repeat as one API request.
The aim: from the calendar to an announcement in a chat in seven taps, typing nothing.

The issue records what was decided with the maintainer on 7 December (translated from Russian):

> - By default any member from participant up may repeat a public ride; a participant's copy waits
>   for review, as now.
> - The original's author is shown a banner that the ride was repeated, with a hint about the
>   "Forbid others to repeat" box.
> - With that box ticked the rule stays as before: only the author, admins and above may repeat.
> - The terms of use may need an edit.

It builds on #611 (the new event's page opens after saving, Edit and Clone stand under the title,
the picture field moves up) and uses #614's optional start time where an event has one.

## Clarifications

### Session 2026-12-07

The maintainer answered every question on 2026-12-07: the second, the third and the sixth -- which
came from their remark of the same day -- in their review of the pull request. The review's other
remarks follow the questions, each with what the spec now says. On 2026-12-08 they answered two of
the three points the pull request asked them to look at: the maker of a copy of someone else's event
does not approve it (FR-017), and three copies a day will do (FR-018).

- Q: May every member who can add events repeat someone else's public event, and what does such a
  copy take? Today only who may edit an event may copy it (`specs/site/events.md`, Story 1.5;
  `tests/test_clone_competition.py`). -> A: Yes, by default: every member from participant up may
  repeat any public event, and a participant's copy waits for review, as their other events do. The
  event's form gets a box with which its author forbids others to repeat it -- ticked, only who may
  edit the event repeats it, as today -- and the author is told when someone else repeats their
  event, with a reminder of the box (decided with the maintainer on 2026-12-07, recorded in issue
  #613 and quoted above). What a copy of someone else's event takes, and that it waits for review
  whoever makes it, the maintainer's review of the same day settled (below; FR-017).
- Q: Does a repeat through the API follow the site's rule -- a participant may repeat, an
  organizer's copy is published at once -- or the API's rule for a new event: organizers only, and an
  organizer's event waits for review (`specs/site/api.md`, Story 1.2)? -> A: The site's, whatever
  the rules become: one rule, in one module, for the site and the API (the maintainer, 2026-12-07).
- Q: On a computer the event's "Share" copies the text, as the issue asks. Should every share button
  follow the one rule -- the share sheet on a phone or a tablet, the clipboard on a computer -- or
  only the event's, the others keeping the system's share sheet wherever the browser has one?
  -> A: Every button, so that alike buttons behave alike: the share sheet on a phone or a tablet;
  on a computer the event's "Share" copies its text and says "Text copied", the others copy their
  link and say "Link copied" (the maintainer, 2026-12-07).
- Q: Do the terms of use need a line saying that other members may repeat a public event unless its
  author forbids it, and in what words? -> A: Yes, drafted for the maintainer's review (2026-12-07),
  and the privacy policy gets one too (their review, below; FR-022). In the terms it is a paragraph of
  its own under "Events and content you publish", its Russian and Kazakh in the pull request's
  description (this file is ASCII), the date at the top of the page changed with it:

  > Unless you forbid it on the event's form or for all your events in your profile, other members
  > may repeat a public event you published: publish a copy of it, with its text, picture and route,
  > as their own event on another day.
- Q: Does a copy of someone else's event take its registration settings and categories too, as a
  copy of one's own does? -> A: Yes, as a clone of one's own event takes them today: for a member who
  may run registration, as the form decides, and never the entries (settled with the maintainer on
  2026-12-07); registration on the site stays off on such a copy until its maker turns it on (their
  review, below).
- Q: An event made on the virtual ride page has its ride or race, and the ride's Discord room, made
  there (the maintainer's remark, 2026-12-07): its page opens the ride, an organizer's holds the
  race, and its text links to the ride and, while the room is open, invites to it. Clone copies that
  text but not the ride, so a clone opens no ride, links to the old one, names its day in its
  link-preview line, and keeps the room's invitation after the room is gone. How is such an event
  repeated? -> A: On the virtual ride page, as FR-016 says: the new ride writes its own link-preview
  lines, description and picture (the maintainer, 2026-12-07).

The maintainer's review of the pull request (2026-12-07), each remark and what the spec now says:

- A ride or any event: the decision names a public ride, and a copy of a one-off race on another
  day announces an event that will not happen, published at once when an organizer makes it. -> A
  copy of someone else's event waits for review whoever makes it, an organizer too (FR-017); and
  another moderator approves it, never its maker: any organizer approves any event, so the maker's
  own look would be a formality (the maintainer, 2026-12-08).
- Its links: a copy of someone else's event sends readers to another organizer's registration and to
  the regulations of another day, and its description often names that organizer, a phone and a
  deadline. -> It takes neither the links to the announcement, the registration and the regulations
  nor the announcement and regulations files; the card says so, and that the description and the
  picture are the author's, to be checked (FR-017).
- Registration: whoever repeats someone else's race would take its registration and see the data of
  the people who register, believing it the original organizer's. -> Registration on the site stays
  off on such a copy until its maker turns it on (FR-017).
- The disk: copies written byte for byte fill it fast. -> A copy keeps the original's files without
  writing them again; a file leaves the disk only when no event keeps it (FR-007).
- Copies of copies: a box ticked before or after the first copy stops nobody repeating the copy, and
  the original's author is not told. -> Nobody else repeats a copy of someone else's event, nor its
  maker's own repeats of it (FR-017).
- One box per event: an author who wants no repeats ticks it on every new event. -> The profile
  forbids others to repeat all of the member's events, published and to come (FR-019).
- Events published before the rule, whose authors never saw the box. -> Each author with a public
  event others may repeat is told of the rule once, with one tap to forbid it for all their events
  (FR-020).
- The notice: an event the events agents bring in has a service account for an author, so the notice
  reaches nobody; and a notice on the site waits for its reader to come. -> No notice of copies of a
  service account's events, which wait for review as every copy of someone else's does; and a mail
  too, for an author who asks for it in the profile (FR-014, FR-019).
- Reports: a moderator cannot tell a copy, nor a report by the original's author. -> The moderation
  page names a copy's original and its author, and marks that author's report (FR-021).
- The review queue: participants may repeat without limit. -> At most three copies of other members'
  events in any 24 hours (FR-018); three will do, and the number is a setting, easy to change (the
  maintainer, 2026-12-08).
- The privacy policy promises to remove personal data with the account, while a copy keeps what it
  was given. -> It says that a copy stays its maker's and how one's data is taken out of it (FR-022).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Repeat my regular event from the calendar (Priority: P1)

A member who leads a weekly ride opens the calendar on a phone, taps "+", picks the ride from the
"Repeat" list and publishes it: three taps, nothing typed, and the new event's page is open.

**Why this priority**: it is the issue's main path; without it regular rides stay in the chats.

**Independent Test**: a browser test on a phone, signed in as a member with a past ride, counts the
taps from the calendar to the new event's page and types nothing.

**Acceptance Scenarios**:

1. **Given** a member with events of their own to repeat, **When** they tap the calendar's "+" (on a
   wide screen, "Submit event"), **Then** the page opens with a "Repeat" list of up to five of their
   events, the most recent first, each row naming the event, its weekday and its place, and with a
   "New event" button that opens the empty form.
2. **Given** several of their events with the same title at the same place on the same weekday --
   last Sunday's ride and the one the Sunday before --, **Then** the list shows them as one row, the
   most recent.
3. **Given** a member with nothing of their own to repeat, **Then** "+" opens the empty form, as today,
   with no extra tap.
4. **When** the member taps a row, **Then** the repeat card opens filled in as last time, its day the
   nearest same weekday (FR-005), with one button that publishes it.
5. **When** they tap that button, **Then** the new event is made and its page opens: published at once
   for an organizer, awaiting review for a participant, as the form does today.

---

### User Story 2 - Repeat an event from its page (Priority: P1)

On an event's page "Repeat" stands under the title, where #611 puts Clone. Repeat, then Publish:
two taps.

**Why this priority**: it is the way in for an event the member has not repeated yet -- one the events
agents brought in, or a ride the member now leads -- and the shortest path from a link in a chat.

**Independent Test**: on a phone, from an event's page, the new event's page is open after two taps.

**Acceptance Scenarios**:

1. **Given** someone who may edit the event, **Then** "Repeat" stands under its title, whatever its
   review state, as Clone does today; it replaces Clone.
2. **Given** a member who may add events and someone else's public event -- approved, neither hidden
   nor invite-only -- that others may repeat -- its author has forbidden it neither on the event nor
   in their profile, and it is no copy of another member's event --, **Then** "Repeat" is there too.
   An event others may not repeat, someone else's hidden, invite-only or unapproved event, and a
   visitor who is not signed in get none.
3. **Given** the repeat card, **Then** it says what will be copied and what will not, and links to the
   full event form, filled in as the card would publish it, for anything more to change. For someone
   else's event it also says that the copy will be the member's own and will wait for review, that
   the event's author will be told (a service account is not, FR-014), that its links to the
   announcement, the registration and the regulations and their files are not copied -- the member
   adds their own in the full form --, and that its description and picture are the author's, to be
   checked for names, phones and dates.

---

### User Story 3 - The copy is complete, and neither event loses a file through the other (Priority: P1)

The copy needs no retyping: what made the event repeated is there. Editing or deleting either event
afterwards never breaks the other.

**Why this priority**: an incomplete copy sends the member back to the form, and a file two events
keep must outlive the one of them that drops it.

**Independent Test**: repeat an event with a picture, documents and registration categories; check
the copy; delete the original and replace a file of the copy; both keep what is theirs.

**Acceptance Scenarios**:

1. **Given** an event the member may edit -- their own, or any for admins and above --, **Then** the
   copy carries its titles, descriptions and link-preview lines in every language, its event types
   and disciplines, its place, its links (announcement, registration, route, regulations),
   invite-only, whether others may repeat it, its link-preview picture, its announcement,
   regulations and route files, and -- for a member who may run registration, as the form decides
   today -- its registration settings and categories.
2. **Given** someone else's event, one the member may not edit, **Then** the copy carries its titles,
   descriptions and link-preview lines in every language, its event types and disciplines, its
   place, its route (link and file) and its link-preview picture, and -- for a member who may run
   registration -- its registration settings and categories, with registration on the site off. It
   carries neither its links to the announcement, the registration and the regulations nor its
   announcement and regulations files.
3. **Given** either, **Then** the copy carries nothing that belongs to the edition repeated: not its
   results (link or file), materials, comments, entries, favorites, reports, ratings, protocols, top
   mark or virtual race. It gets an upload token of its own and, when invite-only, an invitation link
   of its own, which nobody has opened yet.
4. **Given** the copy, **When** either event is edited -- a file replaced or removed -- or deleted,
   **Then** the other's picture and files stay whole.
5. **Given** an event tied to a virtual ride or race -- its page opens one, or it holds one --,
   **When** the member repeats it, **Then** the virtual ride page opens with the original's ride
   filled in for the copy's day, and its "Gather", then the form's button, make the copy with a ride
   or race of its own and, when asked for, a Discord room of its own; the original's ride, riders,
   bibs and room are left as they are.

---

### User Story 4 - Hand the event to a chat (Priority: P1)

After publishing, the new event's page is open, and "Share" hands over a text ready for the chat, in
the page's language, for example:

```
13 December, Sunday, 08:00
Medeu, Almaty
Sunday ride
https://universalbicycle.team/en/calendar/123/
```

**Why this priority**: the announcement in the chat is what riders read; a link alone makes the
leader type the day, the time and the place again.

**Independent Test**: on a phone the share sheet receives the whole text; on a computer the clipboard
holds it; in each of the three languages.

**Acceptance Scenarios**:

1. **Given** an event's page with "Share", **When** the reader taps it on a phone or a tablet, **Then**
   the device's share sheet receives one text: the day with its weekday, and the start time when the
   event has one (#614); the place; the title; the link -- in this order.
2. **Given** a computer, **When** the reader clicks "Share", **Then** the same text is copied and the
   button says so for a moment.
3. **Given** an invite-only event, **Then** the text carries its invitation link; only the people who
   may edit the event get the button, as today.
4. **Given** an event awaiting review or hidden, or an invitee, **Then** there is no button, as today.
5. **Given** an event with no start time, **Then** the day stands alone; with no place, the place line
   is left out.

---

### User Story 5 - An author keeps their event from being repeated (Priority: P2)

Most authors do not mind; one who does ticks one box on the event's form, or forbids it for all
their events in the profile.

**Why this priority**: it is what makes repeating open to everyone acceptable (the maintainer,
2026-12-07).

**Independent Test**: tick the box on an event; another member gets no "Repeat" on it, and the card
and the API refuse them; its author and an admin still repeat it. Turn the profile's setting on, and
none of the author's events offers "Repeat" to others.

**Acceptance Scenarios**:

1. **Given** the event form, adding or editing, **Then** a box "Forbid others to repeat", with a line
   saying what it does, is there for whoever fills the form in, unticked by default. On a copy of
   someone else's event, and for an author whose profile forbids repeats of all their events, a line
   saying so stands in its place.
2. **Given** the box ticked, **Then** only who may edit the event repeats it -- its author, admins and
   above --, as every event is today; other members get no "Repeat", and the card and the API refuse
   them.
3. **Given** copies made before the box was ticked, **Then** they stay as they are: the box stops
   new repeats only, and nobody else repeats those copies (FR-017).
4. **Given** the member's profile, **Then** "Forbid others to repeat my events" is there, off by
   default; on, others repeat none of the member's events, those already published included, until
   it is turned off.
5. **Given** a member with a public event others may repeat, **When** they open a page and have not
   been told of the rule, **Then** the site's reminders say once that other members may repeat their
   public events, with two buttons: one turns the profile's setting on, the other only closes the
   reminder; either ends it.

---

### User Story 6 - An author learns their event was repeated (Priority: P2)

When another member repeats an event, its author hears of it, with a reminder of the box.

**Why this priority**: the author sees what was made from their event and can report a copy or stop
further ones (the maintainer, 2026-12-07).

**Independent Test**: another member repeats an event and the copy is published; the event's author
sees the notice on the next page they open; each of its two buttons ends it.

**Acceptance Scenarios**:

1. **Given** a copy of the member's event made by someone else, **When** the copy is public,
   **Then** on every page, in the place and the look of the site's other reminders, the member sees
   that their event was repeated: where to -- the copy as a link, with its day and who made it --, a
   line saying that a copy they object to can be reported from its page, as any event can, and a
   reminder that the box keeps others from repeating the event. Two buttons answer it: one ticks the
   box on their event, the other only hides the notice; either ends it.
2. **Given** a copy awaiting review, hidden or invite-only, **Then** nothing is said until the member
   may open it.
3. **Given** the member's own repeats of their own events, **Then** there is no notice.
4. **Given** several copies, **Then** a few are named at a time, the newest first, the next ones
   coming as these are answered.
5. **Given** an event whose author is a service account, through which the events agents post,
   **Then** nobody is told of its copies; like every copy of someone else's event, they wait for
   review.
6. **Given** an author who asked in their profile for mails about repeats, **When** a copy of their
   event is published, **Then** a mail also tells them, in their language: the copy, its day and its
   maker, that a copy can be reported, how to forbid repeats, and where the mails are turned off.

---

### User Story 7 - A program repeats an event (Priority: P2)

A member's program -- a club's bot, say -- repeats a ride with one request and gets the new event back.

**Why this priority**: what a member does on the site a program can do (principle VII); the site's
own path comes first.

**Independent Test**: one API request with a member's token makes the copy and answers with it.

**Acceptance Scenarios**:

1. **Given** a member's token, **When** a program asks to repeat an event, optionally naming the day,
   **Then** the copy is made by the same rules as on the site -- who may, what is copied, whether it
   waits for review, the default day, a participant's day of copies -- and comes back as the event's
   detail.
2. **Given** an event the caller may not see, **Then** the answer is that there is no such event; one
   they see but may not repeat is refused; a day on which they already have that event is refused,
   naming it.
3. **Given** an event, **Then** a program reads and writes whether others may repeat it, as it reads
   and writes the event's other fields, and reads which event a copy was made from; it reads and
   writes the member's two settings of FR-019.
4. **Given** an event tied to a virtual ride or race, **Then** the answer names the virtual ride page
   it is repeated on, and no copy is made.

---

### User Story 8 - Moderators see where a copy comes from (Priority: P2)

A copy of someone else's event reaches the moderators as any event awaiting review does, naming the
event it repeats, and participants cannot flood the queue with copies.

**Why this priority**: open repeating must hide a copy's origin neither from the people who approve
it nor from those who handle reports (the maintainer's review, 2026-12-07).

**Independent Test**: a participant repeats another member's event: the moderation page names the
original and its author; that author reports the copy, and the report is marked as theirs; the
participant's fourth copy within 24 hours is refused.

**Acceptance Scenarios**:

1. **Given** a copy of someone else's event awaiting review or reported, **Then** the moderation page
   names, beside it, the event it repeats, as a link, and that event's author.
2. **Given** a report on a copy by the original's author, **Then** the moderation page marks it as
   that author's.
3. **Given** a participant who made three copies of other members' events -- or repeats of such
   copies -- in the last 24 hours, **When** they make another, **Then** the card and the API refuse,
   saying when the next is possible; their other events they repeat as before.
4. **Given** an organizer's copy of someone else's event, **Then** it is in every moderator's queue but
   its maker's, and its page offers its maker neither "Approve" nor "Reject"; another moderator -- an
   organizer, an admin or the owner -- approves it (the maintainer, 2026-12-08).

---

### Edge Cases

- The day: the first day on the original's weekday that is today or later at the event's place and
  later than the original's own first day -- so last Sunday's ride goes to the coming Sunday, and a
  ride already published for the coming Sunday goes to the Sunday after.
- A multi-day event keeps its length; the registration deadline keeps its distance from the start, as
  the wall-clock at the event's place; the start time (#614) stays as it was.
- Another day is chosen on the card itself, under the form's checks; anything else -- the route, the
  title, a file -- is changed in the full form the card links to.
- A second tap on the button, or a program retrying, makes no second copy: a repeat onto a day on
  which the member already has an event with the same title at the same place is refused, with a link
  to that event.
- A copy writes no file: it keeps the original's, so it counts against neither a participant's caps
  (`specs/site/events.md`, FR-EVT-003a) nor the room on the disk; a file uploaded in the full form
  counts as uploads do. A file missing from the disk is not kept, and the card says so.
- A place that can no longer take an event is refused as on the form, and the full form offers
  another. An organizer's repeat onto a city or a region still awaiting approval waits for review, as
  on the form.
- A participant's repeat, and anyone's copy of someone else's event, awaits review, so its page has
  no "Share" until it is approved, as today.
- The original edited or deleted after the repeat: the copy keeps what it was given. A deleted
  original's author is not told of copies made from it.
- Nobody else repeats a copy of someone else's event (FR-017); its maker's own repeats of it name the
  same original. Once the copy is approved they tell its author nothing more; while it waits for
  review, or after it was rejected, they wait for review too, and its author is told of them once
  public.
- An event the events agents brought in: a member repeats it once from its page -- the copy waits
  for review, and nobody is told --; the copy is the member's, and from then on it is in their
  "Repeat" list.
- An event tied to a virtual ride or race: the copy never takes its ride, race or Discord room, nor
  the text that names them. The virtual ride page refuses a gathering as it does today -- another of
  the member's rides within the hour, too many waiting -- and then nothing is made; a ride no longer
  on the site leaves the page's form unfilled, saying so.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The calendar's add page -- "+" on a phone, "Submit event" on a wide screen, and the home
  page's add buttons, which lead to the same page -- opens with "Repeat" when the member has events of
  their own to repeat, and with a "New event" button that opens the empty form. A member with none
  gets the empty form at once. A form opened from a draft or from the repeat card, or sent back with
  an error, opens as the form, as today.
- **FR-002**: The "Repeat" list holds the events the member added that are neither deleted, hidden nor
  rejected; events with the same title at the same place on the same weekday are one row, the one with
  the latest first day; at most five rows, ordered by that day, latest first, each naming the event,
  its weekday and its place.
- **FR-003**: "Repeat" stands under an event's title, where #611 puts Clone, which it replaces: for
  whoever may edit the event, and for every member from participant up on a public event that others
  may repeat -- forbidden neither by its box nor by its author's profile (FR-019), and no copy of
  another member's event (FR-017).
- **FR-004**: The repeat card shows the event as it will be published -- its title, place, picture, day
  and start time (#614) -- and what will and will not be copied; for someone else's event, also what
  User Story 2, scenario 3 says. It asks only for the day (and the start time, #614), both filled in.
  One button publishes it, named for what will happen to this copy: "Publish" when it is published
  at once, "Submit for review" when it will wait. A link opens the full event form filled in as the
  card would publish it, the picture and files the copy takes shown there as kept files, each of
  which may be removed or replaced.
- **FR-005**: The day is the first day on the original's weekday that is today or later at the event's
  place and later than the original's first day. A multi-day event keeps its length, the registration
  deadline keeps its distance from the start as the wall-clock at the place, and the start time (#614)
  stays.
- **FR-006**: A copy of an event the member may edit carries what User Story 3, scenario 1 lists; a
  copy of someone else's event what scenario 2 lists; neither anything that scenario 3 excludes. An
  event tied to a virtual ride or race is copied as FR-016 says.
- **FR-007**: A copy keeps the original's files without writing them again, and a file leaves the
  disk only when no event keeps it any more: replacing, removing or deleting one event's files leaves
  the other's whole (constitution, principle IX). A copy adds nothing to the disk, so it counts
  against neither a participant's caps nor the disk's room; files uploaded in the full form count as
  uploads do.
- **FR-008**: The copy is the repeating member's own event. Whether it is published at once or waits
  for review is decided as for an event added through the form, save that a copy of someone else's
  event always waits (FR-017). After the card, the new event's page opens.
- **FR-009**: A repeat onto a day on which the member already has an event with the same title at the
  same place is refused, naming that event.
- **FR-010**: An event's "Share" hands over one text, made by the site in the page's language: the day
  with its weekday and the start time when there is one (#614), the place (the venue and its city,
  each where it has a name of its own, else the nearest place above that has one), the title, and the
  link "Share" hands over today -- the event's address, or an invite-only event's invitation link.
  Lines with nothing to say are left out.
- **FR-011**: On a phone or a tablet "Share" opens the device's share sheet with the text; on a
  computer it copies the text and says "Text copied" for a moment. Every other share button on the
  site follows the same rule, and on a computer copies its link and says "Link copied".
- **FR-012**: The API repeats an event in one request, by the site's rules, kept once for both, and
  answers with the new event's detail.
- **FR-013**: The event form has the box "Forbid others to repeat" for whoever fills it in, unticked
  by default and kept as the author leaves it; on a copy of someone else's event, and while the
  author's profile forbids repeats (FR-019), a line saying so stands in its place. Ticked, only who
  may edit the event repeats it. The API reads and writes the box with the event's other fields.
- **FR-014**: The author of an event that someone else repeated is told as User Story 6 says: once the
  copy is public, on every page, in the site's reminders, a few copies at a time, newest first, until
  each is answered by ticking the box or by hiding the notice; by mail too, once, when they asked for
  it (FR-019). A service account's events tell nobody.
- **FR-015**: Every word the feature adds exists in Russian, Kazakh and English. On the phones the
  browser suite runs on, the "Repeat" list, the card's button and "Share" are on the first screen
  without scrolling; every control answers a tap across 44 px and is named in words.
- **FR-016**: An event tied to a virtual ride or race -- its page opens one, or it holds one -- is
  repeated on the virtual ride page, where rides, races and their Discord rooms are made: its
  "Repeat", in the list, under its title and in the full form, opens that page with the gather form
  filled in as the original's ride was -- the route, a ride or a race, its settings -- and the start
  on the copy's day (FR-005) at the original's time, the Discord box as the member left it.
  "Gather" makes the new ride or race, its room when the box is ticked, and the copy's form, as an
  event is made there today: the words, picture, track and venue are the page's, written for the new
  ride, and the original's registration settings, categories, other files, links and box come as
  FR-006 says. The copy never shares the original's ride, race, riders, bibs or room, nor names them.
  The API refuses such a repeat and names the page.
- **FR-017**: Someone else's event is one the member may not edit. Its copy carries what User Story 3,
  scenario 2 lists, with registration on the site off until its maker turns it on; waits for review
  whoever makes it, an organizer too, until a moderator other than its maker approves it; and names
  its original, which its maker's own repeats of it name as well. Nobody but who may edit it repeats an
  event that names an original.
- **FR-018**: A participant makes at most three copies of other members' events, repeats of such
  copies included, in any 24 hours, a number set as the file caps are; past it the card and the API
  refuse, saying when the next is possible.
- **FR-019**: The profile has two settings, both off by default: "Forbid others to repeat my events"
  -- on, others repeat none of the member's events, those already published included -- and "Mail me
  when someone repeats my event". The API reads and writes both.
- **FR-020**: Once, a member with a public event that others may repeat is told so in the site's
  reminders, from the first page they open once this feature is live, with a button that turns the
  profile's "Forbid others to repeat my events" on and one that only closes the reminder; either
  ends it.
- **FR-021**: The moderation page names, beside a copy of someone else's event awaiting review or
  reported, the event it repeats, as a link, and that event's author; a report on such a copy by
  that author is marked as theirs.
- **FR-022**: The terms of use get the fourth answer's paragraph. The privacy policy gets one under
  "Content you publish": other members may repeat a public event unless its author forbids it; the
  copy is theirs and stays when the original or the author's account is deleted; one's personal data
  is taken out of a copy on a report from its page or a message through the contact form; and mails
  about repeats go only to who asks for them. Each page's date changes with it.

### Key Entities *(include if feature involves data)*

- **Event**: the copy is a new event whose author is the repeating member. An event also keeps
  whether its author lets others repeat it, the other member's event its content was first copied
  from (none for an event added through the form, nor for its author's repeats of it), and whether
  that event's author has answered the notice about it.
- **Member**: keeps whether others may repeat any of their events, whether they are mailed about
  repeats, and, among the reminders they have closed, the one telling them of the rule.
- **"Repeat" row**: one of the member's events -- the most recent of those sharing its title, place and
  weekday -- named by its title, weekday and place; drawn from the member's events each time.
- **Chat text**: made from the event when its page is shown, in the page's language; not stored.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a phone a member publishes a repeat of their regular event in 3 taps from the calendar
  and in 2 from an event's page, typing 0 characters.
- **SC-002**: After publishing, the new event's page is open with "Share" on the first screen of a
  phone.
- **SC-003**: From the calendar to the announcement sent in a chat app: 7 taps (the 3 above, then
  "Share", the app, the chat, "Send") and 0 characters typed.
- **SC-004**: The text names the day with its weekday, the start time when set, the place, the title
  and the link, in each of the three languages.
- **SC-005**: On a computer one click puts the whole text on the clipboard and says so.
- **SC-006**: A program repeats an event with 1 request.
- **SC-007**: Deleting either event, or replacing or removing one of its files, leaves every file of
  the other whole.
- **SC-008**: An author sees the notice on the first page they open after someone else's copy of their
  event is published, and 1 tap there keeps others from repeating the event again.
- **SC-009**: No copy of someone else's event is public before a moderator other than its maker approves it.
- **SC-010**: A participant makes at most 3 copies of other members' events in any 24 hours.

## Assumptions

- #611 is merged (2026-12-07): the new event's page opens after saving, and Edit and Clone stand
  under the title. This feature turns Clone into Repeat.
- #614 adds the optional start time. Until it lands, the card asks for the day alone and the text names
  the day alone; where an event has a start time, both use it.
- "Three to five" in the issue is read as at most five rows; fewer when the member has fewer.
- The card asks for the day and the time only. A route, a title or a file is changed in the full form,
  one tap further: changing the route link on the card while the copied route file kept drawing the
  old track would put the wrong line on the map.
- The people let into an invite-only original are not let into the copy: the copy's own invitation
  link, which "Share" hands over, lets them in again. An invitation is not reused silently for another
  event (constitution, principle XIII).
- Events that exist today may be repeated by others, as the maintainer chose for the default; none of
  them is changed, and their authors are told once (FR-020), from the first page they open once the
  feature is live -- not before, which would take a release of its own.
- A copy an organizer makes of someone else's event waits in the queue of every moderator but its
  maker, until another moderator approves it (the maintainer, 2026-12-08); once it is approved, its
  maker's later repeats of that copy are their own events, published as their form publishes them,
  and until then they wait for review as the copy does.
- Three copies a day (FR-018), as the maintainer agreed on 2026-12-08; the number is set as the file
  caps are, and changed the same way.
- The "Repeat" list groups by title, place and weekday rather than by the event a copy was made from:
  that also groups the events cloned before this feature.
- The notice names who made the copy as the site names members elsewhere -- beside their comments and
  in the calendar's organizer filter.
- SC-001, SC-003 and SC-006 count events not tied to a virtual ride: such an event takes one tap
  more, "Gather" on the virtual ride page, and the API names that page rather than repeat it
  (FR-016).
- Out of scope: the events agents proposing a ride a member has already published themselves; a
  quick "I'm going"; moving or cancelling an event; filling the form from an announcement pasted
  from a chat.
