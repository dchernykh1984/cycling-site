# Contract: the phone's exchange with the site

Base: `/api/v1/tracker/`. Every operation but those that give a key or the account's token is opened by the phone's
key, `Authorization: Bearer <key>`; a key sends for one rider of one event and reads nothing but what is said here.
The account's token, from the app's sign-in to the account, opens its own operations alone (below).
Bodies are JSON; a request body may be gzipped (`Content-Encoding: gzip`), 16 KB at most before and 64 KB
after unpacking. The app gzips every body: a piece of 600 positions is about 16 KB unpacked. Every answer is
`Cache-Control: no-store`. Times are milliseconds since 1970, UTC.

Errors are `{"detail": "<reason>"}`, the reason in English, for a log: the phone acts on the status and tells the
rider in its own words. The status is the request's; what became of each
part of an exchange is in the answer of a 200 (below). What the phone does with each status:

| Status | Meaning | The phone |
| --- | --- | --- |
| 200 | the exchange was read; each part has its own answer | acts on each part's answer |
| 400 | the request itself cannot be read: not JSON, too large, a version the site does not know | keeps everything, says so, sends that request no more |
| 401 | the key is not known -- taken back, its entry deleted, its event over -- | stops sending, keeps recording, says so |
| 403 | the registration is rejected | keeps the track for its file, says so |
| 401 (the account's token) | the sign-in taken back -- in the cabinet, through the member's API, by another sign-in on this phone --, the account switched off or its address not confirmed | signs out; its rides and keys stay |
| 404, 409 (an entry's key by the account) | not the member's own entry; one that may not send, or its key for this phone taken back | takes nothing, says so |
| 429, 5xx, no answer | later; a request carrying a call is never answered 429 | tries again after a growing pause |

## Getting a key

- `POST /tracker/keys` -- `{ "code": "<one-time code>", "installation": "<the phone's id: 32 lowercase hex digits>",
  "verifier": "<PKCE verifier, when the app asked for the code itself>" }` -> `{ "key": "...", "event": { "id",
  "title": {"ru","kk","en"}, "first_day", "last_day", "ends_at", "audience", "who_sees": "<words for the
  agreement>" }, "rider": { "name", "bib", "entry" } }` -- `ends_at` the moment the event's days and margin end, in
  milliseconds since 1970, UTC, the end of the last day taken in the event's zone; `entry` the registration's id,
  so a phone tells two entries of one member apart. A code is good once, for five
  minutes. No authorization header.
- The code reaches the phone in a link, `https://<site>/<lang>/tracker/open/?code=...`, which the app opens:
  from the button "Link the phone to the entry" on the event's page (the rider's own phone), from the code that page
  shows to scan (another phone), or as the return of the app's own sign-in, which begins at
  `https://<site>/<lang>/tracker/sign-in/?challenge=<S256>&installation=<id>&state=<word>` and, once the member is
  signed in and has chosen among their events with timing by tracks on, comes back by the same link with the
  app's `state` added: `.../tracker/open/?code=...&state=<word>`. The `state` is the app's own random word for that
  sign-in, 16 to 128 of `A-Z a-z 0-9 _ -`; a sign-in without one is refused (400). A code that comes with the
  app's `state` wants its verifier, one without wants none: sent with the wrong one, or with one it does not need,
  the code is refused and spent.
- `DELETE /tracker/keys/current` -- the phone gives its key back.
- The app's sign-in to the account (the maintainer, 2026-12-20): it begins at
  `https://<site>/<lang>/tracker/sign-in/?account=1&challenge=<S256>&installation=<id>&state=<word>`; the member,
  with entries or none, presses "Allow", and the code comes back by the same link with the `state`. Then:
  - `POST /tracker/accounts` -- `{ "code", "installation", "verifier" }` -> `{ "token": "...", "name": "<the
    member's name>" }`: the account's token, once, the verifier required; the phone's earlier token replaced. A
    key's code is not taken here (400, and not spent), nor the account's at `/tracker/keys` (400, and not spent).
  - `GET /tracker/entries` -- `Authorization: Bearer <account token>` -> `{ "entries": [{ "event": {...as above},
    "rider": {...as above}, "opens_at": <ms> }], "pick": <entry id or null> }`: the member's own entries that may send
    whose window has not closed, the soonest first; `pick` the one whose event is today (its days in its own zone),
    else one that ended yesterday with its window still open while no later entry's window has opened, else the one
    whose event comes next, null where two share that place. An entry whose key for this phone was taken back -- by the member, the event's editor or the
    phone giving it back (`DELETE /tracker/keys/current`) -- is not listed, and its key is refused (409), till the
    event page's button gives one again.
  - `POST /tracker/entries/{entry}/key` -- the account's token -> the key's answer as `/tracker/keys` gives it; 404
    for an entry not the member's own, 409 for one that may not send.
  - `DELETE /tracker/accounts/current` -- the app signs out; the keys it got stay.
- A code is made for one registration: a member with two entries in one event chooses which on the page, and
  the key sends for that one.
- The link is opened by the app and by no other: the site serves `/.well-known/assetlinks.json` naming the
  app's package and its signing certificate, both settings of the site.
- **To be proven on a phone before the rest of slice 2 is built**: a browser on Android may keep a link to its
  own site, and a return that no tap began, inside the browser. If it does, the button and the sign-in's last
  page hand the code over by an explicit tap on a link made for the app (an Android intent address naming the
  app's package, with the page itself as what opens when the app is not installed); the scanned code, opened
  by the camera, is unaffected. The exchange behind them does not change.

## One exchange: the newest position, a piece, a call

`POST /tracker/exchange` -- everything the phone has to say in one request, each part optional:

```json
{
  "v": 1,
  "now": { "t": 1797236400000, "clock": 1797236400120, "lat": 43238900, "lon": 76945600,
           "acc": 6, "speed": 83, "battery": 71, "mock": false },
  "piece": { "seq": 7, "source": "a1b2c3d4e5f6", "count": 60,
             "t": [1797236340000, 1000, 1000],
             "clock": [1797236340120, 1000, 1001],
             "lat": [43238100, 13, 14], "lon": [76945000, 10, 10],
             "acc": [6, 0, 1], "speed": [83, 0, -1], "battery": [71, 0, 0],
             "flags": [0, 0, 0] },
  "finished": { "pieces": 42 },
  "help": { "id": "c0ffee01", "t": 1797236399000, "called_off": false }
}
```

- `now`: the newest position. Latitude and longitude in millionths of a degree, accuracy in metres, speed in
  tenths of a metre a second, battery in per cent; -1 for an accuracy, a speed or a battery the phone does not
  have, here and in a piece -- where, like any value, it goes as its difference from the one before.
- `t` is always there: the satellites' time of the fix, or, for a fix that has none, the phone's clock set
  right by its last known difference from the satellites'; `clock` is the phone's own clock at that moment.
- `piece`: `count` positions as columns; the first value of a column is itself, each next the difference from the one
  before. `flags` bit 0: mocked; bit 1: this position comes after a break in the recording -- the only sign of a
  break. `source` is the first 12 of the installation id's 32 hex digits -- the key's own, checked: another is
  `malformed` --; `seq` counts that source's pieces from 1 in this track. At most 600 positions.
- `finished`: the rider ended the recording; the track has that many pieces of this source -- 0 for a ride that
  recorded none, which is whole at once. A piece of a higher number sent later takes the word back: the recording
  goes on.
- `help`: a call for help, or its calling off, by the phone's own id of the call.

Answer:

```json
{
  "piece": { "result": "kept", "code": "", "dropped": 0, "reason": "" },
  "held": [[1, 7], [9, 12]],
  "refused": [[8, 8]],
  "waiting": [[13, 13]],
  "finished": true,
  "whole": false,
  "help": { "id": "c0ffee01", "received": true, "called_off": false, "answered": false },
  "ends_at": 1797379200000,
  "server_time": 1797236401500
}
```

- `piece`: what became of the piece sent, one of:
  - `"result": "kept"` -- on the site now or before; `dropped` how many of its positions were not kept, being
    outside the event's days and margin;
  - `"result": "refused"` -- for good, never to be sent again; `code` says why: `malformed` (the site cannot
    read it), `conflict` (another piece of that number is held). The phone keeps it for the ride's file;
  - `"result": "later"` -- not now; `code`: `tracking_off` (timing by tracks is off for the event), `event_closed`
    (the event deleted, hidden or not approved -- an edit can send an approved event back to review), `disk_full`,
    `busy` (the track is being written a moment longer than the request may wait), or `outside_days` (every position
    outside the event's days and margin: its dates may still change). The phone sends it again after a
    growing pause, slower than after a failed request.
  - `reason`, in the phone's language, says it to the rider.
- `held`: the ranges of the key's source's pieces the site holds, in every answer, a piece sent or not; the piece
  just sent among them once it is on the site's disk and its row saved. `refused`: the ranges it refused for good.
  `waiting`: the ranges answered `later` with `outside_days` that the site keeps as such. The phone sends the lowest
  number it has that is in neither -- a piece answered `later` waiting its own pause meanwhile, the pieces after it
  going on.
- `ends_at`: the event's end and margin as they are now, as in the key's answer -- a postponed or extended event's
  reaches the phone with its next exchange.
- `finished`, `whole`: of this source -- the site has its word that the recording is over, and every piece up to
  `finished.pieces` is held, refused for good, or waiting as `outside_days` while its positions stay outside the
  event's current days. A change of the dates that takes a waiting piece in makes `whole` false again, so the phone,
  which asks `/tracker/state` once a day while it keeps such pieces and the key lives, sends it. Another phone of
  the same rider has its own numbers and its own answers.
- **Each part is taken by itself.** A key that is good opens the exchange -- status 200 -- whatever becomes of
  the piece. A call for help is taken as long as the key lives, keeping the newest place its requests tell --
  the request's `now`, else the newest position the site holds, by the place's own `t` --, so a later request of
  the same call with a newer place puts it right: outside the event's days too, with timing by tracks switched off, and when the piece is
  refused; a rider still out after the event's last hour is heard. The newest position, like a piece's
  positions, is kept only inside the event's days and margin and while timing by tracks is on: a phone
  forgotten in a pocket tells the site nothing of the days after. A newest position stamped more than a minute
  ahead of the site's clock -- a phone's wrong clock -- is neither the rider's newest nor a call's place.
- **A key ends with its event**: a week after the event's last day and margin it is no longer known (401) --
  worked out from the event's dates as they are when the key is used, so a postponed event keeps its keys.
  Only such a key, one taken back or whose entry is deleted (401), or a registration rejected (403), is heard
  nothing of: an event deleted, hidden or sent back to review still takes the calls (`later`, `event_closed`, for
  a piece).

Rules the site keeps:

- a piece is kept whole and synced to the disk before `held` names it, or not at all (FR-007);
- a piece sent again with the same content changes nothing; one of the same number with another checksum or
  length is refused (`conflict`);
- two phones of one rider are two sources: each numbers its own pieces from 1, and neither's answers speak of
  the other's;
- positions whose time is outside the event's days and margin (a day either side unless the event sets
  another) are not used, and the answer's `piece.dropped` says how many; the piece is stored whole, as sent, so
  they count once the event's dates take them in;
- the newest position and a call are shown at once, whatever of the track is still missing (FR-009).

## What the phone may read

- `GET /tracker/state` -> `{ "event": {...as above...}, "held": [[...]], "refused": [[...]], "waiting": [[...]],
  "finished", "whole", "help": [...] }`: the event as it is now (a postponed one's dates) and what the site holds of
  the key's source, with the source's calls, whichever of its keys; the app asks it at every Start and when it lost
  its own count.

Nothing else: no gates, no crossings, no other rider.
