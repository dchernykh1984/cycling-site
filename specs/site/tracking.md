# Site Specification: Timing by tracks

**Status**: Built -- slices 1-8 of `specs/447-online-judge/plan.md` work today; what is left is listed under
"Not built yet"
**Verified against**: branch `447-online-judge` on 2026-12-16
**Code**: `tracking/` (`models.py`, `forms.py`, `keys.py`, `access.py`, `views.py`, `urls.py`, `tracker_urls.py`,
`pieces.py`, `store.py`, `exchange.py`, `geometry.py`, `crossings.py`, `streams.py`, `starts.py`, `recount.py`,
`signals.py`, `line.py`, `analysis.py`, `shown.py`, `watch.py`, `help.py`, `files.py`, `context_processors.py`,
`translation.py`, templates), `tracking/static/tracking/gates-editor.js`, `tracking/static/tracking/tracking-map.js`,
`tracking/static/tracking/tracking-help.js`, `cycling_site/templates/_moderation_banner.html` (the calls' banner),
`locations/maps.py` (`point_links`), `calendar_app/tracks.py` (`timed_points`), the event form's box
(`tracking/templates/tracking/_form_box.html`, `calendar_app/views.py` `_save_tracking`), `Discipline.suggests_tracking`,
the assistant's question (`assistant/prompt.py`, `assistant/fields.py`),
`calendar_app/templates/calendar_app/detail.html` (the riders on the event's map), `tracking/templatetags/tracking_tags.py`,
`protocols/streams.py`, `event_photos/bindings.py` (a change of bibs marks the points), `gunicorn.conf.py`,
`api/endpoints/event_tracking.py`, `api/endpoints/tracker.py`,
`api/auth.py` (`TrackerKeyAuth`, `TrackerAccountAuth`), `protocols/models.py` (each timing stream's `priority`)
**Tests**: `tests/test_tracking_models.py`, `tests/test_tracking_settings_api.py`,
`tests/test_tracking_settings_page.py`, `tests/test_tracking_keys_api.py`, `tests/test_tracking_account_api.py`,
`tests/test_tracking_rider_pages.py`,
`tests/test_profile_sections.py` ("Tracker phones"), `api/tests.py` (`TimingsPriorityApiTest`),
`tests/test_tracking_pieces.py`, `tests/test_tracking_exchange.py`, `tests/test_tracking_gates_api.py`,
`tests/test_tracking_geometry.py`, `tests/test_tracking_crossings.py`, `tests/test_tracking_streams.py`,
`tests/test_tracking_recount.py`, `tests/test_tracking_starts.py`, `tests/test_tracking_access.py`,
`tests/test_tracking_line.py`, `tests/test_tracking_analysis.py`, `tests/test_tracking_shown.py`,
`tests/test_tracking_watch.py`, `tests/test_tracking_help.py`, `tests/test_tracking_files.py`,
`tests/test_tracks_timed.py`, `tests/test_tracking_form.py`, `tests/e2e/test_tracking_map.py`,
`tests/e2e/test_tracking_help.py`,
`tests/e2e/test_tracking_settings.py`, `tests/e2e/test_tracking_ride.py`
**Related**: [events](events.md), [protocols](protocols.md), [api](api.md), [accounts](accounts.md);
`specs/447-online-judge/` (the decisions)

## Overview

An event's riders record their ride with a tracker app on their phones; the site keeps their tracks, finds where
they cross the gates the organizer set and writes those crossings into the event's timing streams as one more
timing device, `online-judge`, which FinishProtocolGenerator reads with the chronometers' streams, each device by
its priority. Today the site keeps each stream's priority, lets an event's editor switch timing by tracks on and
set it from its page or the event's form, ties a rider's phone to their entry with a key of its own, takes the
tracks in, writes the gates' crossings, shows the riders on the event's map, hears calls for help and takes a
rider's track file.

## User Scenarios

### Story 1 -- An event's editor switches timing by tracks on (P1)

1. **Given** one who may edit the event (`calendar_app.visibility.can_manage_or_own`), **Then** the timing token's
   block of the event's page says whether timing by tracks is on and links to its page,
   `/<lang>/calendar/<id>/tracking/`: the switch, the tracks' priority (90 unless changed, 1-99, the smaller the more
   trusted), the margin round the event's days (24 h, 0-72), whether every day is a stage (off: the event is one race,
   through midnight too -- a brevet, a race of 24 hours; the site cannot tell the two from the dates), when a rider is
   silent (1800 s, 60-86400), who sees the riders (only the event's editors unless changed; its hint says those who
   may edit the event see them always, with no delay), what a rider's mark shows (the bib), the readers' delay (none,
   up to a day) and a delay by movement (only with a delay of 300 s or more) -- both muted while only the event's
   editors see the riders, sent as they stand all the same, and left open while one carries an error. Anyone else gets
   403, or 404 for an event they may not open; an event never switched on has no row until a setting is saved.
2. **Given** the same through the API, **Then** `GET` and `PUT /api/v1/competitions/{id}/tracking/` read and change
   any of the settings, one form checking both (`tracking/forms.py`); 404 to one who may not edit the event, 422
   with the reason for a value out of bounds.
3. **Given** an organizer (or higher) on the event's form, new or edited, **Then** a "Timing by tracks" box below the
   registration's switches it on and off as the settings page does, its other settings left as they are; a member
   who is not an organizer has no box. An event never switched on gets no row from an unticked box. Under the box a
   line says where its gates and who sees the riders are set: on an edited event, a link to its settings page, also
   linked at the bottom of the event's page, under "Timing system token"; on a new one, that place once it is saved.
4. **Given** the event assistant, **Then** it reads and sets the box (`timing_by_tracks`, true or false and nothing
   else) and, for an event of several days or of a discipline the owner marked "offers timing by tracks"
   (`Discipline.suggests_tracking`, in Wagtail's disciplines, the owner's alone), asks once whether it is wanted
   unless it is ticked.

### Story 2 -- A rider ties their phone to their entry (P1)

1. **Given** a member with their own entry, not rejected, in an event with timing by tracks on and not over a week
   ago, **Then** the event's page offers "Link the phone to the entry" (with a choice among their entries when they have
   several); it gives a one-time code good for five minutes and a page that hands it to the app by an explicit tap:
   an Android intent address naming the app (`TRACKER_APP_PACKAGE`, the released app's by default) with the tracker's link,
   `/<lang>/tracker/open/?code=...`, where the app is not installed; for another phone the page shows that link as
   text and as a QR code (an inline SVG, black on white in every skin) that phone's camera opens. The event page's
   block says the app is for Android phones for now and links where it is downloaded (`TRACKER_APP_DOWNLOAD_URL`, its
   releases); the hand-over page for another phone and the tracker's link landing in a browser, where the app is not
   installed, link there too; empty, no link is given. Riders are told of the app in three places (the maintainer,
   2026-12-24): by the button that enters the race and in the entry's form -- timed by the phone's track, an Android
   phone with the app is needed --; in the answer to an entry sent, with a link to the block; and in the block, which
   says that one sign-in in the app brings the event there by itself, and what is left without an Android phone: a
   borrowed one, or a watch's or a bike computer's track file given to the organizers after the race.
2. **Given** the app's own "Sign in", **Then** `/<lang>/tracker/sign-in/?challenge=<S256>&installation=<id>&state=<word>`,
   once the member is signed in, lists their entries that may send and hands the chosen one's code back the same way
   with the app's `state` in the link, the code then needing the app's PKCE verifier; a sign-in without a `state` is
   refused.
3. **Given** the app with a code, **Then** `POST /api/v1/tracker/keys` gives, once, a key that sends for that entry
   alone, with the event (its titles, days, when its tracks stop being taken, who will see the rider in words for the
   agreement, which say too that the organizer may change it) and the rider (name, bib, entry); a newer key of the same phone and entry replaces the older. Only
   hashes of codes and keys are kept.
4. **Given** a key, **Then** it works until a week after its event's last day and margin, worked out from the
   event's dates each time it is used, so a postponed event keeps its keys; until its member takes it back -- from the
   phone (`DELETE /api/v1/tracker/keys/current`), the cabinet's "Tracker phones" or `DELETE
   /api/v1/tracking/keys/{id}` --; until the member resets a forgotten password; or until its entry is deleted. The cabinet and `GET /api/v1/tracking/keys` list
   only the keys that still send, each phone by the first letters of its id.
5. **Given** the site's settings `TRACKER_APP_PACKAGE` and `TRACKER_APP_CERT_SHA256`, **Then**
   `/.well-known/assetlinks.json` names the app, so the tracker's links open it; without them it is 404.
6. **Given** the app's sign-in to the account (the maintainer, 2026-12-20) --
   `/<lang>/tracker/sign-in/?account=1&challenge=<S256>&installation=<id>&state=<word>` --, **Then** the member,
   whatever entries they have or none, is told what the app will do and gives it its code by "Allow" alone (none for
   opening the page; a member whose address is not confirmed is sent to confirm it first, and no token works for one), handed back as the entry's code is, with the app's `state`; "Not you?" there signs
   out, asks another member to sign in and brings them back to the same request. `POST /api/v1/tracker/accounts`
   gives, once and with the verifier, the account's token -- one a phone, a new sign-in replacing it; only its hash
   kept -- and the member's name. A sign-in without `account=1`, an older app's, still lists the entries to choose.
7. **Given** the account's token, **Then** `GET /api/v1/tracker/entries` lists the member's own entries that may
   send whose window has not closed, the soonest first, each as a key's exchange gives it with when its window opens,
   and `pick`: the entry the app takes by itself -- the one whose event is today, its days in its own zone, else one
   that ended yesterday with its window still open (a brevet through midnight) while no later entry's window has
   opened -- then the member chooses --, else the one whose event comes next;
   none where two share that place, the member choosing in the app (not by the windows alone: their margins overlap,
   and races on two days running had both open on each race day). `POST
   /api/v1/tracker/entries/{entry}/key` gives the phone's key for one, answering as the code's exchange does (404 for
   an entry not the member's own, 409 for one that may not send); an entry whose key for that phone was taken back --
   by the member, the event's editor or the phone itself giving it back -- is neither listed nor given again by the
   account (409): what was taken off the phone does not come back by itself; the event page's button, the member's
   own word, gives it. `DELETE /api/v1/tracker/accounts/current` signs the
   app out; the keys it got stay. The token opens nothing else -- no participant's powers --, dies with its member's
   account switched off, and the cabinet's "Tracker phones" lists each phone signed in to the account with "Revoke",
   as `GET /api/v1/tracking/accounts` and `DELETE /api/v1/tracking/accounts/{id}` do for the member.

Every page carrying a code is `no-store`, names itself to no other site (`Referrer-Policy: same-origin`: with no
referrer at all a browser sends a form's `Origin` as `null`, which the CSRF check refuses) and asks not to be indexed.

### Story 3 -- A rider's track reaches the site whole over a bad link (P1)

1. **Given** a phone with its key, **Then** `POST /api/v1/tracker/exchange` (JSON, gzipped or not, 16 KB at most as
   sent and 64 KB unpacked, `v` 1; else 400) takes each part by itself: the newest position, a piece of the track,
   the word that the recording is over. A key's requests are limited in the process's memory, 30 at once and one
   more every two seconds (429), a request carrying a call for help never refused. A rejected entry is 403.
2. **Given** a piece -- up to 600 positions as columns of differences (`tracking/pieces.py`) --, **Then** it is
   `kept` once it is written whole and synced at the end of its track's append-only file on the private disk
   (`TRACKS_DIR`; `tracking/store.py`) and its row saved; the same piece again changes nothing. It is `refused` for
   good when the site cannot read it (`malformed`, also a source not its key's) or another piece holds its number
   (`conflict`); `later` while timing by tracks is off (`tracking_off`), the event is deleted, hidden or not
   approved (`event_closed`), the disk would cut into its reserve (`disk_full`), the track is being written past
   three seconds (`busy`), or every position is outside the event's days and margin (`outside_days`: kept waiting
   and taken once the event's dates take it in). Positions outside them are not used, `dropped` counting them.
3. **Given** any exchange, **Then** the answer gives the ranges of the phone's pieces held, refused for good and
   waiting, whether the recording is over and whole -- every piece up to its word settled --, when the event's days
   and margin end and the site's time; `GET /api/v1/tracker/state` gives the same with the event as it is now.
4. **Given** the newest position inside the event's days and margin while timing by tracks is on, **Then** it is
   kept on the track, the newest 200 that no piece covers yet -- unless stamped over a minute ahead of the site's
   clock, a phone's wrong clock, which is neither the rider's newest nor a call's place.

### Story 4 -- The site turns tracks into the marks a protocol is made from (P1)

1. **Given** the event's editor, **Then** the settings page's map shows the event's gates and sets one by taps -- a
   line's two ends, passed from its left to its right -- an arrow across a line passed one way shows it, as it is laid
   and once it is saved (the maintainer, 2026-12-24) --, or a circle's centre and radius -- with its timing point (0 the
   finish line, n a control point), a line passed either way's point of its way back, its names in three languages,
   the groups it serves (none: every group), its least pause, whether its groups start there and whether it gives
   them their starts with the burst's seconds and share; `GET`/`POST`/`PATCH`/`DELETE
   /api/v1/competitions/{id}/tracking/gates` do the same. Refused with the reason: a line without both ends, a circle
   without a radius of 5-5000 m, a place off the earth, a way back's point but on a line passed either way, a gate without a point that gives
   no starts -- told what to type: 0 for the finish, 1 and on for control points --, a point two gates time for one
   group, a group given starts by two gates. A W and P of the burst unset are 60 s and 50 per cent. Every field of
   the gate says under it what it is for, and the page's first lines link the site's own article on refereeing by
   tracks in the reader's language (`TRACKING_GUIDES`, by its slug), where it is published (the maintainer, 2026-12-24).
2. **Given** a piece held, **Then** in its own transaction the crossings of the gates serving the rider are found
   between positions that follow each other in one phone -- inside the piece and across its seams with that phone's
   held pieces of the numbers before and after, never across a break or a hole --, at moments inside the event's days
   and margin, whatever order the pieces came in. A circle is passed as it is entered; where its groups start, the
   start is the way out of it -- the riders wait for it inside -- and the way in its timing point, a finish or a
   control point (the maintainer, 2026-12-24). A rider's crossings of one gate's timing point within its pause are
   one passing, of which the first phone's earliest counts -- a line passed either way as two points has each point's
   passings apart --; the timing points whose counted crossings changed are marked.
3. **Given** a marked point, **Then** a background thread (`tracking.recount`, every `TRACKING_ROUND_EVERY_S`) writes
   its lines anew -- `bib#time#nextLap#`, in time order, in the event's zone, from the counted crossings and the riders'
   active bibs (of a line's stage bibs, the line's own number), a rider without one waiting -- as the device `online-judge` of the finish-times or remote-points stream,
   at the event's tracks' priority, while the event has its upload token, is approved, not deleted, and has timing by
   tracks on; a mark moved meanwhile outlives the writing. A new priority rewrites every stream with a raised revision.
4. **Given** a gate added, moved or removed, the event's days, place, margin or whether every day is a stage changed,
   or `POST .../tracking/recount`,
   **Then** every track of the event is counted again from what it holds, a few seconds a round; a gate's timing point
   changed alone moves its lines from the old point to the new; a rider moved to another category has their
   track counted again; the event's bibs changed, an entry or an account deleted mark every point. The settings say
   `recount`: `waiting` until it is done, then `idle`.
5. **Given** a start gate that gives its groups their starts, **Then** each group it serves -- its categories, else
   every category, else the one group `1` of an event without them -- starts at the first crossing of the first
   stretch of the gate's burst seconds in which at least its share of the group's riders with a track passed it, each
   rider once -- where every day is a stage, of the stage being raced alone, as a race of days starts its groups every
   morning, the share counted of every rider of the group with a track (a stage after many have left the race may want
   the gate's share made smaller); else once for the event, so a ride on through midnight or a morning's ride out
   after a night's stop starts no group again --; the start is written by the thread, one `group#time#` line a group
   of the online judge's group-times stream, the earliest of several gates' (the protocol generator takes a group's
   first line and reads a group named twice as a slip), again when the gate's crossings, its burst, its categories or
   whether it gives starts change, it is removed, a category is renamed, whether every day is a stage changes, or the
   event's days or place do.
6. **Given** every day is a stage, **Then** the streams carry one day, the stage being raced: the latest of the
   event's days in its zone, midnight to midnight and none of the margin's, on which at least a tenth of its riders
   with a track were timed at any gate, or half of a category's, two at least -- the children's day of a race --; the
   first day until then. A phone left recording past midnight does not turn them to the next, except among ten riders
   or fewer. The generator knows no stages: it is so given what an event of that one day would give it,
   whichever way each day is raced -- together, one by one, at will, started by a gate or by the chronometer, from
   another town --; given every day's marks it told each as an error beside right results (the maintainer,
   2026-12-24). Of a stage whose groups' start a gate gives, a rider's crossings before it, the way to the start, are
   left out too, but a rider off over a start line before the group keeps theirs from that moment on: the generator's
   start at will starts them by it. A stage's protocol is made the day it is raced; its finishes and readers' windows
   stand when the next begins. Once the days are stages no more, the streams hold every day's marks.

### Story 5 -- Where everyone rides, on the event's map (P2)

1. **Given** who may see the riders (`tracking/access.py`, the one rule), **Then** the event's editors see every rider
   at once; anyone else must be let open the event's page and is given the riders only as the event says --
   everyone, its riders and their mentors -- a member's, and whoever added a person without an account (the
   maintainer, 2026-12-24) --, those who came by its secret link (`/<lang>/calendar/<id>/tracking/open/
   <key>/`, signed in, the key gone from the address; on an invite-only event only those it already lets in), or no
   one. An editor replaces the link (`POST .../tracking/link`): those who came by the old one see the riders no more.
   Who sees the riders sees the event's gates too (FR-033): on the event's map, each named on a tap, and through
   `GET .../tracking/gates`; editors alone change them. Riders are the entries not rejected: a rejected entry's rider
   is given to readers no more, its marks built again then, after the event's days too, its crossings leave the
   online judge's streams -- back when it is let in again --, and no file of theirs is taken (409). `GET .../tracking/positions` carries the event's `silent_after_s` with the riders.
2. **Given** a track, **Then** the thread keeps it thinned for the maps (a point every 250 m or five minutes, and at each
   break or hole, the best phone's where it has positions), works out its stays (five minutes within 100 m) and the
   window a reader sees it in -- where every day is a stage, a window for each of the event's days in its zone (none
   on the margin's days), opened at the rider's first position that day within 500 m of a start gate of their group, a rider whose group has none never shown to
   readers; closed at that day's finish (as many counted crossings of the finish line after that day's start as their
   laps: the start-list line's, else their category's; their start their group's line of that day in the most trusted
   group-times stream and their own start delay, else their first crossing of a start gate that day), every phone's
   word that the recording ended, the day's end or the event's end; a race of days shows readers the day being raced.
   Else one window for the event, opened at the rider's first position within 500 m of a start gate of their group and
   closed as a day's is, the day's end aside: one race runs on through midnight --, and works
   it again where a gate, a category, the days
   or a piece behind it change; a start list or a group's start moved works out only the finish and the window's end
   again, of every rider of the event, from rows, reading no track's file -- a category's laps changed, of its
   riders. It reads only positions inside the
   event's days as they are now and none stamped ahead of the site's clock; a worse phone's piece a better one covers,
   crossing no gate, sets nothing back. The positions ahead of the pieces are looked through for the rider's finish as
   they come: a reader is shown none past it -- nor any place from before the window opened.
3. **Given** a reader, **Then** the thread builds what each level is given every few seconds (`ShownMarks`), read by
   `GET .../tracking/positions` and `GET .../tracking/tracks/{registration}`: editors every rider now, with how long
   silent; any other reader only riders whose window has opened by their shown moment -- now less the event's delay,
   or by movement the moment their moving time was the delay less than now --, each where they were then, never a
   rider an editor hid; with a delay no silence, by movement no moment; finished once the delay has passed the finish,
   the track to the finish. A rider's track is cut to the reader's window and shown moment. Where every day is a stage,
   a delay leaves a rider off such readers' map each morning, from the day's window opening till their shown moment
   reaches it: the day before's window is not kept (NEEDS CLARIFICATION: the maintainer's choice, raised in review of
   #682).
4. **Given** the event's page, **Then** its map shows the riders the asker may see -- the words the organizer chose by
   each mark as text, and how many minutes ago its place was where the moment is given (FR-035), polled every 15 s
   while the page is seen, a rider's track on a tap across a finger's 44 px, a rider's own mark taking the tap over a
   neighbour's reach, each kept and moved while its rider is given, never drawn anew (the maintainer, 2026-12-24), no
   line across a break, a worse phone's positions only where no better phone has any -- says how
   late it is (by movement: counting only the time they move), and goes full screen with its way back on the screen.
   A change of who sees the riders, how late or what their marks say builds the marks again, after the days too, as
   does what the thread lands for a track then -- a line, a recount, a file, a finish -- and a call answered or called
   off, an account deleted, a name, a group or a team put right. A rider, or an open track, the site says the reader
   may see no more (404, 403) leaves the map at its next poll; a passing refusal -- a limit, a fault -- keeps them.
   Its time slider (issue #679; no button opens it, the maintainer, 2026-12-20) stands under the map, disabled till
   there are riders to show, saying nobody is on it yet -- nothing shows and goes --, with a day to pick where the
   riders' ways span more than one day of the reader's clock -- beside the moment's words, its months short so a day
   fits whole on a 320 px phone, keeping its place unseen while there is no day to pick, so it comes and goes moving
   nothing (interface rule 5) -- (where every day is a
   stage, a reader other than an editor has the day being raced alone -- their way is cut to that day's window;
   NEEDS CLARIFICATION: the maintainer's choice, raised in review of #682). At
   its right end, on the last day, the map is live, as the site gives the reader now; left of it every rider stands
   where they were then, drawn between two points of their way by the time and never across a break or a hole of
   more than six minutes in the coverage, from `GET .../tracking/history` -- asked once there are riders to show,
   again when the polls left a gap of more than six minutes (the page hidden, the phone locked, polls refused) or a
   rider the site gave no more comes back -- a rider come since starts their way with their first place, as riders
   reach the start one by one --, no sooner than a minute after an ask answered with nothing or refused, and again a
   minute apart, at most fifteen times, while a hole lies after the end of a rider's line and once more after it has
   closed: a phone back in the coverage tells its newest place first and sends the stretch before it a piece at a
   time -- each rider
   `positions` gives the asker, with their way as
   `GET .../tracking/tracks/{registration}` cuts it and ending where their mark stands, at once, the answer made once
   a minute for every reader of one level and at once when a rider comes, is hidden or named otherwise
   (the maintainer, 2026-12-24) -- and the live
   places come since; a map late by movement alone has no moments to give, so no slider (`moments` false, no
   riders). It stands at the riders' last moment -- its minutes counted back from it -- and goes on with them while
   it is there; looking back, the moment picked stays, the range standing still. The moment is in the 24-hour clock
   and read out as words; a rider the site gives the reader no more leaves it at the next poll -- nobody left, it
   waits again --, and the slider and its day take a finger's 44 px.
5. **Given** the event's editor, **Then** the settings page and `GET .../tracking/riders` watch every entry with a key
   or a track and every track whose entry is gone, the silent first -- one silent past the event's limit marked `!`
   with how long, on the page, in `silent` and on the map --, with holes, battery, phones and mocked positions; the
   page says who has no bib, their passings waiting until one is given, and how many they are (the maintainer,
   2026-12-24);
   a rider is hidden from readers and shown again (`POST`/`DELETE .../tracking/tracks/{registration}/hide`) and a
   rider's phone key taken back (`DELETE .../tracking/keys/{key}`), the page asking first with the phone's letters
   and the rider's name (the maintainer, 2026-12-24): the letters are those the cabinet and the app show. The page
   says how many of the event's entries have a phone -- linked now, or that has sent -- and names the rest (the same day); through the API they are the participants
   `GET .../tracking/riders` gives no phone for.

### Story 6 -- A rider calls for help (P2)

1. **Given** a phone with a good key, **Then** the exchange's `help` part is taken first, once for the call's own id,
   whatever becomes of the rest -- timing by tracks off, outside the days, the event deleted, hidden or sent back to
   review, past the key's allowance --, keeping the newest place its requests tell, by the place's own time (the
   request's position, else the newest the site holds); its rider may call it off; `GET /tracker/state` gives the phone's calls. A rejected entry is heard nothing of (403).
2. **Given** one who may edit an event whose keys can still bring a call (until a week after its last day and
   margin), **Then** every page carries a banner (`_moderation_banner.html`, so every skin; over its other boxes) that asks `GET
   /api/v1/tracking/help/open` when it loads and every 30 seconds while it is seen, each open call opening its
   event's settings page, where the calls are listed open first with the place, its time, in the site's map services
   (`MAP_LINK_SERVICES`) and marked answered (`GET .../tracking/help`, `POST .../tracking/help/{call}/answer`).
3. **Given** an open call, **Then** the rider's mark says so in words to everyone who sees the rider, a late map saying
   the place shown is not where the rider is now and to tell the organizers; the watch marks it.
4. **Given** a call, **Then** the thread mails the event's author once, in their language, with the rider, the place
   and its time and the time of the call, trying again until it goes; an event with no author has no one to mail,
   and the call stays on the administrators' banner. When that mail told no place, or one older than a minute at the
   press, the first newer place sends one more mail, while the call is open. A call called off before its mail sends
   none; one called off after it sends that it was called off, once. Every moment names its clock. An author whose
   account is switched off is mailed nothing, as an event with no author.

### Story 7 -- An editor adds a rider's track file (P2)

1. **Given** the event's editor and a rider's entry with an account, **Then** the settings page and
   `POST .../tracking/tracks/{registration}/file` take a GPX, TCX or FIT file or the tracker app's own, up to 50 MB,
   and answer `reading`; KML, KMZ and GeoJSON, which keep no times, and any other kind are refused at once, an entry
   without an account with 409, a full disk with 507.
2. **Given** a file read by the thread, **Then** one with no positions, of another ride (the app's file of another
   entry) or of another day (no position in the event's days and margin; the maintainer, 2026-12-24) is `refused`
   with its reason, one of another day read once more whenever the event is counted again: its days may be what was
   put right; one whose median distance from the track held, at the moments both cover, is
   200 m or less is `added`: it fills only the time no phone covers, ranked below every phone; one farther `differs`
   and waits.
3. **Given** a file that differs, **Then** the editor's yes (`POST .../file/{file}/replace`) makes it rank above every
   phone for the time it covers; the phones' pieces stay, and dropping the file (`DELETE .../file/{file}`) brings
   them back. The watch lists each file with its state.

## Functional Requirements

- **FR-TRK-001**: Timing by tracks is off for every event until one who may edit it switches it on.
- **FR-TRK-002**: Each timing stream keeps its program's priority, 50 when it names none; the device id
  `online-judge` is the site's own and no upload may name it ([protocols](protocols.md)).
- **FR-TRK-003**: A phone holds only a key of its own that sends for one entry of one event, which its member can
  take back on the site; signed in to the account, it holds a token that lists the member's entries and gets their
  keys, and nothing else, taken back on the site too.

## Key Entities

- **EventTracking**: event (one to one), on/off, the tracks' priority, who sees the riders, the secret link's key and
  its version, a mark's fields, the readers' delay and whether by movement, when a rider is silent, the margin,
  whether every day is a stage.
- **TrackerKey**: member, entry, the secret's hash, the phone's installation id, when made, last used, taken back.
- **TrackerCode**: member, entry (empty for the account's sign-in), the code's hash, the PKCE challenge (empty for the
  page's, always there for the account's), when made.
- **TrackerAccount**: member, the token's hash, the phone's installation id (one a phone, whoever signed it in: a
  sign-in to another account replaces the earlier member's), when made, last used.
- **Track**: event's tracking, entry (kept null when deleted), rider, the newest positions ahead of the pieces, the
  newest moment, the file's size; one an entry. Its file and its uploaded files leave the disk with it: when the rider's
  account is deleted (FR-012). The track is the rider's, so an event deleted on the site keeps its tracks (the
  maintainer, 2026-12-24); an event's row removed for good in the admin takes them.
- **TrackSource**: track, the phone's source (its installation id's first 12 digits), kind, its newest key, rank,
  how many pieces it said it has.
- **Piece**: track, source, number, held / refused / waiting and why, where its record lies, its checksum and length
  as sent, how many positions, its first and last moments and positions, how many mocked, after a break.
- **Gate**: kind, a line's ends or a circle's centre and radius, names in three languages, timing point and its way
  back's, categories, least pause, start, gives starts, burst's seconds and share, order.
- **Crossing**: track, phone, gate, direction, moment, whether it counts, whether a mocked position made it.
- **StreamChange**: a timing point of an event to be written (-1 its groups' starts), and when that was asked.
- **GroupStart**: start gate, category (none for an event without categories), moment.
- **TrackingInvite**: event's tracking, member, the key's version they came by.
- **LinePoint**: track, moment, place, after a break or hole.
- **ShownMarks**: event's tracking, level (editor or reader), when built, the riders given, each rider's shown moment.
- **TrackSource** of kind file: also the file's name and kind, its state (reading, added, differs, refused) and why,
  how long it overlaps the track held and the median distance there, whether the organizer said yes.
- **HelpCall**: track, key, phone, the phone's id of the call, when pressed, place, received, called off, answered and
  by whom, mailed.

## Not built yet

- Nothing of this area's plan.

## Local assumptions

- None.

## API gaps

- Opening an event's riders by their secret link: the settings, the member's code, keys and taking them back have
  their operations.

## Open Questions

- The burst's W and P have no default in the feature's spec: 60 s and 50 per cent were chosen while building.
- `recount` says `waiting` or `idle`; `running`, begun but not done, needs the moment a recount began kept.

- Whether a tap on the site's own page hands the tracker's link to the app on the Android versions it runs on is to
  be tried on phones; until then the pages hand it over by an intent address.
