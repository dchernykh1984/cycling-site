# Site Specification: The API

**Status**: Baseline -- describes the site as it works today
**Verified against**: `main` on 2026-10-21; `/managing/` (issue #315) against branch `315-managing-registrations` on 2026-10-28; `/virtual-members/` and `/registrations/` (issue #438) against branch `438-virtual-members` on 2026-11-05; `/virtual-ride/settings` and the ride's invitation against branch `virtual-ride-tweaks` on 2026-11-24; `/cabinet/` (the cabinet's folds) against branch feat/cabinet-sections-fold on 2026-12-07; repeating an event (issue #613) against branch 613-quick-repeat on 2026-12-08
**Code**: `api/` (`router.py`, `auth.py` -- the token, and `member_auth`: a confirmed member's session or
token; a session call naming another member in `X-Page-Member` -- the trainer page names the member it rides as --
is refused as unsigned, 401, the session another's by then, issue #730, `tests/test_page_member.py` --,
`schemas.py`), `api/endpoints/`; django-ninja, served at `/api/v1/`
**Tests**: `api/tests.py`, `registrations/tests.py` (participants), `protocols/tests.py`,
`tests/test_gallery_api.py`, `tests/test_input_length_limits.py`, `tests/test_virtual_ride_api.py`,
`tests/test_event_schedule_api.py`, `tests/test_virtual_event.py`,
`tests/test_virtual_ride_sample_time.py`, `tests/test_virtual_ride_app_tokens.py`, `tests/test_virtual_ride_protocol.py`,
`tests/test_managing_api.py`, `assistant/tests/test_api.py`, `tests/test_home_cards.py`,
`tests/test_route_track_api.py`, `tests/test_stats.py`, `tests/test_virtual_members.py`,
`tests/test_registrations_api.py`, `tests/test_api_version.py`, `tests/test_api_described.py`, `tests/test_upload_on_pick.py`,
`tests/test_news_hero_cleanup.py` (a news item's cover), `tests/test_cabinet_sections.py` (the cabinet's folds),
`tests/test_quick_repeat.py` (repeating an event), `tests/e2e/test_api_to_front.py`,
`tests/test_tracking_settings_api.py`, `tests/test_tracking_keys_api.py`,
`tests/test_account_deletion.py` (deleting one's own account)
**Related**: [events](events.md), [locations](locations.md), [news and knowledge](news-and-knowledge.md),
[protocols](protocols.md), [registrations](registrations.md), [events agents](events-agents.md),
[gallery](gallery.md), [tracking](tracking.md) (timing by tracks: `/competitions/{id}/tracking/`,
`/tracking/keys`, `/tracker/`)

## Overview

One API, two kinds of client. Members' tools -- the events agents first among them -- read and
write content with the member's personal token. The timing tools used at a race -- the start-list
maker, the chronometer, the finish-protocol generator -- exchange start lists, timings, live stats
and protocols with the event's upload token. The API has no language prefix.

## User Scenarios

### Story 1 -- A member's tool manages content (P1)

1. **Given** a `Authorization: Bearer <api token>` header, **Then** the request acts as that active
   member; reads also work without a token, as a visitor.
2. **Given** an organizer creates an event through the API, **Then** it waits for review; an admin's
   is created approved -- unless its geography is still pending. The event's author or an admin may
   update it, resubmit it after rejection and soft-delete it (its files leave the disk at once, as on the
   site: [events](events.md) FR-EVT-003); a participant author's patch of the title, days, place or links of a
   published event waits for a moderator as on the site (FR-EVT-002c): the event is answered as it stays, and `change`
   -- in the event's detail, for whoever may edit or review it, null for everyone else -- holds what waits: the names
   in `fields`, their values as a patch takes them, when it was sent, and a rejection's time and reason; the next
   patch goes on from it. Only an admin may hide or unhide it,
   or mark it a top event (`is_top`, read by everybody; a 403 for anybody else);
   descriptions are sanitised and size-limited. An event's link preview text is read and written
   per language like its title (up to 200 characters each; a PATCH carrying one language clears
   the others). Reads preserve empty languages, so writing a response back keeps the chat's
   date-and-place fallback in those languages (issue #318).
   Every event read carries its schedule (`schedule`, issue #614) as its page shows it -- each row's
   `day` (1 for the first), `time` (`HH:MM` on the clock at the event's place), `text` per language
   (up to 100 characters each), `start`, its place (`location_id`, a venue, or `point`, `{lat, lng}`)
   and `source`: `event` for the event's own, `virtual_ride` for a start of a ride it is held in, only
   read, with its `ride_id`, its `category_id` where a race's categories start apart, `last_start` for
   a time trial's last rider and `cancelled` -- and `start_at`, only read: the moment it starts with
   its place's offset, or null. A create or a patch takes the event's own rows, 20 at most, passing
   over those marked `virtual_ride`; a patch without `schedule` leaves them, `[]` clears them and null
   is a 422. A wrong row -- a second start, a day past the event's last (for an event held in a ride
   still to be ridden, past the day after its rides' last), a start in an event held in virtual rides,
   a venue and a point together, a venue the caller may not choose -- is a 422 naming the row and the
   field (`schedule[1].day`), and so are dates a patch shortens past a row's day. An event
   held in virtual rides takes its days and the line under its link from its rides: a patch may send
   them as they are, any other value is a 422 naming the field, and its `preview_text` reads the built
   line ([events](events.md), Story 11). `GET /competitions/{id}/ics` reads the
   event's calendar file, the one its page offers, in the language asked for (`lang`, the site's
   default otherwise; another answers 422), to whoever may read the event (issue #398).
   `GET /competitions/{id}/fpg-config` reads the event's FinishProtocolGenerator config, the one its page offers
   beside the token, in the language asked for (`lang`): to an organizer or above who sees the token (403 for
   others, 401 signed out), 404 for an event without a token, or with neither registration here nor a virtual race.
   `GET /competitions/{id}/track` reads the track the event's route file draws on its map, as a
   GeoJSON feature (a MultiLineString, longitude first) with the file's address, to whoever may
   read the event; an event whose route file draws nothing, or that has none, answers 404.
   `POST /uploads/` (multipart `file`, `language`) keeps one file a member picks on an event's form, unseen,
   until a save of the form names it (`<field>__upload`) or for 24 hours: 201 with its id, name and size; 422
   with the reason in the language asked for when its kind, its size (`EVENT_FILE_MAX_MB`) or a participant's
   day refuses it; 507 when the disk has no room. `DELETE /uploads/{id}` takes one's own back; another's
   answers 404 (the maintainer, 2026-12-02).
   `POST /competitions/{id}/repeat` repeats an event as the caller's own (issue #613), by the site's rules, kept
   once in `calendar_app/repeat.py` ([events](events.md) FR-EVT-002b): a member from participant up, the copy waiting
   for review as on the site -- a participant's, and anyone's copy of someone else's event -- or published as an
   organizer's own; its body's `date_start`, `date_end` and `start_time` optional (the next day of the original's
   weekday, its length kept, the original's start time on the clock at its place); the copy takes its own schedule
   rows, the start moved to `start_time`. 201 with the copy's detail and `missing_files`, the fields whose file the original no longer had on
   the disk; 404 for an event the caller may not read; 403 for one they read but may
   not repeat -- its author's box or setting, or a copy of another member's event; 409 for a day on which they have
   the event already (`existing_id` names it), a place that can take no event, or an event tied to a virtual ride
   (`virtual_ride_url` names the page it is repeated on, nothing made); 422 for an end before the start, an end that
   leaves one of the event's schedule rows past the copy's last day (its day named), a day more
   than five years from today, ahead or back, or a participant's day of copies, saying when the next is possible. An event reads and writes its author's box
   (`repeat_forbidden`) with its other fields, and reads the event a copy was made from (`repeated_from_id`), whose
   copies `repeated_from_ids` lists. A PATCH's null for a field that cannot be empty -- a text (an empty language
   clears that one), the box, the first day, a link (an empty one clears it), a mark -- is a 422 naming it, and so
   is one for a place's name or mark and for an article's text, category or mark.
3. **Given** locations, **Then** the tree can be read; an organizer may get or create a city's
   catch-all venue, and a region's -- the one of its hidden catch-all city, a 404 where the region
   has none; a venue is created approved by an organizer and proposed by a participant;
   regions and cities are proposed by an organizer and approved at once from an admin, countries
   created by admins only;
   updating and deleting is admin and up.
4. **Given** news, **Then** admins create, update and soft-delete articles, and set or remove an article's
   cover (`POST` and `DELETE /news/{id}/hero-image`, the picture as multipart `image`, with the site form's
   checks: a picture, room on the disk; reads give its address as `hero_image_url`); **given** the knowledge
   base, members manage their own drafts and admins publish articles (a news item carries every
   language, a knowledge article its one).
5. **Given** disciplines and event types, **Then** they can be listed with their names per language;
   so can the organizers the calendar filters by (`GET /competitions/organizers`, issue #336), whose
   ids narrow the event list (`organizer_ids`).
6. **Given** the gallery, **Then** anybody reads the albums and photos they could see on the site,
   and admins and the owner create, change and delete albums, upload photos and caption them, by the
   pages' own rules ([gallery](gallery.md), issue #365).
7. **Given** the virtual ride, **Then** a confirmed member (session or token) saves finished rides,
   lists their own -- newest first, 1 to 100 a call (422 beyond), `offset` reading the whole history call after
   call, a ride saved or deleted between two calls moving the rest by one; `q` finds them by their route's name in
   any of its languages and either script, as the cabinet's page does, and `demo=false` leaves out the demo ones --
   and deletes them, reads their records, gathers, joins, leaves and cancels group races,
   opens one group race by its id as a shared link names it (a cancelled one answers 404: it is nobody's), reads a race's
   results, and reports their live position to get the riders beside them ([site shell](site-shell.md)).
   A group race starts `start_in_s` from now (20 s to 1 h) or `start_at`, a moment with its time zone up to a
   year ahead (422 otherwise); one host's races start an hour apart at least, ten waiting at most (409). It is a
   `kind`: a `race`, a `ride` together or a workout together, `plan` -- everyone at once, never a time trial nor held
   by an event (422; `tests/test_group_workouts.py`); `GET /groups`, `GET /groups/{id}` and `/presence` give a workout
   together only to a call naming `protocol` 2 or more, as the page does (`?protocol=`): an app before it would take one
   for a race. A workout together may set one workout for all (`workout_id`, one of its maker's own workouts, or
   `ready_id`, a ready one; 422 for another kind, 404 for a workout not theirs), copied as it is then: each member
   gets it as `workout` in their own watts (`needs_ftp` without an FTP, `in_watts` for a step in watts), and one with
   no FTP types theirs at `POST /virtual-ride/training/ftp` (`ftp_w`, 30 to 1000; kept as accepted, `source` "typed";
   409 for one with an FTP kept; specs/723-group-workouts). The `workout` names what it was copied from (`workout_id`
   or `ready_id`), for a page repeating the group; a member's ride saved in it is that workout ridden, whatever the page
   sends: linked to the ready one, the maker's own for the maker alone, and an FTP test's rule, as copied, proposing
   every rider's FTP. Its host,
   or an admin, changes its wind until the start (`PATCH /groups/{id}` with `wind_ms`, at most 30, and
   `wind_from_deg`: 403 for anyone else, 409 once started, 422 beyond), and a rider on its line before the start
   gets the race back from `/presence` -- its wind, their own start. A time trial without an event starts its riders
   in the order they joined; one under way keeps it (409 on leaving, but for leaving it for good). A rider seen on a
   race's road past their own start who leaves it before its line (`POST /groups/{id}/leave`) has left it for good:
   the membership stays, marked left -- did not finish in its protocol, the bib and the crossings made till then
   kept, none after taken, out of its results and `/presence` at once --, the group says so to them (`left`, and
   beforehand `abandons`: leaving now would be that), joining again answers 409, a second leave changes nothing, and
   a ride they save takes the race's wind and start but no place in it; a host who left still hosts it, and one who
   leaves hands it to a rider still in it. One past its line, or with a ride of it saved, leaves as before, but a
   race with protocols keeps them on its start list (409) (`tests/test_leaving_a_race.py`). `GET /groups` and
   `/presence` list a ride or
   race, and `POST /groups/{id}/join` takes a rider into it, after its start too, until none of its riders has ridden
   it for two hours and never after the day after its start, as its Discord room lasts (409 then); `/presence` gives
   each rider only the riders they see (site shell), and names for everyone on the page the group they ride in
   (`group_id`, `group_kind`, `group_mode`; null riding without one), leaving out the riders of a ride or race not
   shown to the asking member. Each rider beside the member says whether the member may watch them through their eyes
   (`watchable`): an admin and up anyone they see; anyone else the riders of a ride or race they host or that an event
   of theirs holds; a grey one never; through the desktop app's token a participant's powers
   (`tests/test_virtual_ride_watch.py`, specs/715-watching-riders). A ride or race has one event at most -- the one it is raced for, else the one whose
   page opens it -- and is closed when that event is invite-only or hidden: only its host, its riders and the people
   the event is open to find it in `/groups` and `/presence`, and anyone else gets 404 for its link, joining, its line, leaving,
   cancelling, its wind and its results (`tests/test_closed_virtual_rides.py`, specs/716-invite-only-virtual-rides).
   A ride or race and its event are one pair (`tests/test_ride_and_its_event.py`): `POST /groups/{id}/cancel` is its
   host's before its start (409 once it has started); the last ride still on of an event deletes the event with it,
   answering 428 that names the event until `?delete_event=true` says yes (403 for one who may not delete the event);
   from then on the ride answers 404 to everyone, its host too; `DELETE /competitions/{id}` cancels the event's rides,
   and answers 403 below an admin once the event is over, as `PATCH /competitions/{id}` does to a change that
   would make such an event ahead again (`tests/test_deleting_events_over.py`). A ride or race
   whose host's account was deleted, no event's author taking it on, names its `host` as user 0 with no name. A member's place riding a ride or race is
   kept with their membership: a group's `resume_m` is where the asking member comes back to it after their page went
   off -- null when they never rode it, saved a ride of it, left it for good, or it closed --, `resume_finished_s` their time at its line
   when they had passed it (the `finished_s` their page sent, kept for the cool-down before they save), and `/presence`
   lists its members whose page went off on its road (`away`: stood at their last `distance_m`, speed and power 0,
   `finished_s` their time at the line). A ride or race an event's page opens stays its
   host's when they leave it. `/me` names to a guest the page their signing in ends on where it opens on a tab of its own,
   beside their ride (`signed_in_url`), and to a member how the site names them to themselves (`signed_in_as`: their name,
   else their address) and the event form's draft address (`event_draft_url`), where the page's
   calendar box sends a ride's or race's event, and whether the member may tie a race to an event (`organizes`)
   and gather one with a Discord room (`discord_rooms`: the site has a bot and the member is an organizer or up), and
   whether the profile says a woman (`female`) or a man (`male`; neither, the page offers both figures), as the riders
   beside the member in `/presence` and a race's results say of each, and the team the profile names (`team`, written on
   the back of a bot's kit) with where the profile is edited (`profile_edit_url`). `/presence` takes the rider's W/kg
   (`w_per_kg`, never the weight), heart rate (`heart_rate_bpm`) and distance ridden from its own start (`ridden_m`)
   for the riders table (specs/714-board-fields) and gives each rider's to the asking member as
   `trainer.live.figures_for` decides: the W/kg and the distance to everyone, the heart rate only to a rider of the same
   event. It takes what the rider's HUD shows beyond these too (`watch`: the ride's time and climbing, the pulse's zone
   and its strap, the gear ridden, the lock as its plate shows it, the ride's average power and a workout's step with
   the dozen steps its list shows; dropped, the rest kept, where out of the site's bounds) and gives it (`watch`) to a
   member who may watch the rider and names them as the one they watch (`watching`) alone, the zone and the strap only
   where the pulse goes (specs/715-watching-riders). `/presence` takes the kit the rider
   wears (`kit`, the page's id, `^[a-z]{0,16}$`), the colours chosen for the bike, the helmet, the glasses
   and the gloves (`bike_colour`, `helmet_colour`, `glasses_colour`, `gloves_colour`, the page's ids too; empty, the
   kit's, the glasses and the gloves dark) and, for
   a profile naming neither, the figure chosen (`figure_female`), and gives each rider beside with their `kit`, those
   colours and `female` -- the profile's word, else that choice -- and their profile's `team`, never a page's.
   A ride or race gathered with `discord_room` (403 for anyone below an organizer) gets a voice room on the club's
   Discord server: every card names its invitation (`discord_invite_url`), and the gathering's answer says why one
   asked for is not there (`discord_note`); a race of an invite-only event gets its room as any other, its link only
   on the cards of the people the event is open to; the room itself is open to everyone on the club's server, as an
   invite-only event's `discord_room_url` tells its organizer. `POST /discord-rooms/close-due`, open to anyone and changing nothing
   before its time, closes the rooms of the races that are over or cancelled -- the nightly cron's call.
   A group race may be a race with protocols for an event (specs/495-virtual-race): `GET /events` lists the
   asking member's own events to come that a race may be made for (any for an admin); a race made with
   `competition_id` (403 for anyone else's event, or one that is not public) carries `mode` (`group` or `itt`),
   `group_gap_s` (0 when its categories ride apart, `draft_between_groups` false), `itt_interval_s`,
   `draft_between_groups` and `show_ghosts` (a time trial's riders see the others as ghosts), names its `event` (its title in ru, kk and
   en), whether the asking member is registered for it, where to register and where its registered riders are
   listed (`registered`, `register_url`, `participants_url`), and, for a member riding it, `me` -- their bib,
   category, laps and own start; made through the API, it becomes the race its event's page opens when it opens
   none yet (`virtual_ride_url` on the event; the event's detail names the race's Discord room, `discord_room_url`). Joining one needs a registration for the event that is not rejected
   (403 with the event's link) and a free bib in the category's range (409); a race whose event the member may not
   open is no business of theirs -- not listed, 404 by its id and on joining. `/presence` takes the rider's drag area (`cda`, kept to a hundredth, the default for an app older than protocol 3: finer, beside the height, it told the weight), their height (`height_cm`, 70 to 220, 178 unsaid), the moment the page
   read what it sends (`at_ms`, Unix milliseconds by the site's clock as the page reckons it from `server_now`; said more than 5 s before
   it came, or after, the moment it came) and up to 50 `crossings` (a point, its moment
   `at_ms` in Unix milliseconds, `last` for the finish), each written once into the event's timing streams while the event has its
   upload token, and gives each rider beside them with their bib, category, drag area and height, and how long
   before `server_now` their page read their state (`age_s`, `tests/test_virtual_ride_sample_time.py`); a race's results name
   each finisher's category, places counted within it (`tests/test_virtual_race.py`); a ride in demo mode is not among
   them and takes no place, the field still counting every member who joined.
   A ride and a group race carry the wind they were ridden in (`wind_ms`, `wind_from_deg`; 0: none; a ride of a
   group race takes the race's, whatever the page sends): a ride with wind counts for power and, in a wind of up to
   10 m/s, for its time on the route, but sets no top speed. Each also carries where it started along its route (`start_m`, metres past the route's own
   start line, 0 to 1,000,000; 0: there; a group race's every rider starts at its host's, and a ride of it takes the
   race's whatever the page sends): a ride from further on counts for power and top speed, and for its route's time only
   by a whole lap it rode from the route's own line on (`tests/test_virtual_ride_kinds.py`); and where it finished when not at
   the route's own finish (`finish_m`, metres past the start line; null: there), such a ride setting a time on its
   route only by a whole lap it rode before that finish. A ride says its time on its route (`route_time_s`, seconds; null: none): the best of the route's
   whole laps the ride rode, each from the route's own start line -- a race's own time when it is one lap from the
   line, else its fastest lap, wherever the ride itself began --, kept when the time fits in the ride, a race's -- no ride together's -- whatever
   its length (a lap of its cool-down counts as any ridden, and the race's own time may be shorter); a ride that
   sends null has none -- no whole lap, or demo mode in its lap --, and one that leaves the field out (a page from
   before it was sent, a ride another browser began) has its own time as a whole race from the line, else none. A route's best is the least of these ridden in a wind of up to 10 m/s, and
   its attempts the whole laps ridden on it, not the rides (the maintainer, 2026-12-14: two laps in a ride and three
   in another are five): a ride says how many it rode (`route_laps`; 0 or left out: not told, and a ride with a time
   counts for one), kept with its time -- no more than fit in the ride at that time, a race's
   cool-down apart -- and given back in `GET /rides` (`GET /records`, `tests/test_virtual_ride_kinds.py`). A race's
   cool-down, ridden on after its line, is read off its track as it is saved and given beside its result: `cooldown_s`,
   `cooldown_m` and `cooldown_climb_m`, 0 for any other ride and one with no track; `GET /records` counts them in its
   totals (`tests/test_virtual_ride_cooldown.py`). A ride or race together carries its host's finish (`finish_m`; a ride of it takes the race's whatever
   the page sends) and checkpoints (`controls`, at most ten, metres past the start line each, kept in their order once
   each), given with it in `GET /groups`, the join and the lobby (`tests/test_virtual_ride_route_points.py`). A saved ride of a group names
   what the group was -- `group_kind` (`ride`: a ride together, `plan`: a workout together, `race`), `group_mode`
   (`group`, `itt`) and the race's `event_id`, all null for a ride without one -- since a page saves a ride or a race
   together as a race, and a workout together as its rider's workout (`tests/test_virtual_ride_kinds.py`).
   A saved ride may carry its track, and with it the rider's RR intervals (`rr`, 220 to 2500 ms each, 422
   otherwise), which its file carries; every ride's file is a FIT activity (the maintainer, 2026-12-29: one format for
   all; one without RR intervals or gears was a TCX till then); a track's points may each carry the gear after their
   nine values -- `[front_gear, front_teeth, rear_gear, rear_teeth]`, whole, 0 for what is unknown, at most 7 and 31
   gears and 254 teeth, every point of the track with it or none, 422 otherwise --, each shift a gear change in the
   file, a track whose gears are all 0 with none (`tests/test_virtual_ride_gears.py`); a ride whose track file the
   site cannot write is not saved, 503 with why in the page's language (`X-Page-Language`); a track point's `t_s` is the real time from the
   ride's start, its pauses in -- up to a week, a ride paused overnight saved the next day --, and its last point the
   moment it was saved, so a file ends at the save and places each point when it was ridden; with Strava connected, a ride that is not in demo
   mode goes to Strava as a Virtual Ride when it is saved; the member downloads that file of their own ride
   (`GET /rides/{id}/file`: the FIT, as an attachment kept by no cache; 404 for another
   member's ride, for one in demo mode and for one without a track; a ride in `GET /rides` and in the answer to saving it
   says whether it has one, `has_file`; `tests/test_virtual_ride_file.py`), and the member can send one again, read how its upload
   went (`/rides/{id}/strava`) -- `queued`, with `resume_at`, for a ride waiting for Strava (its limits past half,
   or saved before it was connected), which the site sends itself; `/services` says how many rides wait for each
   service and `POST /services/{service}/resend` sends them again ([accounts](accounts.md), story 6) -- and
   disconnect Strava altogether -- signing in with it too, 409 while it is the
   member's only way in (`DELETE /strava`); `/me` says whether Strava is
   available and connected and where to connect it ([accounts](accounts.md), FR-ACC-007), and whether the member
   allowed the live segments and where to allow them (`strava_segments`, `strava_segments_url`). With that
   permission `GET /strava/segments` lists the member's starred Strava ride segments with what Strava gives of them
   with or without its subscription -- the member's best time, its day and how many times they rode it (from the
   segment's `athlete_pr_effort` or `athlete_segment_stats`, whichever carries it), the steepest grade and the
   climb's category -- and
   `GET /strava/segments/{id}` gives one's line with heights, the member's own times on it (none without Strava's
   subscription) and their best effort's pace, read from Strava each time and kept nowhere; without it both answer
   409, Strava's trouble 503 (`tests/test_virtual_ride_segments.py`). The page's
   settings are kept with the member: `GET /settings` hands back the copy kept and the site's stamp of it,
   `PUT /settings` keeps the page's object (64 KB at most; the setup's folded sections are its `folded`, a list of
   their keys -- `route`, `mode`, `friends`, `rider`, `devices`) under a new stamp when the page names the copy
   it had (`base`), and otherwise leaves the later copy in place and answers with it
   (`tests/test_virtual_ride_api.py`). A ride sent to Strava or intervals.icu goes under the name of the event
   it was ridden in, when that event is published and open to the member, else of its route as the trainer page
   named it, and carries an invitation; the event's name and the invitation are in the member's language: their
   profile's, else the one the call names in its `X-Page-Language` header, which the trainer page sends with
   every call (`tests/test_virtual_ride_strava.py`, `tests/test_virtual_ride_intervals.py`). A ride ridden in wind --
   the member's own, turned on, or a group ride's or race's, which its host sets for everyone in it -- names the
   wind on the description's last line, after the invitation and its address: whole m/s, km/h, and the one of eight points it blew from, as the
   trainer names them. Strava takes no weather with an activity: its API has no field for it, and the
   weather it shows it looks up itself for the ride's place and time; intervals.icu gets the same
   description (`tests/test_ride_invitation.py`).
7a. **Given** the virtual ride's desktop app (issue #618, `specs/618-desktop-client/`), **Then** a member signs it in
   through the site: the allow page `/<lang>/virtual-ride/app/allow/` takes only the app's loopback address
   (`http://127.0.0.1:<port>/callback` or `[::1]`), an S256 PKCE challenge and the app's installation id, and its
   "Allow", a POST with CSRF, sends the app a one-time code and the page's language (`lang`) -- the page is in its
   reader's own, not the app's (issue #822) -- at that address, or, in Safari on a Mac and for an app that says it has
   one (`link=1`), at the app's own, `team.universalbicycle.virtualride:/callback` (2027-01-02); `POST /virtual-ride/app/token` exchanges the code once, within
   five minutes, with the verifier, the address and the installation (400 otherwise), for a token kept only as its
   hash, the member's earlier one of that installation going. The token works on `/virtual-ride/` alone, `/me`
   included, for an active member with a confirmed address, with a member's powers only (no organizer's or admin's:
   `/me` says `discord_rooms: false`); its last use is written at most every 15 minutes. `GET /app/tokens` lists the
   member's app tokens -- through an app token that one alone -- and `DELETE /app/tokens/{id}` revokes one (through
   an app token only itself, 404 otherwise); the cabinet's virtual rides card lists and revokes them too. The app
   speaks its member's language: the exchange's answer and `/me` name the account's (`language`, empty while it
   follows its pages'), and `PUT /me/language` sets it to one of the site's (422 otherwise), as the site's own
   switch does -- the app's menu calls it, so the app, the site and the account's mails speak one. `POST /rides`
   takes an optional `client_id` (letters, digits and dashes, 8-64): a ride already saved with it answers 200 with that
   ride, once per member, as its first save answered -- the records it set against the rides before it, its FTP test,
   where it stands with Strava and intervals.icu as the site knows it now; and an optional `finished_at`, the ride's own date unless it is ahead of the site's clock or
   before 2020, when it is dated now and logged; two uploads of one client id at once answer with the one saved.
   Presence takes an optional `headlight` (`on`, `off`) the others get back, empty for a web page, and `shape_fp`, the
   page's copy of the route: riders on another copy do not see each other. `/me` names `features`, what the site
   offers the app (`gather`: a gather form handed to the site's page as `?gather=`; `open`: a link that acts as the
   member goes through `/<lang>/virtual-ride/app/open/`, which checks the browser's session is that member's),
   `protocol`, `{oldest, current}` of the schemas a ride together runs on, pinned at their version
   (`trainer/protocol.py`), and `shapes`, each route's shape version and fingerprint
   (`virtual-ride/data/route-shapes.js`). `POST /groups` refuses a route the site has not (409) and keeps the shape it was
   gathered on: its host alone reads `route_changed` when the route changed since. `POST /groups/{id}/enter`, which a
   page awaits before its ride starts, takes the page's `shape_v`, `shape_fp`, `protocol_oldest` and
   `protocol_current` (all optional, a call without them admitted as before); under a lock on the ride, a race compares
   them with the riders on its line -- online, not gone from it -- or with the site's own on an empty line, and refuses
   a mismatch with a 409 naming the side behind; a ride together refuses nobody; 404 for a ride the member may not
   see (`tests/test_virtual_ride_app_tokens.py`, `tests/test_virtual_ride_protocol.py`,
   `tests/test_virtual_ride_shapes.py`, `tests/test_virtual_ride_api.py`).
8. **Given** managing another member's registrations and photos ([accounts](accounts.md), issue
   #315), **Then** a confirmed member (session or token) reads their link, managers, requests
   waiting and members (`GET /managing/`), makes a link or a new one -- 409 while their profile has
   no name -- and deletes it (`/managing/invite`), asks through a link (`POST /managing/join`: 404 for a key not valid or run
   out, 409 for one's own, a manager already or a request already waiting, with the page's words),
   accepts or rejects requests one by one or all at once (`/managing/waiting/...`), and ends a link
   from either side (`DELETE /managing/members/{user_id}`, `DELETE /managing/managers/{user_id}`).
   An id in the address reaches only the caller's own rows: anything else is a 404.
9. **Given** the home page's cards ([site shell](site-shell.md)), **Then** anybody lists them in
   their order (`GET /home/cards/`), and the owner adds one -- after the others, or at the `position`
   given, counted from 0 --, changes it, moves it (`position`) and deletes it; a card with no heading
   and no text in any language is refused with a 422, as on the site. The partners at the foot of every page are
   kept the same way: anybody lists them (`GET /home/partners/`), the owner adds one with its logo as a file
   (multipart `logo`, with an optional `url` and `name_ru` / `name_kk` / `name_en`), changes it, replaces its logo
   (`POST /home/partners/{id}/logo`) and deletes it.
10. **Given** the site's statistics ([statistics](statistics.md), issue #184), **Then** an owner's
   token reads what the statistics page shows for a period, the server's resources included
   (`GET /stats/?period=`): 401 without a token, 403 for anybody below an owner. A page of the site
   says it was opened in a browser (`POST /stats/hit`, no token, always 204): that is how people are
   counted.
11. **Given** the people without accounts a member adds ([accounts](accounts.md), issue #438),
   **Then** a confirmed member (session or token) reads them with their word, limit and room
   (`GET /virtual-members/`), gives the word (`POST /virtual-members/consent`: 403 for a role that
   adds nobody), adds up to 1000 a request whole or not at all (`POST /virtual-members/`: a 422 names
   every row's mistakes or the room short, `dry_run` saves nothing, somebody added already comes back
   in `existing`), and changes (409 for a copy of somebody added) or deletes one. An id reaches only
   the caller's own people: anything else is a 404. A person is handed over to an account of their
   own as on the profile: `POST /virtual-members/{id}/transfer` makes the link (the list shows it in
   `transfer`, and the request that came through it), `POST /virtual-members/transfers/claim` asks
   through it (404 for a link not valid, run out or used, 409 for one's own person), and
   `POST /virtual-members/{id}/transfer/confirm` or `/reject` answers (404 when no request waits).
12. **Given** the ratings ([ratings](ratings.md), issue #436), **Then** a member lists the events they
   may rate (`GET /ratings/pending`), rates one (`POST /ratings/events/{id}/review`) or refuses
   (`.../decline`); anybody reads the organizers' ratings (`GET /ratings/organizers`); who edits an
   event reads and writes its digest (`GET`/`POST /ratings/events/{id}/summary`) and lists their own
   events with reviews enough for one (`GET /ratings/mine`); an owner marks the
   agents' account (`/service-accounts/`). Anybody reads the participants' rating -- a group's list by sex, age
   group, place and pool, with the groups, age groups and places it may be asked by (`GET /ratings/participants`)
   and a person's card (`GET /ratings/participants/{key}`);
   a member reads their own and their people's (`GET /ratings/participants/mine`); the admins read and replace
   its groups of disciplines and age groups (`GET`/`PUT /ratings/config`).
13. **Given** entries for races ([registrations](registrations.md)), **Then** a confirmed member
   enters themselves, the members they manage and the people they added (`POST /registrations/`,
   one answer per entry), lists those entries (`GET /registrations/`), and changes or cancels one
   (`PATCH`, `DELETE /registrations/{id}`) while registration is open: 404 for an event or an entry
   the caller cannot reach, 409 while registration is closed, for a relay, or for an entry rejected.
14. **Given** Training (issue #712, `specs/712-training`), **Then** a member -- and, with `?member=<id>`, their
   mentor; any other caller 404, whatever their role -- lists, reads, makes, changes and deletes workouts
   (`/training/workouts`), downloads one as .zwo or .fit (`.../file.zwo`, `.../file.fit`), takes in a
   training_plan_generator plan file (`POST /training/workouts/import`: all of it or none), gives a dated copy of their
   own to a member they mentor (`POST /training/workouts/{id}/copy-to/{member}`), brings one from intervals.icu
   (`GET /training/intervals/workouts`, one of them with its steps `GET /training/intervals/workouts/{event}`,
   `POST /training/intervals/fetch/{event}`) -- sending one there,
   `POST /training/workouts/{id}/intervals`, is the member's alone, a mentor's 403 --, reads rides from there (`POST /training/sync/week`: 429
   within its window; `.../sync/year/{y}`: within the hour told as it was left, `kept`, 423 while another request reads it), takes a ready workout (`POST /training/ready/{id}/take`), reads and accepts the FTP
   proposed (`/training/ftp`), reads the threshold heart rate, reads and writes the weight log
   (`/training/weight`: a mentor's weight for a member goes into the member's log), reads progress and
   records (`/training/progress`, `/training/records`), of the days from `since` to `until` where they are given -- each
   route's best time and each peak power with when it was set (`finished_at`), a peak with the ride it was set on --,
   counts a ride's power no more or again (`PUT /training/rides/{site or intervals}/{id}/power`), and closes the mentor
   notice (`POST /training/notice/seen`); everybody signed in keeps how they like Training shown (`GET`, `PATCH
   /training/display`, always their own) and reads the ready workouts, which the owner adds, changes and hides
   (`/training/ready`). A confirmed member has a workout's steps made or changed
   from words (`POST /training/workouts/from-words`, of nobody's list and with no `member`): nothing is saved, `missing`
   lists the steps with something to set or look over, `date` is the day the words name for it, counted from the member's
   own `today` (the site's day when left out or more than a day off); 422 with why for words that are no workout or one
   past the site's or the assistant's limits, 403 without a confirmed address, 429 past the day's requests, 503 while
   another is answered or the model gives none. The virtual ride reads its lists and FTP under `/virtual-ride/training/` (the ready ones
   open to guests), and its ride save names the workout ridden.

### Story 2 -- The timing tools exchange race data (P1)

1. **Given** the event's upload token (`competition_token`), **Then** a tool fetches the participants
   (only entries that count, category ids included, relay member names; no value carries the "#" that parts
   the tools' own lines, nor is longer than an entry takes), uploads and fetches start
   lists, group-start times, finish times and remote control-point times per device, and uploads
   protocols -- an HTML file, a structured document (`protocols/schema/protocol-document-v1.json`),
   or both from one run -- into the section of the event's protocols it names, the first by default
   ([protocols](protocols.md)). The event's author and managers arrange those sections with their
   own token (`/protocols/competitions/{id}/sections`, each section's discipline for the participants' rating
   included). Whoever may read an event's protocol pages
   reads the same through `/protocols/` -- the event's protocols, a protocol's document, update
   history and HTML file; the event's upload token reads its protocol list and documents too,
   invite-only or hidden ([protocols](protocols.md)).
2. **Given** a device uploads its stream, **Then** it carries the `client_revision` it is at: an
   older revision, or a different snapshot at the same revision, is refused with 409; an identical
   re-send or a newer revision replaces the stored one, and the stored revision is echoed back so a
   device that lost its state can resume.
2a. **Given** a group-times, finish-times or remote-points upload names its `priority` (1-99, the
   smaller the more trusted), **Then** the site keeps it with that device's stream, 50 when it names
   none and 422 outside the range; a newer revision carries it, even with the same lines, and a
   same-revision re-send changes none. Every answer gives each device's `priority`; `items`, every
   device's lines joined, stays as it was, so a program that knows no priorities reads as before
   (#447, FR-030/031). The device id `online-judge` is the site's own: an upload naming it is refused
   with 400.
3. **Given** start lists from several devices, **Then** each is the list of the riders registered
   at that device -- a registration point at the start, with its own `device_id` -- and
   `GET /start-list/` gives every device's list and all of them joined in device order, which the
   timing tools take as the start protocol. The same rider on two devices is a rider registered
   twice, a race gone wrong rather than two copies to merge: the finish-protocol generator reports
   every repeated bib as an error (maintainer, 2026-11-24). A device's list stays until that device
   replaces it.
4. **Given** the finish-protocol generator posts a live-stats snapshot (each bib mapped to an opaque
   set of named values), **Then** the site stores it as it is, without interpreting the keys, and
   anyone may read one bib's values for an approved event that is neither deleted nor hidden,
   invite-only ones included (maintainer, 2026-10-31) -- which is how a watch data field (Garmin
   Connect IQ) shows a rider their place and gaps. A bib is found but for spaces round it and leading zeros, the
   very bib first (the maintainer, 2026-12-24); the answer names the race's own.

### Story 3 -- The nightly deploy asks which commit runs (P2)

1. **Given** anyone, **Then** `GET /version/` names the commit the site runs: `RELEASE_COMMIT`
   when the host sets it, else the commit Render names on every deploy (`RENDER_GIT_COMMIT`), and
   empty when neither is set. The nightly deploy (`scripts/deploy_if_behind.py`, issue #153)
   deploys `main` only while the site names another commit, and waits until it names `main`'s.

### Edge Cases

- No token where one is needed: 422; an unknown or malformed token: 401; an event not approved: 401.
- Every request string and list is bounded, and the error names the limit instead of failing on
  the server: an over-long content field (a link, a name, a description) is a 422; a device stream
  over its limits (items, item length, device id, body kept under 2 MB) is a 400.
- An event's link is a web address, taken as the site's form takes it (`example.com` becomes
  `https://example.com`); a `javascript:` or `data:` address is a 422.
- An event's end before its start is a 422, on creation and on a patch of either date.
- An event needs a title in at least one language: none, or blanking them all in a patch, is a 422.
- Text carrying the NUL character or a lone surrogate (half of a UTF-16 pair, as the JSON escape
  `\ud83d` alone writes it), neither of which a column can store, is a 422 wherever it is sent in
  a request's JSON, form fields or query, in a key as in a value; inside an uploaded protocol
  document it is that document's refusal: a 400 when the document comes alone, `document_error` on
  the 200 when HTML comes with it ([protocols](protocols.md)).
- The event listing gives admins everything; anyone else gets approved events that are neither
  hidden nor invite-only, plus their own submissions; deleted events only on request, to an admin
  (all) or a signed-in author (their own).

## Functional Requirements

- **FR-API-001**: Routers: `/competitions/`, `/news/`, `/knowledge/`, `/locations/`, `/disciplines/`,
  `/event-types/`, `/participants/`, `/protocols/`, `/start-list/`, `/group-times/`,
  `/finish-times/`, `/remote-points/`, `/live-stats/`, `/gallery/`, `/home/`, `/event-photos/`
  ([event photos](event-photos.md)), `/virtual-ride/` (with `/services/`, where a member's rides go,
  and `/intervals/workouts`, the workouts planned there: [accounts](accounts.md), FR-ACC-015), `/services/` (the
  profile's card of connected services, [accounts](accounts.md), Story 3), `/managing/` ([accounts](accounts.md)),
  `/training/` and `/virtual-ride/training/` (Story 14),
  `/assistant/` ([event assistant](assistant.md)), `/stats/` ([statistics](statistics.md)),
  `/version/` (the commit the site runs), `/cabinet/` (the folds of the member's cabinet: keeping one is the one
  operation that takes a guest's session too, [accounts](accounts.md) FR-ACC-020; `/cabinet/account`, deleting one's
  own account, FR-ACC-023; `/cabinet/repeats`, the
  member's two settings on repeating their events, FR-ACC-021; and `/cabinet/repeat-notices`, the copies of their
  events others published, answered as on the site's banner -- hidden, or with `forbid` their event's box ticked
  too; a 404 for anybody else's and for a copy they are not told of, [events](events.md) Story 1a). A
  start-list upload also records which registration got which bib, from the lines' trailing `r<id>`
  field; its response is unchanged.
- **FR-API-002**: Personal tokens belong to participants and up (generated on the profile); the
  upload token belongs to an event and is managed by its managers and its author (see
  [events](events.md)).
- **FR-API-003**: Writes keep the same rules as the site: roles, moderation, sanitising, soft delete,
  audit (the audit log records the token's member).
- **FR-API-004**: What a participant or an organizer reads or changes on the site is also available
  here (constitution principle VII); each area's specification lists what is still missing under
  "API gaps", and what is left out on purpose as an **Exception** with its reason.
- **FR-API-005**: `/api/v1/` only grows: endpoints and optional fields are added, never removed,
  renamed or made required, and a value keeps its meaning; a breaking change is a new version
  (constitution principle XI). **Exception** (maintainer, 2026-10-28): the voice chat of group races
  left v1 with its four endpoints and three fields; the live site had never switched it on. **Exception**
  (maintainer, 2026-12-24): `GET /api/v1/knowledge/` and `GET /api/v1/news/` answer without `body` -- the first carried
  the whole knowledge base, 15 MB --; an item's text is read, and changed, by its own address.
- **FR-API-006**: Who may use each operation is written down for every one of them in `tests/test_api_who.py`; the
  test refuses an operation that is not (the maintainer, 2026-12-24), and one that answers a caller without a sign-in
  though it is not meant for anyone.
- **FR-API-007**: Every operation that reads says in `/api/v1/openapi.json` what it answers, field by field, or
  gives a file (`tests/test_api_described.py`). A field its description does not name is left out of the answer, so
  a new one is described with it; the riders' places, polled by any number of readers, are given as they were built,
  and a test reads them over against their description (`tests/test_tracking_shown.py`).

## Key Entities

- **Start list / timing uploads** (`GroupTimesUpload`, `FinishTimesUpload`, `RemotePointUpload`):
  one stream per event, device (and control point), with a client revision.
- **Live stats snapshot**: per event, per competitor.

## Local assumptions

- **Accepted** (maintainer, 2026-10-21: the brand in code does not matter). The API's title describes it as a "cycling portal" (`api/router.py`), though it serves every sport.
- **Accepted** (maintainer, 2026-10-21: the three languages are deliberate and a fourth is not planned -- it would mean translating every event and article, beside which naming the three in code costs nothing). The request and response schemas name each language's field (`api/schemas.py`), and the content
  endpoints accept the literal locales `("ru", "kk", "en")` (`api/endpoints/content.py`).

## Open Questions

- None known.
