# Feature Specification: A desktop client for the virtual ride

**Feature Branch**: `618-desktop-client`
**Created**: 2026-12-11
**Status**: Draft, implementation started on the maintainer's word (2026-12-11)
**Input**: Issue #618 -- a desktop client for the virtual ride: the same maps, much better graphics, cross-platform,
released when its code changes.

## Decisions taken (the maintainer's answers, 2026-12-11)

The questions and every answer are kept outside the repository with the working notes; this is what they decided.

- **Electron, sharing the web trainer's own files.** The desktop app is an Electron shell that loads the same
  files the site's virtual ride page loads (`trainer/static/trainer/virtual-ride/`): the start page, the maps, the objects on
  a route, the physics, the group ride protocol, the texts, the devices. Nothing is copied or ported. Plain
  JavaScript, as today -- no TypeScript, no build step for the shared code.
- **One map, one file.** Both apps read the same `maps/<id>/map.js`. The map gains *semantic* attributes (a tree's
  species, its size and a seed; a building's floors, colour, roof and material; a road's surface) that the web
  ignores and the desktop draws in detail.
- **Quality presets: low, medium, high.** The web stays on low, as it looks today. The desktop defaults to high, on an
  Intel Mac to low (2026-12-25), and may be switched.
  - Target: 60 frames a second at 1440p on a MacBook M1 Pro on high; down to 25 is acceptable.
  - A 2020 laptop with integrated graphics: 30 frames at 1080p on low.
- **What becomes beautiful, in order:** the creatures of the fairy maps (dragons, penguins and the rest, behaving as
  today -- the dragons fly, and the leader over Dragon Volcano breathes fire now and then, as it has since
  2026-12-06; the maintainer asked for "really beautiful textured models of dragons breathing fire (some dragons
  there breathe fire)" and declined only NEW interaction, such as a dragon climbing out of the volcano at a rider), then trees, then grass and road surfaces, then buildings,
  then the sky and water. Every route at once, not one first.
- **Free and own material only, no budget.** Models and textures are free (CC0 and similar), procedural, or made by
  us. The maintainer's own photos of the Cosmostation route and of the Sokol racetrack (with their videos) are used
  as references and, where no person is in the frame, for textures.
- **Other riders in detail**, in this version: detailed figures, a pedalling animation and the teams' kits in high
  resolution.
- **Always summer** in this version. Snow where the web has it (the Cosmostation's top): snow banks on the roadsides,
  the road itself dry.
- **The sky as it really is.**
  - The sun, the moon in its real phase, the real stars and a beautiful Milky Way, for the route's place.
  - Either "now" -- the real time at the place, so starting from Argentina in the daytime may give a night on a
    route in Almaty -- or a chosen date and time.
  - Only the start is chosen: the sky moves on during the ride, and a sunset or a moonrise may happen on the way.
  - The fairy routes are placed in the steppe of Kazakhstan, and their time is that place's.
  - Time in a ride passes as in life.
- **Night.**
  - Street lights only where they exist in life: none at the Cosmostation's top or on the Kyrbaltabay road. On the
    children's routes they exist, on by default, with an option to switch them off.
  - A night slightly lighter than life, where the headlight clearly helps.
  - The headlight has modes on, auto and off; auto lights it at dusk. Other riders see it. It is set in the settings,
    as the view is, and switched during a ride.
- **Offline first.** The app works without the internet and without an account, as a guest.
  - Rides made offline or as a guest are kept and uploaded when a connection and an account appear.
  - On connecting an account, the app asks where to upload them, and whether to.
- **Sign in through the site.** The app opens the browser; the member allows it; the token comes back by itself.
  - Several accounts on one computer (the maintainer's two children each pick their own at the start), each with
    their own settings, devices and records.
  - A guest mode.
  - The token does not expire; it is revoked from the virtual rides section of the member's cabinet.
- **Devices: everything the web supports.** Bluetooth trainers (FTMS, or their makers' own ways), power meters, heart
  rate, cadence, and ANT+ through a USB stick, including the ANT+ shifter's gear (#640). The drivers come with the app;
  an instruction is the fallback where they cannot. Our own Bluetooth device chooser.
- **Riding together.** Riders from the web and from the app ride and race together. An outdated app is told to
  update -- and kept out of group rides -- only when the protocol changed incompatibly, never because a model looks
  better.
- **Release.**
  - Built on every merge that touches the app or the shared code.
  - Versions by release-please, as for the referee apps; zip archives for the referee apps' five platforms -- Linux
    x64 and arm64, Windows x64 and arm64, macOS arm64 -- and for Intel Macs, macOS x64 (the maintainer, 2026-12-25),
    those with an old macOS having one of their own (the maintainer, 2027-01-01; issue #833).
  - No code signing: on macOS the system's own Open Anyway, or `xattr -dr com.apple.quarantine`, in the
    instructions, on Windows "Run anyway" -- once:
    the app brings every newer version itself (the maintainer, 2026-12-26), and what an app downloads carries no
    browser's mark for the system to ask about.
  - The member's cabinet (virtual rides section) links to the releases, and the virtual ride page says, in one modest
    line, that the app exists.
- **Map packs.** The detailed models of a map are a pack downloaded on the first ride on that map and kept. Packs
  live in one release of their own, not in every app release, listed by a manifest with their sizes and hashes. The
  manifest's address may later point at the site instead of GitHub.
- **Defaults awaiting the maintainer's word** (asked 2026-12-12; the strictness of route shapes, FR-DSK-016, too):
  - a group ride or race shows the route's real sky "now", the same for every rider in the app; a chosen time is for
    solo rides only;
  - an app token acts with a member's powers only: what an organizer or an admin may do to others' races or events
    (cancelling or changing someone else's race, tying a race to an event) is done on the site, so a family computer
    where anyone can pick the owner's account gives nobody those powers;
  - a release on every merge, with no release PR. The version is worked out from the commits since the app's last
    tag, as release-please counts them. The alternative is release-please's release PR, merged by the maintainer as
    for the referee apps -- release-please itself cannot release without its PR.
- **The app may be a deploy ahead of the site** (it is built at merge, the site deploys at night): what the site
  does not offer yet is hidden in the app with a line saying the site has not been updated, never an error.
- **Not in this version:** new interaction on the route (a dragon climbing out of the volcano at a rider), spring and autumn, a coach riding for
  a child without an account, the beautiful mode on the web.

## User Scenarios & Testing

### User Story 1 -- A rider downloads the app and rides any route beautifully, offline (Priority: P1)

A rider downloads the zip for their system from the releases, unpacks it and starts the app. There is no
internet. They pick "Guest", choose a route and ride it in the high preset; the detailed models of a map they have
never ridden are not there yet, so the route is drawn as on medium, and the app says the detailed pack will come with
a connection.

**Why this priority**: it is the app's reason to exist: better graphics, everywhere, without depending on the site.

**Independent Test**: start the app with the network off and no account, ride a route, finish it; the ride is kept
locally and shown in the history.

**Acceptance Scenarios**:
1. **Given** no network and no account, **When** the rider starts the app and picks Guest, **Then** the start page
   is the web's, every map and route is offered, and a ride starts.
2. **Given** a map whose pack was never downloaded and no network, **When** the rider starts a ride on it in the
   high preset, **Then** it is drawn as on medium and a line says the detailed models will be downloaded when
   there is a connection.
3. **Given** a network, **When** the rider first rides a map, **Then** its pack is downloaded once, its hash checked,
   and kept; the next ride uses it without downloading.

### User Story 2 -- Several members sign in once and pick their account at the start (Priority: P1)

The maintainer and their two children use one computer. Each signs in once through the site; from then on the app
opens on a list of the three and Guest, and each picks their own.

**Acceptance Scenarios**:
1. **Given** a member presses "Sign in through the site", **When** the browser opens the site's page and they
   allow the app, **Then** the app receives its token by itself (no copying) and adds the member to its list.
   The page names the account that is signed in, with a way to switch to another, so a child does not add their
   parent by mistake; a new sign-in of the same member on the same computer replaces their earlier token.
2. **Given** three members signed in, **When** the app starts, **Then** it shows the three and Guest; each has their
   own settings, devices and records.
3. **Given** a member revokes the app's token in their cabinet, **When** the app next calls the site with it,
   **Then** the site refuses it and the app asks that member to sign in again; the others are not affected.
4. **Given** the computer's disk is read by someone else, **Then** the tokens are stored encrypted by the operating
   system's keychain (Electron's safeStorage), not in plain text. Where the system has no keychain (a Linux without a
   secret service, where safeStorage falls back to a fixed password), the app says so and asks before remembering a
   token; otherwise the member signs in again at each start.
5. **Given** a friend signed in once on the family computer, **When** they choose "Sign out on this computer",
   **Then** the app asks what to do with their unsent rides, revokes their token on the site, and deletes the token and
   that account's storage from the computer. Offline, the revocation waits and is sent at the next connection, and
   the app says so.

### User Story 3 -- Rides made offline or as a guest reach the site later (Priority: P1)

**Acceptance Scenarios**:
1. **Given** a member rode offline, **When** the connection returns, **Then** their rides are uploaded once each --
   a retried upload never makes a second ride on the site -- each dated when it was ridden, not when it was sent
   (its FIT, Strava activity and records follow that date).
2. **Given** rides made as Guest, **When** a member connects an account, **Then** the app asks whether to upload
   them and to which member, and does what was chosen; declined rides stay local. In the same question it offers to
   carry the guest's settings (height, weight, trainer, plan, preset) and remembered devices into that account when
   the account's own copy on the site is still empty, as the web hands a browser's settings to an empty account.
3. **Given** an upload the site refuses (a ride too long, a token revoked), **Then** the ride stays local with the
   reason shown, never lost.
4. **Given** rides not sent yet, **Then** the member's history and records in the app include them, marked "sent when
   online", also while they are being sent after the connection returns; finishing a ride offline says it is kept,
   never that it was not saved. A ride the site refused is listed with the site's reason.

### User Story 4 -- Web and desktop riders ride and race together (Priority: P1)

**Acceptance Scenarios**:
1. **Given** a group ride gathered on the site, **When** a rider joins from the app and another from the web,
   **Then** each sees the other, as two web riders do.
2. **Given** an app newer than the site (released at merge, the site deploying at night), **Then** it rides with
   others when the protocol ranges of the app and the site overlap (FR-DSK-014). Only when they do not -- the site
   older than the oldest protocol the app works with -- does it keep out of group rides and races, with a line
   saying the site has not been updated yet; solo rides go on.
3. **Given** the site's protocol moved on incompatibly, **When** an older app starts, **Then** it says plainly that it
   must be updated for group rides and races, with the link; solo rides still work.
4. **Given** only a model or a texture changed in a newer app, **Then** an older app is not warned and still rides
   with others.
5. **Given** a route whose shape changed on the site after the app was released (or the other way round), **When**
   a rider enters a race's line on it, **Then** a page whose copy of the route differs does not join that race and says
   which side is behind; other routes and solo rides are not affected.

### User Story 5 -- The sky and the night are real (Priority: P2)

**Acceptance Scenarios**:
1. **Given** "now" and a route in Almaty started at 14:00 UTC, **Then** the sky is Almaty's at 19:00 local: the sun
   low in the west or set, as it really is that day.
2. **Given** a chosen date and time, **Then** the sun, the moon (in its real phase) and the stars stand where they
   stood at that moment over the route, and move on during the ride.
3. **Given** a night on a route in a city, **Then** the street lights the map knows are lit; on the Cosmostation's top
   and on the Kyrbaltabay road there are none, whatever OpenStreetMap tags there (a route's "no street lights" in the
   map data, from the maintainer's word); on a children's route the lights are on unless the rider switched them off.
4. **Given** the headlight on auto, **When** dusk comes during a ride, **Then** it lights; others see it.

### User Story 6 -- The same routes, drawn in detail (Priority: P2)

**Acceptance Scenarios**:
1. **Given** the high preset, **Then** the creatures of the fairy maps are detailed, textured models flying as
   today; trees are of their species, varied by seed and the same for every rider; grass and surfaces are textured;
   buildings have floors, windows and roofs; the sky and water are rich.
2. **Given** the web, **Then** a route looks as it did before this change. **Given** the low preset in the app,
   **Then** its scenery looks as the web's, with the app's real sky, time and headlight on top.
3. **Given** the Cosmostation route, **Then** its road, its barriers, the pipe beside it, its snow banks, its spruces
   and junipers and the station's buildings follow the maintainer's photos.

### User Story 7 -- Devices work outside the browser (Priority: P1)

**Acceptance Scenarios**:
1. **Given** a Bluetooth trainer, **When** the rider adds it, **Then** the app's own chooser lists the devices found
   and the trainer connects as on the web.
2. **Given** an ANT+ stick on Windows without a driver, **When** the rider first uses it, **Then** the app installs
   the driver (asking for administrator rights once) or, where it cannot, shows the steps.
3. **Given** an ANT+ shifter, **Then** its gear is ridden and kept as on the web (#640).

### User Story 8 -- The app is released by itself and found from the site (Priority: P2)

**Acceptance Scenarios**:
1. **Given** a merge touching the app or the shared code, **Then** a release with every platform's zip follows.
2. **Given** a newer release, **When** the app starts with a connection, **Then** it says a new version exists and
   offers to update; pressed, it downloads it while the member rides on, showing how much has come, and, told to
   restart, opens again as the new version.
3. **Given** an update that cannot be done -- a folder the app may not write in, another file than the release's, a
   version that does not start on this computer --, **Then** the version there stays as it was, and the reason and the
   newest release's page are shown.
4. **Given** a member's cabinet, **Then** its virtual rides section has the download link and the list of the
   member's app tokens, each with "Revoke"; the virtual ride page says in one line that the app exists.

### Edge Cases

- A pack download interrupted or corrupt: the hash fails, nothing is kept, the next ride tries again.
- Two app windows of one member: one app instance only (the second start focuses the first).
- A member signed in on the app deletes their account: the token stops working; local rides stay, marked
  unsent.
- The site's address unreachable while online: as offline; uploads wait. A site that answers but cannot serve -- 5xx
  while it is deployed, 429 -- is the same: a member's kept reads come from their copies (issue #730).
- A route crossing midnight in "now" mode: the sky follows; the date in the start dialog is the place's.
- A clock wrong on the computer: "now" uses the site's clock when online (as the web does), the computer's
  otherwise.
- The graphics card without WebGL2: the app says so and offers nothing it cannot draw.
- An update on macOS: the ad-hoc signature changes, and the keychain may ask once more for the tokens: the install
  notes say so.
- A link to the site inside the app (sign in, the profile, Strava, registration): it opens in the system browser at
  the site's address, never inside the app. If the browser is signed in as another member than the app's, the site
  says so before anything is done there (FR-DSK-008).
- A computer clock running ahead: the app dates a ride by its clock corrected by the site's last known offset, and
  the site takes any `finished_at` ahead of its clock as now, so no retry is refused forever.
- A browser without WebGL2 or import maps on the web (three.js dropped WebGL 1 after r128; Safari before 16.4 has
  no import maps): the trainer says what the browser lacks, never a blank page.

## Requirements

### Functional Requirements

**The app and the shared code**
- **FR-DSK-001**: The app MUST load the web trainer's own files, the same versions as its release's commit, from
  inside the app (no network needed), and the web MUST keep loading them as today.
- **FR-DSK-002**: three.js MAY be upgraded from r128; the web MUST look the same or very close after the upgrade,
  checked by screenshots before and after on every route.
- **FR-DSK-003**: A quality preset (low, medium, high) MUST choose what is drawn from the same map data. The web uses
  low and nothing it did not draw before; the app defaults to high, on an Intel Mac to low: most of those draw with
  the processor's own graphics.
- **FR-DSK-004**: The map files MUST gain semantic attributes only -- what a thing is, never which model draws it --
  that the web ignores. The OpenStreetMap extract the maps were built from (2026-11-23) was not kept, so attributes
  are added to the existing objects without moving them: a fresh extract is matched to them by position, and new
  objects (street lamps) are added. A test MUST show that every existing object's geometry is unchanged.
- **FR-DSK-005**: What each preset draws (the web draws as today, whatever the app adds):

  | | low | medium | high |
  | --- | --- | --- | --- |
  | Scenery | as the web today | detailed trees, textured surfaces and buildings | all of it, plus grass blades, creatures' detail, rich water and clouds |
  | Sky and time | real sun, moon, stars, time modes | the same | the same, with the Milky Way and shadows |
  | Night | the headlight | plus street lights and lit windows | the same |
  | Post-processing | none | anti-aliasing | anti-aliasing, a glow round the lights at night, ambient occlusion |

  The trees of the land -- spruces, broadleaves, poplars -- are the web's cones and balls on low, shapes of their kind on
  medium and pictures of real ones on high. What a route's data plants by its kind (the web's `GROWS`: a pine, an olive, a
  vine, a rock ...) is the web's shape on low and a real plant's picture on medium and high alike (issue #741).

  The glow at night is the lights' own -- a lamp's head, a children's route's lantern in its colour, a rider's
  headlight, a children's map's crystals, the moon, a dragon's flame --, never a surface they light, however bright: a road's lines and a pavement
  under a lamp and the headlight are as bright as they are lit and no brighter. It comes once the sunset's glow has
  gone from the sky, which is never washed out (the maintainer, 2026-12-14).

- **FR-DSK-006**: Inside the app, every link to the site MUST open in the system browser at the site's address; share
  links MUST be built from the site's address; "Sign in" MUST start the app's own sign-in; making an event from the
  gather form MUST send the member to the site's virtual ride page in the browser with what they typed, so nothing is
  typed twice (principle XIII).
- **FR-DSK-008**: A link to the site that acts as the member -- connecting Strava, registering for a race, the profile
  -- MUST name the app's member. The site MUST check that its signed-in member is the same before going on, and
  otherwise say whose session it is, with a way to switch. Connecting Strava stays the browser round trip that
  specs/site/accounts.md already lists as an **Exception** to the API.
  - The page's `next` MUST be a path of this site: a full address, `//host` or `/\host` is refused.
  - The app MUST send its member-bound links through that page. Until the site has it (FR-DSK-007), it opens the
    plain address and says which account to be signed in as.
  - The page a round trip ends on MUST be a page of the site saying to return to the app (the cabinet's services
    card), never an `app://` address. The app reads `/me` again when its window regains focus.
- **FR-DSK-009**: The app's language MUST be the system's when it is Russian, Kazakh or English, else English; each
  account keeps its own choice (principles IV and VI). A member's is their account's: the app takes it as they sign in
  and whenever the site names another, and a language chosen in the app's menu becomes the account's (sent once the
  site can be reached); an account that follows its pages' language leaves the app's as it is. Guest's is the app's own.
- **FR-DSK-007**: The app MUST work against a site one deploy behind: features the site does not offer yet are hidden
  with a line saying so.

**Accounts and the site**
- **FR-DSK-010**: The site MUST let a signed-in member with a confirmed e-mail allow the app from a page of the site,
  and hand the app a token for the virtual ride's API only, without copying.
  - "Allow" MUST be seen without scrolling on a laptop, over the list of what the app may do: under it, a member signed
    in on the site never learnt that the app still waited (the maintainer, 2027-01-02).
  - A member whose e-mail is not confirmed MUST be asked to confirm it on this very page, or to change a mistaken one,
    and the letter MUST bring them back to it. On a phone or an Android tablet, where the letter may be read, the page
    says that the app is on the computer, in place of "Allow"; an iPad's Safari calls itself a Mac's and is offered it.
  - In Safari on a Mac the answer MUST come back by the app's own address, `team.universalbicycle.virtualride:/callback`
    (a reversed domain name, RFC 8252 7.1): told to warn before a website over HTTP, Safari stops at the loopback one,
    and the member stayed a Guest in the app (the maintainer, 2027-01-02). The app says it has one (`link=1`; a built
    app on a Mac alone), and the site names it by itself, never from what the page was asked. After "Allow" a page of
    the site opens the app and stays, with a button for it, the loopback address as the other way, and what to press if
    Safari stops at that. The code is the loopback address's whichever way it comes back, and the app takes an answer of
    this round's state alone: any website may open it by its address. One that no round waits for -- the app opened anew
    meanwhile, its hour out -- finds a Guest told that the sign-in failed and to try again; the page of a round that
    signed its member in, its button pressed again, has nothing to say. An app without an address of its own comes back
    by the loopback one, its member told beforehand what Safari may show. Other browsers come back by the loopback one.
  - While the browser has the sign-in, a member back in the app MUST be told what is left to do there, "press Allow in
    the browser", and offered the page again. "Later" closes that for the whole round and gives nothing up: "Allow" still
    ends it. The app waits an hour.
  - The page MUST accept only a loopback redirect (`http://127.0.0.1:<port>/callback` or `http://[::1]:<port>/callback`).
  - "Allow" MUST be a POST with CSRF protection.
  - The redirect MUST be parsed strictly: an exact host and path, no user part (`http://127.0.0.1:1@evil.example/`),
    S256 PKCE only. Tests send each of these variants.
  - The page MUST open in its reader's language, whatever the app speaks before anybody has signed in there: the one the
    member keeps on the site, else the one picked in this browser, else the browser's own, else the app's. The app's own
    last page in the browser, "go back to the app", speaks the same one (issue #822).
  - The page MUST name the signed-in account, with a way to switch, and everything the token allows:
    - rides, including deleting them, and sending them to Strava and intervals.icu;
    - records and settings;
    - group rides and races;
    - reading starred Strava segments and efforts, and intervals.icu's planned workouts;
    - reading the workouts and the FTP of Training, keeping an FTP typed in the app, and the account's language;
    - disconnecting Strava; connecting and disconnecting intervals.icu.
    Through an app token, `/app/tokens` lists and revokes only that token itself (signing out); the member manages
    the others in the cabinet.
  - A new token of the same member and the same installation of the app (a random id the app keeps) replaces the
    earlier one when the code is exchanged, not when "Allow" is pressed.
  - An app token MUST act with a member's powers only (default, to be confirmed). Refused through it:
    - tying a race to an event, one's own included;
    - opening a Discord room;
    - running others' races as an admin;
    - seeing races of hidden or invite-only events beyond what the member may see.

    Through it, `/me` reports `discord_rooms: false`. `organizes` stays, so the page still offers "Add it to the
    calendar", which in the app opens the site (FR-DSK-006). The allow page says these powers stay on the site.
- **FR-DSK-011**: An app token MUST be usable only for `/api/v1/virtual-ride/` (`/me` included -- whose answer to a
  guest MUST carry the protocol versions too), MUST NOT expire, and
  MUST be revocable by its member from the cabinet's virtual rides section and through the API; a reset of a
  forgotten password revokes all of them (the maintainer, 2026-12-24).
  - The site stores only a hash of it.
  - It works only for an active account with a confirmed e-mail.
  - Its "last used" time is written at most once every 15 minutes: a group ride sends presence every second.
- **FR-DSK-012**: The app MUST keep several members' tokens, encrypted by the operating system, and a guest.
  - The app MUST start on its own list of who rides, in this order: the members as they were added (one signing in
    again keeps their place), Guest, a row to add an account -- the one who rode last under the hand. With nobody
    signed in on the computer yet it is the same list, Guest and the row to add an account alone (the maintainer,
    2026-12-25). A row chosen opens that rider's window; adding an account opens Guest's and, once it
    is shown, the sign-in's page in the browser, which so stands in front. The list closed without a choice quits
    the app. The account menu lists them in the same order.
  - Each account MUST have a storage of its own (a persistent session partition), so their settings, devices and
    records never mix, online or offline.
  - Offline, the app answers the page's `/me`, `/records`, `/rides` and `/settings` from that account's last copies.
    The answers are marked as copies; the page then keeps its own records and history, the unsent rides included,
    instead of replacing them. The records' rules stay in one place (the site, and the page's own as today), never
    copied into the app.
  - A ride saved offline is answered as "kept, sent when online".
  - "Sign out on this computer" MUST revoke the token through the API -- offline, at the next connection --, delete it
    and the account's storage, after asking what to do with that account's unsent rides.
  - Each member's row of the start's list MUST have a basket that deletes the account from this computer (the
    maintainer, 2026-12-25); Guest and adding an account have none. The app asks first, in the system's window, Cancel
    under the hand: it says how many of the account's rides the site does not have, what goes for good and what stays
    on the site, and asks whether the member is sure. Then everything the app keeps of the account goes -- its token
    (revoked as at a sign-out), its unsent and refused rides, its language and remembered devices, its copies and its
    storage --, and the list stays open without it.
- **FR-DSK-016**: Every route MUST have a shape: a fingerprint and a shape version, kept in one generated file
  (`virtual-ride/data/route-shapes.js`, a global loaded by `<script src>` like the map files, so a page always holds the
  shapes of its own deploy; the site parses the same file) that a test pins.
  - The fingerprint is a hash of the ridden shape itself: the node generator builds each route with the shared
    shape code (projection, curve, spacing, smoothing, gradient -- a file of its own, apart from the drawing) and
    the vendored three.js, samples it every few metres, rounds the samples and hashes them with the length and the
    start, finish and checkpoints. It is worked out once, in node, never in a browser.
  - The shape version moves only when those samples change: a three.js bump, a refactor or a comment that leaves the
    ridden shape alone moves nothing.
  - Versions only rise: a test compares with main's file (CI fetches main for it). A route removed stays in the file
    as removed, so its version is never reused, and the site treats it as absent.
  - Nothing is used to refuse that was stored in advance. Entering a group's line is a call to the site of its own
    (`POST /groups/{id}/enter`), made and awaited before the race starts on the page, carrying the page's route
    shape and protocol range.
    - The site keeps them with the rider (a migration) and compares them with the riders already on the line -- or,
      when nobody is there yet, with its own current ones -- under a lock on the group's row, so two riders entering
      at once cannot both meet an empty line.
    - A call without these fields (an older page, an API client) is admitted as before (principle XI).
  - On a mismatch the rider does not enter, and is told which side is behind: the lower version.
  - A route missing from the site's shapes (one only a newer app has) cannot be gathered on. Pages hide groups on
    routes they do not have.
  - A race keeps its start, finish and checkpoints as stored, in metres. The shape version it was gathered on is
    stored for one purpose only, never to refuse: when it differs from the current one, its host is told the route
    changed since, and may cancel and gather it again (an event's race on the site).
  - Riding free or together on a route, riders whose shape or protocol does not match do not see or draft each
    other: presence carries both, and the site leaves out the riders that do not match. Only a race refuses a rider.
  - The site MUST hand the page its own shapes (route id to version and fingerprint, in `/me`), so the page can say
    what happens: a route whose shape differs is marked where it is chosen and gathered, with the side that is behind,
    and a ride on it says that riders on another copy of the route are left out. A route the site lacks is not
    offered for gathering (FR-DSK-007's line), never an error.
  - "On the line" means marked by `POST /groups/{id}/enter` inside its transaction (the rider's live row names the
    group and when it entered); a lobby presence does not clear the mark before the race starts.
  - A registered rider is checked in the same way before being joined to an event's race, so no bib is given to a
    rider who is then refused.
  - Model, texture or attribute edits change nothing.
  - Strict by default: any change of shape (to be confirmed by the maintainer).
- **FR-DSK-015**: The token MUST never leave for another host.
  - The app's bridge to the site MUST accept only paths under `/api/v1/virtual-ride/` and follow no redirects.
  - The window MUST refuse navigation away from the app and new windows.
  - The app opens in the system browser only `https` addresses of the site and of a short allow-list.
  - `app://` serves only the app's bundle and its packs folder, the path resolved and checked to stay inside them --
    never the accounts' files.
  - The bridge refuses a path with `..` or `.` segments, in any encoding.
  - Each rule has a test.
- **FR-DSK-013**: Saving a ride MUST accept an optional client id, so a retried upload never makes a second ride, and an
  optional `finished_at`, so a ride sent later keeps its own date. A date ahead of the site's clock, or before 2020,
  is taken as now (and logged); no ride is ever refused for its date. Both are
  optional fields (principle XI).
- **FR-DSK-014**: The protocol is what riders on different versions must agree on:
  - the presence and group schemas;
  - the shared rules that decide a race: physics, drafting, laps, finish and checkpoints.

  Its version is a constant in the shared code, sent as a header. The site MUST tell the app the versions it speaks.
  An app older than the oldest MUST say plainly it needs updating and MUST NOT join group rides or races until it
  is; solo rides go on.
  - Each side speaks a range, from its oldest to its current version. The shared code's copy of the range is
    checked against `trainer/protocol.py` by a test, and the app keeps the range it was released with.
  - "Oldest" moves only by an incompatible change.
  - Version 2 brings a workout together, a group's third kind (specs/723-group-workouts): the calls that list groups
    and open one by its link name the page's current version (`?protocol=`), and one older than 2 -- an app released
    before it -- is not given a workout together, which it would take for a race; its rides together and races ride
    on with it.
  - Version 3 brings the riders table's figures (specs/714-board-fields): the presence carries a rider's W/kg, heart
    rate and metres ridden, all optional, so an app of 1 or 2 rides on with 3; its drag area, of the exact weight, is
    not kept -- the default is. An app newer than its site shows dashes for others' new figures until the site's next
    update, its setup saying so (`nearby_figures`, FR-DSK-007's line).
  - An app and a site ride together when their ranges overlap: a newer app on a compatible site rides as usual.
    Otherwise the app keeps out of group rides and races, saying which side has to be updated.
  - A rider whose range does not overlap the ranges of the riders already on a race's line is refused, so an old
    and a new app cannot meet in one race on a site that accepts both. Nothing is stored in advance, so a change
    deployed later never strands a race gathered earlier.
  - The versions' one home is the site (`trainer/protocol.py`: current and oldest). The shared code's constant is
    checked against it by a test.
  - A test MUST fail when the protocol changes without the constant moving. The pinned SHA-256 cover:
    - the presence and group schemas as the API describes them (their OpenAPI JSON);
    - the race rules' own files, hashed without their comments and blank lines.

    The shared JS rules move into files of their own first, so an edit of a lobby screen does not trip the test.

**Offline**
- **FR-DSK-020**: Everything except group rides, races and services (Strava, intervals.icu) MUST work without a
  network and without an account.
- **FR-DSK-021**: Rides MUST be kept locally until the site has them: each as a file in the app's user data, written
  before the first attempt to send it and removed only when the site answers that it has it (a new ride or the same
  client id). A guest's ride MUST be kept in the same form, and uploaded only where the member chose, after asking.

**Sky, time and light**
- **FR-DSK-030**: The app MUST draw the sun, the moon in its real phase and the real stars for the route's place and a
  moment -- "now" or a chosen date and time -- and move them as the ride goes on. The setup page sets them in its
  Graphics section, a section of the app's own after the web's five, beside the graphics preset and the lamps along
  the route: "Sky: date and time", now or chosen (the maintainer, 2026-12-14; since 2026-12-23 the section is
  Appearance, the web's too). The view while riding stands first there and the rider's headlight under it (#786; both
  with the rider until 2027-01-02), then these, the app's alone.
- **FR-DSK-031**: The place's local time MUST be worked out from the route's coordinates, not stored (principle VIII).
- **FR-DSK-032**: Street lights MUST come from map data: a route's own lit stretches (`lit` -- from its start to a
  point or a metre of it, a lamp every so many metres at the road's edge, side to side on a two-way road and on the
  right of a one-way one, ever further apart where the lighting fades, none past the last stretch, its posts of
  their own colour and with a second arm away from the road where the route says so), else the map's
  OpenStreetMap street lamps beside it; a route without either has none. No lamp stands on a road -- the route's
  own, one that meets it or one under it --, in a tunnel or twice where a road is ridden again; on a bridge it
  stands on the parapet. A street lamp's pool of light is wide enough for a lit street's lamps to leave no dark
  stretch between them. The pools are worked out where they fall, pixel by pixel, on the land and the roads under
  the 64 lamps nearest a point 300 m ahead of where the camera looks -- laid as a mesh over the ground, every kerb
  and bank cut them into steps, triangles and squares (the maintainer, 2026-12-19) --, and a tree's picture on high
  takes their light on its colour by how near its foot stands, its crown less as it rises over the lamp's head, lit
  neither by the lamps' nor by the headlight's real lights: lit so as flat squares, each square showed as a lit
  rectangle. They and lit windows are drawn on medium and high. The lamps -- a map's and the children's routes'
  lanterns alike -- MUST have on, auto and off, set in the settings before a ride and not switched during one; auto,
  where they start, lights them at night. A children's route's lanterns are in its own style -- a candy cane, a
  caged flame, a flower, a glowing toadstool, a ship's lantern, a globe -- and a route that names none has the globe.
- **FR-DSK-033**: The headlight MUST have on, auto and off; auto lights it at dusk; it MUST be set in the settings and
  switched during a ride; it starts on auto. Auto lights it while the sun is under 2 degrees above the horizon and
  puts it out above 4 (a gap, so it does not flicker). Its state travels in presence (an optional field the site stores and
  passes on), and riders in the app MUST see the others' headlights; the web draws none. A rider whose state is
  unknown (a web rider) is drawn with the headlight on auto.
- **FR-DSK-034**: In a group ride or race every rider in the app MUST see the same sky: the route's real time
  (default, to be confirmed by the maintainer). The web keeps its own fixed sky.
- **FR-DSK-035**: Roadside snow banks MUST follow the same height rule as the web's snow (`SNOW_FROM_M` in
  `js/world.js`), not a second rule; none stands along a barrier the route's data tells, which it buried
  (2026-12-28; `desktop/page/snowbanks.js`). Outcrops and wide patches of snow, meant for up the slope, keep 130 m off
  every bend of the road (`desktop/page/rocks.js`).

**Graphics**
- **FR-DSK-040**: On high the app MUST draw: the fairy creatures as detailed textured models with today's behaviour,
  the volcano's leader twice as large as the web's figure and its fire with it, a giant over the others (the
  maintainer, 2026-12-14); a model still in its file given its life by the app -- a walker's rock and bob, a flier's
  wings beating --, a bee's wings alone beating, each on its root, its legs, feelers and body still (the maintainer
  and their son, 2026-12-19: its legs beat with its wings, "jerky", "grass sticking out of its chin"); a flier facing
  as the web's figure does and its wings beating along its body's line, however askew its file has it -- the bee 27
  degrees, the parrot a quarter round, which flew backwards beating its head and tail --, a bird's wing feathers each
  beating whole with its side, the small feathers coating its body -- its flanks and back -- still on it;
  the Sea of Monsters' two giants as finer models of the site's own, carried by the app, moved part by part as the
  web's figures are (issue #814; `desktop/page/monsters.js`);
  the children's maps' things -- sweets, houses, rocks, plants -- as models where the creatures pack has one, or made
  by the app itself where none fits (flowers; bamboo of jointed stalks and narrow leaves, the maintainer, 2026-12-24),
  each where the web's figure stands and as large;
  trees by species and seed, the same for every rider; textured grass and surfaces; buildings with floors, windows
  and roofs; the real sky; water with reflections; roadside snow (FR-DSK-035); the other riders as detailed figures
  with pedalling and their teams' kits in high resolution; the kits' list in the rider's section showing each kit on
  that figure and its bike, as the turning figure over it does (the maintainer, 2026-12-19: it showed the web's
  figures).
- **FR-DSK-043**: On medium and high the roads beside the route MUST read as roads: asphalt's grain, edge lines and a
  centre line where a road is wide enough, a gravel verge, and a bank from each edge down to the land wherever the
  road stands over it -- none hangs in the air. Out of town a road up to a bridge climbs on such a bank; a town's
  keeps its walls.
- **FR-DSK-044**: On high the rider's own figure MUST ride the kind of bike chosen in the settings and sit as that bike
  asks: a road or gravel bike in its drops with the back as high as on the hoods -- the figures held the hoods while the
  eyes held the drops (the maintainer, 2026-12-15) --, an aero road bike in its drops with the back lower, a time trial
  bike laid out on its bars, a hybrid or a mountain bike upright on a flat bar. The other riders of a ride, whose kind
  of bike the page does not say, ride the road bike. In first person the bars before the eyes are that bike's own -- a
  drop bar, a time trial's base bar and extensions, a flat bar --, standing higher than the page's drop bar and tipped
  toward the eyes, so that the bar and a short piece of its stem show above the route's profile at the screen's foot,
  centred on the stem -- in the drops a little higher, their hands under the profile otherwise, a time trial's lower,
  its base bar and pads by the profile, the computer half behind it; lower still as a wider lens would show the whole
  stem (the maintainer, 2026-12-15; the photo mode's, gone since 2026-12-16) --, and held by the rider's hands in
  cycling gloves of the colour the rider chose, dark until they do (the maintainer, 2026-12-30, #803), their fingers'
  last joints bare -- not the page's round gloves, which read as a drop bar's horns --
  where that bike is held: a drop bar in its drops -- on the hoods they looked poor (the maintainer, 2026-12-15) --,
  toward their hooks along the tube, the bar's ends out behind the fingers -- nearer the ends the hands held the bar by
  its very ends (2026-12-15) --, a flat bar on its grips, a time trial's at the extensions' tips with the forearms lying
  on its pads, not under them, the elbows on the pads' backs and the arms bent only past them -- bent on the pads, they
  looked broken; each wrist straight as a hand's goes, the forearm coming in from the frame's lower corner. The computer
  stands over the stem on one mount, as the maintainer's own: on the stem's faceplate, up under the computer, not in the
  air (2026-12-15). Its screen shows the speed, and under it the power from a meter or the demo, else the pulse from a
  strap, else the cadence from a sensor, else the ride's minutes -- the HUD's own numbers. A drop bar is drawn from 30 %
  of its model's mesh: at 4 % it was full of holes, the road seen through it (the maintainer, 2026-12-14). A figure
  pedals as a rider does: its seat still on the saddle -- the hips do not sway with the legs -- and each leg working in
  one plane, the knee over the line from hip to pedal or a touch inside it, never thrown out to the side. Its back is
  rounded a little from the saddle to the neck, hollow nowhere, whatever the seat (the maintainer, 2026-12-30, #803); a
  race's number lies on it as it bends, under the team's name, read the right way up by the riders behind. Its shorts
  run across the cleft between its buttocks as cycling shorts do, not down into it (the maintainer, 2026-12-19: "the
  half-buttocks too far apart"), and are whole between the legs: seen from behind over the saddle, no slot and nothing
  seen through at any moment of the turn (the maintainer, 2026-12-24). Its bike's wheels turn true, in the bike's own
  plane, their tyres on its middle; its cassette, its chainring and its brakes' discs turn about their own axles, a
  wheel is whole from both sides, and nothing that stands still goes through a tyre, whatever the bike (the
  maintainer, 2026-12-30, #803); the wheels go round by the metres ridden, down a hill with the pedals still too. Its
  hands hold its bars as the eyes' do: gloves closed round the bar where that bike is
  held, the fingers round it -- not the figure's own open hands, their fingers spread beside the bar --, each figure
  seated on its own bars: a mountain bike's apart from a hybrid's, their bars standing up to 3 cm apart (the maintainer,
  2026-12-15).
- **FR-DSK-045**: On medium and high the land of a children's map MUST have a surface, not one smooth tone: grain and
  patches everywhere, cracks and ash on burnt land, the wind's ripples on sand -- matte: the land takes none of the
  sheen the creatures have.
- **FR-DSK-046**: In the app, on every preset, a children's map's crystals MUST glow, each in its own colour, the page's own
  figures and the creatures pack's models alike: too faintly to see by day, ever more visible as the sun sets, lights
  of many colours at night, on high with a softer glow round each than a lamp's. A model that replaces a figure keeps
  the glow.
- **FR-DSK-041**: Every model, texture and data file MUST be public domain, CC0, CC BY (with its credit shown) or an
  equivalent permissive licence, procedural, or our own -- never non-commercial, no-derivatives or share-alike, with
  three named exceptions: OpenStreetMap's data under ODbL (credited as the page credits it today),
  timezone-boundary-builder's time zone polygons under ODbL (credited with it) and fonts under the SIL Open Font
  Licence. Each third-party one is listed with its licence and source, and its terms are confirmed BEFORE it is
  committed (git history keeps what lands).
- **FR-DSK-042**: No photo with a person in it is published or used as a texture.

**Devices**
- **FR-DSK-050**: The app MUST connect every device the web does, over Bluetooth and ANT+, with its own Bluetooth
  chooser.
- **FR-DSK-053**: With "Connect automatically" on, the app MUST search for the rider's remembered Bluetooth devices
  by itself -- at the start and again while one is away -- with no chooser shown, taking the device of a name asked
  for (of two of one name, the one it remembers); a device known from the account by its name becomes the one
  connected, not a second entry. With it off, it MUST search so for the devices lost on this visit: one that fell
  asleep before the start comes back as it wakes (issue #839). The app's words never speak of a browser or its flags.
- **FR-DSK-051**: The app MUST install the ANT+ stick's driver where the system needs one and allows it (Windows:
  WinUSB; Linux: a udev rule), asking for rights once; otherwise it MUST show the steps.

**Release and packs**
- **FR-DSK-060**: Every merge touching the app or the shared code -- whatever its commit types -- MUST lead to a
  release with zips for Linux x64 and arm64, Windows x64 and arm64 and macOS arm64 and x64 (Intel), its notes saying in
  the three languages which file is whose. The version is worked out from the conventional commits since the app's last
  tag; a merge with only refactor, chore or build commits makes a patch release (default; release-please's PR flow if
  the maintainer chooses it).
  - An Intel Mac with macOS 10.15 to 12, which the app's engine no longer takes, has a zip of its own,
    `mac-x64-old-macos`: the same app on the last engine that runs there (the maintainer, 2027-01-01; issue #833). That
    engine gets no more security fixes, and the notes say so.
- **FR-DSK-061**: The app MUST tell a member a newer release exists and, at their word, MUST update itself (the
  maintainer, 2026-12-26: every release had to be downloaded by hand). It looks only at the app's own releases (their
  tag), not the packs'.
  - A small window names the version once and stays reachable from the Account menu, in it and not beside it: a Mac's
    menu bar takes submenus alone. "Update" downloads the release's zip for this computer -- a Mac's by its macOS too:
    the usual one once an old macOS is updated -- into a folder beside the app, showing the share that has come, with
    Cancel; a ride goes on meanwhile. The file MUST match the size and the SHA-256 GitHub lists for it.
  - Nothing of the app is touched before the member's second word, "Restart"; a ride under way is asked about first.
    The new version is started from where it was unpacked and says it runs on this computer; only then does the old one
    go, and the new one takes its place and opens there; the app opened by hand meanwhile closes at once and leaves it
    to that. Whatever is refused is put back, and the old one opens again, saying why.
  - Only what a release brings is replaced: on Windows and Linux the person's own files in the app's folder stay, and a
    Mac's app keeps the name it was given.
  - Where it cannot be done -- also for an app macOS runs from a hidden read-only copy, never moved from where the
    browser put it -- the window says why and offers the newest release's page.
- **FR-DSK-078**: The setup page's last line MUST name the app's version, in the app alone, the same on every system:
  a Mac's menu names it, nothing in the app did on Windows and Linux (the maintainer, 2026-12-25). After it, what draws
  the picture: the graphics card by its name, or that the processor does in its stead -- the first thing to ask of a
  picture that stutters (issue #864).
- **FR-DSK-082**: On a Mac the app MUST draw with the graphics card wherever it can be had (issue #864: a frame in 1.2 s on
  a Catalina laptop that other programs draw smoothly on). The engine has the processor draw where the card is on its
  list of those not to be trusted, or where the card's Metal is older than it asks for and its OpenGL has failed.
  - Before its first window shows, the app looks at what draws. The processor, and it starts itself anew, asking for
    the card all the same; the processor still, and once more, back on the engine's own way, whose processor draws the
    faster. What it came to is kept for the computer: the next start takes it at once. Each new version of the app asks
    anew, so that a card not had at one bad start is not given up for good.
  - A card's process that fails is begun anew and the ride goes on. Where it fails on and on, the engine has the processor
    draw till the app is started anew. Failing so on the engine's own way, that start asks for the card all the same,
    and this way is kept whatever fails on it.
- **FR-DSK-083**: On low, in the app alone, a ride drawn at under 22 frames a second MUST be made cheaper a step at a
  time: its edges no longer smoothed, then the picture smaller, to half its width and height at the least, and
  stretched to the window (issue #864). A ride's first frames do not count: its world was built before them, and each
  thing in it is drawn for the first time. A step that makes the frames no shorter by a tenth is followed by one more:
  smoothing may cost a card next to nothing where the picture's size costs it much. If that has not helped either, both
  are taken back and tried again a minute on: it is not the card that holds that computer up, or a dearer place has
  been come to meanwhile. Each ride is looked at anew, and a step not judged by its end is taken back. What was reached
  holds till the app is started anew. Medium and high draw as chosen, and the web as it did.
- **FR-DSK-079**: The app's menu -- the accounts, the language, the view, an update put off -- MUST be in sight on every
  system, but in a full screen: on Windows and Linux it was behind Alt, and nothing said so (the maintainer,
  2026-12-26).
- **FR-DSK-062**: Map packs MUST be published apart from the app's releases, listed in a manifest with sizes and
  SHA-256 hashes; the app MUST download a map's pack on its first ride there, check it, keep it, and replace it only
  when the manifest names another one. The manifest's address MUST be a setting.
  - Every pack carries a format version: an app takes the newest pack it can read, and older packs stay published for
    older apps.
  - The app itself MUST carry everything low and medium need. Packs hold only what high adds. Budget: the app's zip
    at most 350 MB, a map's pack at most 500 MB.
  - The first online ride on a map starts at once on medium and downloads the pack meanwhile; the next ride uses it.
  - Unpacking MUST refuse a path outside the pack's folder, and a pack MUST hold no code.
- **FR-DSK-080**: Only the ten newest releases of the app, and the ten newest artifacts of each of its builds, MUST be
  kept, whatever their age: a release that comes out deletes the older ones (the maintainer, 2027-01-01; issue #835).
  Their tags MUST stay, which the next version is counted from, and the packs' releases MUST NOT be touched. The
  app's button of the download page MUST open the newest release's: the one a window names may be gone by then.
  GitHub itself drops an artifact after 90 days.
- **FR-DSK-063**: The site MUST link to the releases from the cabinet's virtual rides section and mention the app in
  one line on the virtual ride page.
- **FR-DSK-064**: The app MUST carry its fonts: offline it looks as online.
- **FR-DSK-065**: The Linux zip MUST start on current Ubuntu, whose AppArmor stops the sandbox of an app unpacked by
  its user before the app's own code runs.
  - The zip's entry point is a launcher script. It checks the restriction and the profile, offers to install the
    AppArmor profile through pkexec or prints the steps, then starts Electron.
  - The launcher speaks the system's language (ru, kk, en): its messages are read from a UTF-8 text file beside it,
    since the repository's shell files are ASCII; English when the file or the language is missing.
  - The profile is bound to a path, so it is offered again when the app is unpacked elsewhere.
  - The install notes give the manual steps.
- **FR-DSK-066**: The install notes MUST say that Windows Smart App Control, when on, refuses an unsigned app with no
  "Run anyway", and how to turn it off. Of a Mac they MUST tell the first start where nothing is folded away: the
  system's own button first, by the name that Mac shows -- its Russian is another before macOS 15, and macOS has no
  Kazakh --, then the command, with what its answers mean.
- **FR-DSK-067**: A double click where the page has no control -- the scene, the loading screen, the menu outside its
  sections -- MUST turn the window full screen or back, as a video player's does and as the View menu's own item (the
  maintainer, 2026-12-16); a control, a section, a window over the page and the ride's own controls keep their double
  clicks.
- **FR-DSK-068**: On a kids' map the night sky MUST be deep space -- clouds of glowing gas, the galaxy's band with its
  dust and its bright heart, far galaxies, stars of many colours -- coming out as night falls, as the stars do, on every
  preset; a real map keeps its real sky (the maintainer, 2026-12-16).
- **FR-DSK-069**: On a kids' map the start and finish's portal MUST glow with a mysterious light round the clock -- its
  runes in their own colour, its stones with them, breathing slowly --: a trace by day, as a crystal's, plain at night
  (the maintainer, 2026-12-16).
- **FR-DSK-070**: A snapshot in the app MUST be its window as it is -- the scene and everything over it in the ride --,
  photographed by the app, not drawn anew; "Save all" MUST ask for a folder in the system's window and write there only
  the ride's JPEGs under their own names, never over a file the folder has (the maintainer, 2026-12-16).
- **FR-DSK-071**: The sun's shadows MUST follow the sun smoothly, a little every frame -- never in steps: the sky
  setting the sun every two seconds made every shadow jump a little each time (the maintainer, 2026-12-18, Cosmostation
  above the Big Almaty Lake viewpoint at 11 in the morning), and a light held for a degree -- two of the sun's own
  breadths -- left a setting sun's shadows standing while it set (the maintainer). The shadows' picture MUST be laid on a
  grid counted from near the rider, not the world's origin, and moved there without moving an edge; a turn of more than
  two degrees -- a moment picked far off, another place -- is taken at once, a nearer one within the next two seconds
  (`desktop/page/shadows.js`, `desktop/page/post.js`).
- **FR-DSK-072**: The snow banks on a road's sides MUST be closed all round -- their ploughed face, their floor to the
  land behind and both ends --, so a bank seen from a turn below or from far off past a bend is snow, never a hollow
  shell (the maintainer, 2026-12-18; `desktop/page/snowbanks.js` `closedRun`); a bank's outer foot MUST lie under the
  ground drawn there, never hanging off the shoulder over an embankment's fall, and a run of banks whose crest stays
  under 30 cm MUST be left out -- it lay on the shoulder as a white sheet (the maintainer, 2026-12-19; `bankProfile`,
  `bankRuns`); a drift on a slope MUST have its whole rim under the land, never seen through from below
  (`desktop/page/rocks.js` `rimDrop`).
- **FR-DSK-073**: In a ride the app MUST write each control's key small on it -- the view, the headlight, a snapshot,
  the pause, the power lock and its steps, the gears and the demo's power --, the word for Space in the page's language, and tell a
  screen reader the keys (`aria-keyshortcuts`); a key written on a control MUST work by its letter and, where a
  Russian or a Kazakh layout types another letter there, by its place (`e.code`); the web's page MUST write them too
  where a mouse is, and none on a phone or a tablet (the maintainer, 2026-12-18 and 2026-12-19; `js/keys.js`, a module the
  page names after its own scripts, for the app and the web alike).
- **FR-DSK-074**: On medium and high the scenery seen across the land MUST stand on past the web's band to
  `appHooks.wide` times as far off the road -- twice on medium, four times on high --, short of the land's edge and
  no nearer any leg of the road than the band reaches, a third as thick there (`OUTER_THICK`): a kids' map's plants
  seen from 600 m (trees, dunes, cactuses, boulders, houses) and its biome's land with them, Medeu's spruces, and on
  high a mountain road's outcrops; a real map's woods MUST keep more of their trees past 150 m of the road -- thicker,
  not wider: its map data hold woods within 500 m, buildings within 250 m. What it adds MUST draw its numbers from
  streams of its own: the band by the road, the animals and the stars stay the web's, one world a day for every rider
  (2026-12-07); low MUST keep the web's scenery and the web's MUST stay as it was (the maintainer, 2026-12-18: "by
  the road some things, past them emptiness"; `desktop/page/scenery.js`). As thick as in the band, a kids' jungle drew
  36 frames a second for 115 (2026-12-19). A route without OpenStreetMap trees -- none today -- keeps the web's.
- **FR-DSK-075**: On medium and high a road's shoulders -- the route's and the roads' going on -- MUST show a photo's
  grain over the web's own colour: a town's pavement paving stones, every other road's gravel (a mountain's, a
  steppe's, a racetrack's run-off, a kids' path's in its own colour -- each biome's verge, or a route's one path
  colour where its look gives one), laid by the ground's metres; the
  photo's brightness alone, so the shoulder keeps the web's colour and no relief shimmers at a low sun (the maintainer,
  2026-12-18: "the shoulder is a strip of one colour"; `desktop/page/surfaces.js`, Poly Haven's CC0 pictures).
- **FR-DSK-076**: On medium and high, where the sun's disc is behind the land kilometres off -- a far ridge across the
  valley at a low sun --, the sun's light MUST be taken from the land and from all that stands on it there, as much as
  of the disc is hidden, its edge as soft as the sun is wide (0.53 degrees): no lit slope, no rider's shadow and no
  glint on the water in a ridge's shade. Worked out on a field 24 km a side round the rider, fading out over its outer
  2 km, from the land and the far range's relief as drawn, out to 20 km toward the sun; anew as the sun turns a tenth of
  a degree or the rider rides 3 km, a millisecond of work a frame, a new field fading in over 3 s (the maintainer,
  2026-12-19; `desktop/page/farsun.js`). Its cost, uncapped on the Cosmostation: on high some 3 % of the frames (148
  to 143 fps), the same while a field is worked out; on medium some 9 % (233 to 212). A field begun is begun again only
  for a sun that jumped a degree -- the sky's time changed --, so a slow computer finishes it; a field shown for a sun
  since jumped shades nothing, the new one fading in from none. The near shadows stay
  the shadow map's, on high.
- **FR-DSK-077**: A ride MUST be heard as the page hears it (`specs/site/site-shell.md`, its zones' beds and calls by
  day) and more (the maintainer, 2026-12-19, tmp/tasks.txt task 25; `desktop/page/sounds.js`): a zone's night beds and
  calls by the sky's clock -- the day's birds falling quiet and the night's crickets, frogs and owls coming in as the
  light goes, the dusk's glow counted as some day --; each thing that sounds in nature where it stands, placed round
  the head as the camera hears it (HRTF: a dragon passing over heard over the head, not thrown from ear to ear) and
  growing louder all the while the rider comes nearer, never all at once beside it: 3.9 dB as its distance halves, a
  river heard over the rider's own tyres from some 55 m (the maintainer, 2026-12-24), the ten loudest loops at a
  time -- a kids' map's animals by their kinds (a dragon's
  wings as it flies, each downstroke loudest mid-way down the wings drawn -- started as much earlier as the sound's
  way out is late, a Bluetooth headset's --, its upstroke softer, its wings and roar heard from 300 m and whole within
  30 m, a larger dragon further and lower by its size -- the volcano's giants from the road --, the two loudest
  beating things at a time, each coming and going softly over two seconds, its roar now and then and its fire as it
  breathes it, the fire at its gain eight times as far as the dragon's wings and roar and heard within three times
  their range, softer toward that edge -- on the volcano's side of the loop, not over all of it --, lowered by its
  size half as much -- the volcano's leader's, 0.7 to 1.7 km from the road, was not heard or not told for a flame (the
  maintainer, 2026-12-19); an elephant's trumpet; a cat's meow, purr or chirrup, heard from the road it is ridden past on
  more often than not (the maintainer, issue #845); every animal's calls, a pond's frogs' too, come by its own turns of
  the clock all riders share, never by a page's own dice, so that riders in one place hear the same (the maintainer,
  2027-01-02); a sleeper silent), a geyser as it bursts, a windmill's
  sails as each sweeps past the bottom of its own turn and its wood once a turn, a lava pool, a fumarole, a pond
  (lemonade fizzing where it is lemonade), a river of water or of chocolate, the volcano's rumble, a real map's rivers
  along their ways, each heard once, its ways joined where they meet --; and the trees' rustle as loud as the wind and
  as many trees as stand within 40 m, counted where they stand on every preset. What each says is the page's table
  (`audio/zones.js` "animals" and "things"); its files are the sounds pack's, downloaded once and asked for each ride
  (FR-DSK-062): a thing whose sound has not come is silent, as on the web. One volume, the page's. A route may be
  heard at a scale of its own (`audio/zones.js` "routes"; the maintainer, 2026-12-19): on Thumbelina's, whose rider is
  a thumb tall, its zones, animals and things sound an octave lower and twice as slow, its things heard from twice as
  far -- a bee a big thing's buzz --, and its butterflies' wings beat as something big's do, beat by beat as they are
  drawn, a snail squelching as it crawls. A hidden window's things fade out (its camera stands where it hid); the pack
  is asked for each ride once the member's volume is up; the Credits menu names every sound's source
  (`desktop/CREDITS.txt`, written by `scripts/virtual_ride/sounds.py`). A sound of a movement drawn is played by the
  movement, a beat at a time, never looped at a pace of its own: a dragon's looped wings beat out of step with the
  wings drawn (the maintainer, 2026-12-19).
  The rider's own tyres MUST roll as the bike chosen does (the maintainer, 2026-12-21; `audio/zones.js` "tyres",
  `desktop/page/sounds.js tyreAt`): a slick's even rustle -- the road's grain under it --, a knobby tyre's slight buzz
  under the rustle -- a mountain bike's an even pulse of the air each knob squeezes out, the back wheel's tone with
  it, a gravel or city tyre's small knobs a puff each, a little uneven --, each bike's a loop made at 30 km/h and
  played as much faster or slower as the speed is to it, heard over a city's traffic (at two fifths of today's
  loudness none was heard even at 50 km/h down Granfondo, the maintainer, 2026-12-21), louder by 7 dB for a speed
  doubled up to 60 km/h and no louder past it -- a descent's tyres would set the world's limiter ducking every other
  sound --, the knobs' buzz falling a further 6 dB for a speed halved below 30 km/h, silent standing and in a pause,
  following the ride in a hidden window too (stepped with the ride's sound, not with the frames drawn); a peaking
  filter for the bike's frame and wheels, a lowpass for the ear above them. Listened to by speed before it went in: a
  swell once a wheel's turn chuffed like a locomotive, a mountain bike's knobs as a ringing slap each hummed like a
  motor and as puffs of noise at random crunched like snow, and a loud buzz at 10 km/h was a motor's -- none of them is
  a tyre's.

### Key Entities

- **App token** (site): a member, an installation id, a name the app gives (the computer's), a hash of the token,
  when it was made and last used, when revoked.
- **Account** (app): a member's id and name, their token (encrypted), their settings, devices and records; Guest is
  one with no token.
- **Installation id** (app): a random id the app keeps in its user data, naming this installation to the site.
- **Unsent ride** (app): a ride with its client id, its member (or Guest) and why it is not on the site yet.
- **Map pack** (release): a map's id, the pack's version, size, SHA-256 and address.
- **Protocol versions** (site): the version the site speaks and the oldest it still accepts.
- **FR-DSK-081**: The scene's depth MUST be kept reversed, in floating point, where the browser has `EXT_clip_control`, and
  logarithmic where it has not (`js/render.js`, the web's page alike): a logarithmic one is written by each pixel's shader,
  and the card then draws whole what something nearer hides. On high on an M1 Pro at 2560x1440 a frame by the 12th
  kilometre of the Cosmostation took the card 46 ms and takes 19, by its lake 41 and 20, on Medeu's fifth 30 and 19; on a
  5K screen 93 and 28 (2027-01-02).

## Success Criteria

- **SC-001**: On a MacBook M1 Pro, every route runs at 60 frames a second on high with a 2560x1440 drawing buffer most
  of the time, and never under 25.
- **SC-002**: The web's routes look the same as before the change: screenshots taken route by route with a frozen
  clock and frozen randomness differ by no more than 2 of 255 on average per channel, no 64x64 tile by more than 8,
  and at most 0.5 % of the pixels by more than 24 -- a missing dragon or landmark fails it.
- **SC-003**: With the network off, a guest rides every route; with it back, nothing ridden is lost or doubled.
- **SC-004**: A web rider and an app rider see each other in one group ride.
- **SC-005**: A release for every platform appears after a merge without anyone's hand.

## Assumptions

- The site's protocol keeps its present endpoints (`/api/v1/virtual-ride/`) and only grows: the app adds headers,
  optional fields and the new calls this specification names (app tokens, entering a line), nothing removed or
  changed for older callers.
- The maintainer's photos and video are theirs and may be used. The video ("Big Almaty Lake uphill", in the working
  notes' `video/` since 2026-12-12) shows Garmin figures over the road: a reference, not a texture.
- GitHub Releases hold files up to 2 GB each, up to 1000 files a release, with no limit on a release's total size or
  downloads; packs stay under those.
