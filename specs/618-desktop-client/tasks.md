# Tasks: A desktop client for the virtual ride

**Input**: [spec.md](spec.md), [plan.md](plan.md). Tick a task in the commit that finishes it; the first unticked
task is where work resumes after a pause.

## Phase 0: Specification

- [ ] T001 Spec, plan and tasks reviewed by an independent agent; findings fixed; repeat until no High or Medium

## Phase 1: three.js upgrade (the web keeps its look)

- [ ] T010 Screenshots of every route on the web at r128, with a frozen clock and Math.random, kept for comparison
- [ ] T011 Vendor three.js (current release) and the addons under `trainer/static/trainer/vendor/three/`, with its licence
- [ ] T012 `js/boot.js` + import map: three.js as a global (the app adds the addons), then the page's classic scripts in order
- [ ] T013 r128 compatibility: colour management off and linear output, legacy light factor; `farHaze` uses `vFogDepth`; fix removed APIs
- [ ] T014 Screenshots compared route by route (mean difference at most 2 of 255); differences fixed
- [ ] T015 The browser suite of the trainer green on chromium and webkit; specs/site updated (three.js no longer from a CDN)

## Phase 2: The app's shell

- [ ] T020 `desktop/` with package.json, Electron, main, preload; one instance; `app://` serving the shared files
- [ ] T021 The trainer page runs in the app as a guest with no network; rides kept locally
- [ ] T022 `site.js` uses the app's bridge when present; the main process holds the site's address
- [ ] T025 Links to the site open in the system browser; share links from the site's address; the event draft opens the site
- [ ] T026 A site one deploy behind: features from `/me`, hidden with a line when absent
- [ ] T027 Fonts bundled in the app
- [ ] T023 CI job `desktop`: lint, `node --test`, Playwright `_electron` smoke test under xvfb (`--use-angle=swiftshader-webgl --enable-unsafe-swiftshader`)
- [ ] T024 A script to run the app from the working tree (`npm start` in `desktop/`)

## Phase 3: Presets, sky, time, light

- [ ] T030 Quality presets (low, medium, high) in shared settings; web pinned to low; app defaults high; switch in settings
- [ ] T031 Vendor astronomy-engine; sun, moon (phase) and stars for a moment and the route's coordinates
- [ ] T032 Stars from BSC5 (reduced) and the Milky Way texture (NASA Deep Star Maps) with credits
- [ ] T033 Time modes "now" and a chosen date and time (the place's local time from coordinates); the sky moves during a ride
- [ ] T034 Lighting from the sun and the moon; night slightly lighter than life
- [ ] T035 Street lights from map data (OSM street lamps and `lit=yes` roads through the route tools), on medium and high; children's routes' lights on by default with a switch
- [ ] T036 Headlight on/auto/off in settings and during a ride; its state in presence (after T053); others' lights drawn in the app
- [ ] T038 A group ride's sky the same for every rider (the route's real time, as confirmed)
- [ ] T037 Tests for each behaviour (astronomy against reference values, modes, lights from data)

## Phase 4: High graphics (in the maintainer's order)

- [ ] T040 Creatures of the fairy maps: detailed textured models, today's behaviour
- [ ] T041 Trees: species presets, seeded variants, instancing, distance levels; species attributes in the maps
- [ ] T042 Grass and surfaces: blades near the camera, PBR asphalt (photos for the Cosmostation), gravel, kerbs; roadside snow banks by `SNOW_FROM_M`
- [ ] T043 Buildings: facades from floors, colour, roof, material; windows lit at night
- [ ] T044 Sky and water: physical sky, raymarched clouds on high, water with reflections
- [ ] T045 Cosmostation from the photos (barriers, pipe, snow banks, spruces and junipers, station buildings, lake colour)
- [ ] T046 Sokol from its photos and videos (stands, pit wall, run-off paint, kerbs); no people, no sponsors' logos
- [ ] T047 Post-processing on high: SMAA, bloom at night, ambient occlusion; shadows (CSM)
- [ ] T048 Licences: a list of every third-party asset with its source and licence (star catalogue and Milky Way verified first)
- [ ] T049 Other riders: detailed figures, pedalling animation, teams' kits in high resolution

## Phase 5: The site

- [ ] T050 `AppToken` model and migration; `AppTokenAuth` on the virtual ride router only (`/me` too); active and confirmed members only; last-used throttled
- [ ] T051 Allow page (loopback redirects only, POST with CSRF, names the account and everything the token allows, switch link) with PKCE code; `POST /api/v1/virtual-ride/app/token`; a foreign redirect refused (test)
- [ ] T052 `GET/DELETE /api/v1/virtual-ride/app/tokens`; cabinet list with Revoke and the releases link
- [ ] T053 `/me` protocol versions and the protocol header; `POST /rides` optional `client_id` (idempotent) and `finished_at` (bounded); presence's headlight state (LiveRider column, migration, PresenceIn field); the protocol test
- [ ] T054 The virtual ride page's line about the app
- [ ] T055 Tests (unit, e2e), translations ru/kk, specs/site (api.md, the trainer's area)

## Phase 6: Accounts and offline

- [ ] T060 Accounts in user data with tokens encrypted by safeStorage (Linux without a keychain: say so, ask); a session partition per account and for Guest; offline `/me` from the account's copy; the chooser at start with Guest
- [ ] T061 Sign in through the site: loopback, state, PKCE, exchange; errors explained
- [ ] T062 Unsent rides as files in user data (written before the first attempt, removed on 201 or the same client id); the page builds a guest's ride too; uploader when online; the guest's question (upload where, or not)
- [ ] T063 Protocol check: a plain warning and no group rides when older than the oldest supported
- [ ] T064 Tests (node, Electron)

## Phase 7: Devices

- [ ] T070 The app's Bluetooth chooser
- [ ] T071 USB permissions for ANT+ sticks; the shifter (#640) works
- [ ] T072 Drivers: Windows WinUSB through libwdi (or steps), Linux udev through pkexec (or steps)
- [ ] T073 Tests where testable

## Phase 8: Map packs

- [ ] T080 Pack builder and manifest (sizes, SHA-256); sources listed with licences
- [ ] T081 A workflow publishing packs to their own release
- [ ] T082 Download on a map's first ride, check, keep, replace when the manifest changes; medium when absent; format version; no path traversal, no code in packs
- [ ] T083 Tests

## Phase 9: Release

- [ ] T090 electron-builder zips for the five platforms; ad-hoc signature on macOS
- [ ] T091 release-please for `desktop` (exclude-paths: other top-level folders, the site's parts of `trainer/`, root files; pinned by a test) or the release flow the maintainer chooses; the release workflow
- [ ] T092 Update check (the app's own release tags only) and its line in the app
- [ ] T093 Install notes (xattr, "Run anyway", drivers, the macOS keychain asking again after an update) in the release notes and beside the download link
- [ ] T094 Skills: `.claude/skills/desktop-client/` and `.agents/` copy; CLAUDE.md table

## Phase 10: Visual pass

- [ ] T100 Screenshots of every route, low and high, day and night; fixes until good
- [ ] T101 Frames measured on the M1 Pro; presets tuned

## Phase 11: Pull request and reviews

- [ ] T110 PR opened (stacked past 90 commits)
- [ ] T111 Review cycle 1 (one agent, 20 minutes) and fixes
- [ ] T112 Review cycle 2 and fixes
- [ ] T113 Review cycle 3 and fixes
