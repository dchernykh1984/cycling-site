# Site Specification: An event's life (submit, review, edit, report, invite)

**Status**: Baseline -- describes the site as it works today
**Verified against**: `main` on 2026-10-21; repeating an event (issue #613) against branch 613-quick-repeat on 2026-12-08
**Code**: `calendar_app/` (models, forms, views, `visibility.py`, `preview_image.py`, `tracks.py`, `schedule.py`,
`repeat.py`, `share.py`),
`calendar_app/static/calendar_app/route_track.js`,
`registrations/views.py` (`can_manage`), `cycling_site/context_processors.py`
(moderation banner)
**Tests**: `calendar_app/tests.py` (model, submit, moderation, detail, edit, comments, reports,
materials, upload token, rich description, several event types), `calendar_app/test_timezones.py`,
`tests/test_invite_only_events.py`,
`tests/test_clone_competition.py`, `tests/test_quick_repeat.py`, `tests/test_event_draft.py`, `tests/test_preview_image.py`, `tests/test_preview_text_form.py`,
`tests/test_competition_link_order.py`, `tests/test_event_form_fields.py`,
`tests/test_event_wording.py`, `tests/test_moderation_banner.py`, `tests/test_event_ics.py`,
`tests/test_event_schedule.py`, `tests/test_event_schedule_api.py`, `tests/test_virtual_event.py`,
`tests/test_top_events.py`, `tests/test_material_files.py`, `tests/test_event_files_cleanup.py`, `tests/test_upload_on_pick.py`, `tests/test_moderation_history.py`, `tests/test_event_changes.py`, `tests/test_concurrent_review.py`,
`tests/test_event_page_after_saving.py`, `tests/test_share_text.py`,
`calendar_app/test_tracks.py`, `tests/test_route_track_page.py`,
`assistant/tests/test_chat.py`,
`tests/e2e/test_competition_form.py`, `test_file_drop.py`, `test_event_files_room.py`, `test_upload_on_pick.py`, `test_add_to_calendar.py`, `test_event_schedule.py`,
`test_competition_materials.py`, `test_description_editor.py`, `test_resubmit.py`, `test_kept_files.py` (unit and e2e),
`test_pending_moderation.py`, `test_invite_only_events.py`, `test_competition_link_order.py`,
`test_map_links_menu.py`, `test_route_track.py`, `test_event_edit_and_repeat_at_hand.py`, `test_quick_repeat.py` (unit and e2e),
`test_event_form_picture_place.py`
**Related**: [calendar](calendar.md), [registrations](registrations.md), [protocols](protocols.md), [ratings](ratings.md) (the organizer's rating beside an event, and what its participants think),
[locations](locations.md), [events agents](events-agents.md), [gallery](gallery.md)

## Overview

Anyone confirmed can propose an event; organizers publish directly and moderate everyone else's.
An event's page gathers what a rider needs -- dates, the place with a map and map links,
registration, documents, results and materials, then the description and the discussion. The site
calls every entry an "event" whatever its kind -- in Russian "meropriyatie", never "sorevnovanie".

## User Scenarios

### Story 1 -- Propose an event (P1)

1. **Given** a participant submits the form, **Then** the event is created **pending approval**;
   an organizer's submission is published at once -- unless it stands on a city or region still
   awaiting approval, when it waits too. The form's button says so: "Submit for review" to a
   participant, "Save" to an organizer (`tests/test_event_form_fields.py`).
2. **Given** the form, **Then** it takes a title (required in Russian, optional in Kazakh and
   English), a rich-text description (sanitised, size-limited, edited with a bundled Quill editor) -- the texts of
   the three languages under tabs, the page's own open (the maintainer, 2026-12-24), the Russian one shown when its
   title is left empty --,
   a start date and an optional end date (not before the start), each from 1900 to five years from today -- a year
   typed in two digits is no year of an event --, several event types and several
   disciplines (both optional; a direction chosen with no discipline under it is saved as its own "Other (...)"; the
   types include events with no ride or race in them -- "Lecture /
   Seminar", where someone tells, and "Workshop", where someone shows, `calendar_app` 0043), a location from the tree or a new venue
   proposed in a city (see [locations](locations.md)), how riders sign up -- a link to another site or, right
   under it, the box of the site's own registration, which hides the link and keeps it --, links and files for
   announcement, regulations, route and results (files: PDF, Office documents, GPX, KML, ZIP or
   images, up to `EVENT_FILE_MAX_MB` (100) each; the route takes KMZ, TCX, FIT and GeoJSON too -- on a
   computer a file may be dragged onto its field's block as well as picked). A file goes the moment it is
   picked (`POST /api/v1/uploads/`), its progress under its field, and meets the checks of a file at once: its
   kind, its size, the disk's room, a participant's day. The save names the uploads (`<field>__upload`) rather
   than carrying them, so Cloudflare's 100 MB a request bounds a file, not a save; a save while a file is still
   on its way waits with "Wait until the files finish uploading, then save."; a form sent back with a mistake
   shows what was uploaded again, and an upload gone by then is said to be no longer kept beside the form's other
   mistakes, a material's in its row too, there until a file is picked again (2026-12-26), unless the save takes that
   material out (2026-12-27); "Remove" takes an upload back. An upload no save names leaves the disk after
   24 hours, and with its member's account (`calendar_app/uploads.py`, `_upload_on_pick.html`; the maintainer, 2026-12-02). Without the
   page's script a file goes with the form, at most 100 MB a save together, as before. For link previews an
   image and a line of text per language (up to 200 characters; a chat shows about the first 80 and
   cuts the rest, the form says so); the image is asked right after the descriptions, before the dates, on the
   form for a new event and on the edit form (issue #611).
3. **Given** an invalid field -- a missing title or date, a link longer than its column, an end
   before the start, an over-long category name, a category's birth bound the birth mode cannot
   read, a registration deadline after the event -- **Then** the form comes back with a translated
   error beside the field or above the registration settings, never a server error, and keeps what
   was entered.
4. **Given** an organizer, **Then** they may also enable registration on the site, choose its mode
   and options (see [registrations](registrations.md)), and make the event invite-only;
   participants are not offered these: a line in their place names them and leads to the request for a role (the
   maintainer, 2026-12-26; `tests/test_event_form_fields.py`).
5. **Given** someone who may edit an event, **Then** its page offers "Edit" and "Repeat" under the
   title, on a phone's first screen, in one row in every language, each answering a tap across 44 px
   (issue #611; the rest of their tools stays at the foot); "Repeat" -- in place of the old "Clone", whose
   `?clone=` links still open the full form -- opens the event's repeat card (Story 1a), and stands there for
   every member on a public event others may repeat (FR-EVT-002b); the full form starts with the event's
   schedule (Story 10).
6. **Given** another page hands the form a draft (the virtual ride's calendar box, "Add it to the calendar as an
   event", ticked when a ride or race is gathered: a POST to
   `/<lang>/calendar/submit/draft/` with the titles, link preview lines and descriptions in each language,
   the start date, and event types and disciplines named in English, as every database's lists name them;
   besides, a route's start and names, registration with its categories, a route's track and the member's own
   virtual ride or race),
   **Then** it is kept for the member's session and the form opens filled with it
   (`/calendar/submit/?draft=1`) -- the descriptions cleaned as an event's are, a name no list has left out, the
   route's start as a venue of the virtual world (the one so named within 100 m, else one proposed then under the
   nearest public city, public for an organizer, awaiting review for anyone else), registration on with the categories in the editor, a
   line saying the track is attached -- nothing an event until submitted; submitting the form the draft opened drops it, one sent from another tab
   leaves it for its own form. A form opened from the draft sends its key back, and only then does the event made from it take the track (unless the
   member chose a file of their own), is ridden in the ride or race -- its page opens it as "Go to the virtual ride", with "Voice chat on Discord" beside it when the race has a room (`discord_room_url` in the API's detail), its
   forms show the link, nobody types it, the API names it as `virtual_ride_url` -- and, an organizer's, holds a race; what is not a drawable track, someone
   else's race or a ride is taken by none (`calendar_app/draft.py`). A ride or race has one event at most, its deleted
   ones aside (`competition_one_event_a_ride`): the draft of one that has its event opens that event's page instead,
   saying "This ride already has its event", and so does a save meeting one made meanwhile in another tab. "Virtual ride" is a type of event of its own
   (`tests/test_event_draft.py`). An event made from a ride's or a race's draft is held in it (Story 11): the form
   the draft opens shows the ride's start among the schedule's rows, and the days, the line under the link and
   the picture fixed.
7. **Given** the form is saved, **Then** the new event's own page opens, in the form's language, rather than
   the calendar: a published one is shared from there straight away, its "Share" handing over one text for a
   chat -- its day with its start time after it (#614), its place, its title and its link, in the page's
   language -- to the share sheet of a phone
   or a tablet, or copying it on a computer ([site shell](site-shell.md), Story 4; issue #613,
   `tests/test_share_text.py`); one waiting for review opens for its author and its moderators alone, says that
   it waits, and offers no share button -- its link would open for nobody it was sent to (issue #611,
   `tests/test_event_page_after_saving.py`).

### Story 1a -- Repeat a regular event (P1)

Issue #613; every rule in `calendar_app/repeat.py`, for the site and the API alike (FR-EVT-002b).

1. **Given** a member with events of their own -- neither deleted, hidden nor rejected --, **When** they open
   the add page ("+" on a phone, "Submit event" on a wide screen), **Then** it opens with "Repeat": at most five
   of them, those with the same titles at the same place on the same weekday at the same start time one row,
   the one with the latest first day, the latest first, each naming the event, its weekday, its start time and
   its place; and "New event" (`?new=1`)
   for the empty form. A member with none gets the form at once, as does a draft (`?draft=1`), a repeat in the
   full form (`?repeat=<id>`) and a form sent back with a mistake (`calendar_app/add.html`).
2. **Given** a row, or "Repeat" under an event's title, **Then** the repeat card opens (`/<lang>/calendar/<id>/
   repeat/`, `calendar_app/repeat.html`): the event's title, place and picture, its day filled in -- the first
   on its weekday that is today or later at its place and later than its own first day; a multi-day event
   keeps its length, its registration deadline its distance from the start as the wall-clock at the place --,
   a day more than five years from today, ahead or back, refused under it (and not taken from the full form's `?day=`),
   its start time filled in from the original's start (#614) -- left empty, the original's stays --, one button
   named for what happens to the copy ("Publish", "Submit for review"), what is copied and what is not, and
   "Open the full form", filled in as the card would publish it -- with the day and the start time the card holds
   --, the files the copy keeps listed as kept files
   with "Remove". After the card the new event's page opens.
3. **Given** a copy of an event the member may edit, **Then** it takes its titles, descriptions and link
   preview lines, types, disciplines, place, links, invite-only (from an organizer up), its box, its own schedule
   rows on the same days of the event and at the same times, the start at the time the card or the API was given
   (a start row of its own where none was marked), its picture,
   announcement, regulations and route files and, for a member who runs registration, its registration
   settings and categories; it is published as the form would publish it. **Given** someone else's event,
   **Then** the copy leaves out the links and files of its announcement, registration and regulations, has
   registration on the site off with the settings and categories ready, always waits for review -- an
   organizer's too, until a moderator other than its maker approves it (`visibility.own_copy`) --, names its
   original, and the card says so, and that the description and the picture are the author's, to be
   checked. Neither takes results, materials, comments,
   entries, favourites, reports, ratings, protocols, the top mark or a virtual race; a copy gets an upload
   token and an invitation link of its own.
4. **Given** a member who already has the event on that day at the same start time -- one at another time that
   day is another event, as the calendar shows it --, **Then** the repeat is refused, the card linking
   to that event (409); **given** a participant's fourth copy of other members' events within 24 hours, it is
   refused, saying when the next is possible.
5. **Given** a copy of someone else's event that is public, **Then** the original's author sees in the
   reminders' banner, the newest first and three at a time, the copy as a link with its day and its maker, that
   a copy one objects to can be reported from its page, and the box; "Forbid others to repeat" ticks the box on
   their event and "Hide" only hides it (`<id>/repeat-notice/`, a 404 for anybody else and for a copy they are not
   told of -- one still waiting, or of a deleted event --; through the API,
   `GET /cabinet/repeat-notices` and `POST /cabinet/repeat-notices/{copy_id}` with `forbid`). Its maker's repeats of
   their copy name the same original; once the copy is approved they are the maker's own and tell nobody, while it
   waits or was rejected they wait for review too and are told of once public (`as_own`); the events agents'
   account is told nothing. An author
   who asked for it in the profile gets one mail too, in their language, once the copy is first approved
   ([accounts](accounts.md) FR-ACC-021).
6. **Given** an event tied to a virtual ride or race -- its page opens one, or it holds one --, **Then** every
   door leads to the virtual ride page with the ride of its earliest start not cancelled, as its page shows it
   (else, every one cancelled, the one its page opens), the copy's day on that start's weekday and the ride's
   time (`ride_url`), whose
   gather form, filled in, makes the new ride or race and the copy's draft; the draft that names the event
   takes its registration settings and categories, and saving it follows the rules above; the original's
   ride, riders, bibs and room are left as they are; a participant whose day of copies is used up, or a member who
   has the event at that time on the ride's day already, is told so on the page before gathering, which then
   repeats nothing. The API makes no such copy and names the page.

### Story 2 -- Review (P1)

1. **Given** an organizer or above, **Then** the moderation page lists pending events (and, for
   admins, pending locations and reported events); approving or rejecting is also
   possible from the event's own page; a rejection needs a reason.
2. **Given** an event is rejected, **Then** its author sees the reason and its history and may edit
   and resubmit it, returning it to pending; history accumulates across rounds.
3. **Given** an event's venue was proposed with it under an approved city, **Then** approving the
   event approves the venue too. **Given** the geography above the venue is itself still pending,
   **Then** only admins see the event in the queue, an organizer cannot approve it, and an admin's
   approval approves the branch with it (see [locations](locations.md)).
4. **Given** a pending event, **Then** its page is visible only to its author and to moderators;
   moderators -- an organizer author included -- get approve and reject on it; it has no star,
   comments or registration.
5. **Given** there is something to moderate, **Then** a banner under the menu tells each moderator
   how many items wait for them and where, counting only what they may act on: the events are the
   ones their moderation queue lists. On a computer it is headed and carries the advice on what to
   approve; on a phone it is a row for each thing that waits and nothing else, and the advice is on
   the moderation page (the maintainer, 2026-12-24).
6. **Given** an admin opens an event, **Then** the foot of its page lists its way through review,
   oldest first -- added, rejected with the reason, resubmitted, approved, returned for review --
   each with its time and who did it (#741). An old event lists what was recorded then: its
   creation, its rejections and its last approval.
7. **Given** two moderators act on one pending event at once, **Then** the first decision stands
   and the second is refused, as on an event already reviewed.
8. **Given** a copy of someone else's event awaiting review or reported, **Then** the moderation page names
   beside it the event it repeats, as a link, and that event's author by their public name; a report on it by
   that author is marked as theirs (issue #613, `calendar_app/_repeat_of.html`).

### Story 3 -- Keep it current (P2)

1. **Given** the author or a manager, **Then** they may edit the event (fields prefilled, the
   registration deadline as the wall-clock at the event's place, issue #344), delete it -- once it is over, an admin
   alone (FR-EVT-003) --, and manage its
   materials, which a new event's form takes too (the maintainer, 2026-12-26; `_materials.html`): named links or
   files in order -- a file of up to `EVENT_FILE_MAX_MB` (100) of the documents' kinds or a
   track's, uploaded in place of the row's link, and deleted from the disk once its row is removed or
   given another file or a link; rows half filled are refused without losing the rest of the edit;
   script URLs refused. A file kept from before -- the announcement's, the route's, the regulations', the
   results' and a material's -- is said under its field as an upload is, "Uploaded: its name (linked), its
   size", with the same "Remove"; the save drops it (`<field>-clear`, `forms.RemovableFileInput`, `_kept_file.html`)
   and until then "Undo" brings it back, a file picked for the field takes its place, and a material's file removed
   wants a link or another file. A saved material goes by its "x", as a row added on the page does: its hidden
   `DELETE` is set and the row says "will be removed when you save" with "Undo" (the maintainer, 2026-12-03: no box
   to tick). The link preview's image is shown as a picture and has no "Remove". A file the media disk has no room for -- it keeps `MEDIA_DISK_RESERVE_MB` free
   whatever is uploaded (operations.md) -- is refused on the form, the event's own files and poster too; the
   files of one save are counted together, and a save with no file is never refused for want of room.
2. **Given** a manager, **Then** they may hide an event (taken down: visible to admins in listings
   and to its managers on its page) and show it again, and delete its comments.
3. **Given** a manager or the event's author, **Then** they see its upload token and may regenerate
   or delete it; the author's account deleted, the event gets a new one ([accounts](accounts.md), FR-ACC-023). The
   timing apps use it to send results (see [API](api.md)). From there they arrange
   the event's protocols in sections, each with the number the generators are set to
   ([protocols](protocols.md), issue #452), and switch timing by tracks on and set it ([tracking](tracking.md),
   issue #447); an organizer or above switches it on and off on the event's form too, in a box below the
   registration's. An event with a token that takes its riders' entries here (registration
   on, or on once) or has a virtual race (a race tied to it, not cancelled) offers beside the token, to an
   organizer or above among those who see it (`accounts.roles.TIMING_CONFIG`; a participant who wrote the event sees
   the token, not this), "Download the FinishProtocolGenerator config": the race-info file FinishProtocolGenerator loads
   (`protocols/fpg.py`, its key=value format; the maintainer, 2026-12-03). It carries only what is plain: the event's
   name in the page's language, its day and place (a virtual race's route); the site's address and the token, the
   groups' and overall protocols published here live (HTML and data, the page's language); the options every race
   takes -- DNF, DNS and DSQ counted and printed, a minimal lap time of 3 seconds, no time limit, the protocol
   refreshed every 30 seconds, the laps' difference not checked; and the Race Info and Columns tabs' words in the page's language,
   the additional info column named as the registration form names it. The race type, the files and which columns
   show are left to the referee: a key the file leaves out keeps what the program has on screen. The data files
   are read from the referee's own disk; a virtual race's start list, starts, finishes and control points from the
   site with the token. The column headers and the laps' check need the latest FinishProtocolGenerator.
   The 3 seconds (the maintainer, 2026-12-24) make one crossing of two marks, a chronometer's and a track's, and are
   shorter than any lap; where timing by tracks is on, a line under the button reminds the referee to put the race's
   own value into the generator, a little less than the fastest lap: with 3 seconds a rider rolling over the start line
   later than that after the start would get a lap for it.
4. **Given** someone who may edit or moderate an event, **Then** its page shows how a link to it
   looks in a chat: the title and the preview text in the page's language, or the date and the
   place when that language has none (issue #318) -- for an event held in virtual rides, the line its
   rides' start builds (Story 11). Nobody else sees the block; the line itself
   lives only in a meta tag (see [search visibility](search-visibility.md)).

### Story 4 -- Report and discuss (P3)

1. **Given** a participant reads a published event, **Then** they may comment (line breaks kept; no
   author e-mail exposed) and report it as inaccurate (reason optional), from its page or, for a mistake in its
   results, from its protocol's ([protocols](protocols.md), FR-PRO-018); a second open report by
   the same member is ignored, reporting again after a dismissal is allowed, and the event stays
   public; pending and hidden events cannot be reported.
2. **Given** an admin, **Then** reported events appear once in the queue with their reports, and
   dismissing clears them; organizers do not see reports.

### Story 5 -- Invite-only events (P3, issue #313)

1. **Given** an organizer marks an event invite-only, **Then** a key is issued and only the people
   who may edit it, those who opened its invitation link while signed in, and its registered
   riders see it -- in lists, the grid, the map, search and on its page, which says so right under its dates. The
   virtual ride it is held in is theirs alone too, and the box says so then (the maintainer, 2026-12-26).
2. **Given** the invitation link, **Then** a visitor not signed in -- a person, or a messenger
   previewing the pasted link -- sees the event's name, preview line and picture, unindexed, with a
   sign-in that comes back to the link (issue #351); signing in lets the reader in and drops the key
   from the address. An event awaiting review or taken down asks to sign in with no preview; a wrong
   key says nothing; a new link shuts the old one but keeps those already in.
3. **Given** an invite-only event, **Then** the sitemap, feeds, iCalendar, public API and landing
   pages never carry it, and its page asks not to be indexed; while it waits for review only
   admins review it. One exception: a rider's live stats stay readable by anybody, as a watch reads
   them (`GET /live-stats/{id}/{bib}`). An invite-only event keeps out whoever is not invited; it is
   not a secret one, and a race can be watched from the roadside (maintainer, 2026-10-31).

### Story 6 -- Put an event into one's own calendar (P3, issue #398)

1. **Given** a published event's page, **Then** "Add to calendar" beside "Share", drawn like it
   (the icon alone on a phone, a tap reaching 44px), leads to the event's own calendar file
   (`/<lang>/calendar/<id>/event.ics`, see [calendar](calendar.md)): one entry in the page's language
   that the reader's calendar offers to add once -- from the schedule's earliest row to its latest
   (Story 10), whole days without one. An event awaiting review or rejected has no button.

### Story 7 -- Top events (P3)

1. **Given** an admin or the owner on an event's form, **Then** a "Top event" box with a line on
   what it does marks the event; anybody else is not offered it, a forged one is ignored, and the
   author editing a top event leaves the mark as it was. A clone starts without it.
2. **Given** a top event, **Then** it goes first wherever events are listed: at the head of the
   list above a divider, first in its day on the calendar, first at its place on the map, first
   among the nearest events (see [calendar](calendar.md)).

### Story 8 -- Add or edit an event by talking (P2, issue #353)

1. **Given** an organizer or anyone above on the event's add page, or on the edit page of an event
   they manage, **Then** the event assistant's chat fills the form from what they tell it, and the
   form's own button saves it (see [event assistant](assistant.md)).

### Story 9 -- The route on the event's map (P2)

1. **Given** an event whose route file holds a track -- GPX, KML, KMZ, TCX, FIT, GeoJSON, or a ZIP
   of them, told by its bytes rather than its name --, **Then** the event's map draws every track in
   it (a GPX file without tracks: its routes) as a line in the skin's route colour, with the start
   marker above it and arrows along it, about 90 px apart on screen, for the way it runs. A line
   under the map says what the arrows show. The map opens on the whole track and the start; a city's
   point standing in for a venue without one is no start, so the map then opens on the track
   alone. Without a track the map opens on the start as before.
2. **Given** a route link and a route file, **Then** the page offers both, each when it is there:
   "Link to the track" opens the link in a new tab, "Download the track" saves the file. A route
   file that holds no track -- a PDF of the route, say -- keeps its "Route" button, which opens it. One named as
   a track that holds none, a broken export, is taken as well, and the form says under it the moment it is picked
   that no track was found (`note` in the upload's answer; the maintainer, 2026-12-24).
   The form asks for the route's file under its link as well, not instead -- the file is what the
   map draws -- while the other documents keep "or upload file" (maintainer, 2026-11-01).
3. **Given** a reader of the event, **Then** `GET /api/v1/competitions/{id}/track` gives the same
   line as a GeoJSON feature with the file's address (see [API](api.md)).

### Story 10 -- When it starts: the schedule (P1, issue #614)

1. **Given** the add or the edit form, **Then** right after the dates a "Schedule" section takes up
   to 20 rows: each a day -- asked only of an event over several days, its list following the dates
   as they are typed --, a time of day on the clock at the event's place, what happens then (up to 100
   characters, the Kazakh and the English folded under the Russian, an empty one showing the
   Russian) and where -- a venue of the site's already reviewed, found by its name, or a point typed
   or tapped on a map. A new schedule comes with one row ready, marked as the start and reading
   "Start" until written; the mark is one across the rows, the plus adds a row, and a row goes by its
   "x" and comes back by "Undo" as a material does. The ready row left empty is no schedule. The
   section's hint says the times are the place's, and that without the start's time the page, the
   ready text for a chat and the phone's calendar give none.
2. **Given** a row the form cannot keep -- a text without a time, a time it cannot read, a 21st row, a
   text over 100 characters, a venue and a point together, a day past the event's dates (for an event
   held in a ride still to be ridden, past the day after its rides' last), the dates shortened past a
   row's day among them --, **Then** the form comes back with the error at the row and the rest kept;
   no row is dropped.
3. **Given** an event with a schedule, **Then** its page shows it right under the dates -- under its results once the
   event is over --, as one list: each row's time at the place -- each day named above its first row when
   the event lasts several days or its rows fall on several --, its words, and its place linked to the
   site's map
   ([locations](locations.md)); the start marked, or reading "Start" when it has no words of its own.
   A start row that names no place gives the event's venue, or, at its city's "Other location", says
   that the start's place is not given. The zone's UTC offset is said once under the list, and where
   the reader's browser gives another, the start's time on their clock beside it -- every row's, for
   an event held in virtual rides.
4. **Given** an event without a start -- no schedule, no row marked, or every ride it is held in
   cancelled --, **Then** the moderators' queue and the approve button on its page mark it "No start
   time", and its page says the same, with a link to the form's schedule, to whoever may edit it until
   it is over -- the page its form opens when saved; nobody else sees it, and no setup hint names it.
5. **Given** a repeat opened as the full form, **Then** it starts with the event's own schedule rows,
   the start marked, a venue since hidden, deleted or awaiting review left out of its row; an event held
   in virtual rides is repeated on the virtual ride page, with a ride of its own (Story 1a), and the form
   its draft opens starts with the event's own rows too, their days counted from its ride's day -- a row
   before it has no day there.

### Story 11 -- An event held in virtual rides (P2, issue #614)

1. **Given** an event held in virtual rides -- the ride or race its page opens and every race
   gathered for it ([site shell](site-shell.md)) --, **Then** their starts are rows of its schedule,
   read from the rides on every use and stored nowhere else: each ride not cancelled gives its start,
   a group race whose categories start apart each category's, a time trial its first start and its
   last rider's; each row links to its ride on the virtual ride page, and its description names no
   start of its own. The event's own rows stand beside them, none of them the start; its forms show
   the rides' rows fixed -- another start comes only with another ride gathered on the virtual ride
   page.
2. **Given** a ride gathered for it or cancelled, its draft saved, its place, its own rows or its
   race's categories changed or a ride saved in the admin, **Then** its days become its rides' -- from
   the earliest start's day to the latest start's at its place (a time trial's last rider's start adds
   none), reaching its own rows' days, which keep their dates as the first day moves --, written by one
   function (`Competition.follow_rides`) and shown fixed in its forms. While a ride is still to be
   ridden, its own rows may stand to the day after its rides' last (a finish after midnight), no
   further. While every ride is cancelled and none is gathered in its place, its days stay, the row of
   the one its page opens is marked cancelled and the event has no start.
3. **Given** a link to it in a chat, **Then** the line under the link is its title and its start's
   day and time at its place -- the day alone while every ride is cancelled --, built when shown and
   kept nowhere; the picture the site drew for it is drawn again whenever that start moves, from the
   lines it was drawn with (`picture_lines`), and one its organizer put in its place stays as it is.
   Its forms show the line and the picture fixed; a patch through the API may send its days and line
   only as they are ([API](api.md)).

### Edge Cases

- An event is soft-deleted; a deleted comment is erased.
- An event's time zone is worked out from its place on every use (`Competition.timezone`,
  `locations.models.timezone_of`): the venue's coordinates, else the nearest place above it that has
  them, else UTC. Nothing about it is stored, so moving an event moves its zone.
- A schedule's times are the clock at the event's place, read in its zone as above -- UTC, said so on
  the page, without a point up its chain: a time the clocks skip that day is read with the offset
  before the jump, one they pass twice as the first. Moved to another zone, an event keeps its own
  rows' times, their moments moving with it; its rides' starts keep their moments.
- Registration closes at its deadline or, without one, at the end of the event's last day, whatever
  its schedule says; the overall and per-category limits close it too (see [registrations](registrations.md)).
- A preview image is normalised: an enormous one is scaled down keeping its shape, a tiny one or a
  non-image refused, camera metadata stripped, transparency kept as PNG, photos stored as JPEG.
- The event page lists registration, documents, protocols and materials before the description;
  uploaded documents follow the same order and a URL takes precedence over a file -- but for the
  route, whose link and file are both offered (Story 9).
- A route file is read once, on the first visit after it arrives, and its line kept beside the event
  (`CompetitionTrack`, keyed by the file's name and the reader's version), so the next visit reads
  no file and a better reader reads it again. The line is thinned to within 5 m, and further until
  at most 4,000 points remain; past about a second's work every n-th point is kept instead. A file
  over 10 MB (kept for its readers, the event takes up to 100), one that declares XML entities, or one
  that breaks its reader draws nothing, and a
  file missing from the disk is tried again on the next visit.
- Map links on the event page -- the services the deployment offers, in its order (see
  [locations](locations.md), Configuration) -- appear only for a venue with its own point, in one
  menu behind a "Link to the start point" button, however many there are (#335); each answers a tap
  across 44 px and opens in a new tab.
- On a phone an event's title shares its row with the page's buttons (share, add to calendar,
  favourite); a word too long for the room they leave breaks, rather than pushing the page sideways.
- A repeat's day: last week's ride goes to the coming weekday, a ride already published for the coming weekday
  to the one after, an original from last week on today's weekday to today -- all at the event's place. The
  original edited or deleted afterwards leaves the copy as it was; a deleted original's author is told of no
  copy of it.

## Functional Requirements

- **FR-EVT-001**: Statuses: pending approval, approved, rejected; approving twice or approving a
  rejected event is refused; resubmitting works only from rejected.
- **FR-EVT-002**: Who may: submit -- participant and up; publish directly, moderate, enable
  registration, make invite-only, use the event assistant on the events they manage -- organizer
  and up. A *manager* of an event is an admin or above, or its author while an organizer. Hide and
  unhide, delete comments, see the invitation link and replace it -- managers;
  edit (materials and the schedule included), delete, resubmit, see and manage the upload token --
  managers and the author whatever their role, but delete an event that is over -- admins and up
  (`roles.DELETE_PAST_EVENTS`); dismiss reports, mark a top event -- admins and up. Repeat an
  event -- whoever may edit it, and from participant up (`roles.REPEAT_EVENTS`) a public event others may
  repeat (FR-EVT-002b).
- **FR-EVT-002c**: What a participant changes in the title, days, place or links of their published event waits for
  a moderator (the maintainer, 2026-12-24: "until the approval the old version is shown, after it the new one";
  `calendar_app/changes.py`, `CompetitionChange`). Until it is approved everyone reads the event as it was; the rest
  of the same edit -- the descriptions, files, materials, schedule, kinds -- is seen at once, and so is every edit by
  an organizer or above and of an event not published yet; a schedule edited while the days wait waits with them, for
  its rows are counted from the first day. The event's page tells its author and its moderators what
  changes, "was" beside "becomes"; the moderation page has a card for it under the new events and the banner counts
  it -- of an event an administrator hid, for administrators alone. Approving writes the change into the event by the
  rules of an event's approval (a place still under review above
  its venue is an administrator's; a venue proposed with the change is approved with it) and of an edit (an event that
  is over is made one ahead again by an administrator alone); a place gone meanwhile, days that no longer go with the
  event's, or a change sent anew since the moderator's page was opened -- its buttons name the change they show --
  approve nothing. Rejecting asks for a reason, which the author reads on the event's page
  and in their list; the event stays. An event has one change at most: the author's form and patches go on from the
  one that waits -- from the event's own place when the one asked for was refused meanwhile --, and an edit that asks
  for the event as it is takes it back. An author who may publish events by then edits the event itself. Gathering a
  virtual ride for the event settles the days that wait (`changes.settle_days`): the event stands, with its schedule
  or the one that waited with them, on the first of these to hold the ride's day -- those asked for, its own, the
  ride's --, and the rest of the change waits on.
- **FR-EVT-002b**: Repeating (issue #613; the maintainer, 2026-12-07): `calendar_app/repeat.py` holds every rule,
  for the card, the full form, a virtual ride's draft and `POST /api/v1/competitions/{id}/repeat`. Others may
  repeat a public event unless its author ticked "Forbid others to repeat" on its form (`repeat_forbidden`, for
  whoever fills the form in, unticked by default) or forbade it for all their events in the profile
  (`User.forbid_repeats`, read live), and unless it names an original. A copy of someone else's event -- one
  the member may not edit -- names it in `repeated_from` (its maker's repeats of the copy name the same one),
  waits for review whoever makes it, and counts against a participant's `REPEATS_PARTICIPANT_DAILY` (3) in any
  24 hours, an organizer not counted (`roles.REPEATS_UNCAPPED`); the history's "added" steps count them. A
  repeat onto a day on which the member has an event with the same titles at the same place and start time (none
  for an event without one) is refused; the
  member's row is locked first, so two taps make one copy. The form shows a line in place of the box on a copy
  of someone else's event and while the author's profile forbids repeats, and a save leaves the box as it was.
- **FR-EVT-002d**: An event saved by its form on a day its author has another event starting on says so on its page,
  the newest of them linked, with the advice to check it and to delete one if it is a double -- "Back" and "Save"
  again made a second (the maintainer, 2026-12-24); nothing is refused, and an event made from a virtual ride, which
  has one at most, says nothing. Deleting a comment asks first, on an event, an
  article and a news item alike.
- **FR-EVT-003**: Deleting is soft (`is_deleted`); a deleted event is seen by nobody. Its files leave the media
  disk at once -- documents, route, poster, materials, protocols and their versions, save one another event still
  names (FR-EVT-003b) -- and the row keeps no name of them: the row stays as the import agents' key, the files
  with it would be kept for nobody (the maintainer, 2026-12-02; `calendar_app/files.py`, the page's button and
  `DELETE /api/v1/competitions/{id}` alike). Once it is over -- its last day gone at its place
  (`Competition.is_over`) -- only an admin deletes it: its riders' protocols, results and photos stay theirs; its
  author is offered no Delete, on its page told who deletes it, and refused by the site and the API (403;
  specs/716-invite-only-virtual-rides, FR-015) -- nor may an edit below an admin move it ahead again, its days or
  its place. Its virtual rides and races are cancelled with it: a ride and its
  event are one pair, and cancelling an event's last ride still on deletes the event in turn, asked first -- a ride
  removed for good, with its host's account or in the admin, deletes none --; the event's page and the cabinet say
  so before a delete. Its page's "Go to the virtual ride" (`virtual_ride_url`) opens the ride its
  page was made from, set once, else -- that one cancelled, or a race it does not hold -- the first race it holds still
  on (`calendar_app.schedule.page_ride`).
- **FR-EVT-003b**: A repeat keeps its original's files rather than writing them again (issue #613; the
  maintainer's review, 2026-12-07): the copy's fields name the original's stored files, read under the original's
  row lock, so one stored file may be named by several events. A file one of them lets go -- replaced, removed,
  or the event deleted -- leaves the disk only when, once that save is committed, no event's field names it any
  more (`files.still_named`). A copy adds no bytes, so it counts against neither a participant's caps nor the
  disk's room; a kept file missing from the disk is not kept, and the card names it.
- **FR-EVT-003a**: An event file the form replaces with another leaves the disk once the save is committed; a
  save that fails keeps it. An event added by a participant keeps at most `EVENT_FILES_PARTICIPANT_MAX_MB` (300)
  of files together, its own and its materials', counted as the save would leave them (a file replaced or a
  material removed in the same save makes room), and only a save that adds bytes is refused -- an event already
  past it still takes its author's corrections and a smaller file. A participant also uploads at most
  `EVENT_FILES_PARTICIPANT_DAILY_MB` (300, its own setting, equal to the event's cap for now) through the event
  forms in any 24 hours, replaced files included; a refused save is not counted, and a file uploaded as it is
  picked counts when it is picked, once (`calendar_app.EventUpload`, kept two days). The refusals speak to the participant ("You can keep...", "You can upload...") and the day's
  says when these files would fit (as the oldest uploads stop counting, "in 3 h 20 min"). Above the documents a
  participant sees what the event may still keep and what may be uploaded now, said again as files are picked,
  uploaded and removed -- with their material's unsaved row, too -- and as a form sent back shows them again
  (2026-12-27), and the page checks both caps
  before sending, counted as the server counts them (`calendar_app/_files_room.html`, `_files_together.html`;
  the maintainer, 2026-12-02). An organizer's and above have neither cap
  (`roles.EVENT_FILES_UNCAPPED`, the maintainer, 2026-12-02).
- **FR-EVT-004**: Who sees a published event: everybody, unless it is hidden (managers and its author,
  told that an administrator hid it, on its page, admins in listings) or invite-only (managers, invitees,
  registered riders whose entry is not rejected, and the mentor of a person with such an entry: the
  member who added them without an account -- who may have taken the person over from the one who
  entered them --, or the one who manages their account; the maintainer, 2026-12-24).
- **FR-EVT-005**: Rich descriptions are sanitised on save and in the admin; translations do not leak
  across locales on save.
- **FR-EVT-006**: Redirects after moderation follow only a safe `next`, never downgrading https.
- **FR-EVT-007**: Every save that moves an event to another status adds a step to its history --
  the new and the previous status, who (the signed-in user or the API token's owner; the author for
  the event being added; the reviewer for an approval or a rejection) and when, and a rejection's
  reason -- whatever door it took: the moderation page, the author's resubmission, the status field
  of the Wagtail admin, the API. An approval or a rejection also records its reviewer and time on
  the event, unless the save already named them; a save that keeps the status records nothing. The
  steps of the events added before the history was kept come from the audit log's creation entry,
  the rejection history and the last approval; their resubmissions are unknown. Only admins and
  owners see it: at the foot of the event's page, and as `moderation_history` in the API's event
  detail, with `approved_by_id` and `approved_at` when the event is approved; null for everyone
  else.

## Key Entities

- **Competition** (event): titles and descriptions per locale, dates, status and rejection history,
  author, location, event types, disciplines, document links/files, preview image and preview text
  per locale, the lines of a picture the site drew from a virtual ride (`picture_lines`), registration
  settings, upload token, hidden / deleted / invite-only / top flags and invite key; whether others may
  repeat it (`repeat_forbidden`), the other member's event its content was first copied from
  (`repeated_from`) and whether that event's author has answered the notice of it (`repeat_noticed`).
- **CompetitionScheduleItem** (a schedule row): its event, its day within it (1 for the first), a
  time of day at the event's place, a text per locale (up to 100 characters), whether it is the start
  -- one row per event at most -- and a venue or a point, never both; ordered by day and time. The
  starts of an event's virtual rides are rows read from the rides, not stored.
- **CompetitionInvite**: a member let in by the invitation link.
- **CompetitionComment**, **CompetitionReport** (open or dismissed), **CompetitionMaterial**
  (ordered named link).
- **CompetitionTrack**: the line the route file draws, kept with the name of the file it was read
  from; empty for a file that holds no track.

## Local assumptions

Where the code still assumes a place, a brand or a sport (constitution, principle VI):

- **Accepted** (maintainer, 2026-10-21: the three languages are deliberate and a fourth is not planned -- it would mean translating every event and article, beside which naming the three in code costs nothing). Russian is the base language of an event: its Russian title is required, the Kazakh and English
  ones optional (`calendar_app/forms.py`).
- **Accepted** (maintainer, 2026-10-21: the brand in code does not matter). An event page's meta description ends with the brand written in code ("Details, start point and
  results on the Universal Bicycle Team calendar.", `calendar_app/models.py`).

## API gaps

- Approving and rejecting an event, or a change of a published one (FR-EVT-002c): organizers and up moderate on
  the site; the API only resubmits a rejected event.
- Proposing an event as a participant, which waits for review on the site: `POST /competitions/` takes an organizer
  (403). Hiding and unhiding one's own as an organizer, a button of its page on the site: `is_hidden` is an admin's
  in `PATCH /competitions/{id}` (403).
- Registration on the site and invite-only events: enabling registration, its mode, options and
  categories; making an event invite-only and issuing a new invitation link.
- Materials (named links or files), uploaded documents (announcement, regulations, route, results) and the
  link-preview image: the API takes the five links only. `POST /uploads/` keeps a file for the site's form, but
  `PATCH /competitions/{id}` does not yet take an upload's id.
- The upload token: the API shows it to the event's author and admins, but cannot regenerate or
  delete it.
- Commenting on an event, a manager's deleting a comment under it, reporting it as inaccurate, and accepting an
  invitation.
- **Exception**: repeating an event tied to a virtual ride or race (Story 1a, 6). The virtual ride page makes the new
  ride or race, its room, words and picture, which the site does not write a second time (the maintainer,
  2026-12-07); `POST /competitions/{id}/repeat` answers 409 with that page's address (`virtual_ride_url`).

## Open Questions

- None known.
