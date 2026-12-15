# Site Specification: Timing by tracks

**Status**: Being built -- slices 1-5 of `specs/447-online-judge/plan.md` work today; the rest is listed under
"Not built yet"
**Verified against**: branch `447-online-judge` on 2026-12-15
**Code**: `tracking/` (`models.py`, `forms.py`, `keys.py`, `access.py`, `views.py`, `urls.py`, `tracker_urls.py`,
`pieces.py`, `store.py`, `exchange.py`, `geometry.py`, `crossings.py`, `streams.py`, `starts.py`, `recount.py`,
`signals.py`,
`translation.py`, templates), `tracking/static/tracking/gates-editor.js`, `tracking/templatetags/tracking_tags.py`,
`protocols/streams.py`, `event_photos/bindings.py` (a change of bibs marks the points), `gunicorn.conf.py`,
`api/endpoints/event_tracking.py`, `api/endpoints/tracker.py`,
`api/auth.py` (`TrackerKeyAuth`), `protocols/models.py` (each timing stream's `priority`)
**Tests**: `tests/test_tracking_models.py`, `tests/test_tracking_settings_api.py`,
`tests/test_tracking_settings_page.py`, `tests/test_tracking_keys_api.py`, `tests/test_tracking_rider_pages.py`,
`tests/test_profile_sections.py` ("Tracker phones"), `api/tests.py` (`TimingsPriorityApiTest`),
`tests/test_tracking_pieces.py`, `tests/test_tracking_exchange.py`, `tests/test_tracking_gates_api.py`,
`tests/test_tracking_geometry.py`, `tests/test_tracking_crossings.py`, `tests/test_tracking_streams.py`,
`tests/test_tracking_recount.py`, `tests/test_tracking_starts.py`,
`tests/e2e/test_tracking_settings.py`, `tests/e2e/test_tracking_ride.py`
**Related**: [events](events.md), [protocols](protocols.md), [api](api.md), [accounts](accounts.md);
`specs/447-online-judge/` (the decisions)

## Overview

An event's riders record their ride with a tracker app on their phones; the site keeps their tracks, finds where
they cross the gates the organizer set and writes those crossings into the event's timing streams as one more
timing device, `online-judge`, which FinishProtocolGenerator reads with the chronometers' streams, each device by
its priority. Today the site keeps each stream's priority, lets an event's editor switch timing by tracks on and
set it, and ties a rider's phone to their entry with a key of its own.

## User Scenarios

### Story 1 -- An event's editor switches timing by tracks on (P1)

1. **Given** one who may edit the event (`calendar_app.visibility.can_manage_or_own`), **Then** the timing token's
   block of the event's page says whether timing by tracks is on and links to its page,
   `/<lang>/calendar/<id>/tracking/`: the switch, the tracks' priority (90 unless changed, 1-99, the smaller the more
   trusted), the margin round the event's days (24 h, 0-72), when a rider is silent (1800 s, 60-86400), who sees the
   riders (only the event's editors unless changed), what a rider's mark shows (the bib), the readers' delay (none,
   up to a day) and a delay by movement (only with a delay of 300 s or more). Anyone else gets 403; an event never
   switched on has no row until a setting is saved.
2. **Given** the same through the API, **Then** `GET` and `PUT /api/v1/competitions/{id}/tracking/` read and change
   any of the settings, one form checking both (`tracking/forms.py`); 404 to one who may not edit the event, 422
   with the reason for a value out of bounds.

### Story 2 -- A rider ties their phone to their entry (P1)

1. **Given** a member with their own entry, not rejected, in an event with timing by tracks on and not over a week
   ago, **Then** the event's page offers "Ride with the tracker" (with a choice among their entries when they have
   several); it gives a one-time code good for five minutes and a page that hands it to the app by an explicit tap:
   an Android intent address naming the app (`TRACKER_APP_PACKAGE`) with the tracker's link,
   `/<lang>/tracker/open/?code=...`, where the app is not installed; for another phone the page shows that link.
2. **Given** the app's own "Sign in", **Then** `/<lang>/tracker/sign-in/?challenge=<S256>&installation=<id>`, once
   the member is signed in, lists their entries that may send and hands the chosen one's code back the same way,
   the code then needing the app's PKCE verifier.
3. **Given** the app with a code, **Then** `POST /api/v1/tracker/keys` gives, once, a key that sends for that entry
   alone, with the event (its titles, days, when its tracks stop being taken, who will see the rider in words for the
   agreement) and the rider (name, bib, entry); a newer key of the same phone and entry replaces the older. Only
   hashes of codes and keys are kept.
4. **Given** a key, **Then** it works until a week after its event's last day and margin, worked out from the
   event's dates each time it is used, so a postponed event keeps its keys; until its member takes it back -- from the
   phone (`DELETE /api/v1/tracker/keys/current`), the cabinet's "Tracker phones" or `DELETE
   /api/v1/tracking/keys/{id}` --; or until its entry is deleted.
5. **Given** the site's settings `TRACKER_APP_PACKAGE` and `TRACKER_APP_CERT_SHA256`, **Then**
   `/.well-known/assetlinks.json` names the app, so the tracker's links open it; without them it is 404.

Every page carrying a code is `no-store`, sends no referrer and asks not to be indexed.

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
   kept on the track, the newest 200 that no piece covers yet.

### Story 4 -- The site turns tracks into the marks a protocol is made from (P1)

1. **Given** the event's editor, **Then** the settings page's map shows the event's gates and sets one by taps -- a
   line's two ends, passed from its left to its right, or a circle's centre and radius -- with its timing point (0 the
   finish line, n a control point), a line passed either way's point of its way back, its names in three languages,
   the groups it serves (none: every group), its least pause, whether its groups start there and whether it gives
   them their starts with the burst's seconds and share; `GET`/`POST`/`PATCH`/`DELETE
   /api/v1/competitions/{id}/tracking/gates` do the same. Refused with the reason: a line without both ends, a circle
   without a radius of 5-5000 m, a way back's point but on a line passed either way, a gate without a point that gives
   no starts, a point two gates time for one group, a group given starts by two gates. A W and P of the burst unset
   are 60 s and 50 per cent.
2. **Given** a piece held, **Then** in its own transaction the crossings of the gates serving the rider are found
   between positions that follow each other in one phone -- inside the piece and across its seams with that phone's
   held pieces of the numbers before and after, never across a break or a hole --, at moments inside the event's days
   and margin, whatever order the pieces came in. A rider's crossings of one gate within its pause are one passing,
   of which the first phone's earliest counts; the timing points whose counted crossings changed are marked.
3. **Given** a marked point, **Then** a background thread (`tracking.recount`, every `TRACKING_ROUND_EVERY_S`) writes
   its lines anew -- `bib#time#nextLap#`, in time order, in the event's zone, from the counted crossings and the riders'
   active bibs, a rider without one waiting -- as the device `online-judge` of the finish-times or remote-points stream,
   at the event's tracks' priority, while the event has its upload token, is approved, not deleted, and has timing by
   tracks on; a mark moved meanwhile outlives the writing. A new priority rewrites every stream with a raised revision.
4. **Given** a gate added, moved or removed, the margin changed, or `POST .../tracking/recount`, **Then** every track of
   the event is counted again from what it holds, a few seconds a round; a rider moved to another category has their
   track counted again; the event's bibs changed, an entry or an account deleted mark every point. The settings say
   `recount`: `waiting` until it is done, then `idle`.
5. **Given** a start gate that gives its groups their starts, **Then** each group it serves -- its categories, else
   every category, else the one group `1` of an event without them -- starts at the first crossing of the first
   stretch of the gate's burst seconds in which at least its share of the group's riders with a track passed it, each
   rider once; the starts are written by the thread as `group#time#` lines of the online judge's group-times stream,
   again when the gate's crossings, its burst, its categories or whether it gives starts change, it is removed, or a
   category is renamed.

## Functional Requirements

- **FR-TRK-001**: Timing by tracks is off for every event until one who may edit it switches it on.
- **FR-TRK-002**: Each timing stream keeps its program's priority, 50 when it names none; the device id
  `online-judge` is the site's own and no upload may name it ([protocols](protocols.md)).
- **FR-TRK-003**: A phone holds only a key of its own that sends for one entry of one event, which its member can
  take back on the site.

## Key Entities

- **EventTracking**: event (one to one), on/off, the tracks' priority, who sees the riders, the secret link's key and
  its version, a mark's fields, the readers' delay and whether by movement, when a rider is silent, the margin.
- **TrackerKey**: member, entry, the secret's hash, the phone's installation id, when made, last used, taken back.
- **TrackerCode**: member, entry, the code's hash, the PKCE challenge (empty for the page's), when made.
- **Track**: event's tracking, entry (kept null when deleted), rider, the newest positions ahead of the pieces, the
  newest moment, the file's size; one an entry.
- **TrackSource**: track, the phone's source (its installation id's first 12 digits), kind, its newest key, rank,
  how many pieces it said it has.
- **Piece**: track, source, number, held / refused / waiting and why, where its record lies, its checksum and length
  as sent, how many positions, its first and last moments and positions, how many mocked, after a break.
- **Gate**: kind, a line's ends or a circle's centre and radius, names in three languages, timing point and its way
  back's, categories, least pause, start, gives starts, burst's seconds and share, order.
- **Crossing**: track, phone, gate, direction, moment, whether it counts, whether a mocked position made it.
- **StreamChange**: a timing point of an event to be written (-1 its groups' starts), and when that was asked.
- **GroupStart**: start gate, category (none for an event without categories), moment.

## Not built yet

- The riders' map and who sees it (the secret link and its `POST /link`), the organizer's watch list, calls for help
  (the exchange's `help` part), a rider's track file, the event form's box and the assistant's question: slices 6-8
  of `specs/447-online-judge/plan.md`.
- A code to scan for another phone: the page shows the link as text.

## Local assumptions

- None.

## API gaps

- None for what is built: the settings, the member's code, keys and taking them back have their operations.

## Open Questions

- The burst's W and P have no default in the feature's spec: 60 s and 50 per cent were chosen while building.
- `recount` says `waiting` or `idle`; `running`, begun but not done, needs the moment a recount began kept.

- A code to scan for another phone needs a QR encoder the site does not have: a new dependency, the maintainer's
  choice.
- Whether a tap on the site's own page hands the tracker's link to the app on the Android versions it runs on is to
  be tried on phones; until then the pages hand it over by an intent address.
