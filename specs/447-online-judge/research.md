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

- **Decision**: one append-only file a track under the private media root (`TRACKS_DIR`, beside
  `RIDE_TRACKS_DIR`), each piece a framed record -- sequence number, length, checksum, body --, written and
  synced before the answer; one `Track` row holds the ranges of pieces held, the newest position and the
  counters. A finished track is rewritten once, sorted and packed like a virtual ride's (`trainer/tracks.py`).
- **Why**: a row a piece is 360 thousand rows an event, a file a piece as many files; the maintainer's rule is
  tracks on the disk. Append-only with a checksum survives a crash at any byte: a torn tail is dropped on the
  next read, and its piece, not being in the ranges, is asked for again.
- **Weighed**: pieces as `bytea` rows -- simplest to reason about, but 300 riders x 10 hours is several hundred
  megabytes in the database; a row a position -- eleven million rows an event.
- **Order of the two writes**: file first, then the row. A crash between leaves a record the row does not
  count; the phone sends the piece again, the file holds it twice, the reader takes the first.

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
  before it and the first of the piece after it, when the site holds them and no break lies between. A crossing
  is a row unique by (track, gate, direction, moment). Whether a crossing counts under the gate's least pause
  is decided by one pass over that rider's crossings of that gate in time order, run whenever one is added.
- **Why**: order of arrival must not change the result (SC-002); a unique row makes a repeat harmless; the
  pause is a rule over a handful of rows.
- **Weighed**: counting only a contiguous run from the track's start -- simpler, but a missing early piece would
  hold every later crossing back, against "the newest first".

## R6. From crossings to the timing streams

- **Decision**: after any change of an event's counted crossings the lines of the affected timing point are
  written anew from the rows, in time order, under the stream's lock, by the helpers `trainer/race.py` uses
  (`clock`, `_replace` -- moved to `protocols/streams.py` for both). The device is `online-judge`; its streams
  carry the event's tracks' priority. Lines are `bib#time#nextLap#`; the site writes `finish` for nothing -- the
  protocol generator counts the laps.
- **Why**: the stream is a snapshot by design (`client_revision`), and rewriting it from rows keeps it equal to
  them whatever happened in between.
- **Weighed**: appending a line a crossing -- cannot remove a line when a gate moves.
- **The bib**: from `IssuedBib` (state active) of the rider's registration; crossings of a rider without one
  wait as rows and enter the stream when the bib is given (a signal on `IssuedBib`).

## R7. A group's start

- **Decision**: for each group a start gate serves: among the counted crossings of that gate by the group's
  riders who have a track, in time order, the first stretch of W seconds that holds at least P per cent of them;
  the start is that stretch's first crossing. Kept as a `GroupStart` row and written as `group#time#` in the
  online judge's group-times stream. Counted again whenever a crossing of a start gate is added; it can move
  earlier while early pieces are still arriving, and the protocol generator reads the latest.
- **Why**: the maintainer's choice of 2026-12-14 (second round).

## R8. Priority on the timing streams

- **Decision**: `priority` (1-99) on `GroupTimesUpload`, `FinishTimesUpload`, `RemotePointUpload`, 50 when an
  upload names none; optional in the three uploads, always in the answers' `devices`. The start list keeps none.
- **Why**: FR-030/FR-031; older programs send and read as before.

## R9. Who sees what, and how late -- one module

- **Decision**: `tracking/access.py` answers for (reader, event): a level -- editor, reader, none -- and for a
  reader the delay and whether it counts movement only. Editors are `calendar_app.visibility.manages`; riders
  are the event's registrations not rejected; mentors by `accounts.managing.acts_for`; link holders by a
  `TrackingInvite` row whose key version equals the event's -- replacing the key raises the version and voids
  them all (FR-034). Every page and operation that shows a position, a track, a gate or a call asks this module
  and nothing else.
- **Why**: one rule, one place (constitution VIII; the maintainer's rule of rules in one place).

## R10. What a reader is shown

- **Decision**: computed on the site, never in the browser:
  - **the window**: from the first position within 500 m of a start gate serving the rider's group to the
    rider's crossing of their finish gate; kept on the track row, counted again at a recount;
  - **the delay**: the shown moment is now less the delay; with "movement only" it is the moment at which the
    rider's moving time was the delay less than it is now;
  - **movement**: the track's stays -- stretches in which every position is within 100 m of the stretch's first
    -- are kept on the track row as a short list, extended as pieces arrive in order; time inside a stay is not
    movement;
  - the reader gets the position at the shown moment and the track up to it.
- **Why**: the browser must never hold what the reader may not see (SC-007, SC-010).
- **Cost**: the event's marks for a level are built once and kept in the process's memory for ten seconds (one
  process, four threads); the answer to the client is `no-store`.

## R11. The maps

- **Decision**: Leaflet, as the event's map already is. The riders' layer polls
  `GET .../tracking/positions` every 15 s while the page is seen; a rider's track is fetched when their mark is
  opened, thinned on the site to a few hundred points. Full screen: the Fullscreen API where the browser has
  it for an element, else the map fixed over the page -- an iPhone's Safari has none. The gates' editor is the
  site's own small script on the same map: two taps for a line, a tap and a radius for a circle, handles to move.
- **Weighed**: Leaflet.draw -- a dependency for three shapes.

## R12. Calls for help

- **Decision**: a `HelpCall` row made once for the phone's own id of the call; a banner by a context processor
  for those who manage an event with an open call (one cheap query a page, cached a few seconds); an e-mail to
  the event's organizers -- its author and those who manage it by name, not every administrator -- in each
  one's language, sent once a call through the site's mail; the map's mark through R10 like any mark.
- **Why**: the maintainer's answers (second and third rounds).

## R13. A rider's track file

- **Decision**: `calendar_app/tracks.py` gains readers that keep each position's time for the formats that
  have it -- GPX, TCX, FIT -- and the app's own file; KML and GeoJSON carry no times and are refused with the
  reason. Against the track held: where the two overlap in time, the file's positions are compared with the
  track's at the same moments; a median distance over 200 m is "differs" and needs the organizer's yes to
  replace that stretch; otherwise the file fills only the time the track lacks. A file's positions come into
  the same store as pieces of their own source, so everything downstream is one path.
- **Spec**: FR-014 says "the formats the site reads for route tracks"; the plan narrows it to those of them
  that carry times.

## R14. Recounts

- **Decision**: a thread started by gunicorn as `trainer/sending.py`'s is, with its own lock in Postgres; the
  queue is a mark on the event's tracking row (`recount_asked_at`). It takes one event, reads its tracks one by
  one, sleeps between tracks, and gives way when the site is busy (a short pause after every track).
- **Why**: FR-032; a restart loses nothing, the mark is still there.

## R15. Limits

- **Decision**: a piece's size and count (R4); positions outside the event's days and margin refused; a key's
  requests limited by the site's existing per-client limits for the API, sized for a request every few seconds;
  the disk reserve of the gallery (`GALLERY_DISK_RESERVE_MB`) made one shared rule for both, and the
  administrators told when a tenth above it (the stats' disk tile already shows it).

## R16. Time

- **Decision**: positions and crossings are kept in UTC; lines in the streams are written in the event's time
  zone by `clock`, as the virtual race's are. No zone travels with marks (the maintainer, third round).

## R17. Reading 300 phones without slowing the site

- **Decision**: a piece's request does: auth by key (one indexed read, the key's use stamped at most once in
  15 minutes as app tokens are), decode, one file append with sync, one row update, the gates' check in memory
  (an event's gates cached in the process), and only when a crossing is found the rows and the stream. No
  request waits on a recount.
- **To measure before the first event**: the append's sync time on Render's disk under 300 phones (a script in
  quickstart.md).

## Open for the field tests (not blocking the plan)

- The satellite link's real speed, delay and breaks (the maintainer tests it with their own SIM).
- Whether a minute a piece is the right size on that link.
- How Android versions from 7.0 on keep the app alive (the app's own plan).
