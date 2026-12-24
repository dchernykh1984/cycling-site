# Contract: the organizer's and the reader's operations

Base: `/api/v1/competitions/{id}/tracking/`. Authorized as the rest of the site's API (session or personal
token); the riders' operations -- positions, tracks, gates -- also answer a visitor who is not signed in where
the event lets everyone see the riders, as the site's other public reads do. "Editor" is one who may edit the
event. Every answer that carries a position, a track, a gate or a call
is `Cache-Control: no-store`. Every operation is 404 for an event the asker may not see at all.

## Settings (editor)

- `GET /` -> `{ enabled, priority, audience, link, mark_fields, delay_s, delay_moving_only, silent_after_s,
  margin_h, stages_by_day, recount: "idle" | "waiting" }`; `link` is the secret link, given to editors only. `recount` is
  `waiting` from the ask until every track is counted again; a `running` apart from it would need the moment a
  recount began kept, which the site does not keep (specs/site/tracking.md, API gaps).
- `PUT /` -- any of those but `link` and `recount`. Switching `enabled` on needs nothing else; with it off no
  piece is taken (FR-001, FR-003). `delay_moving_only` is refused with a `delay_s` under 300 s, a stay's least
  length.
- `POST /link` -- a new key: the old link opens nothing and those who came by it see the riders no more
  (FR-034).
- `POST /recount` -- ask for the crossings to be counted again. It also happens by itself: for the whole event
  after a change of a gate (but its names and order), of the event's days, margin or place, whose positions now in
  or out are counted again, or of whether every day is a stage (the groups' starts written anew with it); for one track after its rider moved to another category. A change of bibs, a group's
  start, a category's laps or the start list rewrites the streams or what readers are shown without one (R6, R14).

## Gates (editor; readers who see the riders may read)

- `GET /gates` -> list of `{ id, kind, a, b, centre, radius_m, name: {ru,kk,en}, point, point_back,
  categories: [ids], pause_s, is_start, starts_groups, burst_s, burst_percent, order }`. A line's `point` is the number
  of a pass from the left of a->b to its right, `point_back` of the other; a one-way line counts the first
  alone.
- `POST /gates`, `PATCH /gates/{gate}`, `DELETE /gates/{gate}` -- editor. Refused with the reason: a line
  without two ends, a circle without a radius, a timing point two gates would share for one group, two gates
  giving starts to one category.

## The riders (readers the event's setting lets see them)

- `GET /positions` -> `{ as_of, late_s, moving_only, silent_after_s, riders: [ { registration, fields: {name?, bib?,
  group?, team?, city?}, lat, lon, at?, silent_s?, finished?, stopped?, help? } ] }` -- `silent_after_s` the event's
  limit past which a rider's `silent_s` is marked, as the map marks it.
  - An editor gets every rider with a track, where they are now, `late_s` 0, with `at` and `silent_s`.
  - Any other reader gets only riders whose window has opened by their shown moment (from 500 m of a start gate
    of their group; a rider whose group has none is not given) and who are not hidden, each where they were at
    the shown moment
    (the event's delay, by movement when the event says so), `late_s` the delay. `finished` comes once the
    delay has passed the rider's finish; `stopped` once the shown moment has reached the end of the recording.
    With a delay there is no `silent_s`; with `moving_only` no `at` either. `help` is true for a rider with an
    open call, and the page says the place is late.
  - `fields` holds only what the organizer chose.
- `GET /tracks/{registration}` -> `{ line: [[lat, lon, at?], ...], points: [[lat, lon, at?], ...], breaks:
  [index, ...] }` -- the track as held, thinned; the positions ahead of the track as points; `breaks` where a
  break or a hole of missing pieces lies, so the map draws no line across it; for a reader cut to their window
  and their shown moment, without moments where `/positions` gives none, and 404 for a rider not given there.
- The secret link is a page, not an API operation: `/<lang>/calendar/<id>/tracking/open/<key>/`, the key in
  the path as an invitation's is. A signed-in reader who opens it is let in from then on and sent on to the
  event's page, the key gone from the address; one not signed in is sent to sign in and back. The page asks
  not to be indexed and names itself to no other site. On an invite-only event it lets in only those the event already lets
  in (research R9).
- "Riders and their mentors" are the event's registered members and those who act for them
  (`accounts.managing.acts_for`); riders without an account are outside this stage.

## The watch (editor)

- `GET /riders` -> every registration with a key or a track, and every track whose entry was deleted (with
  `registration` null, `track` its id, the name its account's, read only): `{ registration, track, name, bib, group,
  last_piece_at, newest_at, silent_s, silent (past the event's `silent_after_s`), missing: [[from, to], ...], battery,
  phones: [{key, source, last_at}],
  finished, whole, help, hidden, mocked, files: [ { file, name, state: "reading" | "added" | "differs" | "refused",
  reason?, overlap_s?, median_m? } ] }`, the silent first. `mocked` is how many positions the rider's phones called
  mocked; crossings made of such positions are counted like any other -- the organizer is told, the site refuses
  nothing.
- `POST /tracks/{registration}/file` (multipart, 50 MB at most) -- a track file for that rider: `{ file,
  result: "reading" }`; it is read in the background, and `GET /riders` then gives for it `added`, `refused`
  with the reason, or `differs` with `overlap_s` and `median_m`. `POST /tracks/{registration}/file/{file}/replace`
  is the organizer's yes for one that differs (FR-016); `DELETE .../file/{file}` drops it. Formats: GPX, TCX,
  FIT, the app's own file; others are refused with the reason. An app's file whose header names another event or
  entry is refused, `another_ride`; one with no position in the event's days and margin, `other_days`.
- `DELETE /keys/{key}` -- take a phone's key back.
- `POST /tracks/{registration}/hide`, `DELETE /tracks/{registration}/hide` -- take that rider out of what
  readers are given, mark and track alike, and put them back: for a rider who left the course and rides home
  with the app on.

## Calls for help

- `GET /help` (editor) -> the event's calls, open first: `{ id, registration, name, bib, at, lat, lon, place_at,
  received_at, called_off_at, answered_at, answered_by }` -- `place_at` the place's own time, in milliseconds,
  null with no place. A call is open until an editor answers it or its
  rider calls it off; either way it stays in this list.
- `POST /help/{call}/answer` (editor) -- mark it answered.
- Across events, for the banner: `GET /api/v1/tracking/help/open` -> the open calls of the events the asker may
  edit; asked by the pages of such members when they load and every 30 seconds.

## The rider's own (the member)

- `GET /api/v1/tracking/keys` -> the member's phones' keys that still send: event, the phone's name (the first four
  letters of its own id, as the cabinet shows it), when made, when last used.
- `POST /api/v1/competitions/{id}/tracking/keys/code` -- `{ "registration": <id> }`, one of the member's own
  entries in that event -> a one-time code for it, what the page's button and its scanned code carry.
- `DELETE /api/v1/tracking/keys/{key}` -- take one back.
