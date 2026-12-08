# Tasks: An optional schedule for an event

1. [x] Specification and plan, approved by the maintainer on 2026-12-08 after two reviews.
2. [x] `CompetitionScheduleItem` -- `day`, `time`, `text` in three languages, `is_start` (one per
   event), a venue or a point -- with its constraints, order and migration; the admin's inline beside
   the materials'; tests.
3. [x] `Competition.rides()`, `schedule_rows()`, `start_moment()`, `entry_start()` and `end_moment()`:
   the event's own rows and its rides' starts, each at its moment at the place; tests at UTC+5, with
   no place, at a skipped and a doubled hour, with every ride cancelled.
4. [x] The add and edit forms: the schedule after the dates -- the ready row, the plus, the "x" and
   "Undo" shared with the materials, a row's day, its text with the Kazakh and English folded, the
   start's mark -- and a copy keeping `schedule_rows()`; tests and translations.
5. [x] The event's page: the schedule under the dates, its start on the first screen, the offset said
   once, the reader's time for the start (every row of an event held in virtual rides); tests and
   translations.
6. [x] A row's place: chosen in the form (the event's venue, another, or a point), named and linked to
   the map on the page, "Other location" said; the places' map takes `?point=`; tests.
7. [x] The calendar entry from `entry_start()` to `end_moment()` in the event's file, the subscription
   and the API's file; tests.
8. [x] The API: `schedule` and `start_at`, taken, given and refused as the plan's contract says; tests.
9. [ ] An event held in virtual rides: `follow_rides()` -- its days from its rides -- run wherever a
   ride is gathered or cancelled, the draft saved or the place changed; `GroupRideAdmin` with
   `start_at` read-only; the forms show its rides' rows and its dates fixed; tests.
10. [ ] Its words: `link_line()` for the meta tags and the API; `picture_lines` and
    `ride_picture.redraw()`; the virtual ride page no longer sends the line under the link or the
    "Start" item, and sends a new ride's picture lines; tests.
11. [ ] A missing start: the form's hint, and "No start time" in the moderators' queue, on the approve
    button and on the page for whoever may edit the event; tests and translations.
12. [ ] The assistant: rows with their day, text, start and place in its contract, its parsing and its
    page script; tests.
13. [ ] The agents: `Candidate.schedule`, the model's answer and the create, a paragraph in each
    guidance file; tests with recorded texts and answers.
14. [ ] The one-off command's helpers: the "Start" item taken out of a description, a picture the site
    drew drawn again with its lines kept; tests.
15. [ ] Browser tests: the form and the page on every browser and device and once per skin; "Add to
    calendar" with rows.
16. [ ] `specs/site/` (events, calendar, API, site shell, locations, assistant, events agents) and the
    `interface` skill's "Time first for a ride" row.
17. [ ] Three review cycles, then `/code-review max` against `upstream/main`, each finding its own
    commit.
18. [ ] Whichever of #613 and #614 lands second: the ready text names the start row's time and text.
19. [ ] After the deploy, on the maintainer's word: the one-off script for the events held in virtual
    rides made before the change -- listed and tried without writing first, the old values kept
    outside the repository.
20. [ ] The maintainer: try the entry on an iPhone, a Mac and an Android phone.
