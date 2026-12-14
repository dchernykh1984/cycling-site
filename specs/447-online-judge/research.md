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
    code, exchanged with the verifier (PKCE), as the desktop app does.
- **Why**: a key that can only send one rider's positions for one event is the least a lost or borrowed phone
  can leak; the desktop app's `AppToken` opens the virtual ride's API for the whole account and is the wrong
  size.
- **Weighed**: one token model with scopes -- a wider change to `AppTokenAuth` for no gain; the member's
  personal API token on the phone -- it opens the whole account.
- **Note**: a code shown on a screen can be photographed within its five minutes; what it gives is the right
  to send positions as that rider. The rider's keys are listed in the cabinet and on the event's page and can
  be taken back.

## R3. How a track is kept

- **Decision**: the positions in one append-only file a track under the private media root (`TRACKS_DIR`, beside
  `RIDE_TRACKS_DIR`), each piece a framed record -- source, sequence number, length, checksum, body. Beside it a
  row a piece, `Piece`: its source and number, where it lies in the file, its checksum, the moments and places
  of its first and last positions, whether it begins after a break. The file is never rewritten.
- **One writer at a time, one transaction**: whoever changes a track -- a piece's request, a file's reading, a
  recount -- first locks the `Track` row. Then, for a piece: the record is appended and synced; in one database
  transaction the `Piece` row, the crossings the piece gives (R5) and the mark that the event's streams are to
  be written (R6) are saved. A crash before the commit leaves a record no row names: the phone, not seeing the
  piece in `held`, sends it again, the file holds it twice and the reader goes by the rows. A crash after the
  commit has lost nothing.
- **What `held` is**: read from the `Piece` rows of the asking source; nothing keeps it a second time.
- **A piece sent again**: the same number with the same checksum and length changes nothing; with another it is
  refused (409).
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
  flags (mocked, after a break). At most 600 positions and 16 KB a piece; the app sends a minute at a time by
  default.
- **Why**: a minute at a position a second is about half a kilobyte gzipped -- one short request on a link of a
  few kilobits a second; JSON keeps the contract readable and testable on both sides.
- **Weighed**: a binary format (protobuf, CBOR) -- a third smaller, a dependency and a tool on both sides more;
  kept as a later version if the field tests ask (`v` in every piece).

## R5. Counting crossings as pieces arrive in any order

- **Decision**: a piece is checked against the event's gates together with the last position of the piece
  before it in time and the first of the piece after it -- both read from their `Piece` rows --, where no break
  lies between. A crossing is a row unique by (track, gate, direction, moment). Whether a crossing counts under
  the gate's least pause is decided by one pass over that rider's crossings of that gate and direction in time
  order, run whenever one is added.
- **Two sources of one rider** -- two phones, a phone and a file -- may cover the same time. Each source has a
  rank, set when it first appears and raised above the others only by a file the organizer sends to replace;
  for any moment the positions of the highest-ranked source that covers it are the track. The result does not
  depend on which arrived first.
- **Why**: order of arrival must not change the result (SC-002); a unique row makes a repeat harmless; the
  pause is a rule over a handful of rows.
- **Weighed**: counting only a contiguous run from the track's start -- simpler, but a missing early piece would
  hold every later crossing back, against "the newest first".

## R6. From crossings to the timing streams

- **Decision**: a request that adds or removes a counted crossing only marks the event's timing points as
  changed, in its own transaction. The background thread (R14) writes the marked points' lines anew from the
  rows, in time order, under the stream's lock, every few seconds -- well inside the minute of SC-005 --, by the
  helpers `trainer/race.py` uses (`clock`, `_replace`, moved to `protocols/streams.py` for both). The device is
  `online-judge`; its streams carry the event's tracks' priority. Lines are `bib#time#nextLap#`; the site writes
  `finish` for nothing -- the protocol generator counts the laps.
- **When it writes**: while the event has its upload token, is approved and not deleted -- `trainer/race.py`'s
  own rule, `writing` -- and has timing by tracks on.
- **Why**: a piece's request then costs only that piece's work (FR-032), whatever the size of the stream; the
  stream is a snapshot by design (`client_revision`), and writing it from the rows keeps it equal to them.
- **Weighed**: writing the stream inside the piece's request -- a stream of thousands of lines rewritten for
  one crossing, in a request of a slow link; appending a line a crossing -- cannot remove a line when a gate
  moves.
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
  `group#time#` in the online judge's group-times stream. Counted again whenever a crossing of a start gate is
  added; it can move earlier while early pieces are still arriving, and the protocol generator reads the latest.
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
  and nothing else.
- **Why**: one rule, one place (constitution VIII; the maintainer's rule of rules in one place).

## R10. What a reader is shown

Computed on the site, never in the browser, from what the background thread has worked out of each track
(`analysed_to`): its stays and its window. The thread goes over a track's new positions in time order every few
seconds; what it has not yet reached, and any stretch the site holds no positions for, is treated as unknown.

- **A stay** is a stretch of at least five minutes in which every position lies within 100 m of the stretch's
  first. Shorter than that it is riding: a rider at speed is never within 100 m of one place for five minutes.
- **Movement** is time covered by positions and outside stays. Unknown time is not movement: a hole in the
  track, or the stretch between the track's end and a newest position sent ahead of it, never moves a reader's
  view forward.
- **The shown moment** for a reader: now less the delay; with "movement only", the latest moment at which the
  rider's moving time was at least the delay less than it is at the end of what is analysed. The reader is
  shown the last position the site holds at or before that moment, and the track up to it; a newest position
  sent ahead of the track is shown to editors only.
- **The window** a reader sees a rider in:
  - it opens at the rider's first position within 500 m of a start gate serving their group; where the event
    has no such gate, at the rider's first position inside the event's days -- and the settings page says that
    riders are then shown from wherever they started the app;
  - it closes at the first of: the rider's finish -- as many counted crossings of their finish gate after the
    window opened as their category has laps (one where it names none; a crossing within the gate's pause of
    the window's opening is the start, not a lap) --; the app's word that the recording ended; an editor
    stopping the showing of that rider (`hidden_at`); the end of the event's days and margin;
  - after it closes the reader sees the rider as finished or stopped, at the place and moment it closed.
- **Editors** see every rider's whole track and newest position at once, whatever the window and the delay.
- **Why**: the browser must never hold what the reader may not see (SC-007, SC-010), and what is not known must
  err on the side of showing less -- a camp behind a hole in the track stays hidden.
- **Cost**: a reader's marks for an event are built from the rows -- a track's window and stays, the `Piece`
  holding the shown moment -- once for a level and kept in the process's memory for ten seconds; only the piece
  holding the shown moment is read from the file. The answer to the client is `no-store`.
- **The laps are for showing only**: the protocol generator decides who finished; the site's count of laps
  closes a window and nothing else.

## R11. The maps

- **Decision**: Leaflet, as the event's map already is. The riders' layer polls
  `GET .../tracking/positions` every 15 s while the page is seen; a rider's track is fetched when their mark is
  opened, thinned on the site to a few hundred points. Full screen: the Fullscreen API where the browser has
  it for an element, else the map fixed over the page -- an iPhone's Safari has none. The gates' editor is the
  site's own small script on the same map: two taps for a line, a tap and a radius for a circle, handles to move.
- **Weighed**: Leaflet.draw -- a dependency for three shapes.

## R12. Calls for help

- **Decision**: a `HelpCall` row made once for the phone's own id of the call.
  - **The banner**: every page of one who may edit an event with timing by tracks on carries a small script
    that asks `GET /api/v1/tracking/help/open` when the page loads and every 30 seconds while it is seen, so a
    call reaches a page already open (SC-008); other members' pages carry nothing.
  - **The e-mail**: to the event's organizer -- its author, the one the site knows the event by --, in their
    language, once a call, through the site's mail. The site has no other named organizers of an event;
    administrators see the banner.
  - **The map's mark** through R10 like any mark.
- **Why**: the maintainer's answers (second and third rounds).

## R13. A rider's track file

- **Decision**: `calendar_app/tracks.py` gains readers that keep each position's time for the formats that
  have it -- GPX, TCX, FIT -- and the app's own file; KML and GeoJSON carry no times and are refused with the
  reason. The route readers' own limits (10 MB, thinned to a few metres) are the map's and do not apply: a
  rider's file is taken up to 50 MB, every position kept.
- **Read in the background**: the upload's request only stores the file and answers `reading`; the background
  thread (R14) reads it, compares it with the track held and either adds it or leaves it as `differs`. The
  watch list shows which. A day of positions is too much work for a request.
- **Against the track held**: where the two overlap in time, the file's positions are compared with the
  track's at the same moments; a median distance over 200 m is `differs` and needs the organizer's yes, which
  makes the file a source ranked above the others for the time it covers (R5); otherwise the file is a source
  ranked below them and fills only the time they lack. Nothing held is deleted either way.
- **Spec**: FR-014 names the formats "that carry the positions' times".

## R14. The background thread: analysis, streams, recounts

- **Decision**: one thread started by gunicorn as `trainer/sending.py`'s is, with its own lock in Postgres. Every
  few seconds, for each event with timing by tracks on and something new: it brings each changed track's stays
  and window up to date (R10), writes the timing points marked as changed (R6), and, where a recount is asked
  (`recount_asked_at`), reads the event's tracks one by one and counts their crossings and the groups' starts
  again. Each track is done under its row's lock in a transaction of its own, so a piece arriving for it waits
  a moment and is then counted on top; the thread pauses after every track.
- **Why**: FR-032; a restart -- the nightly deploy in the middle of a ride of several days -- loses nothing: the
  marks are rows, and the thread goes on from them.
- **One process**: the caches of R10 and R17 live in the site's one process (`gunicorn.conf.py` sets threads
  and no workers). With more workers they would only cost more; the thread's lock already keeps it single.

## R15. Limits

- **A piece**: its size and count (R4); positions outside the event's days and margin dropped.
- **Requests**: the site has no limit of requests a client today. The phone's operations get one of their own,
  a key: a small allowance kept in the process's memory, sized for a request every few seconds, answered with
  429 past it. A key, not an address: the phones of one event may all come through one operator's address.
- **The disk**: the site's one rule for it, `cycling_site.storage.has_room` -- the media disk keeps
  `MEDIA_DISK_RESERVE_MB` free, 500 by default --, asked before a piece is appended; refused with 507 where it
  says no (FR-013). The administrators are told through the site's alarms when the room left for tracks falls
  under a tenth of the disk.
- **Room for the first event**: the disk is about 1 GB and the reserve half of it, so what is free for every
  upload together is what the other files leave of the other half. An event of 300 riders for 10 hours is
  estimated at 50 to 70 MB of positions. To measure before the first event: the room free above the reserve,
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
- **To measure before the first event**: the append's sync time on Render's disk under 300 phones (a script in
  quickstart.md).

## Open for the field tests (not blocking the plan)

- The satellite link's real speed, delay and breaks (the maintainer tests it with their own SIM).
- Whether a minute a piece is the right size on that link.
- How Android versions from 7.0 on keep the app alive (the app's own plan).
