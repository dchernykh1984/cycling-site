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
- three.js (current release, MIT), vendored under `trainer/static/trainer/vendor/three/`: the core, plus the
  addons used (GLTFLoader, KTX2Loader, EffectComposer and passes, Sky, Water, CSM) -- no more CDN.
- astronomy-engine (MIT): the sun, the moon and its phase, the stars' apparent places, for any moment and place.
- A bright-star catalogue: the Yale Bright Star Catalogue (BSC5, public domain), reduced to the visible stars.
- The Milky Way: NASA/Goddard SVS "Deep Star Maps" (public domain, credited), reduced to a sky texture.
- A time zone from coordinates offline: a small MIT lookup (tz-lookup or an equivalent), used only to show and
  choose the place's local time. The sky itself needs only the instant and the coordinates.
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

**Target Platform**: Linux x64 and arm64, Windows x64 and arm64, macOS arm64. The reference machine is a MacBook
M1 Pro.

**Performance Goals**:
- 60 frames a second at 1440p on high on the M1 Pro, never under 25.
- 30 frames at 1080p on low on a 2020 laptop with integrated graphics.

**Constraints**:
- The web keeps its look and its load: it loads nothing it did not before, except three.js itself, now from the
  site.
- Source files are ASCII.
- No asset in git larger than a few MB: packs are built in CI and attached to a release.

**Scale/Scope**: five maps, every route; three locales; the site's existing virtual ride API.

## Renderer decision

**WebGLRenderer (WebGL2), not WebGPURenderer.**
- The shared code patches its materials with `onBeforeCompile` (six places). WebGPURenderer does not run GLSL patches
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
- `alatau.html` gets an import map and one module, `js/boot.js`.
- `boot.js` imports three.js and the addons, exposes them as `window.THREE` (and `THREE_ADDONS`), then runs the page's
  classic scripts in their order. Today's `<script>` list stays in the HTML, marked to run after three.js.
- The app's page (`desktop/app/index.html`) uses the same boot with its extra scripts.
- Compatibility with r128's look:
  - `THREE.ColorManagement.enabled = false` and `outputColorSpace = LinearSRGBColorSpace` (r128 drew linear);
  - light intensities scaled by `Math.PI` where r155 removed the legacy factor;
  - each checked by screenshots before and after, route by route.

## The app (`desktop/`)

- `main.js`:
  - one instance;
  - a privileged `app://` scheme serving the bundled shared files, so localStorage and IndexedDB work as on a site;
  - the window;
  - the Bluetooth chooser (`select-bluetooth-device`) and USB permission handlers;
  - the accounts and the site client;
  - the packs;
  - the update check;
  - the driver installers.
- **The site is called from the main process.** `site.js` (shared) uses `window.desktop.site(path, options)` when the
  app provides it, else `fetch` with the session as today. The main process adds the site's address and the active
  account's `Authorization: Bearer` token: the token never reaches the page, and no CORS rule is needed on the site.
- **Sign in through the site:**
  - a loopback redirect to `http://127.0.0.1:<port>/callback` with `state` and a PKCE `code_challenge`;
  - the site's allow page (a member signed in, one button) redirects there with a one-time code;
  - the app exchanges the code and its verifier for the token at `POST /api/v1/virtual-ride/app/token`.
- **Offline:** the page keeps working as a guest or as an account. Unsent rides are kept in the page's store with a
  client id and sent by the main process when the site answers and an account is chosen; a guest's rides wait for
  the member's choice.
- **Packs:**
  - a manifest (JSON: map id, version, size, SHA-256, URL) at a configurable address;
  - the pack downloaded on a map's first ride, checked and unpacked into user data;
  - the page asks the main process for a model by name and gets a local `app://packs/...` URL, or none: it then draws
    medium.

## The site

- `trainer.models.AppToken`:
  - fields: user, name, `token_hash` (SHA-256), created, last used, revoked;
  - `api.auth.AppTokenAuth` accepts it on `/api/v1/virtual-ride/` only.
- **Allow page** `/<lang>/virtual-ride/app/allow/`:
  - login required;
  - names what the app gets: rides, records, settings, group rides -- nothing else;
  - its one button makes the code, which is good for five minutes and one exchange.
- **API:**
  - `POST /app/token` (code + verifier -> token);
  - `GET /app/tokens` and `DELETE /app/tokens/{id}` -- the member's own, API parity with the cabinet;
  - `GET /me` gains `protocol: {current, oldest}` (optional fields);
  - `POST /rides` gains an optional `client_id`, unique per member: a repeat answers with the ride already saved.
- **Cabinet:** the virtual rides section lists the app tokens with "Revoke" and links to the releases. The virtual
  ride page gains one modest line about the app.

## Graphics on high (from semantic map data)

- **Creatures:** detailed, textured models with today's paths and flapping -- CC0 models where they fit, else
  sculpted procedural meshes with PBR materials.
- **Trees:** species presets (Tian Shan spruce, poplar, elm, birch, apple, juniper, pine), generated per seed,
  instanced with distance levels and impostors.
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
- **Light:**
  - the sun and the moon;
  - street lamps;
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
- **9.** Release: the five platforms' zips; release-please for `desktop`; the update check; install notes.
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
- **release-please and shared code:**
  - **Inclusion.** release-please counts commits by path. The `desktop` package needs the shared files counted too:
    the root path, with `exclude-paths` listing every other top-level folder, pinned by a test against the
    repository's tree.
  - **Release PR.** release-please releases when its release PR is merged; whether that is wanted, or a release on
    every merge, is NEEDS CLARIFICATION.
