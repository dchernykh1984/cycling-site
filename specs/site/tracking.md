# Site Specification: Timing by tracks

**Status**: Being built -- slices 1-2 of `specs/447-online-judge/plan.md` work today; the rest is listed under
"Not built yet"
**Verified against**: branch `447-online-judge` on 2026-12-15
**Code**: `tracking/` (`models.py`, `forms.py`, `keys.py`, `access.py`, `views.py`, `urls.py`, `tracker_urls.py`,
templates), `tracking/templatetags/tracking_tags.py`, `api/endpoints/event_tracking.py`, `api/endpoints/tracker.py`,
`api/auth.py` (`TrackerKeyAuth`), `protocols/models.py` (each timing stream's `priority`)
**Tests**: `tests/test_tracking_models.py`, `tests/test_tracking_settings_api.py`,
`tests/test_tracking_settings_page.py`, `tests/test_tracking_keys_api.py`, `tests/test_tracking_rider_pages.py`,
`tests/test_profile_sections.py` ("Tracker phones"), `api/tests.py` (`TimingsPriorityApiTest`),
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

## Not built yet

- Tracks (pieces in, ranges out), gates and crossings, the online judge's streams and recount, groups' starts from
  gates, the riders' map and who sees it (the secret link and its `POST /link`), calls for help, a rider's track file,
  the event form's box and the assistant's question: slices 3-8 of `specs/447-online-judge/plan.md`.
- A code to scan for another phone: the page shows the link as text.

## Local assumptions

- None.

## API gaps

- None for what is built: the settings, the member's code, keys and taking them back have their operations.

## Open Questions

- A code to scan for another phone needs a QR encoder the site does not have: a new dependency, the maintainer's
  choice.
- Whether a tap on the site's own page hands the tracker's link to the app on the Android versions it runs on is to
  be tried on phones; until then the pages hand it over by an intent address.
