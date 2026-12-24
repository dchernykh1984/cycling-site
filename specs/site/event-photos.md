# Site Specification: Event photos by bib

Originals may be JPEG, PNG, WebP, HEIC/HEIF, TIFF, BMP, GIF or AVIF. Formats outside
JPEG/PNG/WebP must include a separate web-compatible preview in the index. The site
uses that preview for thumbnails and keeps the original storage link for downloads;
it never decodes camera formats or rewrites originals.

**Status**: Baseline -- describes the first slice of issue #349 as built
**Verified against**: branch fix/event-photo-gallery on 2026-10-27; a member's manager (issue #315) against
branch `315-managing-registrations` on 2026-10-28; a bib a member names themselves against branch
`own-bib-and-trainer-drag` on 2026-11-03; the people without accounts a member added (issue #438)
against branch `438-virtual-members` on 2026-11-05
**Code**: `event_photos/` (models, index, dropbox, bindings, actions, permissions, forms, views,
templates, template tags), `api/endpoints/event_photos.py`, `api/endpoints/start_list.py` (bindings on
upload), `cycling_site/urls.py` (`serve_media` refuses the private prefix),
`calendar_app/templates/calendar_app/detail.html`, `accounts/templates/accounts/profile.html`
**Tests**: `tests/test_event_photos.py`, `tests/e2e/test_event_photos.py`, `tests/test_input_length_limits.py`,
`tests/test_virtual_members.py`
**Related**: [gallery](gallery.md), [registrations](registrations.md), [protocols](protocols.md), [api](api.md);
feature design in `specs/349-external-photo-albums/`

## Overview

A photographer's Dropbox folder, shared "anyone with the link", holds the race photos and a
`photo-index.v1.json` saying which bibs are on which photo. The event's creator or an admin connects
the folder; the site reads the index with its own Dropbox app (no organizer token) and keeps a copy.
Readers find photos by bib; a member opens "Photos with me" -- one album per registration, from the
bib StartProtocolMaker gave that registration -- and marks each photo "this is me" or "not me". A
member the start lists bound no bib to may name their own, which finds them that bib's photos and lets
nobody mark them.
Thumbnails come from Dropbox and are kept by the site; a click opens the photo in Dropbox.

## User Scenarios

### Story 1 -- An organizer connects an album (P1)

1. **Given** the event's creator or an admin, **Then** "Manage event photos" on the event page opens a
   form: folder link, title (prefilled from the event) and photographer in three languages, with a
   link to the indexing instructions (the Sport Photo Indexer program, or the skill in the Sport Photo
   Indexer project). Only Dropbox shared folder links are accepted.
2. **When** they add it or press "Refresh participants' tagging", **Then** the index is read and
   checked; on success the photo counts and revision show, otherwise the reason is shown in words,
   with what to do, and the last published state stays. An album whose index was never read is shown
   to its managers alone, and so are the photos of an event still under review.
3. An index that drops photos without listing them in `removed_photo_ids`, an older revision, or an
   album id already connected elsewhere is refused.

### Story 2 -- A reader finds photos by bib (P1)

1. **Given** an event with albums, **Then** its single "Photos from the event" link opens an overview
   with personal registration cards, photo sources and bib search. The search shows the
   photos with that accepted bib (or confirmed by a registration holding it), unless every
   registration holding the bib marked the photo "not me".
2. Each thumbnail opens the photo in Dropbox in a new tab: through the site, which sends the reader to
   the index's own file link, or to the file's own address in the shared folder. Dropbox's phone app
   opens the folder's `preview=` address as the whole folder, so that address is only the fallback
   while Dropbox cannot be asked.
3. **Given** a signed-in reader and a search with results, **Then** "Download all (ZIP, size)" gives
   the found photos' originals as one archive; a guest is offered sign-in that returns to the search.

### Story 3 -- A participant checks their album (P1)

1. **Given** a member registered on the site whose start line carried their registration id, **Then**
   the event photo overview and the profile ("My race photos") link one album per registration.
2. The album shows confirmed photos first, then candidates marked "Check: is this you?".
3. The athlete marks "This is me" or "Not me"; "Not me" removes the photo with a short undo; after
   that the cross is final. A check can become a cross.
4. Without a known bib the album says so and points to the bib search.
5. "Download all (ZIP, size)" gives the album's originals as one archive; a photo marked "not me" is
   not in it.
6. **Given** a member who manages another member's registrations and photos ([accounts](accounts.md),
   issue #315), **Then** the member's registrations appear among theirs in "My race photos", on the
   event's overview and in `GET /event-photos/me/registrations`, each card titled with the member's
   name and bib; they open the member's albums ("Photos of ...") and mark the photos as the member
   would (`can_represent`). The member sees and marks only their own; once the link ends, the former
   manager gets a 404, as any stranger does.
7. **Given** a member who added people without accounts ([accounts](accounts.md), issue #438),
   **Then** those people's entries appear among the member's as a managed member's do, titled with
   the person's name, and the member marks their photos; nobody else sees them.
8. **Given** a personal album -- a registration's or a named bib's -- without a single photo of its
   person (a start not ridden, a bib in no picture), **Then** it has no card, on the event's overview
   or in the profile; `GET /event-photos/me/registrations` still lists it, with its counts at 0
   (`tests/test_event_photos.py::PageAndApiTests::test_an_album_with_no_photo_is_shown_neither_on_the_event_page_nor_in_the_profile`).

### Story 4 -- A member names their own bib (P2)

Maintainer decision 2026-11-03. It widens, for looking only, the 349 rule that a personal album needs a
start list's bib: marks still do.

1. **Given** a signed-in member, an event with an indexed album (imported, not hidden) and no bib the
   start lists bound to the member's own registration there -- whether they have no registration or one
   still without a bib -- **Then** the event's photo overview offers "My bib at this event": one bib per
   member and event, which they change or take back whenever they like. Only the member names it, not
   their manager. A bib no photo carries yet has no card (3.8); a line under the field says so.
2. **Then** its card is in "Photos with me" and in the profile's "My race photos", for the member and
   whoever manages their photos, as a registration holding that bib would have it: the bib's accepted
   matches (confirmed) and candidates (to check), the counts, a cover and "Download all".
3. Nobody marks its photos "this is me" or "not me", neither the member nor their manager. It never
   enters a registration's album or the bib search, and nobody else's marks change it.
4. **Given** a bib the start lists bound to the member's own registration at the event -- active, under
   review or in dispute -- **Then** no bib is named there and one named before is not shown, until the
   binding goes. The bib search stays open to everybody as it was.
5. **Given** a member who added people without accounts, **Then** the overview offers them a bib for
   each such person too, on the same terms -- its list holds only the people the start lists gave no
   bib at the event, and with nobody left the form is not drawn -- and its card says the member named
   it, while a bib no photo carries yet is said under the form with the person's name; the API takes the person's id (`person`) on `PUT` and `DELETE .../my-bib`, and
   `GET /me/declared-bibs` says whose each one is.

## Functional Requirements

- **FR-EVP-001**: Reading uses only the site's Dropbox app credentials (`DROPBOX_APP_KEY`,
  `DROPBOX_APP_SECRET`); folder links are cleaned to `rlkey`/`st`.
- **FR-EVP-002**: The index is checked by `event_photos/index.py` (schema, paths, SHA-256 digests,
  bib text, manual marks bound to the original's digest, limits from settings) before any write.
- **FR-EVP-003**: Import compares the revision again under the album's row lock and writes in bulk;
  a removed photo keeps its row and marks and returns with them.
- **FR-EVP-004**: Thumbnails are stored under `MEDIA_ROOT/private/event_photos/`, which `serve_media`
  refuses, and served by a view applying the album's visibility with `Cache-Control: private`;
  a changed digest makes a new one and the old file is deleted after commit.
- **FR-EVP-005**: A start-list upload recomputes `IssuedBib` from field 10 of every device's lines
  (`event_photos/bindings.py`): absent versus empty field, stage bibs within `START_LIST_MAX_STAGES`,
  conflicts suspend the bib, history in `IssuedBibEvent`. The upload's response is unchanged.
- **FR-EVP-006**: Decisions are per registration and photo; undo reverts one recorded change while it
  is the latest and within `PHOTO_DECISION_UNDO_SECONDS`, and the page offers it only then. Repeating
  "Not me" is idempotent on the page and API, even after the photo leaves the personal grid; it
  preserves the original undo window and never exposes hidden photos.
- **FR-EVP-007**: The organizer page shows participants' marks per album and per bib method. The question before
  an album is disconnected names how many of them are deleted with it (the maintainer, 2026-12-24).
- **FR-EVP-008**: Every page operation has an `/api/v1/event-photos/` counterpart with the same rules.
- **FR-EVP-009**: Photo pages have a breadcrumb from Events to the actual event, its photo
  overview, then the current source album, participant name or searched bib. The event title
  always opens the event, never a different photo level.
- **FR-EVP-010**: Thumbnails preserve the entire frame, including portraits and on hover. Their
  captions sit below the image. Image alternatives do not duplicate adjacent link captions;
  unavailable previews show a translated fallback while the original link remains usable.
- **FR-EVP-011**: The browser requests at most two nearby previews concurrently. A temporary 503
  or a dropped request is retried with a growing, randomly spread delay (never sooner than
  Retry-After, at most 30 s apart, 12 times) once the card is in view again, so a busy server
  delays a preview instead of losing it. Each web process allows at most two concurrent storage
  calls -- thumbnail downloads and photo addresses (FR-EVP-015) -- and uses four Gunicorn threads so
  marks need not wait for them. Cached
  thumbnails bypass this limit, and a disk below its reserve (`MEDIA_DISK_RESERVE_MB`) refuses before downloading,
  a thumbnail that would cut into it after. Busy or
  temporarily unavailable thumbnails return private, non-cacheable 503 with Retry-After on both
  site and API. Index imports retain their own timeout.
- **FR-EVP-012**: A separate opt-in integration check uses real Dropbox app authentication to read
  a secret-configured fixture index and decode one thumbnail, without writing storage or the
  site's database. CI runs it on main, or the owner by hand, with the `production` environment's
  secrets, which only `main` may use: no pull request's code receives the credentials. It tries up
  to ten times a minute apart and is red only when every try failed; a red one holds the deploy.
- **FR-EVP-013**: "Download all" streams a ZIP of the originals as they are read from storage, writing
  nothing to disk: a registration's album (its owner, whoever manages the owner's photos, and the
  event's managers) or a bib's search
  results (signed-in readers only, since every byte passes through the site; the link is `nofollow`).
  One archive at a time per web process; another answers "try again in a minute" on the page and
  503 with Retry-After over the API. An archive over `PHOTO_ARCHIVE_MAX_BYTES` (by the index's
  sizes) is not offered and answers 413 over the API. An original over
  `PHOTO_ARCHIVE_MAX_FILE_BYTES`, or one storage cannot give after one short retry, is left out and
  listed with its link in a text file inside the archive. Equal file names get a number.
- **FR-EVP-014**: A named bib (`DeclaredBib`) is one per member and event -- two where handing a person
  without an account over to the member brought another number (issue #438), and naming a bib again
  leaves one -- and is read as an index's
  bib (`normalize_bib`, `is_valid_bib`). It is offered only at an event with an indexed album and only
  while the start lists bound no bib to the member's own registration there (`declared_bib_refusal`);
  while such a binding exists it is not shown (`declared_in_force`). Its album is `_bib_album` without
  a registration, seen by its member and their manager (`can_see_declared`); no mark operation takes it.
  The API: `PUT` and `DELETE /event-photos/competitions/{id}/my-bib` (always the caller's own; 409 with
  the reason when refused, 422 for a bib an index would refuse), `GET /event-photos/me/declared-bibs`
  (cards; `own` marks the caller's), `GET /event-photos/declared-bibs/{id}/photos` and its `/archive`.
- **FR-EVP-015**: A photo opens through `<event>/photos/open/<photo>/`, and over the API through
  `GET /event-photos/photos/{id}/open`, which a photo page's `open_url` names; both follow the photo's
  visibility. The file's own address comes from `sharing/get_shared_link_metadata` with the site's app
  on the first open and is kept (`IndexedPhoto.file_url`); a newer index that moves the file empties
  it. Asking takes one of the storage slots of FR-EVP-011; with both busy, or Dropbox not answering,
  the reader goes to the folder's preview at once. The site redirects only to an address inside the
  album's own folder on Dropbox.

## Key Entities

- **ExternalAlbum**: event, folder link, localized title and photographer, album id from the index,
  revision, counts, last error, hidden flag.
- **IndexedPhoto** / **BibObservation**: a photo of the index and the bibs on it.
- **IssuedBib** / **IssuedBibEvent**: a bib a start list gave a registration, and its history.
- **PhotoDecision** / **PhotoDecisionEvent**: a registration's mark on a photo, and every change.
- **DeclaredBib**: the bib a member named at an event, for themselves or for a person without an
  account they added -- one of the two, never both; a preference, never a right.

## Local assumptions

- Dropbox is the only storage adapter so far (maintainer decision); Google Drive is next.
- The registration's own account counts as the athlete; people entered on the spot without an
  account use bib search only.

## API gaps

None: the pages' operations are all in `/api/v1/event-photos/`.

## Binding review

Restored bindings remain usable but carry a visible `review` state in personal cards and galleries.
The organizer sees the registration, bib, source device and revision that need checking in the
start-list diagnostics, including foreign registration IDs and stage limits.


## Automatic producer and review corrections

SportPhotoIndexer offers one local automatic button: bib OCR first, then whole-person appearance
matching, selected by default; OCR only is also available. The one-album boundary, model downloads,
provisional thresholds and unmeasured pilot accuracy are documented in the feature recognition
contract. Appearance observations are always candidates. The site validates normalized regions
and active manual-review locks before publication; vectors never enter its database or the index.

Manager album listings include hidden photos and their flag through the API, just as on the page.
Personal covers use confirmed photos with usable thumbnails; candidates use a placeholder. Own
confirmations remain visible even without a current bib binding. Personal API cards include counts,
confirmed count, state, participant/category and a token-protected thumbnail URL. Photo marks,
undo and manager moderation keep the current gallery page. Start-list references work for past
events too; dates do not invalidate registration IDs or historical bibs.

## Open Questions

Pilot precision/recall, CPU time and useful appearance thresholds still need measurements on real
photos. Cross-album appearance matching and additional storage connectors remain future slices.
