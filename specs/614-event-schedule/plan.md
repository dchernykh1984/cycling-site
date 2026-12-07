# Implementation Plan: An optional schedule for an event

**Branch**: `614-event-schedule` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

## Summary

A new table of rows, `CompetitionScheduleItem` -- an event, a day within it (Q2), a time of day and a
short text (Q3) -- ordered by day and time; its first row is the start. `Competition.start_moment()`
combines the event's first day, that row's day and time and the zone of the event's place, worked out
on each use as today (issue #344) -- or, for an event ridden in a virtual ride, reads the ride's own
start, of which the event keeps no copy; the event's page, the calendar builder, the API and the
ready text of #613 read it. The add and edit forms carry the rows as the edit form carries materials;
the API carries them as `schedule` and the start as `start_at`; a copy, the event assistant and the
events agents fill them. Without a schedule or a ride, everything stays as it is.

## Technical Context

- Python 3.13, Django 6 with Wagtail 7, PostgreSQL; pytest (xdist) and Playwright. `USE_TZ = True`.
- `Competition.timezone` is `locations.models.timezone_of(location)`: the place's coordinates, else
  the nearest place above with them, else UTC -- computed on each use, never stored.
- One builder, `calendar_app.feeds._event_lines`, makes the event's own file, the subscription (at
  most `MAX_EVENTS`, 1000 entries) and `GET /api/v1/competitions/{id}/ics` (#398); every entry today
  is `DTSTART;VALUE=DATE` and `DTEND;VALUE=DATE`.
- The event form is a plain `forms.Form` (`SubmitCompetitionForm`) drawn by `submit.html` and
  `edit.html`; their field loop draws the types and the dates, so a block placed right after it
  follows the dates. The edit form already edits a list of rows: the materials, an inline formset
  (`CompetitionMaterialForm`, `BaseCompetitionMaterialFormSet`) whose rows are added on the page,
  taken out with their "x" and brought back with "Undo". Django's admin shows materials as an inline;
  the Wagtail snippet shows none.
- `_competition_initial` fills edit and copy alike, the dates for edit only.
- A virtual ride or race (`trainer.models.GroupRide`) gets its `start_at` once, when gathered on the
  virtual ride page, and keeps it: the API changes only its wind, and another start is another ride.
  The page makes the ride, its Discord room (`trainer/discord.py`) and, with the calendar box, the
  event's draft (`SubmitDraftView`, `calendar_app/draft.py`), which dates the event by `start_at` at
  the venue's zone and whose words name the start on the host's clock. `Competition.virtual_ride` --
  an integer, not a foreign key, never typed -- names the ride the event's page opens: set when the
  form opened from the draft is saved (`_apply_draft`), and pointed at a race gathered for the event
  when it had none or in place of one cancelled or not held (`POST /api/v1/virtual-ride/groups` with
  `competition_id`). A copy does not take it.
- The page shows a moment bound to an event with `calendar_tags.event_time`: in the place's zone with
  its offset, and in the reader's (`request.reader_timezone`) when they differ.
- The API (django-ninja, pydantic 2.13): `CompetitionIn`, `CompetitionPatchIn` (read with
  `exclude_unset`, so a field left out is never touched; `discipline_ids` already takes `[]` as
  clearing and null as a 422) and `CompetitionOut`, shared by the list and the detail.
- The events agents (`agent/`, `telegram_agent/`; Instagram's was removed in #475) ask the model for
  a JSON list of events (`agent/llm.py`, `telegram_agent/llm.py`), hold each as
  `agent.models.Candidate`, and only create events (`agent/site_api.py`, `POST
  /api/v1/competitions/`); their guidance files are in Russian. The event assistant reads and fills a
  list of the form's fields (`assistant/templatetags/assistant.py`) under its contract
  (`assistant/prompt.py`) and its parsing (`assistant/fields.py`).

## Constitution Check

*GATE: passes, and passes again after the design below. The three open questions (spec,
Clarifications) are the maintainer's to answer; none of them is a violation.*

- **I (facts from their source)**: a row is only what an organizer entered or what a source states;
  the agents' prompts and guidance say a row comes only from a time the text names, in its words;
  nothing is read out of descriptions or guessed for events already stored.
- **II (the maintainer's decisions)**: the maintainer revisited #398's choice on 2026-12-07 and asked
  for the schedule and the agents' part in it, and the same day for virtual rides to be taken into
  account. Approved events are not touched: the agents only propose new events, and an event gains a
  schedule only when someone edits it; an event made on the virtual ride page shows its ride's start
  with nothing of its own written, which the pull request names for the maintainer. The new block
  takes the page's existing styles; the light and dark themes are unchanged.
- **III (tests)**: unit tests for the model, the form, the page, the calendar file, the API, the
  assistant, the agents and the draft; Playwright tests for the form and the page on the five
  browsers and devices -- Pixel 7 and iPhone 15 among them -- and once per skin; coverage stays at 90%
  or more. The agents' tests read recorded texts and recorded model answers: no agent runs, since
  every run costs money and starts only when the maintainer asks.
- **IV (languages)**: the section's name and hint (the hint reuses "Local time at the event's
  place.", already translated), "Start", the buttons and the errors in ru, kk and en (`translations`
  skill); the times are figures on the 24-hour clock (`interface`, rule 12). A row's text as Q3
  decides: one line as written -- an exception to record in `specs/site/events.md`, as a material's
  caption is already one line (`CompetitionMaterial`) -- or three languages through modeltranslation,
  an empty one showing the Russian (`MODELTRANSLATION_FALLBACK_LANGUAGES`).
- **V (small, complete changes)**: each step of the design is a commit with its tests; the
  `specs/site/` files it changes are updated in the same pull request.
- **VI (anywhere)**: no zone, place or sport in code -- the zone is the place's, whichever IANA zone
  `tzfpy` gives; "Start" is a word in the catalogues, for any activity; the calendar file is the
  iCalendar standard; nothing is added to "Local assumptions".
- **VII (API)**: reading, setting, replacing and clearing the schedule through
  `/api/v1/competitions/`, and reading the start (`start_at`), a virtual ride's included, ship in the
  same change, with their tests.
- **VIII (one fact, one home)**: the date stays in `date_start` -- a row's day is its place among the
  event's days, never a second date; a row's time is its own; the zone stays the place's; a virtual
  ride's start stays the ride's `start_at`, which the event reads rather than copies. One method,
  `start_moment()`, gives the start to the page, the calendar builder, the API and #613's text. The
  rows' editor shares the materials' script rather than a copy of it.
- **IX (nothing lost)**: one migration creates the table and rewrites no row; events without a
  schedule keep their pages, files and answers; a row is erased only by the rule the spec states (taken
  out of the form); a deleted event keeps its rows; the rows survive edits, copies and API patches that
  leave the field out.
- **X (checked input)**: bounded -- at most 20 rows, a text of at most 100 characters, a time in hours
  and minutes; the API refuses a row without a time, a time finer than a minute or with a zone or an
  offset, a text too long and too many rows with a 422 naming the row and the field; the schedule goes
  only where its event goes (`visibility.can_open`, `public_events`).
- **XI (the API's promises)**: one optional field, in and out, and one field only read, `start_at`;
  a client that never sends `schedule` creates events without one, and its patches leave it alone;
  nothing is renamed or made required; calendar entries keep their `UID`, so a subscribed calendar
  updates the entry it has.
- **XII (any screen)**: each row's time is the browser's own time field and its text a text field,
  both labelled; the plus and each "x" are named in words and answer a tap across 44 px on a phone; the
  schedule on the page is a list, its first row on the first screen of a 360 px phone.
- **XIII (ask once)**: a copy keeps the schedule; an event ridden in a virtual ride takes its start
  from the ride, set once on the virtual ride page; the event assistant and the agents fill rows from
  what they were told or read.
- **XIV (explain where it is met)**: the section says beside it that its times are the local time at
  the event's place and that the first row is the start, where the calendar entry begins.

## Research

1. **How the calendar file carries a start.** Decision: `DTSTART:<moment>Z`, the moment in UTC
   (RFC 5545, 3.3.5, form 2), worked out from the date, the row and the place's zone. Every calendar
   reads it and shows the entry in its reader's own zone, and it needs no `VTIMEZONE` -- one must come
   with each `TZID` a file uses (3.2.19, 3.6.5). Alternatives: `TZID=<zone>` with a `VTIMEZONE` per
   zone -- right, but the site would write every zone's rules into the file; a floating time (form 1)
   -- "07:00" in every zone, wrong for a reader elsewhere.
2. **How the entry ends (Q1).** RFC 5545: a `DATE-TIME` `DTSTART` without `DTEND` ends at its start
   (3.6.1), and a `DTEND` must be later than the start (3.8.2.2). Proposed: `DTEND` is the last row's
   moment when it is later than the first; with one row, a one-day event's entry has no `DTEND` and a
   multi-day event's ends at the midnight after its last day at the place.
3. **Rows in a table, not a list in a column of the event.** Decision: `CompetitionScheduleItem`,
   edited through an inline formset as the materials are, so the forms, the admin's inline and the
   checks follow one pattern; the order comes from each row's day and time, not from a position.
   Alternative: a JSON list on the event -- one table fewer, but a second way of editing rows beside
   the materials', with checks of its own.
4. **A row's day is its place among the event's days, not a date (Q2).** Decision: `day`, 1 for the
   first; moving or copying the event to other days moves its schedule with it, and the date is stored
   once. Alternative: a date on each row -- a second copy of the event's dates for every move to
   rewrite.
5. **Times of day, not moments.** Decision: `TimeField`. A moment would freeze the zone the event had
   when saved, while #344 works it out from the place on each use; moving the event to a place in
   another zone keeps "07:00", the time at the start line -- unlike the registration deadline, a
   moment, which keeps its instant (#344).
6. **A clock time the place skips, or passes twice.** `zoneinfo` with `fold=0` reads a skipped
   "02:30" with the offset before the jump (Europe/Berlin, 2026-03-29: 01:30Z, 03:30 on the new
   clock) and a doubled one as the first (2026-10-25: 00:30Z) -- checked locally. Decision: that rule,
   as the spec states it.
7. **The API's time.** pydantic 2.13 reads "07:00" and "07:00:00", but also "07:00:30",
   "07:00+05:00" and the number 25200 (as 07:00 UTC) -- checked locally. Decision: one annotated type
   in `api/schemas.py` that refuses a zone or an offset and anything finer than a minute, and writes
   "HH:MM".
8. **The form's time field.** Decision: the browser's own time field (`type="time"`) in each row, as
   the dates above it are the browser's own date fields. Alternative: a typed "HH:MM" like the
   `interface` skill's "Typed date" (`_typed_date.html`) -- made for dates of birth decades away,
   which a time does not have; if the event form's dates move to it, the times follow.
9. **The bounds.** Decision: 20 rows and 100 characters a text -- room for a three-day stage race's
   program and for one line on a phone; both kept in one place in code, which the form, the API and
   the agents read.
10. **A virtual ride's start: read from the ride, not copied.** A ride's `start_at` is set once and
    never changes, and the ride, its Discord room and its event's draft come from the virtual ride
    page (the maintainer, 2026-12-07). Decision: `start_moment()` returns the ride's `start_at` for
    an event ridden in one, cancelled or not, while the ride is on the site; the forms show it as a
    fixed row "Start"; the API gives it as `start_at`, not as a row of `schedule`, so a client's list
    holds only the organizer's rows and a round trip never writes the ride's start; a race gathered
    for the event in place of another moves the start with nothing to rewrite. Alternatives: copying
    `start_at` into the first row when the event takes its ride, then refusing changes to it -- a
    second home for the fact, written in two places (`_apply_draft` and a race gathered for an event)
    and guarded in four (the form, the API, the admin's inline, the dates); filling the ready row
    once from the draft (this plan's first version) -- the event and its ride could disagree from the
    first edit.

## Data model

- `CompetitionScheduleItem`: `competition` (a foreign key, `related_name="schedule"`; the rows go only
  when the event's row itself is erased, and the site soft-deletes events, so a deleted one keeps
  them), `day` (a small positive integer, 1 by default; Q2), `time` (`TimeField`), `text`
  (`CharField(max_length=100, blank=True)`; with Q3's other answer `text_ru`, `text_kk`, `text_en`
  through modeltranslation); ordered by `day`, `time`, `pk`. A migration creates the table.
- `Competition.start_moment(zone=None)`: for an event ridden in a virtual ride (`virtual_ride` naming
  a ride still on the site, cancelled or not), the ride's `start_at`; else the first row's moment --
  `date_start` plus its day less one, at its time, in `zone` or `self.timezone` (fold 0); else None.
  `end_moment()` for the entry's end as Q1 decides, a ride's start counted among the rows. A caller
  that already has the zone passes it; one that lists events reads their rides' starts in one query
  and caches each on its event, as the API's list caches `_city_id`.
- `Competition.schedule_rows()`: the rows as the page shows them -- the event's own and, for an event
  ridden in a ride, the ride's start among them as the row "Start" -- for the page, the end, the
  copy and the forms.

## API contract (`/api/v1/competitions/`)

- Out -- `CompetitionOut` (the list, the detail, the answer to a create or a patch): `schedule`,
  `[{"day": 1, "time": "05:00", "text": "..."}]` in order, the event's own rows; `[]` without one.
  `start_at`: `start_moment()` in ISO 8601 with the place's offset (`"2026-12-13T19:00:00+05:00"`),
  or null -- a virtual ride's start is here and not in `schedule`.
- In -- `POST /`: `schedule` optional; absent or `[]`, none. `PATCH /{id}`: absent, unchanged; a list
  replaces the rows; `[]` removes them; null is a 422, as for `discipline_ids`. `start_at` is not
  taken: a virtual ride's start is changed only by gathering another ride.
- A row: `time` required, "HH:MM" (or "HH:MM:00"); `text` optional, at most 100 characters (Q3's other
  answer: `{"ru", "kk", "en"}`); `day` optional, 1 by default, at most the event's number of days (Q2;
  with its other answer there is no `day`).
- 422 naming the row and the field: a row without a time, a time finer than a minute or with a zone or
  an offset, a text too long, more than 20 rows, a day the event does not have.
- `GET /{id}/ics` changes with the builder (research 1 and 2).

## Design

1. `calendar_app/models.py`: the model, `start_moment`, `end_moment`; the migration;
   `calendar_app/admin.py`: an inline beside the materials' (the Wagtail snippet shows neither).
2. `calendar_app/forms.py`: `CompetitionScheduleItemForm` and its inline formset -- at most 20 rows,
   each able to be taken out; an empty row, the untouched ready row among them, is left out; a text
   without a time is an error on its row; the day among the event's days (Q2).
   `_schedule_fields.html`, included by `submit.html` and `edit.html` right after the form's field
   loop, so that it follows the dates: the hint, the rows, the plus. For an event ridden in a virtual
   ride -- the form opened from a draft with its ride (`_draft_context` passes `draft_ride`), or the
   event's edit form -- the ride's start stands in place of the ready row, fixed, with its words. The
   script that adds, takes out and brings back the materials' rows moves into one include that both
   lists use.
3. `calendar_app/views.py`: the add and edit views save the rows after the event, as the edit view
   saves materials; a form sent back keeps them; a copy is given the source's `schedule_rows()`, a
   virtual ride's start among them as a row of its own. The event made from a draft starts at its
   ride's start once `_apply_draft` sets `virtual_ride`, as today; nothing is written for the start.
4. `calendar_app/templatetags/calendar_tags.py` and `detail.html`: `schedule_rows()` as a list right
   under the line of dates, the zone's offset said once, the start without a text read as "Start"; a
   ride's start not on one of the event's days names its day; when the reader's offset differs, the
   start adds "your time: 21:00 (UTC-5)", with the reader's day in the page's words when it is another
   day (`date_range_words`), sharing the zone and offset steps with `event_time`.
5. `calendar_app/feeds.py`: `_event_lines` writes the timed `DTSTART` and its end when the event has
   a start, the `VALUE=DATE` lines otherwise; the subscription and the event's file fetch the rows with
   their events (`prefetch_related("schedule")`) and their rides' starts in one query, and
   `build_calendar` works each place's zone out once a build.
6. `api/schemas.py`, `api/endpoints/competitions.py`: the row type and `schedule` in the three
   schemas, `start_at` in `CompetitionOut`; a create and a patch write the rows in the event's own
   transaction; the list fetches the rows and the rides' starts with its events.
7. The assistant: `schedule` in its contract (`assistant/prompt.py`: rows of `"time": "HH:MM"` and
   `"text"`), in its parsing (`assistant/fields.py`: a row kept only with a time) and in its page
   script, which fills rows through the same plus a person taps (configured in
   `assistant/templatetags/assistant.py`); one line of `assistant/skills/event/general.md`. A virtual
   ride's fixed start is not among the fields it fills.
8. The agents: `Candidate.schedule`; each event in the model's answer gains `"schedule": [{"time":
   "HH:MM", "text": str}]` (and `"day"`, Q2), with the rule that a row comes only from a time the text
   states, in its words (`agent/llm.py`, `telegram_agent/llm.py`); `site_api.create` sends it; a
   paragraph in each guidance file (`agent/guidance.md`, `telegram_agent/guidance.md`).
9. #613: its ready text reads `start_moment()`; whichever of the two lands second writes that line.
10. `specs/site/`: `events.md` (the form, the copy, the page, Story 6's entry, the draft, Key Entities,
    and Q3's exception if it is one), `calendar.md` (the subscription's entry), `api.md` (`schedule`
    and `start_at`), `site-shell.md` (the calendar box: the event starts at its ride's start),
    `assistant.md` and `events-agents.md` (what they fill); the `interface` skill's "Time first for a
    ride" row names the schedule. The specifications of #398 and #344, which say events carry no time,
    stay as the record of those features; `specs/site/` is what holds the site as it then works.

## Tests

- `tests/test_event_schedule.py`: the rows' order by day and time; `start_moment` at a place in UTC+5,
  with no place (UTC), at a skipped and at a doubled hour; the form -- the ready row left empty is no
  schedule, a row with a time is kept, and a text without a time, a bad time, 21 rows or 101
  characters come back with their errors and the rest kept; the event's days and place moved; a copy
  keeps the rows; the page -- the list under the dates, the offset once, "Start" for a first row
  without a text, the reader's time and day for a browser in America/New_York and not for one in
  Asia/Almaty, nothing without a schedule. An event ridden in a race starts at the race's `start_at`
  -- its page, its file, the API's `start_at` --, cancelled or not, and at the new race's once another
  is gathered for it; its forms, the one opened from the race's draft among them, show the start
  fixed and the organizer's rows around it; a copy keeps the start as a row of its own; dates that
  leave out the race's day name it beside its time; an event made from a race before the change shows
  the race's start.
- `tests/test_event_ics.py`, `tests/test_ics_feed.py`: an entry with rows begins at its moment in UTC
  and ends as Q1 decides; one without rows is as before; the subscription carries the same entry, its
  queries not growing with its events.
- `api/tests.py`: `schedule` in the list and the detail, empty by default; a create with and without
  it; a patch that replaces, leaves and clears it, and null refused; each 422; a client's create and
  patch without the field, unchanged; `start_at` of an event with rows, without, and ridden in a race,
  the list's queries not growing with its events; `GET /{id}/ics` of an event with rows.
- `assistant/tests/`: rows filled from an answer, a row without a time left out, the form's rows sent
  with each message.
- `agent/tests/`, `telegram_agent/tests/`: recorded announcements and model answers -- the times a text
  names become rows, a text naming none gives none, and the create sends them.
- `tests/e2e/test_event_schedule.py` (every browser and device, every skin): an organizer fills the
  ready row's time by its label, adds a row with the plus, takes one out with its "x" and brings it
  back, saves, and sees the schedule's first row on the event's first screen, a 360 px phone's
  included; the plus and the "x" answer a tap across 44 px. `tests/e2e/test_add_to_calendar.py`: the
  button's file of an event with rows begins at its moment.

## What each answer changes

- **Q1**: proposed, as above. **Always the moment**: no `DTEND` with a schedule. **One length**:
  `DTEND` is the start plus a length kept in a setting.
- **Q2**: yes, as above. **No**: no `day` -- not in the table, the form, the API or the agents' answers;
  every row is on the first day, and a ride past midnight writes its finish in the description, since
  "02:00" would sort before "22:00".
- **Q3**: one line, as above, recorded in `specs/site/events.md` as an exception to principle IV.
  **Three languages**: `text_ru`, `text_kk` and `text_en` through modeltranslation, an empty one
  showing the Russian; each row's Kazakh and English lines folded under its Russian one in the form;
  `text` as `{"ru", "kk", "en"}` in the API; the agents and the assistant give the three as they give
  titles -- more work in the form, the API and the tests alike.

## Out of scope

What the spec's Assumptions leave out; registration still closes as it does; the time is not shown
large on a card ("Time first for a ride"), since no listing shows it. A race gathered for an event
is not checked against the event's days, as today, nor are an event's dates against its ride's day.
The link preview line's hint keeps its example of a meeting and a start time on purpose: that line
is what a chat shows under a pasted link, and its own fallback carries no time; the schedule's hint
says the calendar entry and the page take their times from the schedule.

## Complexity Tracking

None: the Constitution Check has no violation to justify.
