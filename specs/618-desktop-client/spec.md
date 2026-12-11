# Feature Specification: A desktop client for the virtual ride

**Feature Branch**: `618-desktop-client`
**Created**: 2026-12-11
**Status**: Draft, implementation started on the maintainer's word (2026-12-11)
**Input**: Issue #618 -- a desktop client for the virtual ride: the same maps, much better graphics, cross-platform,
released when its code changes.

## Decisions taken (the maintainer's answers, 2026-12-11)

The questions and every answer are kept outside the repository with the working notes; this is what they decided.

- **Electron, sharing the web trainer's own files.** The desktop app is an Electron shell that loads the same
  files the site's virtual ride page loads (`trainer/static/trainer/alatau/`): the start page, the maps, the objects on
  a route, the physics, the group ride protocol, the texts, the devices. Nothing is copied or ported. Plain
  JavaScript, as today -- no TypeScript, no build step for the shared code.
- **One map, one file.** Both apps read the same `maps/<id>/map.js`. The map gains *semantic* attributes (a tree's
  species, its size and a seed; a building's floors, colour, roof and material; a road's surface) that the web
  ignores and the desktop draws in detail.
- **Quality presets: low, medium, high.** The web stays on low, as it looks today. The desktop defaults to high and
  may be switched.
  - Target: 60 frames a second at 1440p on a MacBook M1 Pro on high; down to 25 is acceptable.
  - A 2020 laptop with integrated graphics: 30 frames at 1080p on low.
- **What becomes beautiful, in order:** the creatures of the fairy maps (dragons, penguins and the rest, behaving as
  today -- the dragons fly; no fire, no new interaction), then trees, then grass and road surfaces, then buildings,
  then the sky and water. Every route at once, not one first.
- **Free and own material only, no budget.** Models and textures are free (CC0 and similar), procedural, or made by
  us. The maintainer's own photos of the Cosmostation route and of the Sokol racetrack (with their videos) are used
  as references and, where no person is in the frame, for textures.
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
- **Devices: everything the web supports.** Bluetooth trainers (FTMS), power meters, heart rate, cadence, and ANT+
  through a USB stick, including the ANT+ shifter's gear (#640). The drivers come with the app; an instruction is the
  fallback where they cannot. Our own Bluetooth device chooser.
- **Riding together.** Riders from the web and from the app ride and race together. An outdated app is told to
  update -- and kept out of group rides -- only when the protocol changed incompatibly, never because a model looks
  better.
- **Release.**
  - Built on every merge that touches the app or the shared code.
  - Versions by release-please, as for the referee apps; zip archives for the referee apps' five platforms: Linux
    x64 and arm64, Windows x64 and arm64, macOS arm64.
  - No code signing: on macOS `xattr -dr com.apple.quarantine` in the instructions, on Windows "Run anyway". The app
    checks for a newer version itself, since macOS lets an unsigned app not update itself.
  - The member's cabinet (virtual rides section) links to the releases, and the virtual ride page says, in one modest
    line, that the app exists.
- **Map packs.** The detailed models of a map are a pack downloaded on the first ride on that map and kept. Packs
  live in one release of their own, not in every app release, listed by a manifest with their sizes and hashes. The
  manifest's address may later point at the site instead of GitHub.
- **Not in this version:** interaction on the route (a dragon breathing fire), spring and autumn, a coach riding for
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
2. **Given** three members signed in, **When** the app starts, **Then** it shows the three and Guest; each has their
   own settings, devices and records.
3. **Given** a member revokes the app's token in their cabinet, **When** the app next calls the site with it,
   **Then** the site refuses it and the app asks that member to sign in again; the others are not affected.
4. **Given** the computer's disk is read by someone else, **Then** the tokens are stored encrypted by the operating
   system's keychain (Electron's safeStorage), not in plain text.

### User Story 3 -- Rides made offline or as a guest reach the site later (Priority: P1)

**Acceptance Scenarios**:
1. **Given** a member rode offline, **When** the connection returns, **Then** their rides are uploaded once each --
   a retried upload never makes a second ride on the site.
2. **Given** rides made as Guest, **When** a member connects an account, **Then** the app asks whether to upload
   them and to which member, and does what was chosen; declined rides stay local.
3. **Given** an upload the site refuses (a ride too long, a token revoked), **Then** the ride stays local with the
   reason shown, never lost.

### User Story 4 -- Web and desktop riders ride and race together (Priority: P1)

**Acceptance Scenarios**:
1. **Given** a group ride gathered on the site, **When** a rider joins from the app and another from the web,
   **Then** each sees the other, as two web riders do.
2. **Given** the site's protocol moved on incompatibly, **When** an older app starts, **Then** it says plainly that it
   must be updated for group rides and races, with the link; solo rides still work.
3. **Given** only a model or a texture changed in a newer app, **Then** an older app is not warned and still rides
   with others.

### User Story 5 -- The sky and the night are real (Priority: P2)

**Acceptance Scenarios**:
1. **Given** "now" and a route in Almaty started at 14:00 UTC, **Then** the sky is Almaty's at 19:00 local: the sun
   low in the west or set, as it really is that day.
2. **Given** a chosen date and time, **Then** the sun, the moon (in its real phase) and the stars stand where they
   stood at that moment over the route, and move on during the ride.
3. **Given** a night on a route in a city, **Then** the street lights the map knows are lit; on the Cosmostation's top
   there are none; on a children's route the lights are on unless the rider switched them off.
4. **Given** the headlight on auto, **When** dusk comes during a ride, **Then** it lights; others see it.

### User Story 6 -- The same routes, drawn in detail (Priority: P2)

**Acceptance Scenarios**:
1. **Given** the high preset, **Then** the creatures of the fairy maps are detailed, textured models flying as
   today; trees are of their species, varied by seed and the same for every rider; grass and surfaces are textured;
   buildings have floors, windows and roofs; the sky and water are rich.
2. **Given** the low preset in the app, or the web, **Then** a route looks as the web did before this change.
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
1. **Given** a merge touching the app or the shared code, **Then** a release with the five platforms' zips follows.
2. **Given** a newer release, **When** the app starts with a connection, **Then** it says a new version exists, with
   the link; it never replaces itself.
3. **Given** a member's cabinet, **Then** its virtual rides section has the download link and the list of the
   member's app tokens, each with "Revoke"; the virtual ride page says in one line that the app exists.

### Edge Cases

- A pack download interrupted or corrupt: the hash fails, nothing is kept, the next ride tries again.
- Two app windows of one member: one app instance only (the second start focuses the first).
- A member signed in on the app deletes their account: the token stops working; local rides stay, marked
  unsent.
- The site's address unreachable while online: as offline; uploads wait.
- A route crossing midnight in "now" mode: the sky follows; the date in the start dialog is the place's.
- A clock wrong on the computer: "now" uses the site's clock when online (as the web does), the computer's
  otherwise.
- The graphics card without WebGL2: the app says so and offers nothing it cannot draw.

## Requirements

### Functional Requirements

**The app and the shared code**
- **FR-DSK-001**: The app MUST load the web trainer's own files, the same versions as its release's commit, from
  inside the app (no network needed), and the web MUST keep loading them as today.
- **FR-DSK-002**: three.js MAY be upgraded from r128; the web MUST look the same or very close after the upgrade,
  checked by screenshots before and after on every route.
- **FR-DSK-003**: A quality preset (low, medium, high) MUST choose what is drawn from the same map data. The web uses
  low and nothing it did not draw before; the app defaults to high.
- **FR-DSK-004**: The map files MUST gain semantic attributes only -- what a thing is, never which model draws it --
  that the web ignores.

**Accounts and the site**
- **FR-DSK-010**: The site MUST let a signed-in member allow the app from a page of the site, and hand the app a
  token for the virtual ride's API only, without copying.
- **FR-DSK-011**: An app token MUST be usable only for `/api/v1/virtual-ride/`, MUST NOT expire, and MUST be revocable
  by its member from the cabinet's virtual rides section and through the API. The site stores only a hash of it.
- **FR-DSK-012**: The app MUST keep several members' tokens, encrypted by the operating system, and a guest; each
  with their own settings, devices and records.
- **FR-DSK-013**: Saving a ride MUST accept an optional client id, so a retried upload never makes a second ride
  (principle XI: an optional field).
- **FR-DSK-014**: The site MUST tell the app the protocol versions it speaks; an app older than the oldest one MUST
  say plainly it needs updating and MUST NOT join group rides or races until it is; solo rides go on.

**Offline**
- **FR-DSK-020**: Everything except group rides, races and services (Strava, intervals.icu) MUST work without a
  network and without an account.
- **FR-DSK-021**: Rides MUST be kept locally until the site has them; a guest's rides MUST be uploaded only where
  the member chose, after asking.

**Sky, time and light**
- **FR-DSK-030**: The app MUST draw the sun, the moon in its real phase and the real stars for the route's place and a
  moment -- "now" or a chosen date and time -- and move them as the ride goes on.
- **FR-DSK-031**: The place's local time MUST be worked out from the route's coordinates, not stored (principle VIII).
- **FR-DSK-032**: Street lights MUST come from map data; a route without them has none. The children's routes'
  lights MUST be on by default with an option to switch them off.
- **FR-DSK-033**: The headlight MUST have on, auto and off; auto lights it at dusk; it MUST be set in the settings and
  switched during a ride; other riders MUST see it.

**Graphics**
- **FR-DSK-040**: On high the app MUST draw: the fairy creatures as detailed textured models with today's behaviour;
  trees by species and seed, the same for every rider; textured grass and surfaces; buildings with floors, windows
  and roofs; the real sky; water with reflections; roadside snow where the map's snow zone is.
- **FR-DSK-041**: Every model and texture MUST be free to redistribute (CC0 or equivalent), procedural, or our own;
  each third-party one is listed with its licence and source.
- **FR-DSK-042**: No photo with a person in it is published or used as a texture.

**Devices**
- **FR-DSK-050**: The app MUST connect every device the web does, over Bluetooth and ANT+, with its own Bluetooth
  chooser.
- **FR-DSK-051**: The app MUST install the ANT+ stick's driver where the system needs one and allows it (Windows:
  WinUSB; Linux: a udev rule), asking for rights once; otherwise it MUST show the steps.

**Release and packs**
- **FR-DSK-060**: A merge touching the app or the shared code MUST lead to a release with zips for Linux x64 and
  arm64, Windows x64 and arm64 and macOS arm64, versioned by release-please.
- **FR-DSK-061**: The app MUST tell a member a newer release exists, with its link, and MUST NOT update itself.
- **FR-DSK-062**: Map packs MUST be published apart from the app's releases, listed in a manifest with sizes and
  SHA-256 hashes; the app MUST download a map's pack on its first ride there, check it, keep it, and replace it only
  when the manifest names another one. The manifest's address MUST be a setting.
- **FR-DSK-063**: The site MUST link to the releases from the cabinet's virtual rides section and mention the app in
  one line on the virtual ride page.

### Key Entities

- **App token** (site): a member, a name the app gives (the computer's), a hash of the token, when it was made and
  last used, when revoked.
- **Account** (app): a member's id and name, their token (encrypted), their settings, devices and records; Guest is
  one with no token.
- **Unsent ride** (app): a ride with its client id, its member (or Guest) and why it is not on the site yet.
- **Map pack** (release): a map's id, the pack's version, size, SHA-256 and address.
- **Protocol versions** (site): the version the site speaks and the oldest it still accepts.

## Success Criteria

- **SC-001**: On a MacBook M1 Pro, every route runs at 60 frames a second at 1440p on high most of the time and never
  under 25.
- **SC-002**: The web's routes look the same as before the change (screenshots compared route by route).
- **SC-003**: With the network off, a guest rides every route; with it back, nothing ridden is lost or doubled.
- **SC-004**: A web rider and an app rider see each other in one group ride.
- **SC-005**: A release for the five platforms appears after a merge without anyone's hand.

## Assumptions

- The site's protocol keeps its present endpoints (`/api/v1/virtual-ride/`); the app adds headers and an optional
  field, nothing else.
- The maintainer's photos are theirs and may be used; the YouTube video "Big Almaty Lake uphill" is theirs too but
  its source is not at hand -- frames come from it only if they download it from YouTube Studio.
- GitHub Releases hold files up to 2 GB each with no limit on a release's total size or downloads; packs stay under
  that.
