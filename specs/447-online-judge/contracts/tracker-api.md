# Contract: the phone's exchange with the site

Base: `/api/v1/tracker/`. Every operation but the two that give a key is opened by the phone's key,
`Authorization: Bearer <key>`; a key sends for one rider of one event and reads nothing but what is said here.
Bodies are JSON; a request body may be gzipped (`Content-Encoding: gzip`), 16 KB at most before and 64 KB
after unpacking. Every answer is `Cache-Control: no-store`. Times are milliseconds since 1970, UTC.

Errors are `{"detail": "<reason in the phone's language>"}`. What the phone does with each status:

| Status | Meaning | The phone |
| --- | --- | --- |
| 200 | taken, or already held | goes on |
| 400 | the piece is malformed or too large | keeps the track, shows the reason, does not repeat the request as it is |
| 401 | the key is not known or was taken back | stops sending, keeps recording, says so |
| 403 | the registration is rejected or gone | keeps the track for its file, says so |
| 409 | the same piece number with other content | keeps both on the phone, says so (a fault, not a state to recover from by itself) |
| 429, 5xx, no answer | later | tries again after a growing pause |
| 507 | the site's disk is full | tries again later, says so |

## Getting a key

- `POST /tracker/keys` -- `{ "code": "<one-time code>", "installation": "<the phone's id>",
  "verifier": "<PKCE verifier, when the app asked for the code itself>" }` -> `{ "key": "...", "event": { "id",
  "title": {"ru","kk","en"}, "first_day", "last_day", "audience", "who_sees": "<words for the agreement>" },
  "rider": { "name", "bib" } }`. A code is good once, for five minutes. No authorization header.
- The code reaches the phone in a link, `https://<site>/<lang>/tracker/open/?code=...`, which the app opens:
  from the button "Ride with the tracker" on the event's page (the rider's own phone), from the code that page
  shows to scan (another phone), or as the return of the app's own sign-in, which begins at
  `https://<site>/<lang>/tracker/sign-in/?challenge=<S256>&installation=<id>` and, once the member is signed in
  and has chosen among their events with timing by tracks on, comes back by the same link.
- `DELETE /tracker/keys/current` -- the phone gives its key back.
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
  "piece": { "seq": 7, "source": "a1b2c3d4", "count": 60,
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
  tenths of a metre a second, battery in per cent.
- `t` is always there: the satellites' time of the fix, or, for a fix that has none, the phone's clock set
  right by its last known difference from the satellites'; `clock` is the phone's own clock at that moment.
- `piece`: `count` positions as columns; the first value of a column is itself, each next the difference from
  the one before. `flags` bit 0: mocked; bit 1: this position comes after a break in the recording -- the only
  sign of a break. `source` is the phone's installation id shortened; `seq` counts that source's pieces from 1.
  At most 600 positions.
- `finished`: the rider ended the recording; the track has that many pieces of this source. A piece of a
  higher number sent later takes the word back: the recording goes on.
- `help`: a call for help, or its calling off, by the phone's own id of the call.

Answer:

```json
{
  "piece": { "kept": true, "dropped": 0, "reason": "" },
  "held": [[1, 7], [9, 12]],
  "finished": true,
  "whole": false,
  "help": { "id": "c0ffee01", "received": true, "called_off": false, "answered": false },
  "server_time": 1797236401500
}
```

- `piece`: whether the piece sent was kept; `dropped` how many of its positions were not, being outside the
  event's days and margin; `reason`, in the phone's language, when it was not kept: timing by tracks is off
  for the event, or every position was outside its days. A piece not kept for such a reason is not sent again.

- `held`: the ranges of this source's pieces the site holds, the piece just sent among them once it is on the
  site's disk and its row saved. The phone sends the lowest number it has that is not in them.
- `finished`, `whole`: of this source -- the site has its word that the recording is over, and holds every piece
  up to `finished.pieces`. Another phone of the same rider has its own numbers and its own answers.
- **Each part is taken by itself.** A key that is good opens the exchange -- status 200 -- whatever becomes of
  the piece. A call for help is taken as long as the key lives, with the place the same request tells kept
  with the call: outside the event's days too, with timing by tracks switched off, and when the piece is
  refused; a rider still out after the event's last hour is heard. The newest position, like a piece's
  positions, is kept only inside the event's days and margin and while timing by tracks is on: a phone
  forgotten in a pocket tells the site nothing of the days after.
- **A key ends with its event**: a week after the event's last day and margin it is no longer known (401).
  Only such a key, one taken back, or a registration rejected or gone (403), is heard nothing of.

Rules the site keeps:

- a piece is kept whole and synced to the disk before `held` names it, or not at all (FR-007);
- a piece sent again with the same content changes nothing; one of the same number with another checksum or
  length is 409;
- two phones of one rider are two sources: each numbers its own pieces from 1, and neither's answers speak of
  the other's;
- positions whose time is outside the event's days and margin (a day either side unless the event sets
  another) are not kept, and the answer's `piece.dropped` says how many;
- the newest position and a call are shown at once, whatever of the track is still missing (FR-009).

## What the phone may read

- `GET /tracker/state` -> `{ "event": {...as above...}, "held": [[...]], "finished", "whole", "help": [...] }`:
  what the site holds of this rider's track, for a phone that lost its own count (FR-009 of the app's spec).

Nothing else: no gates, no crossings, no other rider.
