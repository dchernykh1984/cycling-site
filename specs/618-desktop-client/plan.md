# Implementation Plan: A desktop client for the virtual ride

**Branch**: `618-desktop-client` | **Date**: 2026-12-11 | **Spec**: [spec.md](spec.md)

## Summary

An Electron app in `desktop/` loads the web trainer's own files from inside the app and adds what only it draws:
a quality preset that turns the same map data into detailed scenery, a real sky, night lights, accounts that work
offline, devices outside the browser, and map packs. The site gains app tokens, an allow page, an idempotent ride
upload and protocol versions. three.js moves from r128 to the current release for both, the web keeping its look.

## Technical Context

**Language/Version**:
- JavaScript (ES2022) in the shared trainer files: plain scripts, as today, no build.
- The Electron main and preload processes: ES modules on Node 22.
- Python 3.13 and Django 6 on the site.

**Primary Dependencies** (each checked for its licence before it lands; all are permissive):
- Electron (current stable) and electron-builder (zip targets); Playwright's `_electron` for the app's tests.
- Licences: public domain, CC0, CC BY with credit, or equivalent permissive -- never NC, ND or SA -- except
  OpenStreetMap data and timezone-boundary-builder's polygons (both ODbL, credited) and fonts under the SIL OFL;
  confirmed before a file is committed.
- three.js (current release, MIT), vendored under `trainer/static/trainer/vendor/three/`: the core, plus the
  addons used (GLTFLoader, KTX2Loader, EffectComposer and passes, Sky, Water, CSM) -- no more CDN.
- astronomy-engine (MIT): the sun, the moon and its phase, the stars' apparent places, for any moment and place.
- A star catalogue and a Milky Way texture whose terms allow redistribution with credit. Candidates: the Yale Bright
  Star Catalogue (BSC5) and NASA/Goddard SVS "Deep Star Maps" -- their background (Milky Way) layer, so bright stars
  are not drawn twice. Their terms are NOT confirmed yet (Debian files BSC5 as non-free; Deep Star Maps credits
  ESA/Gaia/DPAC): verified before either lands, else another source.
- A time zone from coordinates offline, used only to show and choose the place's local time; the sky itself needs
  only the instant and the coordinates. A maintained lookup built on timezone-boundary-builder's polygons -- the same
  source as the site's `tzfpy` -- for example `@photostructure/tz-lookup`. This is a second runtime of the site's
  rule (principle VIII), accepted because the app works offline; it reads the same data.
- Procedural trees: ez-tree (MIT) or an equivalent generator, seeded per tree.
- Textures and models: CC0 sources (Poly Haven, ambientCG, Quaternius, Poly Pizza CC0), procedural ones, and the
  maintainer's photos.

**Storage**:
- Site: PostgreSQL, a new `AppToken` model with only its hash stored.
- App: its user-data folder -- the accounts (tokens encrypted with safeStorage), the page's own localStorage and
  IndexedDB as on the web (settings, records, unsent rides), and the downloaded packs.

**Testing**:
- Django unit tests and Playwright e2e for the site.
- Playwright e2e for the shared trainer code (existing pattern: the trainer page, `page.evaluate`).
- `node --test` for the app's main-process modules.
- Playwright `_electron` smoke tests under xvfb in CI.

**Target Platform**: Linux x64 and arm64, Windows x64 and arm64, macOS arm64 and x64 (Intel), and
macOS 10.15 to 12 on Intel, on an older Electron (issue #833). The reference machine is a MacBook M1 Pro.

**Performance Goals**:
- 60 frames a second at 1440p on high on the M1 Pro, never under 25.
- 30 frames at 1080p on low on a 2020 laptop with integrated graphics.

**Constraints**:
- The web keeps its look and its load: it loads nothing it did not before, except three.js itself, now from the
  site, and the map files' new attributes. Those are encoded compactly (short keys, codes), and a map file may grow
  by at most 25 % -- Almaty's is 2.6 MB today.
- Source files are ASCII.
- No asset in git larger than a few MB: packs are built in CI and attached to a release.

**Scale/Scope**: five maps, every route; three locales; the site's existing virtual ride API.

## Renderer decision

**WebGLRenderer (WebGL2), not WebGPURenderer.**
- The shared code patches its materials with `onBeforeCompile` (five assignments of four functions). WebGPURenderer does not run GLSL patches
  and would need every material rewritten in node materials -- a second rendering path to keep in step with the web.
- WebGL2 gives what the high preset needs:
  - PBR materials and an environment from the sky;
  - cascaded shadows;
  - instancing for thousands of trees and grass blades;
  - post-processing: SMAA, bloom for lights at night, ambient occlusion;
  - shader-based clouds and water.
- WebGPU stays possible later for parts that gain from compute (particles), behind the same preset switch.

## Loading three.js without a build

three.js no longer ships a classic-script build.
- `virtual-ride.html` gets an import map and one module, `js/boot.js`.
- A classic script before them checks `HTMLScriptElement.supports('importmap')` and WebGL2; without either (Safari
  before 16.4, a browser without WebGL2) it shows what the browser lacks instead of a blank page.
- `boot.js` imports three.js, exposes it as `window.THREE`, then runs the page's classic scripts in their order.
  Today's `<script>` list stays in the HTML, marked to run after three.js. The web imports the core only; the app's
  boot imports the addons too (`THREE_ADDONS`), so the web downloads nothing it does not use.
- The app loads `virtual-ride.html` itself over `app://` -- no second start page, and the relative paths
  (`new Worker('virtual-ride/js/ticker-worker.js')`) keep working. `boot.js` adds the app's own scripts and the addons
  when `window.desktop` exists.
- Compatibility with r128's look:
  - `THREE.ColorManagement.enabled = false` and `outputColorSpace = LinearSRGBColorSpace` (r128 drew linear);
  - light intensities scaled by `Math.PI` where r155 removed the legacy factor;
  - the shader patches: five assignments of four functions. `farHaze` (js/world.js) uses `fogDepth`, which current
    three.js names `vFogDepth`, so it is rewritten; the other chunks still exist;
  - `MeshLambertMaterial` moved to per-fragment lighting after r128: the relief's large facets may shade a little
    differently. The screenshots show it; a difference that cannot be removed is shown to the maintainer side by
    side;
  - the web without WebGL2 (three.js dropped WebGL 1) or import maps says what it lacks instead of a blank page (the
    classic check above);
  - each checked by screenshots before and after, route by route: a frozen clock and frozen randomness (Fairyland
    is drawn anew each day and each ride; the clouds move), compared with a tolerance of 2 of 255 on average.

## The app (`desktop/`)

- `main.js`:
  - one instance;
  - a privileged `app://` scheme serving the bundled shared files, so localStorage and IndexedDB work as on a site;
  - the window;
  - the Bluetooth chooser (`select-bluetooth-device`) and USB permission handlers;
  - the accounts and the site client;
  - the packs;
  - the update check, and the update itself;
  - the driver installers.
- **The token never leaves for another host.**
  - The bridge takes only a path matching `^/api/v1/virtual-ride/`, with no `.` or `..` segment in any encoding,
    and joins it to the site's address itself (never `new URL(path, site)`, which an absolute path would override);
    it follows no redirects.
  - `will-navigate` and `setWindowOpenHandler` refuse everything but the app's own pages.
  - `shell.openExternal` takes only `https` addresses of the site and a short allow-list.
  - Node tests for each rule.
- **The site is called from the main process.** `site.js` (shared) uses `window.desktop.site(path, options)` when the
  app provides it, else `fetch` with the session as today. The main process adds the site's address and the active
  account's `Authorization: Bearer` token: the token never reaches the page, and no CORS rule is needed on the site.
- **Processes.** The preload is CommonJS (a sandboxed preload has no ES modules). Every window has `sandbox`
  and `contextIsolation` on and `nodeIntegration` off.
- **The language** is the system's when it is ru, kk or en, else en; each account keeps its own choice and the page
  gets it as `?lang=`.
- **One storage per account.**
  - Each account, and Guest, runs the page in its own persistent session partition (`persist:account-<id>`,
    `persist:guest`), so settings, devices and records never mix.
  - Offline, the main process answers `/me`, `/records`, `/rides` and `/settings` from that account's last copies,
    marked as copies. On such an answer the page keeps its own `Records.data` -- today `Records.pull()` replaces it --
    so a record set offline stays, and no rule of records is copied into the main process. A queued save answers
    "kept, sent when online" rather than an error (today's page shows "not saved"). Without a partition per
    account, today's fallback -- "the member whose settings this browser keeps" (js/records.js) -- would hand one
    child another's data.
  - Electron registers a protocol and the device and permission handlers per session: each partition gets
    `app://` and the handlers when it is made.
  - Electron grants every permission by default, so each partition's request and check handlers allow only what the
    trainer uses (Bluetooth, USB and serial devices, fullscreen, screen wake lock) and refuse the rest (camera,
    microphone, geolocation, notifications), with a node test.
- **Carrying the guest's setup.** When a member connects an account, the question about the guest's rides also offers
  to carry the guest's settings and remembered devices into that account if its site copy is empty, as the web hands
  a browser's settings to an empty account (js/site.js, js/bluetooth.js).
- **Sign out on this computer** revokes the token through the API (offline, queued for the next connection),
  deletes it and the account's partition, after asking what to do with its unsent rides.
- **Links to the site.** Every site-relative address the page opens (sign-in, profile, Strava, registration, the event
  draft) goes to the system browser at the site's address (`shell.openExternal`). One that acts as the member goes
  through the site's `/<lang>/virtual-ride/app/open/?next=...&member=<id>`. That page checks that the browser's
  session is the app's member and otherwise says whose it is, with a way to switch: the family's browser is usually
  signed in as someone else. Its `next` must be a path of the site (`url_has_allowed_host_and_scheme`, as
  `strava_connect` does); tests send full addresses, `//host` and `/\host`. Until the site has the page, the app opens
  the plain address and names the account to be signed in as. The gather form's values travel to the site's page in
  its address. A round trip's `next` (Strava's `topPath()` today) is rewritten to the cabinet's services card, never
  an `app://` address, and the app reads `/me` again when its window regains focus. Share links are built from the
  site's address, not `location.origin`. "Sign in" starts the app's flow. Making an event from the gather form opens
  the site's virtual ride page in the browser.
- **A site one deploy behind.** The app reads what the site offers from `/me` (protocol versions, and later a list of
  features) and hides what is not there yet, with a line saying so.
- **Sign in through the site:**
  - a loopback redirect to `http://127.0.0.1:<port>/callback` with `state` and a PKCE `code_challenge`;
  - the site's allow page (a member signed in, one button) redirects there with a one-time code;
  - the app exchanges the code and its verifier for the token at `POST /api/v1/virtual-ride/app/token`.
- **While uploads are pending** -- offline, or just after the connection returns -- the main process answers
  `/rides` as a copy with the unsent rides listed, and `/records` as the last copy, the page keeping its own records
  meanwhile -- no rule of records in the app. It refreshes the page once they are sent. A ride the site refused is
  listed with the site's reason.
- **Offline:**
  - The page keeps working as a guest or as an account. The page's localStorage is not enough for rides: it drops a
    write silently, and a long ride is about 1.5 MB.
  - Each finished ride -- a guest's too: the page builds the body for a guest as well -- goes to the main process as
    a file in user data (`rides/<client id>.json`). The file is written before the first attempt and removed only when
    the site answers 201 or names the same client id.
  - The ride carries its `finished_at`: the computer's clock corrected by the site's last known offset. A guest's rides
    wait for the member's choice.
- **Packs:**
  - a manifest (JSON: map id, version, format version, size, SHA-256, URL) at a configurable address; an app takes the
    newest pack of a format it reads, and older packs stay published;
  - unpacking refuses paths outside the pack's folder; a pack holds no code;
  - the pack downloaded on a map's first ride, checked and unpacked into user data;
  - the page asks the main process for a model by name and gets a local `app://packs/...` URL, or none: it then draws
    medium.

## The site

- `trainer.models.AppToken`:
  - fields: user, name, `token_hash` (SHA-256), created, last used (written at most every 15 minutes), revoked;
  - `api.auth.AppTokenAuth` accepts it on `/api/v1/virtual-ride/` only, `/me` included (today `OptionalApiTokenAuth`,
    which would answer 401), and only for an active account with a confirmed e-mail.
- **Allow page** `/<lang>/virtual-ride/app/allow/`:
  - login and a confirmed e-mail required;
  - accepts only a loopback redirect (`http://127.0.0.1:<port>/callback`, `http://[::1]:<port>/callback`) -- RFC 8252
    7.3 and RFC 9700 4.1: PKCE alone does not stop an attacker who starts the flow with their own redirect;
  - goes on in the reader's language, a member's kept one, the one picked in this browser or the browser's own, whatever
    language the app asks in; the way back to the app names it (`lang`) for the app's own page there (issue #822);
  - names the signed-in account, with a link to switch, and everything the token allows: rides including deleting
    them, records, settings, group rides, connecting and disconnecting Strava and intervals.icu;
  - "Allow" is a POST with CSRF. It makes the code, good for five minutes and one exchange (the earlier token of the
    same member and installation is replaced at the exchange);
  - a test sends a foreign redirect and expects a refusal.
- **API:**
  - `POST /app/token` (code + verifier -> token);
  - `GET /app/tokens` and `DELETE /app/tokens/{id}` -- the member's own, API parity with the cabinet;
  - `GET /me` gains `protocol: {current, oldest}` (optional fields);
  - `POST /rides` gains an optional `client_id`, unique per member: a repeat answers with the ride already saved.
    It also gains an optional `finished_at`: today a ride is dated when it is saved (`VirtualRide.finished_at`
    defaults to now), and FIT, Strava and the records follow that date;
  - presence gains the headlight's state: a `LiveRider` column with its migration and a `PresenceIn` field (today an
    unknown field is dropped);
  - the protocol version (FR-DSK-014) arrives as a header and is answered in `/me`. Its home is `trainer/protocol.py`
    (current, oldest). Beside it sit the pinned SHA-256 of the presence and group schemas' OpenAPI JSON and of the
    race rules' own files, hashed without comments and blank lines: the shared JS rules move into files of their own
    first. A test fails when one changes without the version moving; another checks the shared code's constant
    against it. Each side speaks a range [oldest, current]; the app keeps the range it was released with, and an app
    and a site ride together when the ranges overlap -- so a compatible app released during the day still rides with
    others before the night deploy;
  - route shapes (FR-DSK-016):
    - a script (node, run in CI and by a test) writes `virtual-ride/data/route-shapes.js`, a global loaded by `<script src>`
      (hashed like the map files, so a page holds its own deploy's shapes); the site parses the same file;
    - the shape code (`proj`, the curve and its spacing, smoothing, `sampleAt`, `trackAlong`, `gradeAt`, and the
      course's own `buildCourse`, `lineBack` and `COURSE_S0` -- a finish before the line moves a race) moves out of
      `buildTrack`'s drawing parts into a file of its own, used by the page and by the generator;
    - per route: a fingerprint -- the generator builds the route with that code and the vendored three.js, samples the
      ridden shape every few metres, rounds the samples and hashes them with the length, start, finish and
      checkpoints -- and a shape version that moves only when the samples change;
    - versions only rise (a test against main's file; CI fetches main); removed routes stay in the file as removed;
  - checking at the moment of riding, nothing used to refuse that was stored in advance:
    - `POST /groups/{id}/enter`, called and awaited by `mpEnter` before `startRace`, carries the page's route shape
      and protocol range;
    - the site stores them on the rider's `LiveRider` (a migration), and `/enter` marks the rider on the line inside
      its transaction (the live row names the group and the time it entered); a lobby presence does not clear that
      mark before the start;
    - joining an event's race (a registered rider's bib) checks the same fields first, so no bib goes to a rider then
      refused;
    - `/me` hands the page the site's shapes (route id to version and fingerprint): the page marks a route whose
      shape differs where it is chosen and gathered, names the side behind, does not offer gathering on a route the
      site lacks, and a ride on a differing route says riders on another copy are left out;
    - it compares them, under `select_for_update` on the `GroupRide` row, with the riders on the line, or with its
      own when the line is empty;
    - on a mismatch it refuses, naming the lower version's side; a call without the fields is admitted as before;
    - presence carries them too, and `riders_beside` leaves out riders who do not match, so free and together riders
      never see or draft a different shape -- only a race refuses;
    - a route absent from the site's shapes cannot be gathered on, and pages hide groups on routes they lack;
    - `GroupRide` stores the shape version it was gathered on, only to tell its host the route changed since (cancel
      and gather again);
  - the app token is keyed by member and installation id, a random id the app keeps in its user data; the earlier
    token is replaced at the exchange; through an app token `/app/tokens` lists and revokes only itself;
  - `/me`'s answer to a guest carries the protocol versions too;
  - an app token acts with a member's powers only (default awaiting the maintainer). `roles.py` gains the rule;
    `_runs`, `can_tie` (one's own event too), the Discord room check and `_sees_event` refuse organizer, manager and
    admin powers through an app token. `/me` reports `discord_rooms: false` through it, and `organizes` stays, so "Add
    it to the calendar" opens the site;
  - the loopback listener binds 127.0.0.1 and ::1 only (Node binds every interface by default, which brings a firewall
    prompt);
  - `/<lang>/virtual-ride/app/open/`: the member check for links the app opens in the browser (FR-DSK-008);
  - a `finished_at` ahead of the site's clock, or before 2020, is taken as now and logged; no ride is refused for its
    date;
  - `app://` serves only the bundle and the packs folder, the resolved path checked to stay inside them.
- **Cabinet:** the virtual rides section lists the app tokens with "Revoke" and links to the releases. The virtual
  ride page gains one modest line about the app.

## Graphics on high (from semantic map data)

- **Creatures:** detailed, textured models with today's paths and flapping -- CC0 models where they fit, else
  sculpted procedural meshes with PBR materials.
- **Trees:** species presets (Tian Shan spruce, poplar, elm, birch, apple, juniper, pine), generated per seed,
  instanced with distance levels and impostors.
- **Attributes without moving anything.** The OSM extract the maps were built from (2026-11-23) was not kept, and
  rerunning the tools on a fresh one would move today's objects (and the web's look). So a fresh extract is matched to
  the existing objects by position to annotate them, and new objects (street lamps) are added. A test asserts every
  existing object's geometry is unchanged.
- **Species and lights come from data:**
  - species from OSM `genus`, `species` and `leaf_type` where present, else a seeded mix per land cover;
  - street lights from OSM `highway=street_lamp` (the route tools in `scripts/virtual_ride/`);
  - the children's routes get their own lights as data.
- **Grass and surfaces:**
  - blades near the camera, textures further off;
  - PBR asphalt with cracks and patches (the Cosmostation's from the photos), gravel, kerbs;
  - roadside snow banks in the map's snow zone.
- **Buildings:** facades built from floors, colour, roof and material; windows lit at night.
- **Sky and water:**
  - a physical sky, the sun and the moon with the real phase, stars from BSC5, the Milky Way texture;
  - clouds raymarched on high;
  - water with reflections.
- **What each preset draws:** see FR-DSK-005. The sky, the time modes and the headlight are on every preset; street
  lights and lit windows on medium and high.
- **Snow banks** follow the web's height rule (`SNOW_FROM_M`, `SNOW_WHOLE_M` in js/world.js).
- **Light:**
  - the sun and the moon;
  - street lamps: OSM `highway=street_lamp` points and roads tagged `lit=yes`;
  - the rider's headlight: a spot light for the rider, a light cone and glow for the others;
  - the headlight state travels in presence as an optional field.

## Constitution Check

| Principle | How the plan keeps it |
| --- | --- |
| I Facts from their source | Species, lights and surfaces from OSM; the sky from an astronomy library; unknowns marked |
| II The maintainer's decisions | Merging is theirs. Their 2026-12-11 decision replaced the spec review before code with agent reviews until clean |
| III Tests | Django, e2e, node and Electron tests for every behaviour; the whole pipeline green; coverage kept |
| IV Languages | The app's words come from the shared ru/kk/en texts; the site's new pages through the catalogues |
| V Small changes | One commit per change; one PR (the maintainer's choice), stacked past 90 commits |
| VI Anywhere | No place in the code. Lights, species, snow zones and time zones come from data and coordinates. "Now" is any place's time |
| VII API | App tokens listed and revoked through the API as in the cabinet. Signing in establishes the caller, so it comes before the API (recorded) |
| VIII One home | The shared files are the one source; the time zone is worked out from coordinates; a pack is derived from its sources |
| IX Nothing lost | Unsent rides kept until the site has them; uploads idempotent by client id |
| X Input checked, data private | Codes one-time and short-lived; PKCE; tokens hashed on the site and encrypted on the computer; scoped to the virtual ride |
| XI The API grows | New endpoints and optional fields only |
| XII Usable by everyone | The app's own dialogs reachable by keyboard and named for screen readers; the site's pages as every page |
| XIII Ask once | One sign-in per member per computer |
| XIV Explain where met | The allow page says what the app gets. Install steps (xattr, "Run anyway", drivers) stand in the release notes and beside the download link |
| XV Participants first | One zip, unpack, start: no installer, no account needed |

## Phases (each a run of commits, pushed as it goes)

- **0.** Spec and plan reviewed by an independent agent until no High or Medium remains.
- **1.** three.js upgrade for the web: vendored, `boot.js`, compatibility, screenshots before and after, the browser
  suite green.
- **2.** The app's shell:
  - `app://` scheme, the shared page, guest rides offline;
  - CI job: lint, node tests, Electron smoke test under xvfb.
- **3.** Quality presets; the sky and time (astronomy, stars, Milky Way, "now" or a chosen moment, time zone from
  coordinates); night lights from data; the headlight.
- **4.** High graphics in the maintainer's order: creatures, trees, grass and surfaces (snow banks), buildings, sky
  and water; the Cosmostation and Sokol from the photos.
- **5.** The site:
  - app tokens, the allow page, the exchange, the cabinet's list and link, the page line;
  - API, protocol versions, client ids;
  - tests, specs, translations.
- **6.** The app's accounts: chooser, sign-in, encrypted tokens, the site client, unsent rides and the guest's
  question.
- **7.** Devices: the Bluetooth chooser, USB for ANT+, the shifter, drivers (Windows WinUSB through libwdi, else
  steps; Linux udev through pkexec).
- **8.** Packs: build, manifest, their release, download, check, fallback.
- **9.** Release: every platform's zip; a release on every merge touching the app or the shared code (or
  release-please's PR, as the maintainer decides); the update check; install notes.
- **10.** Visual pass over every route (low and high, day and night) with fixes; frames measured on the M1 Pro.
- **11.** The PR, then three review cycles of one agent for 20 minutes each.

## Risks

- **three.js upgrade and the web's look:** mitigated by the compatibility settings and screenshot comparison.
  `onBeforeCompile` patches use chunks that still exist (`common`, `begin_vertex`, `worldpos_vertex`,
  `color_fragment`, `fog_fragment`).
- **Beautiful creatures without a budget:** CC0 animated models are mostly stylized. Detailed textured dragons may
  need sculpting in code; the result is shown to the maintainer early.
- **Windows driver installation:** libwdi needs a built helper. If no redistributable build can be produced in CI,
  the instruction (Zadig) is the fallback the maintainer accepted.
- **CI and WebGL:** a runner without a GPU draws WebGL only in software, and Chromium allows it only when asked. The
  Electron smoke test starts the app with `--use-angle=swiftshader-webgl --enable-unsafe-swiftshader`.
- **Remembered devices:** Electron keeps USB permissions in memory only and has no Bluetooth permission type. The app
  remembers devices itself and answers its own `select-*` handlers.
- **Web Bluetooth on Linux** is experimental in Chromium. It needs the `enable-experimental-web-platform-features`
  switch and BlueZ 5.41 or newer. Checked early (Phase 2), so the plan learns before Phase 7 whether Linux needs a
  native path.
- **Linux sandbox:** Ubuntu 24.04's AppArmor stops the sandbox of an app unpacked by its user before the app's code
  runs. So the zip's entry point is a launcher script: it checks the restriction and the profile, offers the profile
  through pkexec or prints the steps, then starts Electron. The profile is path-bound and offered again for a new
  folder. CI runs the smoke test once with the restriction off and once with it on, through the launcher. With it
  on and no one to answer pkexec, the launcher must print the steps and exit non-zero, and the test checks exactly
  that.
- **Windows Smart App Control** refuses unsigned apps with no "Run anyway": the install notes say how to turn it off.
- **WebGL2 in CI:** three.js needs WebGL2 since r163; the first step of Phase 1 checks that every CI browser (chromium,
  firefox, webkit, Pixel 7, iPhone 15) gets a WebGL2 context, before anything depends on it.
- **macOS keychain and the ad-hoc signature:** after an update the keychain may ask again for the tokens. The install
  notes say so.
- **release-please and shared code:**
  - **Every merge releases.** Any commit touching the app or the shared code releases, whatever its type (a vendored
    three.js bump is a `build` commit): feat gives a minor version, a breaking change a major one, anything else a
    patch.
  - **Inclusion** (if release-please is chosen). release-please counts commits by path and has no "include" outside
    a package. The `desktop`
    package uses the root path with `exclude-paths` listing everything but the app and the shared files:
    - every other top-level folder;
    - inside `trainer/`, the site's own parts (models, views, migrations, templates, tests);
    - the root files.

    A test pins the list against the repository's tree. Only `feat`, `fix` and `perf` commits make a release.
  - **Release PR.** release-please releases only from its merged release PR ("github-release ... based on the last
    merged release PR"), and agents do not merge pull requests. The default, asked of the maintainer on 2026-12-12,
    is a release on every merge. The workflow works the version out from the conventional commits since the last
    `desktop-v*` tag (feat: minor, fix and perf: patch, a breaking change: major), then tags and releases. If the
    maintainer chooses release-please's PR instead, T091 uses it.

## Findings while building

- **three.js r187 in the test browsers** (T009, 2026-12-12, a probe on ubuntu-24.04 with Playwright 1.60): Chromium,
  WebKit, Pixel 7 and iPhone 15 give WebGL2 and draw r187; headless Firefox there gives no WebGL at all, as with r128,
  and the tests already treat it as a browser without 3D.
- **The look after the upgrade** (T014): 38 of 39 frames within SC-002 once the page's and three.js's `Math.random`
  are taken as two streams (three.js draws a different number of object ids between releases). The one over,
  Fairyland's flower kittens at 60 %, is `MeshLambertMaterial` lit per pixel on a large facet: worst tile 8.8 of 255.
- **Web Bluetooth on Linux** (T029): Electron 45 offers `navigator.bluetooth` on Linux with Chromium's
  `enable-experimental-web-platform-features` switch, which the app sets there (checked in CI, which has no adapter:
  pairing a trainer through BlueZ still needs a real Linux computer). macOS offers it as is.
- **The Linux sandbox** (T029): on Ubuntu 24.04 the CI job lifts `kernel.apparmor_restrict_unprivileged_userns` before
  starting the app; a member's computer gets the launcher's profile instead (FR-DSK-065, T074).
- **npm and Electron's binary:** `npm install` here did not run Electron's install script, so the binary was missing;
  CI runs `node node_modules/electron/install.js` after `npm ci`.
- **Packs on the page's own origin** (T065): the app serves a pack's files at `app://trainer/packs/<pack>/<file>`,
  not a second `app://packs` host: a texture WebGL reads then needs no CORS answer and the page's CSP no second
  origin. The files come from the user data's `packs/` once downloaded (Phase 8), else from `desktop/packs/build/`.
