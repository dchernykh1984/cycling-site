# Site Specification: Results protocols

**Status**: Baseline -- describes the site as it works today
**Verified against**: `main` on 2026-11-07
**Code**: `protocols/` (models, views, `protocols/document.py`, `protocols/rendering.py`, `protocols/sections.py`),
`protocols/access.py`, `protocols/static/protocols/`, `protocols/schema/protocol-document-v1.json`,
`api/endpoints/protocols.py`
**Tests**: `protocols/tests.py`, `cycling_site/tests.py` (media), `tests/test_protocol_images.py`, `tests/test_protocol_document.py`,
`tests/test_protocol_upload.py`, `tests/test_protocol_sections.py`,
`tests/test_protocol_read_api.py`, `tests/e2e/test_competition_result_emphasis.py`,
`tests/e2e/test_protocol_sections.py`,
`tests/e2e/test_protocol_live.py`, `tests/e2e/test_protocol_document.py`, `tests/e2e/test_protocol_ladder.py`,
`api/tests.py`
(protocol endpoints)
**Related**: [events](events.md), [API](api.md); the `protocols` skill holds the security detail

## Overview

A protocol is what the timing software uploads through the API with the event's upload token: the
HTML file it writes for itself, a structured document describing the results (issue #310), or both
from one run. The event page links its protocols, section by section under each section's heading
(issue #452); each opens on a page of its own. A document is
drawn by the site, in its own look, for a phone and a desktop and in every skin; HTML alone is shown
as it was written, in a sandboxed frame. While results are live the page follows new uploads.

The document describes itself -- sections, columns with their labels, roles and priorities, cells,
header and footer lines, groups and column switches -- so a new column, header field or kind of
table needs a change in the generator only; the site knows nothing of laps, attempts or referees.
One kind of section has a layout of its own: a ladder, the stages of a knockout with the tables of
their heats (issue #454).

## User Scenarios

### Story 1 -- Publish results (P1)

1. **Given** the timing software holds the event's upload token, **When** it uploads an HTML file as
   the absolute or the group protocol (with an optional stage label and a live flag), **Then** the
   protocol is created or replaced and the call returns its id and the file's hash.
2. **Given** a second upload of the same type, **Then** the protocol is updated and the previous file
   kept as a version; the ten most recent versions are kept. The same results sent again, as a generator does all
   through a live race, add none: the last version's time is moved on to theirs (the maintainer, 2026-12-24).
3. **Given** a delete call for a type, **Then** that protocol and its versions are removed and its
   link leaves the event page.
4. **Given** an upload with a structured document (`document`, JSON, schema 1), with or without the
   HTML, **Then** the protocol holds exactly what that upload carried -- the last upload wins in both
   directions -- and the call says which form is shown. A document that cannot be accepted is a 400
   alone; sent with HTML, the HTML is stored and `document_error` says why.
5. **Given** an upload that fails half-way (storage or database), **Then** the protocol keeps its
   previous content and file and nothing new is left on disk; uploads of one event take turns, so
   the protocol never mixes two uploads.
6. **Given** an upload or a delete naming a section (`section`, issue #452), **Then** it acts on that
   section's protocol of its type and leaves the other sections' alone; without one it acts on
   section 1, as software that does not know sections always did. A section the event does not have
   -- never added, or deleted -- is a 400 that says so and names the event's sections, since
   numbers are never reused (adding a section does not bring a deleted number back);
   nothing is kept.

### Story 2 -- Read results (P1)

1. **Given** an event with protocols, **Then** its page links them as filled, bold buttons that stay
   legible in every skin, at rest, on hover and in focus; a live protocol is marked "Live". Each
   section holding protocols has a block of its own, in the order of the sections' numbers, under
   its name in the page's language -- section 1, unnamed, under "Protocols".
2. **Given** a live protocol's page, **Then** it asks every minute whether a newer upload exists
   (`PROTOCOL_POLL_INTERVAL_MS`) and, when one does, loads it into a second, hidden frame; the frame
   reports which upload it holds, whether that upload is live and the form it is shown in, and only
   that report replaces the protocol on screen. A final upload ends the polling only once its own
   content is on screen; a final one shows the results without polling; the page lists the update
   history.
3. **Given** a newer upload that fails to load (an error page, a broken connection, a request that
   never answers, no report within `PROTOCOL_LOAD_TIMEOUT_MS`), **Then** the results already on screen stay, the page says the
   update failed, and the next round tries again -- final or not. A live protocol deleted while its page is
   open: the page says these results are no longer on the site and asks on; the same protocol sent again -- the
   event, the section and the type -- has the address it had, so the page and the links shared show it (the
   maintainer, 2026-12-24).
4. **Given** a hidden browser tab, **Then** it does not poll; on return it checks at once, and never
   runs two checks at the same time.
5. **Given** the protocol page, **Then** the fullscreen button has an accessible name, and a link
   opens the protocol on a page of its own (where a browser has no fullscreen for a frame, the
   button opens that page).
6. **Given** a program, **Then** it reads what the pages show through the API, under the same rule:
   `GET /api/v1/protocols/?competition_id=` lists an event's protocols in the order of its sections,
   each with its section's name in every language; `GET /api/v1/protocols/{id}` gives one with its
   document as the site keeps it (null when the last upload brought none it took) and its update
   history, the latest first; `GET /api/v1/protocols/{id}/html` gives its HTML file as uploaded, as
   an attachment under the policy the page frames it with. A published event's protocols are
   anybody's; an invite-only event's only the people it lets in and its managers, by their own
   token; an unpublished, hidden or deleted event's nobody's -- a 404, as for a protocol that does
   not exist.
7. **Given** a timing tool holding the event's upload token, **Then** it reads the event's protocol
   list and a protocol's document by that token (`competition_token`), invite-only or hidden, as
   it reads the event's start lists and times -- so a cup reads a stage held on an invite-only
   event (maintainer, 2026-11-24). A token no approved, undeleted event holds is a 401 (an
   unpublished or deleted event's own too), another event's token reads nothing (404), and the
   HTML file keeps the pages' rule.

### Story 3 -- Read a drawn protocol on a phone (P1)

1. **Given** any screen, phone or desktop, **Then** every table fits its box: while one is wider,
   the least important column still shown is left out -- the highest priority number (the
   document ranks columns 1 to 9; without a rank, place, number, name and result are 1 and the rest
   2; a table with no 1 keeps its first three). Columns of one priority are one set, left out
   together or not at all -- every lap, never laps 1 to 4 without 5 and 6; priority 1 always
   stays. The choice is one for the whole protocol -- every table measured with every row, whatever
   the category or the search hides -- so switching category or searching never changes the columns
   or the chips. The page never scrolls sideways, and a button on each row (keyboard-reachable)
   opens what was left out. A row of chips, "Columns:", names each set in the order of the columns
   (a set of several is named from its headings, "Lap 1-6"): a chip is drawn pressed while its set
   shows, and a tap shows or leaves out that set and no other -- from the first tap every set keeps
   what it shows, the width no longer moves any, and a table that no longer fits scrolls inside its
   box; the last set shown cannot be turned off. "All columns", the last chip and
   offered only while something is left out by the width or by hand, shows
   every column, scrolling inside the table, with the place, number and name columns kept in view
   -- where they stay
   however often a filter or a switch is pressed while the table is scrolled. Group chips and
   column switches wrap onto as many rows as they need on a phone, never scrolling sideways;
   times stay on one line.
2. **Given** a reader, **Then** they search every field of a row -- name, number, team, city and
   the rest, not times or second lines -- in Latin or Cyrillic whichever the protocol uses (both
   are folded to one script, the rule the gallery's event picker uses), filter by the document's groups (in
   every table, whatever its layout), and switch the document's toggled columns; notes such as the
   reasons for a DSQ are always visible under their row. The group filter offers only groups that
   hold rows, and appears only when there are at least two of them; it is labelled "Category:" and
   its first chip, "All categories", shows every row.
3. **Given** a live drawn protocol, **Then** a newer upload swaps in its tables and keeps the reader's
   search, group and switches by their ids; a group that disappeared falls back to "All categories".
4. **Given** a protocol in another language than the page, **Then** the page says which.
5. **Given** a ladder (a section of type `ladder`: its stages in the order ridden, each holding the
   tables of its heats; issue #454) on a desktop, from 992px, **Then** its stages stand side by side,
   the first on the left; a stage's heats share its height evenly, each level with the middle of the
   two before it, joined to them by thin lines where every heat had exactly two; a stage with as
   many heats as the one before stands them together in the middle, without lines. A heat nobody is
   seated in is an empty box; a heat named as its stage does not repeat the name. Each table shows
   what fits its column as any table fits its box (story 3.1), place and name at the least, set as
   tight as on a phone; when the stages do not fit, the ladder scrolls sideways inside its box. A
   search keeps every stage in its place; while it is on, the lines and the empty heats step out
   of sight, keeping their room.
6. **Given** a ladder on a phone, **Then** its stages are a list, the last first, each under its
   name, without the empty heats and without the stages that hold nothing but them.

### Story 4 -- Arrange protocols in sections (P2)

1. **Given** whoever sees the event's upload token -- its author or a manager -- **Then** a link in
   the token's block opens the event's protocol sections: each with its number, its name and how
   many protocols it holds, the numbers being what the generators are set to.
2. **Given** that page, **Then** they add a section named in every language of the site (none may be
   left out) and it gets the next number the event never had; they rename any section, section 1
   included, the same way.
3. **Given** a section other than the first that holds no protocols, **Then** they delete it and its
   number is not given again; one holding protocols stays until the generator deletes them, and the
   page says so instead of offering the button. Section 1 is never deleted.
4. **Given** the API (`/api/v1/protocols/competitions/{id}/sections`), **Then** the same people list,
   add, rename (a language left empty keeps its name) and delete sections by the same rules:
   someone else's event is a 404, a missing name a 422, deleting section 1 or a section holding
   protocols a 409.
5. **Given** an event of more than one discipline, **Then** the sections page offers each section the
   discipline its results rate under in the participants' rating ([ratings](ratings.md), issue #436): one
   of the event's own, or none; the first section gets a row for it without a name and is still shown as
   "Protocols". The API sets it with `PUT /api/v1/protocols/competitions/{id}/sections/{number}/discipline`
   (`{"discipline_id": id or null}`; a discipline the event does not have is a 422) and lists it as each
   section's `discipline_id`.

### Edge Cases

- Unknown token: 401; no token: 422; an event not approved: 401; wrong protocol type, wrong content
  type, an over-size file or neither a file nor a document: 400; a stage label over its 200
  characters: 422 naming the limit, and nothing kept; GET on the upload endpoint: 405.
- A section number below 1 or beyond the column's range, or one the event does not have: 400.
- An HTML file's own name is cut to fit the name the site stores it under, and the 255 bytes a file
  name holds on the server's disk, upload after upload: the name is the site's, and a reader gets the
  file as `protocol-<id>.html`, so no name is too long.
- A protocol of an event that is not approved, hidden or deleted -- its page, its file, its fragment
  and its last-updated hash -- is 404; a protocol of an invite-only event is 404 to anyone not let in.
  So the event's page -- which its managers still open while it is hidden, and its author and
  moderators while it awaits review -- links none of its protocols then. The event's upload token
  still reads a hidden or invite-only event's protocol list and documents through the API (story 2.7).

## Functional Requirements

- **FR-PRO-001**: Protocol types: absolute and group, one of each per section of an event (with a
  stage label).
- **FR-PRO-002**: The protocol file is served as HTML with `nosniff`, `no-store`, `X-Frame-Options:
  SAMEORIGIN` and a narrow Content Security Policy: `sandbox allow-scripts` without same-origin,
  inline script and style only, no frames, forms or connections; external script, `<base>` and
  meta-refresh are stripped as well, best effort on top of the policy (which is what refuses a script
  from elsewhere and `<base>`), in one reading of the file, so serving it takes time in proportion to its
  size whatever markup it holds. The file itself is never served from `/media/`: `serve_media` answers 404
  for `protocols/` and `protocol_versions/` (`protocols.models.SANDBOXED_ONLY`), however the address
  is spelled, so these views are the only way to it.
- **FR-PRO-003**: Images in a protocol may come only inline (`data:`) or from the serving site's own
  address (and the media host, when media is kept elsewhere); the address is taken from the
  deployment, not written down; nothing else is reachable.
- **FR-PRO-004**: The polling address carries the reader's language prefix like every reader-facing
  address.
- **FR-PRO-005**: The live page trusts only the state read with the content it applies: the framed
  file carries the hash, the live flag and the form of the row it was read from, so an upload that
  lands between the check and the load can neither be shown under another upload's flag nor end
  live early. Content in another form than the page, or of another stage than the one the page names,
  reloads the page.
- **FR-PRO-006**: The protocol page's link preview title is "<event> -- <kind of protocol>", with the
  section's name between them when the organizer named the section; the trail above the results
  names it too and links to its block on the event's page.
- **FR-PRO-007**: The document's schema is `protocols/document.py`, exported to
  `protocols/schema/protocol-document-v1.json` for the generators. Within a major version unknown
  fields are ignored, an unknown section type is drawn by its shape, an unknown role means none; an
  id used twice, a cell or a reference to something undeclared, a non-http(s) link, a NUL
  character (PostgreSQL cannot keep it) or JSON that cannot be read is refused.
- **FR-PRO-008**: A document may hold at most 100 000 table cells (rows x columns over every table,
  plus one per note), 200 columns and 5000 rows per table, 20 000 rows, 500 sections nested 3 deep,
  and 10 second lines under a cell or a heading. Naming the column chips from their headings takes time
  in proportion to the headings' length, however many digits they hold.
- **FR-PRO-009**: HTML lines of a document are sanitized and keep only pictures from this site or
  inline (as FR-PRO-003); cell links are http(s), `nofollow noopener`.
- **FR-PRO-010**: `protocols/<pk>/fragment/` returns the drawn document with the hash, live flag and
  form of the row it was drawn from (`X-Protocol-*`); a protocol without a document answers empty.
- **FR-PRO-011**: A column with no heading and no value in any row is not drawn.
- **FR-PRO-012**: A section with no rows -- a group nobody rode in -- is not drawn, nor a section
  left with nothing in it. In a ladder, a heat with no rows keeps its place as an empty box on a
  desktop; a ladder with no rows at all is not drawn.
- **FR-PRO-013**: The document's header -- the conditions of the race, the weather above all -- is
  drawn in a box of its own above the tables; its footer -- the people who ran the race -- as one
  line of smaller type under them, a block of the generator's own text keeping a line of its own.
  Date, place, course and sponsors are the event page's, and the generators no longer send them.
- **FR-PRO-014**: Deleting a protocol section and publishing into it take turns on the event's row, so a
  protocol never lands in a section being deleted.
- **FR-PRO-015**: A section of type `ladder` is drawn as a ladder only when it has the shape --
  stages with the tables of their heats, nothing nested deeper, no table of its own; otherwise it
  is drawn by its shape, as any unknown kind. The layout is the stylesheet's alone: no script
  places a heat, so a heat is where it belongs before any script runs (fitting the columns, as in
  every table, may then make the tables shorter).
- **FR-PRO-016**: One rule decides who reads an event's protocols (`protocols/access.py`); the
  protocol pages and the API both ask it, so a reader the page turns away gets nothing from the API.
  The one exception is the event's own upload token, which only the API takes: it reads the
  protocol list and documents of its event, invite-only or hidden (story 2.7).
- **FR-PRO-017**: An upload the media disk has no room for -- it keeps `MEDIA_DISK_RESERVE_MB` free, the HTML
  and its version both counted (operations.md) -- answers 507 with the reason, and the protocol keeps what it
  had: nothing of the upload is left on the disk.
- **FR-PRO-018**: Under the results a confirmed member of the site tells the moderators of a mistake ("Report a
  mistake"): the event's own report ([events](events.md), Story 4), opened on the protocol's kind, section and stage,
  coming back to the protocol's page.

## Key Entities

- **Protocol**: event, section number, type, HTML file and/or structured document, last updated, live
  flag, stage label, hash of the upload.
- **ProtocolVersion**: an earlier upload of a protocol, its file and/or document (ten kept).
- **ProtocolAddress**: event, section, type and the number of a protocol deleted by the timing software,
  given to it again when it comes back.
- **ProtocolSection**: event, number, name in every language, deleted flag, the discipline its results rate
  under (issue #436) and when it changed. Section 1 needs no row until it is named or given a discipline; a
  deleted section keeps its row so its number is never given again.

## Local assumptions

- None known. A protocol document belongs to one language (`lang`), like a knowledge article: its
  labels are the referee's, not translated (an exception to constitution principle IV, recorded
  here).

## API gaps

- None: an event's protocols, a protocol's document, HTML file and update history are read through
  `/api/v1/protocols/` (FR-PRO-016).

## Open Questions

- Protocol generation is still done by a separate desktop application; moving it onto the site is
  open in issue #172.
