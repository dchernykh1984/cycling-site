---
name: protocols
description: Race protocols - how an uploaded results file is served, why it is sandboxed, what may and may not appear inside one, and the live-results loop. Read before touching protocols or the timing API.
---

# Protocols

A protocol is what the timing software uploads through the API by a token the event carries: an HTML
results file, a structured document, or both from one run. HTML alone is shown inside an iframe; a
document is drawn by the site itself.

## The structured document (issue #310)

- Schema: `protocols/document.py` (pydantic), exported to
  `protocols/schema/protocol-document-v1.json`; a test keeps the two equal. The generators
  (FinishProtocolGeneratorPython, StravaProtocolGenerator) keep a copy of that file and check their
  documents against it -- after changing the schema, copy it there too.
- The site knows no sport: sections, columns (label, `role`, `priority`, `group`, `toggle`), cells
  (`text`, `sub`, `url`, `strong`), rows (`group`, `status`, `note`), header/footer items, and the
  `groups` and `toggles` registries. A new column or header line is a generator change only.
- Compatibility: within schema 1 unknown fields are ignored and unknown section types drawn by their
  shape. A breaking change is schema 2; the site refuses a major it does not know, and an upload
  that also carried HTML falls back to it (`document_error`).
- `protocols/rendering.py` turns the stored document into what the templates draw;
  `protocol.css` / `protocol-doc.js` do the phone layout, search, group filter and toggles. The
  limits (FR-PRO-008) bound what one upload costs to draw -- keep the cell budget when adding parts.
- The upload switches a protocol in one transaction (event row locked, files written first under
  new names, displaced files deleted on commit).

## Sections (issue #452)

An event's protocols are shown in sections, each under a heading of its own. Section 1 is every
event's and is called "Protocols" until the organizer names it; the organizer adds the others on a
page linked from the token's block (`protocols/sections.py`, `/protocols/event/<pk>/sections/`), named
in every language, and the generators publish into one by its number (`section` on upload and
delete; without it, section 1). One protocol of each type per section; a section the event does not
have is a 400. A deleted section keeps its row, so its number is never given again, and a section
holding protocols is not deleted. Start lists, timings and live stats stay one per event.

## Ladders (issue #454)

A section of type `ladder` holds the stages of a knockout as its sections, in the order ridden, and
each stage the tables of its heats (FinishProtocolGenerator's finals). `rendering.py` recognises the
shape (anything else is drawn by its shape), keeps a heat without rows as an empty box and marks the
stages for the lines; `_ladder.html` writes them; `protocol.css` alone lays them out -- side by side
from 992px, each heat level with the two before it, a list with the final first below. The script
only marks a search in progress (`protocol-searching`), which hides the lines and the empty boxes;
`fitColumns` fits each heat's table into its column like any other. A heat's time in the
finals has priority 4 (the generator's choice), so a narrow column keeps place and name.

## A virtual race writes timing too (specs/495-virtual-race)

A group race in the virtual ride tied to an event writes into the event's timing streams as one more device,
`virtual-race-<id>` (`trainer/race.py`): StartProtocolMaker's start list lines (the bib -- kept or first free in the
category's range -- name, category as the group, its laps, a time trial's start delay, `r<registration>`), the groups'
starts and every crossing in the chronometer's format, `nextLap` and the last lap's `finish`, a turn back a control
point. The site writes them itself and only while the event has its upload token, which never leaves the server;
FinishProtocolGenerator's "Get data from site" reads them with that token as it reads a chronometer's.

## Each device's priority (specs/447-online-judge)

A group-times, finish-times or remote-points upload may name its `priority`, 1-99, the smaller the more trusted;
none is 50 (`protocols.models.PRIORITY_DEFAULT`). It lives on the device's stream, a newer revision carries it, and
every answer gives it per device; `items` stays every device's lines joined. FinishProtocolGenerator keeps, of a
crossing timed by several devices, the most trusted one's marks. The device id `online-judge` is reserved for the
site's own judge (`ONLINE_JUDGE_DEVICE`) and refused in an upload.

## It is somebody else's HTML on our domain

So it is served under a deliberately narrow policy (`protocols/views.py`): `default-src 'none'`,
`sandbox allow-scripts` without `allow-same-origin`, inline script and style only, no frames, no
forms, no connections. Regexes strip `<script src>`, `<base>` and meta-refresh as well, best
effort: the policy is what refuses a script from elsewhere and `<base>`. A refresh written with an
entity (`http-equiv="&#114;efresh"`), or an inline script, can still send the frame off the site.

The uploaded file is never served from `/media/`: `serve_media` answers 404 for `protocols/` and
`protocol_versions/`, so those views are the only way to it. Never link a protocol's
`html_file.url`; link its page or its `/html/` view.

Consequences worth knowing before promising anything:

- **Images.** `img-src` allows `data:` and the site's own origin, the latter built from the request
  so every deployment allows its own address and no other. `'self'` cannot do that job here: with
  `sandbox` and no `allow-same-origin` the document's origin is opaque and matches nothing.
- **What is external is blocked**, deliberately -- pictures, scripts and connections from elsewhere,
  forms and frames: a file we did not write must not be able to call home or count who opened it.
  The one way out still open is the frame sending itself away, by a refresh the strip misses or an
  inline script (above).
- **Give every image `width` and `height`.** The iframe measures the document once, on load, and a
  picture that arrives afterwards is not an event it re-measures -- without the attributes the
  browser reserves no space and the bottom of the protocol is cut off.

## Live results

A protocol marked live is polled by the page (`protocols/static/protocols/protocol-live.js`):
`/api/protocols/<pk>/last_updated/` returns the file hash, the live flag and the form it is shown
in. That answer is only a hint. A newer upload is loaded into a second, hidden frame, and the
script `protocol_html` injects into every file reports back the hash, live flag and form of the row
the file was read from (`protocol_state`). Only that report swaps the frame and ends live -- an
upload landing between the two requests would otherwise be shown under the other one's flag, and a
frame's `load` event fires for an error page too. No report within `PROTOCOL_LOAD_TIMEOUT_MS`
keeps the old protocol on screen and retries next round, even when the hint said "final".
The polling URL is built with `{% url %}`, so it carries the language prefix like every other
reader-facing address.

## Versions

Each upload keeps the previous file as a `ProtocolVersion`, and the detail page lists the update
history. Ten versions are kept.
