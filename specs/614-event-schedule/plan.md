# Implementation Plan: An optional schedule for an event

**Branch**: `614-event-schedule` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

## Summary

A new table of rows, `CompetitionScheduleItem` -- an event, a day within it, a time of day, a short
text in three languages, the mark of the start and, if given, a place, a venue or a point -- ordered
by day and time. `Competition.schedule_rows()` gives the rows as the page shows them: the event's own
and, for an event held in virtual rides, its rides' starts -- each ride's, its categories', a time
trial's first and last --, read from the rides on each use. `start_moment()` is the earliest row
marked as the start, `entry_start()` the earliest row of all and `end_moment()` the entry's end, each
from the event's dates, the row and the zone of its place, worked out on each use as today (issue
#344); the event's page, the calendar builder, the API and the ready text of #613 read them. For an
event held in virtual rides, one writer, `follow_rides()`, sets its days from its rides' and draws
its picture again whenever a ride is gathered for it or cancelled; the line under its link is built
when shown, its description carries no start, and its forms show these fixed. The forms carry the
rows as the edit form carries materials; the API carries them as `schedule` and the start as
`start_at`; a copy, the event assistant and the events agents fill them. The moderators, and on its
page whoever may edit it, see an event without a start marked. The events held in virtual rides made
before the change are brought into step by a one-off command after the deploy, on the maintainer's
word, not by a migration. Without a schedule or a ride, everything stays as it is.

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
- `_competition_initial` fills edit and copy alike, the dates for edit only; it copies the
  description and the line under the link (`preview_text`), not the picture (`preview_image`).
- A virtual ride or race (`trainer.models.GroupRide`) gets its `start_at` once, when gathered on the
  virtual ride page: the API changes only its wind, and another start is another ride -- but the
  Django admin (`trainer/admin.py`, `GroupRideAdmin`, no `readonly_fields`) edits it. A race starts
  everyone at once, or its categories `group_gap_s` apart in the event's order of categories
  (`trainer.race.categories`), or, a time trial (`mode`), its riders `itt_interval_s` apart, the last
  one's start kept as `last_start_at` (`race.start_offset_s`, `last_start`, `write_start`).
- `Competition.virtual_ride` -- an integer, not a foreign key, never typed -- names the ride the
  event's page opens: set when the form opened from the draft is saved (`_apply_draft`), and pointed
  at a race gathered for the event when it had none or in place of one cancelled or not held (`POST
  /api/v1/virtual-ride/groups` with `competition_id`, which `race.can_tie` allows for a public event
  that registers and is not over). That call changes nothing else of the event. An event may hold
  several races: `GroupRide.competition` (`related_name="virtual_races"`) is not unique.
  `trainer/discord.py` finds an event's Discord room the same way -- `virtual_ride`, then its races
  -- and takes a closed room's line out of the event's description. A copy takes no ride.
- The page's calendar box (`sendEventDraft`, `trainer/static/trainer/virtual-ride/js/group-ride.js`) sends
  the event's draft (`SubmitDraftView`, `calendar_app/draft.py`): the date, which the view sets again
  from `start_at` at the venue's zone; the line under the link and the description in each language,
  from `ev.racePreview` / `ev.ridePreview` and `ev.raceText` / `ev.rideText`
  (`trainer/static/trainer/virtual-ride/text/*.js`), both naming the start on the host's clock with its
  offset, the description's "Start" item linking to the ride (`?group=<id>`); and the picture's lines
  -- the route, `picture_when` on the same clock, the title, the route's length and climb -- which
  `calendar_app.ride_picture.draw` draws once into `preview_image` -- as `ride-<event id>.jpg`, and
  only when the event has no picture yet (`_apply_draft`) --, the lines not kept. Its venue
  (`draft.virtual_venue`) lies by the route's start in the virtual world, so the event's zone is that
  place's: UTC+5 for Almaty's routes.
- The page shows a moment bound to an event with `calendar_tags.event_time`: in the place's zone with
  its offset, and in the reader's (`request.reader_timezone`) when they differ.
- The API (django-ninja, pydantic 2.13): `CompetitionIn`, `CompetitionPatchIn` (read with
  `exclude_unset`, so a field left out is never touched; `discipline_ids` already takes `[]` as
  clearing and null as a 422) and `CompetitionOut`, shared by the list and the detail; a reference is
  an id (`location_id`), a localized text `{"ru", "kk", "en"}` (`LocalizedStr`).
- A place is a node of the four-level tree (`locations.models.Location`); an event's is a venue or,
  for a city with no venue picked, its hidden "Other location" (`get_or_create_other_location`), which
  has no coordinates. The places' map (`LocationsMapPage`, `/{lang}/map/`) narrows to a place and what
  lies under it with `?location=<id>` and takes no point. The event form picks its place with
  `_location_cascade.html`, which proposes a new venue with a point on a Leaflet map.
- The moderators' queue (`ModerationView`, `moderate.html`) lists the events waiting for review, which
  are approved there or from the event's page (`detail.html`). The add and edit forms open the event's
  page when saved (`SubmitCompetitionView`, `EditCompetitionView`), and the page knows whether its
  reader may edit the event (`can_edit`, from `can_manage_or_own`).
- Live content -- an event's words, dates and picture -- is changed after a deploy through the
  production shell (`production-access`) or the API, on the maintainer's word, and never mixed into
  a pull request (`working-with-the-maintainer`, "Data work").
- The events agents (`agent/`, `telegram_agent/`; Instagram's was removed in #475) ask the model for
  a JSON list of events (`agent/llm.py`, `telegram_agent/llm.py`), hold each as
  `agent.models.Candidate`, and only create events (`agent/site_api.py`, `POST
  /api/v1/competitions/`); their guidance files are in Russian. The event assistant reads and fills a
  list of the form's fields (`assistant/templatetags/assistant.py`) under its contract
  (`assistant/prompt.py`) and its parsing (`assistant/fields.py`); the event's place among them, given
  in words and found among the site's places (`assistant/places.py`, `resolve`): a venue, a new venue
  proposed, or a note when the city is not on the site.

## Constitution Check

*GATE: passes, and passes again after the design below. The maintainer answered the four questions on
2026-12-08 (spec, Clarifications); no answer is a violation. Two choices are justified under
Complexity Tracking.*

- **I (facts from their source)**: a row is only what an organizer entered or what a source states;
  the agents' prompts and guidance say a row comes only from a time the text names, in its words, and
  is the start only when the text calls it so or names no other time; nothing is read out of
  descriptions or guessed for events already stored.
- **II (the maintainer's decisions)**: the maintainer revisited #398's choice on 2026-12-07 and asked
  for the schedule and the agents' part in it, the same day for virtual rides to be taken into
  account, and, reviewing this spec, for the rest: where, the mark of the start, a missing start that
  stands out, and events held in virtual rides taking from them all that their times decide; on
  2026-12-08 they answered the four questions and kept live content out of migrations. Approved
  events are touched by that rule only: an event held in virtual rides moves to its rides' days when
  one is gathered for it or cancelled, and those made before the change are brought into step --
  their days, the start's line out of their descriptions, their pictures -- by a one-off command
  after the deploy, run only on the maintainer's word (design step 11). The agents only propose new
  events, and an event gains a schedule only when someone edits it. The new block takes the page's
  existing styles; the light and dark themes are unchanged.
- **III (tests)**: unit tests for the model, the form, the page, the calendar file, the API, the
  assistant, the agents, the draft, the rides' rows and the days and picture that follow them, the
  admin, the mark of a missing start, the map's point and the helpers the one-off command calls;
  Playwright tests for the form and the page on the five browsers and devices -- Pixel 7 and iPhone
  15 among them -- and once per skin; coverage stays
  at 90% or more. The agents' tests read recorded texts and recorded model answers: no agent runs,
  since every run costs money and starts only when the maintainer asks.
- **IV (languages)**: the section's name and hint (the hint reuses "Local time at the event's
  place.", already translated), "Start", the mark of the start, the place's words, a cancelled ride's,
  the fixed fields' explanations, "No start time", the line under the link's pattern, the picture's
  day and time, the buttons and the errors in ru, kk and en (`translations` skill); the times are
  figures on the 24-hour clock (`interface`, rule 12). A row's text is in the three languages, as the
  title is (the maintainer, 2026-12-08), through modeltranslation, an empty one showing the Russian
  (`MODELTRANSLATION_FALLBACK_LANGUAGES`); the form gives one field, the Kazakh and the English folded
  under it and optional. A ride's row's text is built from translated words and the route's and
  category's own names.
- **V (small, complete changes)**: each step of the design is a commit with its tests; the
  `specs/site/` files it changes are updated in the same pull request.
- **VI (anywhere)**: no zone, place or sport in code -- the zone is the place's, whichever IANA zone
  `tzfpy` gives; a point is coordinates anywhere; "Start" is a word in the catalogues, for any
  activity; the calendar file is the iCalendar standard; nothing is added to "Local assumptions".
- **VII (API)**: reading, setting, replacing and clearing the schedule -- its rows' marks and places,
  a ride's rows read -- through `/api/v1/competitions/`, and reading the start (`start_at`), ship in
  the same change, with their tests.
- **VIII (one fact, one home)**: the date stays in `date_start` -- a row's day is its place among the
  event's days, never a second date; a row's time is its own; the zone stays the place's; a ride's
  starts -- its own, its categories', its last rider's -- stay the ride's, which the event reads
  rather than copies; a row's venue is a node of the tree, and the start row without a place of its
  own is at the event's venue, read. One copy cannot be avoided: the days of an event held in virtual
  rides, which every listing filters and orders on in the database; the rides are the source and
  `follow_rides()` the one writer (Complexity Tracking). The line under its link is built when shown;
  its picture is redrawn by the same writer. `start_moment()` and `entry_start()` give the start and
  the entry's beginning to the page, the calendar builder, the API and #613's text. The rows' editor
  shares the materials' script rather than a copy of it.
- **IX (nothing lost)**: one migration creates the table and rewrites no row; events without a
  schedule or a ride keep their pages, files and answers; a row is erased only by the rule the spec
  states (taken out of the form); a deleted event keeps its rows; the rows survive edits, copies and
  API patches that leave the field out. No migration changes an event: the one-off command for the
  events held in virtual rides (design step 11) first lists them and writes nothing, keeps their old
  description, dates and picture outside the repository for rollback, then changes their days, takes
  one line out of their descriptions -- the start the schedule now gives, as `trainer/discord.py`
  takes out a closed room's -- and draws again only a picture the site drew; their stored line under
  the link stays, unused while they are held in rides. It runs only on the maintainer's word, tried
  first on a local restore of a production backup.
- **X (checked input)**: bounded -- at most 20 rows, a text of at most 100 characters in each language,
  a time in hours and minutes, a day among the event's; at most one of the event's own rows marked as
  the start, none in an event held in
  virtual rides; a row's venue one the member may choose for the event, its point on the earth, never
  both; the API refuses a row without a time, a time finer than a minute or with a zone or an offset,
  a text too long, too many rows and a wrong mark or place with a 422 naming the row and the field; the
  schedule goes only where its event goes (`visibility.can_open`, `public_events`).
- **XI (the API's promises)**: optional fields, in and out -- `schedule` and its rows' `start`,
  `location_id` and `point` -- and one only read, `start_at`; a client that never sends `schedule`
  creates events without one, and its patches leave it alone; a ride's rows sent back are passed over,
  so a round trip writes nothing it should not. One new refusal, for events held in virtual rides
  only (Complexity Tracking). Nothing is renamed or made required; calendar entries keep their `UID`,
  so a subscribed calendar updates the entry it has.
- **XII (any screen)**: each row's time is the browser's own time field and its text a text field, its
  place and its mark labelled; the plus and each "x" are named in words and answer a tap across 44 px
  on a phone; a place's link is its name, not a pin alone; the schedule on the page is a list, its
  start row on the first screen of a 360 px phone.
- **XIII (ask once)**: a copy keeps the schedule; an event held in virtual rides takes its days, its
  starts and the words bound to them from its rides, set once on the virtual ride page; the start row
  comes with the event's venue; the event assistant and the agents fill rows from what they were told
  or read.
- **XIV (explain where it is met)**: the section says beside it that its times are the local time at
  the event's place and what its start is for; the fixed fields say they follow the virtual rides and
  where another start comes from.

## Research

1. **How the calendar file carries a start.** Decision: `DTSTART:<moment>Z`, the moment in UTC
   (RFC 5545, 3.3.5, form 2), worked out from the date, the row and the place's zone. Every calendar
   reads it and shows the entry in its reader's own zone, and it needs no `VTIMEZONE` -- one must come
   with each `TZID` a file uses (3.2.19, 3.6.5). Alternatives: `TZID=<zone>` with a `VTIMEZONE` per
   zone -- right, but the site would write every zone's rules into the file; a floating time (form 1)
   -- "07:00" in every zone, wrong for a reader elsewhere.
2. **How the entry ends (Q1).** RFC 5545: a `DATE-TIME` `DTSTART` without `DTEND` ends at its start
   (3.6.1), and a `DTEND` must be later than the start (3.8.2.2). Decision (the maintainer, 2026-12-08,
   as proposed): `DTEND` is the latest row's moment when it is later than the earliest; with one row,
   or rows all at one moment, a one-day event's entry has no `DTEND` and a multi-day event's ends at
   the midnight after its last day at the place. Alternative: one length for every event -- an
   invented end (the maintainer).
3. **Rows in a table, not a list in a column of the event.** Decision: `CompetitionScheduleItem`,
   edited through an inline formset as the materials are, so the forms, the admin's inline and the
   checks follow one pattern; the order comes from each row's day and time, not from a position.
   Alternative: a JSON list on the event -- one table fewer, but a second way of editing rows beside
   the materials', with checks of its own.
4. **A row's day is its place among the event's days, not a date (Q2).** A row names its day, for
   races over several days and virtual races' stages on different days (the maintainer, 2026-12-08).
   Decision: `day`, 1 for the first; moving or copying the event to other days moves its schedule
   with it, and the date is stored once; an event held in virtual rides keeps its days long enough for
   its own rows (research 13). Alternative: a date on each row -- a second copy of the event's dates
   for every move to rewrite.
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
10. **A virtual event's starts: read from its rides, not copied.** A ride's `start_at` is set once,
    and the ride, its Discord room and its event's draft come from the virtual ride page (the
    maintainer, 2026-12-07). Decision: `schedule_rows()` reads the event's rides -- the one
    `virtual_ride` names and those whose `competition` is the event, not cancelled -- and gives a row
    for each start: a ride's; each category's when a group race's `group_gap_s` is above 0, at
    `start_at` plus the category's index in `race.categories` times the gap, as `start_offset_s`
    reckons it; a time trial's `start_at` and `last_start_at`. Each is captioned with its route and
    category; a list reads its events' rides in one query. The forms show them fixed; the API gives
    them in `schedule`, marked (research 16). Alternatives: copying the starts into rows -- a second
    home written wherever a ride changes; the ride `virtual_ride` names alone (this plan's second
    version) -- the starts of an event's other rides typed by hand, to drift (the maintainer's
    review); each rider's own start in a time trial (his other option) -- a schedule that differs by
    reader, left for later.
11. **The start: a mark, not the first row.** Decision: a boolean on the row, held by one of the
    event's own rows at most (a partial unique constraint), the ready row coming with it;
    `start_moment()` is the earliest marked row's moment, a ride's included, and `entry_start()` the
    earliest row's. Alternatives: the first row as the start (this plan's earlier versions) -- a
    meeting added before it would be announced as the start (the maintainer's review); several marks
    among the event's own rows -- more starts for the ready text to choose from, which the rides' rows
    already cover.
12. **A cancelled ride.** Decision: a cancelled ride gives no rows; with every ride cancelled, the
    one `virtual_ride` names gives its start, marked cancelled, and the event has no start
    (`start_moment()` and `entry_start()` None), so the calendar entry is whole days, as an event's
    without a start. Alternative: an entry with `STATUS:CANCELLED` (the maintainer's other option) --
    an event not itself cancelled would read as cancelled in every subscribed calendar until a ride
    is gathered again.
13. **The days of an event held in virtual rides: a copy with one writer.** The calendar, the list,
    the map, the feeds and the API filter and order events by `date_start` and `date_end` in the
    database, so the days cannot be read from the rides on each use. Decision:
    `Competition.follow_rides()` writes them -- from the earliest start's day to the latest's among
    the rides not cancelled, at the event's place, or to the day of the event's own latest row when
    that is later; unchanged when every ride is cancelled -- and is
    called wherever an event's rides or place change: a ride gathered for it (`create_group`), one
    cancelled (`cancel_group`, and `leave_group` when it cancels), the draft's event saved
    (`_apply_draft`), the event's place changed (the forms and the API), a ride saved in the admin
    (`GroupRideAdmin.save_model`, `start_at` read-only there). Alternatives: a join on the rides in
    every listing -- each query grows; a signal on `GroupRide` -- the same calls, unseen.
14. **The words bound to the start.** Decision: the line under the link of an event held in virtual
    rides is built when shown -- its title and its start's day and time at its place, one msgid; the
    day alone with every ride cancelled --, and the page's meta tags and the API read one method,
    `link_line()`. The virtual ride page stops sending that line and the description's "Start" item;
    the schedule's start row links to its ride. `Competition.picture_lines` (JSON, never typed) keeps
    the route, title, facts and language of a picture the site drew; `ride_picture.redraw()` draws
    it again with the start's day and time at the event's place, or the cancelled word, and the
    virtual ride page sends a new ride's lines with `competition_id`. Alternative: rewriting the
    stored words whenever a ride changes (the maintainer's lesser option) -- copies again, each
    rewrite parsing an organizer's text.
15. **Where: a venue or a point.** Decision: a row's `location` (a venue the member may choose for
    the event, as its own place) or `lat` and `lng` (a point), never both; a venue links to
    `/{lang}/map/?location=<id>`, a point to `/{lang}/map/?point=<lat>,<lng>`, which the places' map
    learns -- centred there, with a pin. The start row without a place is at the event's venue, read
    from it; at "Other location" the page says the start's place is not given. Alternatives: a venue
    proposed for every point -- the tree filling with one-off places to review (the `locations`
    skill); another site's map -- the maintainer asked for the site's own. The assistant gives a
    row's place as it gives the event's, through `places.resolve`; the agents give none, since a
    row's place is not guessed from a source (the maintainer, 2026-12-08).
16. **One list in the API.** Decision: a ride's rows in `schedule`, each `"source": "virtual_ride"`
    with its `ride_id`, a category's start its `category_id`, a time trial's last start
    `"last_start": true` and a cancelled ride's `"cancelled": true`, its `text` empty -- a caption is
    the page's, built from these, as a place is an id; the event's own `"source": "event"`. A patch's
    list keeps the event's own and passes over the rest. `start_at` stays: the start in one read, for
    #613 and clients. Alternative: a ride's start in `start_at` alone (this plan's second version) --
    a client assembling the schedule from two fields, unlike the page (the maintainer's review).
17. **Events made before the change: a one-off command, not a migration.** Live content is not
    changed by a migration in the repository, and approved events are the maintainer's (the
    maintainer, 2026-12-08). Decision: after the deploy, only on the maintainer's word, a one-off
    script through the production shell (`production-access`) brings the events held in virtual
    rides into step, calling the site's own helpers; it first lists them and writes nothing, keeps
    the old values outside the repository for rollback and leaves an organizer's own picture as it
    is (design step 11). Alternative: a data migration (this plan's third version) -- approved
    events rewritten by a deploy, against that rule.

## Data model

- `CompetitionScheduleItem`: `competition` (a foreign key, `related_name="schedule"`; the rows go only
  when the event's row itself is erased, and the site soft-deletes events, so a deleted one keeps
  them), `day` (a small positive integer, 1 by default), `time` (`TimeField`), `text`
  (`CharField(max_length=100, blank=True)`; `text_ru`, `text_kk`, `text_en` through
  modeltranslation), `is_start` (a boolean; one per event at most, a partial unique
  constraint), `location` (a foreign key to a venue, null; places are soft-deleted, so it stays) and
  `lat`, `lng` (decimals as a venue's, null; a check constraint: a venue or a point, not both);
  ordered by `day`, `time`, `pk`. A migration creates the table.
- `Competition.rides()`: the event's rides -- the one `virtual_ride` names and its `virtual_races` --
  read in one query for a list of events and cached on each, as the API's list caches `_city_id`.
- `Competition.schedule_rows()`: the rows as the page shows them, each with its moment -- the event's
  own, and its rides' (research 10 and 12) -- for the page, the end, the copy, the forms and the API.
- `Competition.start_moment(zone=None)`: the earliest row marked as the start and not cancelled -- an
  own row's `date_start` plus its day less one, at its time, in `zone` or `self.timezone` (fold 0), or
  a ride's moment --; else None. `entry_start()`: the earliest row's moment, None when every ride is
  cancelled. `end_moment()`: the latest row's moment when later than the earliest; else the midnight
  after the last day at the place for a multi-day event, None for a one-day one (research 2). A
  caller that already has the zone passes it.
- `Competition.follow_rides()`: the one writer of the days and the picture of an event held in virtual
  rides (research 13 and 14), drawing again only a picture that has `picture_lines`;
  `Competition.picture_lines` (a JSON field, empty, never typed); `Competition.link_line(lang)`: the
  line under the link -- built for an event held in virtual rides, the stored `preview_text` for any
  other.

## API contract (`/api/v1/competitions/`)

- Out -- `CompetitionOut` (the list, the detail, the answer to a create or a patch): `schedule`, every
  row of `schedule_rows()` in order -- the event's own,
  `{"day": 1, "time": "05:00", "text": {"ru": "...", "kk": "...", "en": "..."}, "start": true,
  "location_id": 12, "point": null, "source": "event"}`, and a ride's, `{"day": 1, "time": "19:02",
  "text": {"ru": "", "kk": "", "en": ""}, "start": true, "source": "virtual_ride", "ride_id": 81,
  "category_id": 5, "cancelled": false}` (research 16) --;
  `[]` without one. `start_at`: `start_moment()` in ISO 8601 with the place's offset
  (`"2026-12-13T19:00:00+05:00"`), or null. `preview_text`: `link_line()` in each language.
- In -- `POST /`: `schedule` optional; absent or `[]`, none. `PATCH /{id}`: absent, unchanged; a list
  replaces the event's own rows, rows marked `"source": "virtual_ride"` passed over; `[]` removes
  them; null is a 422, as for `discipline_ids`. `start_at` is not taken. For an event held in virtual
  rides, `date_start`, `date_end` and `preview_text` pass when they are what it has, and are a 422
  naming the field otherwise.
- A row: `time` required, "HH:MM" (or "HH:MM:00"); `text` optional, `{"ru", "kk", "en"}`
  (`LocalizedStr`, a language left out empty), each at most 100 characters; `day` optional, 1 by
  default, at most the event's number of days; `start` optional, false by default; `location_id` or
  `point` (`{"lat", "lng"}`), optional.
- 422 naming the row and the field: a row without a time, a time finer than a minute or with a zone or
  an offset, a text too long, more than 20 rows, a day the event does not have, two rows marked as the
  start or one in an event held in virtual rides, a venue and a point together, a venue the client may
  not choose for the event, a point off the earth.
- `GET /{id}/ics` changes with the builder (research 1 and 2).

## Design

1. `calendar_app/models.py`: the model and its constraints, `rides`, `schedule_rows`,
   `start_moment`, `entry_start`, `end_moment`, `follow_rides`, `link_line`, `picture_lines`; the
   migration; `calendar_app/admin.py`: an inline beside the materials' (the Wagtail snippet shows
   neither).
2. `calendar_app/forms.py`: `CompetitionScheduleItemForm` and its inline formset -- at most 20 rows,
   each able to be taken out; an empty row, the untouched ready row among them, is left out; a text
   without a time is an error on its row; the day among the event's days, offered for an event over
   several days; one mark of the start at most; a place a venue or a point. `_schedule_fields.html`,
   included by `submit.html` and `edit.html` right after the form's field loop, so that it follows the
   dates: the hint, saying what the start is for (Story 10), the rows, the plus. Each row's text is one
   field, its Kazakh and English folded under it and optional. Each row's place: the event's venue
   offered first,
   another found with the search `_location_cascade.html` uses, or a point on its Leaflet map, opened
   for that row; the mark of the start a radio across the rows. For an event held in virtual rides --
   the form opened from a draft with its ride (`_draft_context` passes `draft_ride`), or the event's
   edit form -- the rides' rows stand fixed with their words, the organizer's rows bear no mark, and
   the dates, the line under the link and the picture are shown fixed, saying they follow the rides.
   The script that adds, takes out and brings back the materials' rows moves into one include that
   both lists use.
3. `calendar_app/views.py`: the add and edit views save the rows after the event, as the edit view
   saves materials, and run `follow_rides()` for an event held in virtual rides; a form sent back
   keeps them; a copy is given the source's `schedule_rows()` -- the rides' starts as rows of its own,
   the earliest marked -- and not the line under the link of one held in rides. `_apply_draft` keeps
   the picture's lines in `picture_lines` and draws its day and time at the place.
4. `calendar_app/templatetags/calendar_tags.py` and `detail.html`: `schedule_rows()` as a list right
   under the line of dates, the zone's offset said once, the start marked and read as "Start" without
   a text, a cancelled ride's row so marked, each place named and linked to the map, "Other location"
   said beside the start; when the reader's offset differs, the start -- every row, for an event held
   in virtual rides -- adds "your time: 21:00 (UTC-5)", with the reader's day in the page's words when
   it is another day (`date_range_words`), sharing the zone and offset steps with `event_time`. The
   meta tags read `link_line()`.
5. `calendar_app/feeds.py`: `_event_lines` writes the timed `DTSTART` from `entry_start()` and its end
   when there is one, the `VALUE=DATE` lines otherwise; the subscription and the event's file fetch
   the rows with their events (`prefetch_related("schedule")`) and their rides in one query, and
   `build_calendar` works each place's zone out once a build.
6. `api/schemas.py`, `api/endpoints/competitions.py`: the row type and `schedule` in the three
   schemas, `start_at` in `CompetitionOut`, `preview_text` from `link_line()`; a create and a patch
   write the event's own rows in the event's own transaction, refuse changes to what an event held in
   virtual rides takes from them, and run `follow_rides()` when its place changes; the list fetches
   the rows and the rides with its events.
7. The assistant: `schedule` in its contract (`assistant/prompt.py`: rows of `"day"`, `"time":
   "HH:MM"`, `"text"` in the three languages as it gives the title, `"start"`, and `"place"` in the
   shape the event's has), in its parsing (`assistant/fields.py`: a row kept only with a time; its day
   a whole number from 1, the first when not given; its place found by the same `places.resolve` --
   a venue of the site's becomes the row's venue and numbers the organizer wrote its point, while a
   spot the site does not have, or a city alone, leaves the row without a place and with a note,
   since a row proposes no new venue (research 15)) and in its page script, which fills rows through
   the same plus a person taps (configured in `assistant/templatetags/assistant.py`); one line of
   `assistant/skills/event/general.md`. The rides' fixed rows are not among the fields it fills.
8. The agents: `Candidate.schedule`; each event in the model's answer gains `"schedule": [{"day": int,
   "time": "HH:MM", "text": LOCALIZED, "start": bool}]` -- the text in the three languages, as the
   title's (`LOCALIZED`, `agent/llm.py`) -- with the rule that a row comes only from
   a time the text states, in its words, and is the start only when the text calls it so or names no
   other time (`agent/llm.py`, `telegram_agent/llm.py`); `site_api.create` sends it; a paragraph in
   each guidance file (`agent/guidance.md`, `telegram_agent/guidance.md`).
9. #613: its ready text reads `start_moment()` and the start row; whichever of the two lands second
   writes that line.
10. The virtual rides: `create_group`, `cancel_group` and `leave_group` (when it cancels) in
    `api/endpoints/virtual_ride.py` run `follow_rides()` for the ride's event; `GroupRideAdmin` shows
    `start_at` read-only and runs it from `save_model`; `calendar_app/ride_picture.py` gains
    `redraw()`. The page's calendar box no longer sends the line under the link or the description's
    "Start" item (`ev.racePreview` and `ev.ridePreview` go, `ev.raceText` and `ev.rideText` lose the
    item, in the three `text/*.js`), and sends a new ride's picture lines with `competition_id`.
11. No data migration (research 17). After the deploy, only on the maintainer's word, a one-off script
    through the production shell brings every event held in virtual rides made before the change into
    step: first it lists them with what would change -- the days, the description's "Start" item in
    each language, the picture -- and writes nothing; then it keeps their old description, dates and
    picture outside the repository for rollback, runs `follow_rides()` and takes the "Start" item out,
    matched as `ev.raceText` and `ev.rideText` wrote it, as `trainer/discord.py` matches its room's
    line. A picture the site drew (`ride-<event id>.jpg`) is drawn again, its lines read from its
    ride's route, its title and its track, in Russian, and kept in `picture_lines`; one its organizer
    put in its place is left as it is. The helpers it calls ship here with their tests; it is tried
    first on a local restore of a production backup.
12. A missing start: `moderate.html` and the approve button in `detail.html` mark a waiting event
    without a start "No start time", from `start_moment()`, and `detail.html` shows the same line to
    a reader who may edit the event (`can_edit`) while it is not over -- the page the forms open when
    saved; the queue fetches the rows and rides with its events. No setup hint names it.
13. The places' map: `LocationsMapPage` takes `?point=<lat>,<lng>` -- centred there, with a pin.
14. `specs/site/`: `events.md` (the form, the copy, the page, Story 6's entry, the draft, the start's
    mark, the rows' places and languages, the mark of a missing start, Key Entities), `calendar.md`
    (the subscription's entry), `api.md` (`schedule`, `start_at` and what an event held in virtual
    rides refuses), `site-shell.md` (the calendar box: the event follows its rides), `locations.md`
    (the map's point), `assistant.md` and `events-agents.md` (what they fill); the `interface` skill's
    "Time first for a ride" row names the
    schedule. The specifications of #398 and #344, which say events carry no time, stay as the record
    of those features; `specs/site/` is what holds the site as it then works.

## Tests

- `tests/test_event_schedule.py`: the rows' order by day and time; `start_moment` and `entry_start`
  at a place in UTC+5, with no place (UTC), at a skipped and at a doubled hour, with a meeting before
  the start and with no row marked; the form -- the ready row left empty is no schedule, or no start
  beside other rows; a row with a time is kept; a text without a time, a bad time, 21 rows, 101
  characters in any language, two marks, a venue and a point come back with their errors and the
  rest kept; the event's days and place moved, and shortened past a row's day; a copy keeps the
  rows; the page -- the list under the dates, the
  offset once, "Start" for a start without a text, the places named and linked, "Other location" said
  beside the start, the reader's time and day for a browser in America/New_York and not for one in
  Asia/Almaty, nothing without a schedule; a row's text in the three languages, an empty one read in
  Russian; "No start time" in the queue and on the approve button for a waiting event without a
  start, on its page for its organizer and a moderator and not for a reader or once it is over, and
  on no event with a start.
- `tests/test_virtual_event.py`: an event held in a race, a race whose categories start apart and a
  time trial -- each start's row, its day and text, the earliest the start; the race cancelled and
  another gathered: the rows, the days, the line under the link and the picture follow, the
  description has no start; every ride cancelled: the row marked, no start, whole days; the forms,
  the one opened from the draft among them, show the rides' rows, the dates, the line and the picture
  fixed; a copy keeps the starts as rows of its own and not the line; the admin shows `start_at`
  read-only and its other changes are followed; an own row past the rides' days keeping the event's
  days long enough for it; the helpers the one-off command calls -- the "Start" item taken out in
  each language, a picture the site drew drawn again and one its organizer put in its place left.
- `tests/test_event_ics.py`, `tests/test_ics_feed.py`: an entry with rows begins at the earliest
  row's moment in UTC and ends at the latest's; with one row, a one-day event's has no end and a
  multi-day event's ends at the midnight after its last day; one without rows, or with every ride
  cancelled, is whole days; the subscription carries the same entry, its queries not growing with
  its events.
- `api/tests.py`: `schedule` in the list and the detail, empty by default, a ride's rows marked, a
  row's text in the three languages; a create with and without it, a text in one language only; a
  patch that replaces, leaves and clears it, a ride's rows sent back
  passed over, and null refused; each 422; an event held in rides -- its days and line sent as they
  are pass, others are a 422; a client's create and patch without the field, unchanged; `start_at`
  of an event with rows, without, and held in a race, cancelled or not; the list's queries not
  growing with its events; `GET /{id}/ics` of an event with rows.
- `locations/tests.py`: the map with `?point=` -- centred there, with a pin; a point off the earth
  read as none.
- `assistant/tests/`: rows filled from an answer in the three languages, a row without a time left
  out, the start marked, a row of the second day put on the second day, a row's place -- a venue of
  the site's, a point from numbers the organizer wrote, a spot the site does not have left with a
  note --, the form's rows sent with each message.
- `agent/tests/`, `telegram_agent/tests/`: recorded announcements and model answers -- the times a text
  names become rows, their texts in the three languages, the start marked as it calls it or as its
  one time, a text naming none gives none, and the create sends them.
- `tests/e2e/test_event_schedule.py` (every browser and device, every skin): an organizer fills the
  ready row's time by its label, adds a row with the plus and gives it a place, moves the mark of the
  start, takes a row out with its "x" and brings it back, saves, and sees the start row on the event's
  first screen, a 360 px phone's included; the plus and the "x" answer a tap across 44 px.
  `tests/e2e/test_add_to_calendar.py`: the button's file of an event with rows begins at its
  earliest row.

## The maintainer's answers (2026-12-08)

Q1 as proposed; Q2 yes; Q3 three languages, as the title; Q4 no setup hint -- the mark on the event's
own page for whoever may edit it instead. Each is folded into the sections above.

## Out of scope

What the spec's Assumptions leave out; registration still closes as it does; the time is not shown
large on a card ("Time first for a ride"), since no listing shows it; no setup hint (issue #319) names
an event without a start, since setup hints are about setting up the site (the maintainer,
2026-12-08). The link preview line's hint
keeps its example of a meeting and a start time on purpose for an event not held in virtual rides:
that line is what a chat shows under a pasted link, and its own fallback carries no time; the
schedule's hint says the calendar entry and the page take their times from the schedule.

## Complexity Tracking

- **A copy of the rides' days (principle VIII).** An event held in virtual rides keeps its days in
  `date_start` and `date_end`, which every listing filters and orders on in the database; reading
  them from the rides would put a join into each of those queries. The rides are the source,
  `follow_rides()` the one writer, called wherever the rides or the event's place change, and the code
  says so.
- **One new refusal (principle XI).** A patch changing the days or the line under the link of an event
  held in virtual rides is a 422 naming the field, as the form shows them fixed (the maintainer's
  review, 2026-12-07); a patch sending them as they are passes, so a client's round trip works as
  before, and no other event's answers change.
