# Feature Specification: The virtual ride when the site cannot be reached

**Feature Branch**: `730-site-unreachable`
**Created**: 2026-12-23
**Status**: Agreed with the maintainer
**Input**: Issue #730 -- what the web page and the desktop app do when the site cannot be reached: the internet gone, or
the site down for a minute while it is deployed (it answers 502 or 503 then).

## Clarifications

### Session 2026-12-23

The maintainer agreed to the analysis of what already works and what does not, and to the way of building the rest:

- Q: A ride under way when the site goes away? -> A: It rides on (already so): the page keeps asking the site every
  second, and once it answers the rider is where they got to, for the site and for the others; a race's crossings go
  with the first answer. The rider is now told there is no connection.
- Q: A ride the web page could not save? -> A: Kept in the browser and sent by itself -- by a "Send again" button,
  once the site answers again, and the next time the page opens -- never twice (its `client_id`, as the desktop app's
  rides). Rather than "do not close the page": a page closed loses nothing kept.
- Q: Warn as the page closes? -> A: Only if the ride could not be kept in the browser (its storage full): then the
  results say not to close the page and to save the ride to a file, and closing asks first.
- Q: Where are the rides waiting to be sent shown? -> A: In the ride's results and in the menu's history ("not sent to
  the site yet"), as the desktop app shows its own.
- Q: When is the rider told there is no connection? -> A: After 10 s with no answer from the site; gone with its
  first answer.
- Q: The desktop app opened while the site is deployed? -> A: An answer of 5xx or 429 to a read the app keeps a copy
  of is taken as no answer: the copy is given, as offline.
- Q: The site refusing the page's calls once (401, 403)? -> A: The page asks again later, not never again.

## User Scenarios

### US1 -- Riding on while the site cannot be reached (P1)

A member rides; the internet goes, or the site is deployed. The ride goes on; after 10 s without an answer a line on
the ride screen says there is no connection to the site and the ride goes on; with the site's first answer it goes,
and the rider is where they got to, for the site and the others.

### US2 -- A ride the web page could not save (P1)

A member finishes a ride while the site cannot be reached. The results say the ride is not on the site yet and why --
no internet, or the site not answering (probably being updated), or not answering in time, or not reached, or the
member signed out --
that it is kept in this browser and goes to the site by itself, with a "Send again" button and "Save to file" beside
it. The menu's history lists it as not sent yet. It is sent once the site answers the page again, at the next page
opened, or by the button; once sent, the history lists it as the site's.

### US3 -- A ride the browser could not keep (P2)

The browser's storage is full: the ride is not kept. The results say so -- do not close the page, or save the ride to a
file -- and closing the page asks first, until the ride is sent by the button.

### US4 -- The desktop app opened during a deploy (P2)

The app opens while the site answers 502: the member's last copies are taken as when offline -- who they are, their
records, settings, rides and Training's workouts.

## Requirements

- **FR-001**: The page's calls to the site carry on as before while it cannot be reached; a ride rides on, and the
  first answer carries where the rider got to (unchanged; `js/group-ride.js` mpPoll).
- **FR-002**: After 10 s with no answer from the site (`MP_NO_SITE_MS`), the ride screen shows "No connection to the
  site" with the ride going on, among its other banners and drawn as they are (`#noSiteBanner`), after the device
  search so its coming and going moves no button; it goes with the first answer. Only a page
  that talks to the site -- a member's -- shows it.
- **FR-003**: A call refused with 401 or 403 stops the page's calls for a while (`MP_REFUSED_AGAIN_MS`, 30 s), not for
  good: then it asks again, and talks to the site as before once it answers -- only if the site still takes the
  browser's session for the page's own member (`Records.stillMe`, its `/me`): another signed in on another page
  meanwhile is not the page's to ride as (review, cycle 1). The no-connection line counts its 10 s from each start of
  asking.
- **FR-004**: The web page keeps a ride it sends in the browser, under its member (`virtual-ride:unsent:<user_id>:<client_id>`),
  with its `client_id` and the moment it finished by the site's clock, before sending it; the site's answer taking it
  removes it. A ride refused by the site for itself (a 4xx but 401, 408 and 429) is not kept: the results say why. A
  member's kept rides are sent only as that member -- the site asked whom it takes the browser's session for first
  (`/me`), the session being the browser's and the page's member its own -- one after another: with the site's first
  answer to the page, when the page opens, and by "Send again". A ride the site cannot take now (a 5xx) keeps no other
  back; no network or a sign-out stops the round. One it refuses later is listed in the history as refused, with its
  reason, as the desktop app's (the last 10, `virtual-ride:unsent-refused:<user_id>`). "Send again" pressed while a
  round is out sends after it; a ride sent from another page of the browser is said to be on the site (review,
  cycle 1).
- **FR-005**: The results of a ride kept say: not on the site yet; why (no internet; the site not answering, probably
  being updated; not answering in time; the site not reached, the browser online; signed out -- sign in again and it
  goes after); kept in this browser, it goes by itself; "Send again". Once sent, they say so; sent or refused by
  another page of the browser, they say what came of it (the `storage` event). An answer naming no ride took nothing.
  A ride before, sent during the next one's results, writes nothing into them (review, cycle 2), nor an answer for it
  come late; a ride taken whose records then fail to come is not said unsaved (review, cycle 3). A ride the site held
  already -- its first try's answer lost, or another page of the browser sending it first -- is answered as its first
  save was: the records it set, its FTP test, where it stands with Strava and intervals.icu (review, cycle 5).
- **FR-006**: A ride the browser could not keep says: do not close the page, or save the ride to a file; while it is
  not sent -- its first try out too -- closing the page asks first (`beforeunload`), every such ride kept in the page
  till it is sent (review, cycle 1).
- **FR-007**: The menu's history lists a member's kept rides as not sent yet, as the desktop app lists its own. Each
  ride is kept under a key of its own (`virtual-ride:unsent:<user_id>:<client_id>`): two pages keeping and sending at
  once lose none (review, cycle 2).
- **FR-011**: The page names the member it rides as on its calls (`X-Page-Member`); the site refuses a call whose
  session is another member's by then as unsigned (401), so no call of the page -- a ride's first try, a kept ride, its
  settings, its place on the road -- goes as that member (review, cycle 2).
- **FR-012**: A page whose site did not say who rides as it opened (`/me` failing: deployed, the network down) asks
  again every 30 s (`RECONNECT_MS`) until it does, the member then known and their ride kept (review, cycle 2); a
  guest named so lets the last member's records and settings go, as a page opening as one does; a member named whose
  records then fail to come stays known (review, cycle 3). Named during a ride, the ride goes on as it started: the
  rider's figure, a guest's default settings and the account's copy of a member's come at the menu, and nothing of
  the browser's settings goes to the account before that copy is read (`SettingsSync.held`; review, cycle 5).
- **FR-008**: The desktop app answers a read it keeps a copy of (`desktop/lib/copies.js` COPIED) from the copy when
  the site answers 5xx or 429, as when it cannot be reached (FR-DSK-012).

## Out of scope

- Opening the web page without the site: the page itself comes from the site.
- A guest's ride on the web page: it goes nowhere now either (its file is offered).
