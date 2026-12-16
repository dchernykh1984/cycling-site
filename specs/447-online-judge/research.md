# Research: decisions of the plan and their reasons

Each entry: the decision, why, and what else was weighed. Facts about the site are from its code on
2026-12-14 (main d6e60af4).

## R1. Where the feature lives

- **Decision**: a new app `tracking`; the API in `api/endpoints/tracker.py` (the phone) and
  `api/endpoints/event_tracking.py` (organizer and reader).
- **Why**: the feature has its own models, rules and pages; `trainer` is the virtual ride, `protocols` the
  uploaded results, `calendar_app` the events.
- **Weighed**: inside `protocols` (it owns the timing streams) -- but tracks, gates and the map are not
  protocols.

## R2. The phone's key

- **Decision**: a model of its own, `TrackerKey` -- a secret kept as its hash, a member, an event, the phone's
  installation id, when made, when last used, when taken back -- and an auth class of its own that opens the
  phone's operations and nothing else. A key is given for a one-time code that lives five minutes, as the
  desktop app's token is (`trainer/app_tokens.py`: `digest`, `s256`, the code's lifetime are reused):
  - the event's page button and its scanned code carry the code in a link the app opens (an Android App Link
    of the site's own address, so no other app takes it);
  - the app's own "Sign in" opens the site's sign-in in the browser with a challenge and comes back with a
    code, exchanged with the verifier (PKCE), as the desktop app does; the app's random `state` goes with the
    challenge and comes back in the link, so the app knows which code wants its verifier (the tracker's plan
    review, 2026-12-16: the button's link and the sign-in's are otherwise the same, and a wrong guess spends the
    code).
- **Why**: a key that can only send one rider's positions for one event is the least a lost or borrowed phone
  can leak; the desktop app's `AppToken` opens the virtual ride's API for the whole account and is the wrong
  size.
- **Weighed**: one token model with scopes -- a wider change to `AppTokenAuth` for no gain; the member's
  personal API token on the phone -- it opens the whole account.
- **Note**: a code shown on a screen can be photographed within its five minutes; what it gives is the right
  to send positions as that rider. The rider's keys are listed in the cabinet and on the event's page and can
  be taken back; a key ends by itself a week after its event's last day and margin, worked out from the
  event's dates when the key is used -- a postponed event keeps its keys --; until then a call for help is heard.
- **Not yet known**: whether a tap on the site's own page, and the sign-in's return, reach the app through the
  link alone on the Android versions the app runs on (7.0 and later). The first task of slice 2 is to try it
  on phones; the fallback is in the contract.

## R3. How a track is kept

- **Decision**: the positions in one append-only file a track under the private media root (`TRACKS_DIR`, beside
  `RIDE_TRACKS_DIR`), each piece a framed record -- source, sequence number, length, checksum, body. Beside it a
  row a piece, `Piece`: its source and number, where it lies in the file, its checksum, the moments and places
  of its first and last positions, whether it begins after a break. The file is never rewritten.
- **One writer at a time, one transaction**: whoever changes a track -- a piece's request, a file's reading, a
  recount -- first locks the `Track` row, and holds it only to write: a file is read and a recount counted
  outside it (R14). The lock is `FOR NO KEY UPDATE` (`select_for_update(no_key=True)`), so a call's row, which
  refers to the track, is never held by it. Then, for a piece: the record is appended and synced; in one database
  transaction the `Piece` row, the crossings the piece gives (R5) and the mark that the event's streams are to
  be written (R6) are saved. A crash before the commit leaves a record no row names: the phone, not seeing the
  piece in `held`, sends it again, the file holds it twice and the reader goes by the rows. A crash after the
  commit has lost nothing.
- **A new key for the same phone and entry** takes the older one's place: the site takes the older key back when
  it gives the new one, and `TrackSource.key` names the newest; calls are the source's, so `/tracker/state`
  answers those made with either.
- **What `held` is**: read from the `Piece` rows of the asking source; nothing keeps it a second time. A piece
  refused for good -- unreadable, or another of its number held -- has a row too, marked so and
  with no place in the file, so the phone is told not to send it again and the track can still be whole.
- **A piece sent again**: the same number with the same checksum and length changes nothing; with another it is
  refused (`conflict`).
- **Why**: the rows answer in one indexed read what three rules need -- the last position before a piece and
  the first after it (R5), whether a repeat is the same piece, and where a rider was at a moment (R10) --
  without reading the file in a request. A row is about a hundred bytes: 300 riders, 10 hours, a piece a minute
  are 180 thousand rows and some twenty megabytes an event; the positions themselves, the bulk, stay on the
  disk (the maintainer's rule of 2026-12-06).
- **Weighed**: ranges of pieces kept as JSON on the track row -- no index for R5 and R10, and two requests
  rewriting one JSON; pieces as `bytea` rows -- several hundred megabytes an event in the database; packing a
  finished track into one sorted file -- a rewrite that races an append already acknowledged, for a saving the
  first events do not need.

## R4. A piece on the wire

- **Decision**: JSON, optionally gzipped (`Content-Encoding: gzip`), columns of scaled whole numbers as
  differences from the one before -- the virtual ride tracks' own packing --: time in milliseconds (UTC, the
  satellites'), the phone's clock, latitude and longitude to 1e-6 degree, accuracy in metres, speed, battery,
  flags (mocked, after a break). At most 600 positions a piece, its body at most 16 KB gzipped and 64 KB unpacked (the
  contract); the app sends a minute at a time by default.
- **Why**: a minute at a position a second is about half a kilobyte gzipped -- one short request on a link of a
  few kilobits a second; JSON keeps the contract readable and testable on both sides.
- **Weighed**: a binary format (protobuf, CBOR) -- a third smaller, a dependency and a tool on both sides more;
  kept as a later version if the field tests ask (`v` in every piece).

## R5. Counting crossings as pieces arrive in any order

- **Each source by itself.** A crossing is found between two positions that follow each other in one source:
  inside a piece, or across the seam of a piece and the same source's piece of the next or the previous number,
  once both are held. A piece whose neighbour of that source is missing is checked up to its edge only: the hole
  is a break until the missing piece comes, and that piece's own check then takes its seams. Each pair of
  consecutive positions is checked once, when the second of the pieces holding them arrives; a break (the
  position's flag) ends a pair. Nothing is found across a hole or a break (FR-027).
- **A crossing** is a row of its source, unique by (source, gate, direction, moment).
- **Passings, and what counts**: a rider's crossings of one gate, in either direction, from all their sources, in time
  order, fall into passings -- a crossing and those after it within the gate's pause (the spec's edge case of a rider
  riding to and fro across a gate); a passing's direction is that of the crossing that counts. A gate where riders
  turn back within its pause counts one passing: its pause is set below the turn's time. Of a passing one crossing
  counts: that of the highest-ranked source, the earliest among equals; inside the time a file the organizer confirmed
  to replace covers, that file's crossings alone count. One pass over these few rows decides it, run whenever one is
  added or removed, and when a phone's piece comes to cover the moment of a filling file's crossing.
- **The ranks**, fixed whatever the order of arrival: phones by when their first key was made, the first the
  highest; a file that fills below every phone, its crossings counted only at moments no phone's positions cover
  (R13) -- where a phone covered the moment and found no crossing, the phone's word stands; a file confirmed to
  replace above every phone, a later one above an earlier.
- **The track shown** (R10) for a moment is the highest-ranked source that covers it, a replacing file's span
  its own.
- **Why**: order of arrival must not change the result (SC-002); a unique row makes a repeat harmless; the
  pause is a rule over a handful of rows. A crossing guessed across minutes of unknown road, and found again
  when that road arrives, would be two marks of one passing.
- **Weighed**: the piece before and after in time, whatever its source -- a straight line across a hole of
  missing pieces makes a crossing up; one merged track of every source -- its seams need positions from the
  middle of another source's piece, which a request does not read.

## R6. From crossings to the timing streams

- **Decision**: a request that adds or removes a counted crossing only marks the event's timing points as
  changed -- a `StreamChange` row a point, in the piece's own transaction (R3) --; a mark made while the
  thread writes outlives that writing. The background thread (R14) writes the marked points' lines anew from the
  rows, in time order, under the stream's lock, every few seconds -- well inside the minute of SC-005 --, by the
  helpers `trainer/race.py` uses (`clock`, `_replace`, moved to `protocols/streams.py` for both). The device is
  `online-judge`; its streams carry the event's tracks' priority. Lines are `bib#time#nextLap#`; the site writes
  `finish` for nothing -- the protocol generator counts the laps.
- **When it writes**: while the event has its upload token, is approved and not deleted -- `trainer/race.py`'s
  own rule, `writing` -- and has timing by tracks on. The marks are kept while it cannot, and written once it can:
  crossings found before the token exists reach the streams then (US3 scenario 5).
- **Why**: a piece's request then costs only that piece's work (FR-032), whatever the size of the stream; the
  stream is a snapshot by design (`client_revision`), and writing it from the rows keeps it equal to them.
- **Weighed**: writing the stream inside the piece's request -- a stream of thousands of lines rewritten for
  one crossing, in a request of a slow link; appending a line a crossing -- cannot remove a line when a gate
  moves.
- **A change of the tracks' priority** is written to the online judge's streams with a `client_revision`
  raised, lines unchanged, so the protocol generator sees it -- by a write of its own, since `_replace` raises the
  revision only for other items; and the online judge's stream rows are made with the tracks' priority, not
  `_stream`'s default. An upload by the event's token naming the device
  `online-judge` is refused: the id is the site's own.
- **A deleted entry or account**: a deletion of an entry -- outright, its bibs going with it, which calls no
  bindings' recompute -- or of an account marks the event's points as changed after its commit, so the rider's
  lines leave the streams.
- **A rejected entry**: riders are the entries not rejected (R9): its crossings are written into no stream, and
  its rejection -- or its letting in again -- marks the event's points as changed after its commit, so its lines
  leave the streams, or come back.
- **The bib**: from `IssuedBib` (state active) of the rider's registration; crossings of a rider without one
  wait as rows. A change of the event's bibs marks its points as changed once its transaction commits -- one
  mark, not a signal a row.

## R7. Groups, and a group's start

- **A rider's group** is their registration's category, as the virtual race takes it (`trainer/race.py`
  `group_of`): the category's name on one line, or `1` for an event without categories. A gate keeps the
  categories it serves, not their names, so a renamed category goes on being served; the name is taken when a
  line is written. The start list of the event must name its groups as its categories are named -- as it does
  when StartProtocolMaker takes its riders from the site's registrations; the settings page says so beside the
  gates.
- **A group's start**: for each category a start gate serves: among the counted crossings of that gate by the
  category's riders who have a track, in time order, the first stretch of W seconds that holds at least P per
  cent of them; the start is that stretch's first crossing. Kept as a `GroupStart` row and written as
  `group#time#` in the online judge's group-times stream. Worked out by the background thread (R14) when the
  crossings of a start gate changed, or the gate's `burst_s`, `burst_percent`, `starts_groups`, `is_start` or
  categories changed, or a gate giving starts was deleted -- for the categories it served before and after -- the groups' starts have a `StreamChange` of their own --, never in a
  request, where two riders' pieces would race on one start. It can move earlier while early pieces are still
  arriving, and the protocol generator reads the latest.
- **One start gate gives a category its start**: two gates that give starts may not serve one category.
- **Why**: the maintainer's choice of 2026-12-14 (second round).

## R8. Priority on the timing streams

- **Decision**: `priority` (1-99) on `GroupTimesUpload`, `FinishTimesUpload`, `RemotePointUpload`, 50 when an
  upload names none; optional in the three uploads, always in the answers' `devices`. The start list keeps none.
- **Why**: FR-030/FR-031; older programs send and read as before.

## R9. Who sees what, and how late -- one module

- **Decision**: `tracking/access.py` answers for (reader, event): a level -- editor, reader, none -- and for a
  reader the delay and whether it counts movement only. Editors are those the site lets edit the event and
  hold its upload token, `calendar_app.visibility.can_manage_or_own` -- its author whatever their role,
  administrators and up; riders are the event's registrations not rejected; mentors by
  `accounts.managing.acts_for`; link holders by a
  `TrackingInvite` row whose key version equals the event's -- replacing the key raises the version and voids
  them all (FR-034). Every page and operation that shows a position, a track, a gate or a call asks this module
  and nothing else. Editors are asked first (`can_manage_or_own`, a hidden event's author included); everyone else must
  be let open the event's page by its own rule, `can_open` -- a deleted event nobody, one not approved only its
  reviewers, a hidden or invite-only one only those it lets in --, so a rider's place is never shown where the event
  itself is not. On an invite-only event the secret link lets in only those the event already lets in, and the
  settings page says so beside the link.
- **Why**: one rule, one place (constitution VIII; the maintainer's rule of rules in one place).

## R10. What a reader is shown

Computed on the site, never in the browser, by the background thread (R14): every few seconds it brings each
changed track's stays and window up to date (`analysed_to`) and builds, for each event and each level of
reader, the marks that level is given; a reader's request only reads what was built. What the thread has not
yet reached, and any stretch the site holds no positions for, is unknown.

- **A stay** is a stretch of at least five minutes in which every position lies within 100 m of the stretch's
  first. Shorter than that it is riding: a rider at speed is never within 100 m of one place for five minutes.
- **Movement** is time covered by positions and outside stays. Unknown time is not movement.
- **Positions ahead of the track**: the newest positions told with the phone's exchanges and not yet covered by
  pieces are kept, the latest two hundred of them (`Track.ahead`), and dropped as pieces cover them. They are
  looked through for the rider's start and finish gates as they come, each with the one before it -- coarsely,
  a position an exchange --: a finish found there closes the window at once, until the pieces put its moment
  right, and a reader is never shown a position ahead of the track past it. A lap's crossing of a finish line
  holds a reader's view there too, for the minute until its piece is read; a start gate's crossing within its pause
  of the window's opening is the rider rolling over the line at the start. The analysis reads only positions inside
  the event's days as they are now -- a postponed event's old day opens no window -- and none stamped ahead of the
  site's clock; a reader is never given a place from before the window's opening.
- **The shown moment** for a reader: now less the delay; with "movement only", the latest moment at which the
  rider's moving time, counted from the window's opening, was at least the delay less than it is at the end of what
  is analysed -- always inside the track. A reader is given a rider only once the shown moment has reached the
  window's opening (`shown_from`): what came before it -- a ride from home to the start -- is never shown. "Movement
  only" needs a delay of at least five minutes, a stay's least length: with less, the first minutes of a camp would
  count as riding and be shown. The settings refuse less. The reader is given the last position at or before the
  shown moment -- of the track, or, with the plain delay, of the positions ahead of it too --, the track up to that
  moment and the positions ahead of it up to that moment as points. With no delay that is the newest position, at
  once (FR-009).
- **While a track's analysis is set back**, readers keep what was last built for that rider, cut at the earlier
  of the old closing and their shown moment: nothing new is shown until the analysis catches up, and a rider does
  not vanish from the map for the minutes it takes.
- **The window** a reader sees a rider in:
  - it opens at the rider's first position within 500 m of a start gate serving their group (`Gate.is_start`).
    A rider whose group has no start gate is not shown to readers at all, and the settings page says so: a
    start gate may be set for the window alone, giving no group starts, where a judge gives the starts;
  - it closes at the first of: the rider's finish; the word of every phone of the rider that its recording
    ended (a phone that sends a piece after that word takes the word back); the end of the event's days and
    margin;
  - **the rider's finish** is as many counted crossings of their finish gate after their start as their laps: their
    start-list line's (field 3, read as the generator reads it: a whole number, else 1), else their category's (one
    where it names none). **Their start** is their group's start plus their own start delay from the
    event's start list (a time trial's), as the generator takes it (`calculator.py`: the group's start and
    `start_delay`): the start list's lines as the generator merges them, devices in id order, a rider's first line
    found by their `r<registration>` reference, else by their bib, its time shift (field 9 counted from 0, as the
    generator and `event_photos/bindings.py` count; `D HH:MM:SS.mmm` as StartProtocolMaker writes it, `H:MM:SS` as `trainer/race.py`
    does -- read as the generator's `parse_time_string` reads it: an optional day, then `H:M` with optional seconds
    and fraction, a bare `0` for none) read by the start list's parser in `event_photos/bindings.py`, which reads the
    bibs and references today; a start-list upload sets back only the tracks of the riders whose start it changed --
    their line's time shift, laps, group or bib, or the line added or removed --, compared with the lists held before
    (R14) -- the group's start where the site knows one -- the group's line in the event's group-times streams, the online judge's `GroupStart` among them at
    the tracks' priority, of the smallest priority number among the devices that give that group, chosen a group at
    a time -- two devices of that number: the first line in the streams' order, devices by id, as the generator takes
    it --, as the protocol generator chooses it (a
    line the site cannot place in time is not used; another device's line is read as the event's zone's standard
    time -- its offset without the summer hour --, as the generator reads a chronometer's mark (its R7), the online
    judge's and a virtual race's own lines as the event's wall time, as `clock` writes them; a chronometer whose
    summer box is ticked is an hour late in summer, here as in the generator) --, else their first counted crossing of a start gate of their
    group: a start at will, as the generator's Custom Start takes the earliest mark. Where the finish gate is itself
    a start gate of the group, a crossing of it within the gate's pause after the start is the rider rolling over
    the line, not a lap -- by its time, not by being the first: a front-row rider already past the line at the gun
    has none. Passes before the start count for nothing: a rider early at a start on the finish line is not finished
    there.
- **What a reader sees at a closing** -- never ahead of their shown moment:
  - the finish: once now less the delay, by the clock, has passed the finish, the reader sees the rider as
    finished and the whole track to the finish -- whatever "movement only" says, the finish line being no
    secret and nothing after it being shown;
  - the recording ended, or the event's days over: the reader's view simply stops where their shown moment
    stops; `stopped` is told only once the shown moment has reached the closing. With "movement only" it never
    does while the rider stays where they stopped -- a camp is not shown;
  - **hidden by an editor** (`hidden_at`): the rider leaves the readers' answers altogether -- no mark, no
    track -- until shown again.
- **What a late reader is not told**: a reader with a delay gets no `silent_s`, and with "movement only" no
  moment of the position shown: either would say what the rider is doing now. The page says the map is late.
- **Editors** see every rider's whole track and newest position at once, whatever the window and the delay.
- **Why**: the browser must never hold what the reader may not see (SC-007, SC-010), and what is not known must
  err on the side of showing less.
- **Where it is kept**: the thread saves what it builds in a row an event and a level of reader (`ShownMarks`),
  and a reader's poll reads that row, kept a few seconds in the process that serves it -- so any number of
  processes may serve readers, the thread's lock keeping one builder. A rider's thinned line is kept as rows
  appended as the positions come (`LinePoint`): a point every 250 m or five minutes, whichever is first, and at each
  break or hole of missing pieces, marked so no line is drawn across it -- a rule that never looks ahead, so what is
  shown of it does not depend on what is not yet shown, and no long value is written again for every piece. Each
  rider's shown moment for a level is kept in the same `ShownMarks` row, never served, and `GET /tracks` reads the
  points of the window up to it: no reader's request reads a file. Editors get every point.
- **Cost**: the thread reads, for a changed track, the new positions once; a reader's poll is a read of one
  row, or of the process's copy of it. The answer to the client is `no-store`.
- **The laps are for showing only**: the protocol generator decides who finished.

## R11. The maps

- **Decision**: Leaflet, as the event's map already is. The riders' layer polls
  `GET .../tracking/positions` every 15 s while the page is seen; a rider's track is fetched when their mark is
  opened, thinned on the site to a few hundred points. Full screen: the Fullscreen API where the browser has
  it for an element, else the map fixed over the page -- an iPhone's Safari has none. The gates' editor is the
  site's own small script on the same map: two taps for a line, a tap and a radius for a circle; a gate's place is
  set again by its taps after "Change" (no handles to drag), and a tap on a gate shows its name, setting no place.
- **Weighed**: Leaflet.draw -- a dependency for three shapes.

## R12. Calls for help

- **Decision**: a `HelpCall` row made once for the phone's own id of the call, taken whenever the key is good
  (the contract), keeping the newest place its requests tell, with that place's own time (`place_at`): a call
  pressed with an old place or none -- before Start, the satellites not found yet -- is put right by the fresh fix
  the phone sends next (the tracker's plan review, 2026-12-16). The settings page and the API give the place's
  time with the place.
  - **Open** is a call neither answered by an editor nor called off by its rider. A call called off stays in
    the event's list, marked so; the banner and the map's mark go when it is called off or answered.
  - **The banner**: every page of one who may edit an event that has timing by tracks on, or had it and whose
    keys can still bring a call -- until a week after its last day and margin, the keys' own span (R2) --,
    carries a small script that asks `GET /api/v1/tracking/help/open` when the page
    loads and every 30 seconds while it is seen, so a call reaches a page already open (SC-008) -- also when
    timing by tracks was switched off before the call came. Other members' pages carry nothing.
  - **The e-mail**: to the event's organizer -- its author, the one the site knows the event by --, in their
    language, once a call. The background thread (R14) sends it, not the phone's request, and tries again
    until it is sent (`mailed_at`). The site has no other named organizers of an event; administrators see the
    banner. An event with no author -- the account deleted, `submitted_by` set null -- has no one to mail: the call's
    `mailed_at` is set with nothing sent, so the thread stops trying, and the call stays on the banner of the
    administrators, who may edit every event. The mail gives the place's time and the call's, each with its clock
    named; when it told no place, or one older than a minute at the press, the first newer place sends one more mail
    with it, while the call is open (`mailed_place_at`, `remailed_at`). A call its rider called off before its mail
    sends none; one called off after it sends that it was called off, once (`off_mailed_at`).
  - **The banner** is drawn with the page, its open calls on the reader's clock, a call not today's with its day;
    its script redraws it only when the calls change, so nothing below moves once the page is drawn.
  - **The map's mark** through R10 like any mark.
- **Why**: the maintainer's answers (second and third rounds).

## R13. A rider's track file

- **Decision**: `calendar_app/tracks.py` gains readers that keep each position's time for the formats that have it
  -- GPX, TCX, FIT -- and the app's own file (the tracker app's `contracts/ride-file.md`): UTF-8, a first line `#
  ride-track v1 event=<id> entry=<id> source=<id>` -- `key=value` words, a key the site does not know ignored; `event` and `entry`, where given, must be the
  upload's event and registration, else the file is refused with the reason `another_ride`, and a file without them
  is taken --,
  then a line a position -- the satellites' time in milliseconds since 1970 (UTC), latitude and longitude in
  millionths of a degree, accuracy in metres, speed in tenths of a metre a second, battery in per cent, flags (bit 0
  mocked, bit 1 after a break), each followed by `#` --, a line not whole or beginning with `#` skipped, a field
  after the seventh ignored; KML and GeoJSON carry no times and are refused with the reason. The route readers' own
  limits (10 MB, thinned to a few metres) are the map's and do not apply: a rider's file is taken up to 50 MB, every
  position kept -- the readers' cap of points read (`_MAX_POINTS_READ`) is the map's and is lifted for it.
- **Read in the background**: the upload's request only stores the file and answers `reading`; the background thread
  (R14) reads it and compares it with the track held outside the track's lock, in slices between its rounds -- the
  readers for a rider's file stream it (GPX and TCX by `iterparse` on the file itself, FIT by the site's own `_fit`
  reader made to read record by record, the app's file line by line -- no new dependency), keeping times, so a 50 MB
  file never sits whole in memory --, and either adds it -- the lock taken only to append its records and rows -- or
  leaves it as `differs`. The watch list shows which. A day of positions is too much work for a request.
- **Against the track held**: where the two overlap in time, the file's positions are compared with the
  track's at the same moments; a median distance over 200 m is `differs` and needs the organizer's yes, which
  makes the file a source ranked above the others for the time it covers (R5); otherwise the file is a source
  ranked below them and fills only the time they lack. Nothing held is deleted either way.
- **Spec**: FR-014 names the formats "that carry the positions' times".

## R14. The background thread: analysis, streams, recounts

- **Decision**: one thread started by gunicorn as `trainer/sending.py`'s is, with its own lock in Postgres. Every
  few seconds, for each event with timing by tracks on and something new -- for what readers are shown, also with
  nothing new until the event's days, margin and delay are past, since a delay and the silent mark move with the
  clock alone (R10) -- and for any event with a call not yet mailed, timing on or off, for the e-mails alone --: it brings each changed track's stays
  and window up to date (R10), works out the groups' starts (R7), writes the timing points marked as changed
  (R6), builds what each level of reader is shown (R10), sends the calls' e-mails (R12), and, where a recount is
  asked -- the event's (`EventTracking.recount_asked_at`) or one track's (`Track.recount_asked_at`) --, reads those
  tracks one by one and counts their crossings again.
- **Long work between rounds**: each round first writes the marked streams, the groups' starts, what readers are
  shown and the calls' e-mails; a recount, a file's reading and an analysis set back to its beginning then get a few
  seconds, a track (or a slice of a file) at a time, and go on in the next round -- so a whole event's recount or
  re-analysis never holds the streams, the maps or a call back for minutes. A change of the delay alone needs no
  re-analysis: only what readers are shown is built again. After each slice the thread sleeps a moment, so the
  request threads get the interpreter (one process, the GIL): measured under load (quickstart 7, a gate moved
  mid-race); a worker process of its own is no way out -- a Render disk attaches to one service, and the track files
  are on the web service's --, so if pages slow past SC-006 the slices shrink and the pauses grow, and the
  maintainer is told before the first event. An organizer's new recount while one runs starts it again from the
  first track.
- **No long work under a track's lock**: a recount counts a track's crossings outside the lock and writes them
  under it, comparing the pieces it read with those now held (one added meanwhile is counted on top). A phone's
  piece waits for a track's lock two seconds at most (`lock_timeout`) and is answered `later` with `busy` past
  them; its newest position is dropped for that exchange, its call taken as always.
- **The analysis's progress**: every set-back raises the track's `analysis_version`; the thread advances
  `analysed_to` and the window (`shown_from`, `shown_to`) with a compare-and-set on the version it read -- a value
  alone would not tell two clears apart --; a set-back meanwhile wins, and the thread works the track again from
  what is now held.
- **What is worked out again**: a change of the event's gates -- a gate's timing point changed alone marks its old
  and its new point --, of a rider's category, of the event's days, its place (whose zone the days are in) or its
  margin, and a recount set the analysis back -- of every track of the event, or of the one track --
  to its beginning (`analysed_to` cleared). A group's start that moves (a `GroupStart`, or the group's line in
  another device's group-times stream) and a start-list upload, for the event's tracks, and a change of a category's
  laps, for that category's tracks, work out only the finish and the window's end again (`Track.finish_asked_at`),
  from rows, reading no track's file (R10); a
  category renamed marks the groups' starts as changed (point -1), its name being in their lines. A change of a
  gate (but its names and its order on the page), of the event's days, its margin (the tracking settings) or its
  place (whose zone moves the days' bounds in UTC) also asks a recount of the event (`recount_asked_at`), positions now in or out of the days being counted again; a rider
  moved to another category asks a recount of their track (`Track.recount_asked_at`) and marks the points of the gates serving either
  category and the groups' starts (-1) as changed. A change of the delay alone builds only what readers are
  shown again. A piece that
  fills a hole behind `analysed_to` sets it back to the piece's first moment. The thread then works the stays,
  the window and what readers are shown out again.
- **Why**: FR-032; a restart -- the nightly deploy in the middle of a ride of several days -- loses nothing: the
  marks are rows, and the thread goes on from them.

## R15. Limits

- **A piece**: its size and count (R4); positions outside the event's days and margin dropped.
- **Requests**: the site has no limit of requests a client today. The phone's operations get one of their own, a
  key: an allowance kept in the process's memory -- 30 requests, one more every two seconds --, answered with 429
  past it. A phone sends an exchange every 15 s while it records and, after a gap, its backlog at once in pieces of
  up to 600 positions: a ten-hour gap is 60 requests, sent in about a minute. A key, not an address: the phones of
  one event may all come through one operator's address. A request carrying a call for help is counted but never
  refused.
- **The disk**: the site's one rule for it, `cycling_site.storage.has_room`, asked for a rider's file too (its
  upload refused with the reason where it says no), and -- the media disk keeps
  `MEDIA_DISK_RESERVE_MB` free, 500 by default --, asked before a piece is appended; where it says no the piece is
  answered `later` with `disk_full` and the exchange's other parts are taken (FR-013). The administrators are told
  through the site's alarms when the room left for tracks falls under a tenth of the disk.
- **Room for the first event**: the disk is about 1 GB and the reserve half of it, so what is free for every
  upload together is what the other files leave of the other half. An event of 300 riders for 10 hours is
  estimated at about 90 MB of positions, the pieces' bodies kept gzipped as R4 sizes them (half a kilobyte a
  minute). To measure before the first event: the room free above the reserve,
  and a real hour's file size.

## R16. Time

- **Decision**: positions and crossings are kept in UTC; lines in the streams are written in the event's time
  zone by `clock`, as the virtual race's are. No zone travels with marks (the maintainer, third round).

## R17. Reading 300 phones without slowing the site

- **Decision**: a piece's request does: auth by key (one indexed read, the key's use stamped at most once in
  15 minutes as app tokens are), the key's allowance (R15), decode, the track row's lock, one file append with
  its sync, the gates' check in memory against the piece and its neighbours' edge positions (an event's gates
  cached in the process), and one transaction: the `Piece` row, the crossings found and the mark of the timing
  points changed. Streams, stays, windows and recounts are the background thread's (R14). No request waits on
  it.
- **A slow body**: the site has four threads, and a request whose body trickles in over a thin link holds one
  while it does. A minute's piece is about half a kilobyte and travels in one or two packets; the app is to
  keep to that size on a thin link, the 16 KB being a ceiling for a good one. Whether the proxy in front of the
  site hands a request on only when its body is whole is not known and is to be measured.
- **To measure before the first event**: the append's sync time on Render's disk under 300 phones, and how
  many of the four threads 300 phones on a link of a few kilobits a second keep busy (scripts in
  quickstart.md).

## R18. The switch on the event's form, and the assistant's question

- **The assistant as it is** only fills the event's form (`assistant/conversations.py`: its answer's `set`); the
  form's own button saves, and while an event is being added no event exists yet.
- **Decision**: the event's form gets one more box, "Timing by tracks", beside "Registration" -- the same
  switch as the event's page has. Saving the form makes or changes the event's `EventTracking` row. The
  assistant asks about it and ticks the box, as it fills any other field, and says where the settings will be:
  on the event's page, once the event is saved (US8).
- **When it asks**: for an event whose last day is after its first, and for one of a discipline marked
  `suggests_tracking` -- a new box on `Discipline`, set by the administrators in the site's data (the
  maintainer names adventure races); no sport is written into code (constitution VI).
- **Files**: the event skills of the assistant (`assistant/skills/event/`), `specs/site/assistant.md`.

## Open for the field tests (not blocking the plan)

- The satellite link's real speed, delay and breaks (the maintainer tests it with their own SIM).
- Whether a minute a piece is the right size on that link.
- How Android versions from 7.0 on keep the app alive (the app's own plan).
