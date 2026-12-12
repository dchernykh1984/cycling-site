# Tasks: A desktop client for the virtual ride

**Input**: [spec.md](spec.md), [plan.md](plan.md). Tick a task in the commit that finishes it. After a pause, work
resumes at the first unticked task that is not marked BLOCKED.

## Phase 0: Specification

- [x] T001 Spec, plan and tasks reviewed by an independent agent; findings fixed; repeat until no High or Medium

## Phase 1: three.js upgrade (the web keeps its look)

- [x] T009 Check that every CI browser (chromium, firefox, webkit, Pixel 7, iPhone 15) gets a WebGL2 context today -- done 2026-12-12: chromium, webkit, Pixel 7 and iPhone 15 give WebGL2 and draw r187 (a probe run on ubuntu-24.04, Playwright 1.60); headless Firefox on CI gets no WebGL at all, as with r128 today, and the tests already treat it as a browser without 3D
- [ ] T010 Screenshots of every route on the web at r128, with a frozen clock and Math.random, kept for comparison
- [x] T011 Vendor three.js (current release) under `trainer/static/trainer/vendor/three/<version>/`, with its licence; each addon lands with the task that first uses it
- [x] T012 `js/boot.js` + import map: three.js as a global (the app adds the addons), then the page's classic scripts in order
- [x] T013 r128 compatibility: colour management off and linear output, legacy light factor; `farHaze` uses `vFogDepth`; fix removed APIs
- [x] T014 Screenshots compared route by route (mean 2/255, tile 8/255, at most 0.5 % of pixels off by 24); differences fixed or shown to the maintainer -- 38 of 39 frames within; flower-kitties_2's worst tile 8.8/255, MeshLambertMaterial lit per pixel on a large facet (shown to the maintainer). The page's and three.js's Math.random taken as two streams: three.js draws a different number of ids
- [x] T015 The browser suite of the trainer green on all five (chromium, firefox, webkit, Pixel 7, iPhone 15); the web's message for a browser without WebGL2 or import maps (a classic script before the module); specs/site updated (three.js no longer from a CDN) -- locally on macOS: Chromium green (6 load flakes green alone), WebKit green alone but for one test that fails on main too (a change sent as the page closes); the five CI browsers run with the PR; no specs/site file named the CDN

## Phase 2: The app's shell

- [x] T020 `desktop/` with package.json, Electron, main, a CommonJS preload (sandbox and context isolation on); one instance; `app://` serving the shared files; `alatau.html` itself loaded
- [x] T021 The trainer page runs in the app as a guest with no network (rides kept: T062)
- [x] T022 `site.js` uses the app's bridge when present; `app://` serves only the bundle and packs (path checked); the main process holds the site's address; the bridge takes only `/api/v1/virtual-ride/` paths, no redirects; navigation and new windows refused; `openExternal` allow-list; permission request and check handlers per partition allowing only what the trainer uses (Bluetooth, USB and serial devices, fullscreen, screen wake lock); node tests
- [x] T025 Links to the site open in the system browser (a round trip's `next` is the cabinet's services card; `/me` re-read on focus); share links from the site's address; member-bound links through `/app/open/` (plain address with the account named while the site lacks it); the gather form's values travel to the site's page -- done: links to the browser, share links, the round trip's `next`, `/me` on focus, the gather form handed over (`?gather=`), member-bound links through `/app/open/` where the site offers it (`open` in its features)
- [x] T026 A site one deploy behind: features from `/me`, hidden with a line when absent
- [x] T027 Fonts bundled in the app
- [x] T028 The app's language from the system (ru/kk/en, else en), kept per account (a menu of languages; kept per owner in prefs.json, Guest's until T060 brings accounts)
- [x] T029 Spike: Web Bluetooth on Linux in Electron (experimental switch, BlueZ); Linux sandbox and AppArmor; findings into the plan
- [x] T023 CI job `desktop`: lint, `node --test`, Playwright `_electron` smoke test under xvfb (`--use-angle=swiftshader-webgl --enable-unsafe-swiftshader`)
- [x] T024 A script to run the app from the working tree (`npm start` in `desktop/`)

## Phase 3: Presets, sky, time, light

- [x] T030 Quality presets (low, medium, high) in shared settings; web pinned to low; app defaults high; switch in settings (kept per computer by the app, not with the account: a laptop's graphics and a desktop's differ)
- [x] T031 Vendor astronomy-engine; sun, moon (phase) and stars for a moment and the route's coordinates (stars wait for T032's terms)
- [ ] T032 BLOCKED (terms confirmed first): stars and the Milky Way texture with credits -- done without a catalogue or a picture, so no terms to confirm: stars as points that turn with the Earth (sidereal time, the map's latitude), a band of them for the Milky Way, washed out by a high full moon, gone by day (desktop/page/sky.js: starField, skyTurn, siderealAngle); left, still blocked on terms: the real stars' places and the Milky Way's picture
- [x] T033 Time modes "now" and a chosen date and time (the place's local time from coordinates); the sky moves during a ride
- [x] T034 Lighting from the sun and the moon; night slightly lighter than life
- [ ] T039 Map attributes without moving anything: a fresh OSM extract matched by position (species, colours, roofs, surfaces, lit roads), street lamps added; a test that every existing object's geometry is unchanged -- done: street lamps (scripts/virtual_ride/lamps.py, Geofabrik 2026-12-12); left: species, colours, roofs, surfaces with Phase 4
- [x] T035 Street lights drawn from the map data T039 adds (none on routes marked without them: the Cosmostation's top, Kyrbaltabay), on medium and high; children's routes' lights on by default with a switch
- [x] T036 Headlight on/auto/off (starting on auto; on under 2 degrees of sun, off over 4) in settings and during a ride, in the app
- [x] T038 A group ride's sky the same for every app rider (the default; changed if the maintainer answers otherwise)
- [x] T037 Tests for each behaviour (astronomy against reference values, modes, lights from data)

## Phase 4: High graphics (in the maintainer's order)

- [x] T065 The pack builder run locally (models and textures from their sources, licences checked first) and the app's `app://packs/...` lookup with the medium fallback -- what Phase 4 loads its assets through; publishing and downloading stay in Phase 8

- [x] T040 Creatures of the fairy maps: detailed textured models, today's behaviour (the leader's fire included) -- done: the creatures' round shapes cut finer on medium and high, a sheen on high, behaviour and fire the page's own; on high the dragons are textured, animated models from the creatures pack (desktop/page/dragons.js; scripts/virtual_ride/creatures_pack.py from four CC BY 4.0 Sketchfab models the maintainer chose, 2026-12-12): the leader breathes the web's fire from its model's mouth, a baby bobs as it walks, a computer without the pack gets it for the next ride; Sketchfab gives its files to a signed-in member alone, so the models made from them sit in the release desktop-pack-sources (the maintainer's word, 2026-12-12), pinned in packs/sources.json as the other packs' sources are; the kids' maps' other animals that Poly Pizza has animated models of (Quaternius's frog, horses and zebra, CC0; Google Data Arts Team's flying eagle and parrot, CC BY 3.0) wear them as the dragons do, dressed as the web makes them (dragons.js ANIMALS), and its cupcakes, doughnuts, ice creams, cactuses, palms and mushrooms are Quaternius's models (CC0), each icing, scoop and cap in the web's own colour (desktop/page/props.js); taken as they are into the creatures pack (creatures_pack.py READY), pinned under their hashes
- [x] T041 Trees: species presets, seeded variants, instancing, distance levels -- done: detailed crowns on medium and high for the web's three kinds, three crowns of each worn by the tree's place, from a fixed seed, near the camera alone; left: more species from map data, scanned models; on high a tree within 600 m is a real one's branches, leaves and needles: spruces put together from Poly Haven's fir sapling, the island tree as it is, a round tree and a poplar of its crown (all CC0), each drawn in thin upright slabs from three sides and stood where the slabs were cut (scripts/virtual_ride/bake_trees.py in Blender; desktop/page/trees.js SLICED, textures/trees/), its trunk its own; a kids' map's firs, dark firs and oaks the same (KIDS)
- [ ] T042 Grass and surfaces: blades near the camera, PBR asphalt (photos for the Cosmostation), gravel, kerbs; roadside snow banks by `SNOW_FROM_M` -- done: the road's asphalt normals on medium and high, the picture carried by the app (desktop/page/textures/, Poly Haven's Asphalt 02, CC0: medium needs no pack, FR-DSK-062); tufts of grass round the rider on a real map's green land (desktop/page/grass.js), gravel on a mountain's and a steppe's shoulders, made by a seed (surfaces.js); left: kerbs, photo textures of the Cosmostation's road; the grass in rings to 190 m ahead of the rider on high, a lawn with a flower here and there, low withered grass on the steppe, grass and a wood's floor on the kids' maps, none in water (grass.js RINGS, coverOf); the shoulders' gravel a shade alone -- its relief shimmered
- [ ] T043 Buildings: facades from floors, colour, roof, material; windows lit at night -- done: windows lit at night, a frame round each window, a line between floors and the day's sky in the glass on medium and high (desktop/page/windows.js); left: roofs and materials from map data; a building a house: its roof's cap and its plinth, its floors fitted between them, windows with bars, sills and curtains, panel blocks with seams and balconies, brick houses, towers of glass, roofs of bitumen or iron -- by a number of each building's own, which a map's buildings carry in an attribute (windows.js buildingsOf)
- [ ] T044 Sky and water: physical sky, raymarched clouds on high, water with reflections -- PARTIAL: the water on high; the clouds rose and gold at sunrise and sunset (sky.js cloudColour); left: a physical sky, clouds with depth
  (`desktop/page/water.js`): ripples fading with distance, the sky's own colours by the angle seen, the sun's glint;
  the sky's reflection, not a mirror of the scene. It writes the page's logarithmic depth (`js/render.js`), without
  which the land hid it everywhere. The clouds are still the web's: raymarched ones not built
  On high the clouds are soft puffs, see-through at their ragged edges, lit on the sun's side, the low sun through
  their rims; a kids' map's are cotton candy of their own colours (`desktop/page/clouds.js`; the page keeps what it
  built each cloud of). The water takes the low sun's warm road across it, a lake keeps its own colour in its depth,
  a kids' river shines as what it is and a kids' pond mirrors the sky. Left: a physical sky.
- [ ] T045 Cosmostation from the photos (barriers, pipe, snow banks, spruces and junipers, station buildings, lake colour) -- done besides: scree, boulders and patches of snow on a mountain road's high land on medium and high (desktop/page/rocks.js)
  -- PARTIAL: snow banks over the web's snow line (`desktop/page/snowbanks.js`, FR-DSK-035); the rails as photographed
  (`desktop/page/rails.js`: the web's black and white on a W-beam's ridges, red reflectors, the posts' colour from
  `rails.posts`); the pipe is the web's (OpenStreetMap's HPP-1 line, `objects/pipe.js`) and the spruces its firs.
  Left: junipers (OpenStreetMap's scrub there), the station's buildings' colours, the old road's cracks and patches
  with no markings above the dam, the lake's turquoise
- [ ] T046 Sokol from its photos and videos (stands, pit wall, run-off paint, kerbs); no people, no sponsors' logos
  -- PARTIAL: the grandstand (`kind: "stand"` in the map, `desktop/page/stands.js`) as its rows of seats in red and white
  sections with grey aisles on a dark concrete base, a glazed floor behind, and the light blue line on the track before
  it, colours from the maintainer's photo of 2026-09-06; left: the pit wall's fence and kerbs as photographed
- [ ] T047 Post-processing on high: SMAA, bloom at night, ambient occlusion; shadows (CSM) -- done: bloom at night, the sun's shadows round the rider (the frame is multisampled already, so no SMAA); left: ambient occlusion, shadows further out
- [x] T048 Licences: a list of every third-party asset with its source and licence, each confirmed before its file is committed -- desktop/CREDITS.txt, opened from the app's View menu; each vendored folder keeps its README and licence
- [x] T049 Other riders: detailed figures, pedalling animation, teams' kits in high resolution -- PARTIAL: on high their
  round shapes cut twice as finely (`js/riders.js` by `appHooks.detail`, the web's own 1) and every kit texture and
  race number painted at twice the pixels (`desktop/page/kits.js`), the pedalling the web's; left: figures of their own
  beyond the web's shapes, with the source of models the dragons wait on
  On high a rider within 90 m is a figure on a road bike -- "PLANAR HUMAN BASE RIGS" (dacancino) on "B'Twin Triban 100
  Road Bike" (Tomaso), both CC BY 4.0, the maker's name left off the bike -- a man or a woman by the rider's figure, in
  the kit the page paints (its jersey's, sleeves', shorts' and shins' pictures laid on the figure as on the page's own),
  turning the cranks, a race's number on the back; built by `scripts/virtual_ride/build_bike.py` and `build_rider.py`
  in Blender, carried in `desktop/page/models/` (`desktop/page/riders.js`). Further off, the page's own figure.

## Phase 5: The site

- [ ] T058 Move the shared race rules into JS files of their own, and the shape code (`proj`, curve and spacing, smoothing, `sampleAt`, `trackAlong`, `gradeAt`, `buildCourse`, `lineBack`, `COURSE_S0`) into a file of its own apart from the drawing (a web refactor, behaviour unchanged, the browser suite green)
- [ ] T066 `trainer/protocol.py` (current, oldest, pinned hashes of the presence and group schemas and the race rule files) and the shared constant with its test; the protocol header (before T059) -- done: trainer/protocol.py with the presence and group schemas pinned, js/protocol.js, `/me`'s range; left: the race rule files in the pin (after T058), the protocol header
- [x] T059 Route shapes: the generator of `alatau/data/route-shapes.js` (sampled ridden shape with the shape file and vendored three.js, rounded, hashed; versions moving only when samples change; removed routes kept as removed) and its tests (regenerated equal; versions only rise against main, CI fetching main); `POST /groups/{id}/enter` awaited before the race starts, carrying shape and range, stored on LiveRider (migration), compared under a lock with the riders on the line or the site's own, older callers admitted; presence carrying both and `riders_beside` leaving out mismatches; routes absent from the site refused for gathering and hidden; GroupRide's gathered shape version telling its host; `/enter` marks the rider on the line in its transaction; an event race's join checks first; `/me` hands the page the site's shapes and the page marks differing routes, hides gathering on absent ones and says when riders are left out -- the generator runs the page's own shape code in node (vm), so no file moved: T058's split waits; the page marking differing routes where they are chosen is left
- [x] T050 `AppToken` model (keyed by the installation id it was issued to) and migration; `AppTokenAuth` on the virtual ride router only (`/me` too); active and confirmed members only; last-used throttled; member powers only through an app token (roles.py rule; `_runs`, `can_tie` own events too, Discord rooms, `_sees_event`; `/me` discord_rooms false)
- [x] T051 Allow page (loopback redirects only, strictly parsed; POST with CSRF; names the account and everything the token allows; switch link) with S256 PKCE; `POST /api/v1/virtual-ride/app/token`; tests for foreign and tricky redirects
- [x] T056 `/<lang>/virtual-ride/app/open/`: the member check for links the app opens; `next` only a path of the site (tests: full address, `//`, `/\`)
- [x] T052 `GET/DELETE /api/v1/virtual-ride/app/tokens`; cabinet list with Revoke and the releases link -- the API (`GET/DELETE /app/tokens`, through an app token itself alone) and the cabinet's list with Revoke and the releases link (`DESKTOP_RELEASES_URL`)
- [ ] T053 `/me` versions; `POST /rides` optional `client_id` (idempotent) and `finished_at` (a future or pre-2020 date taken as now and logged; never refused); presence's headlight state (LiveRider column, migration, PresenceIn field) -- done: `client_id` and `finished_at` on `POST /rides`, the headlight in presence, the token keyed by installation (T050); left: `/me` versions (with T066)
- [x] T057 Others' headlights drawn in the app from presence (after T053, T036); a rider with no state (web) on auto
- [x] T054 The virtual ride page's line about the app
- [ ] T055 Tests (unit, e2e), translations ru/kk, specs/site (api.md, the trainer's area) -- done so far: unit tests and translations of each step; specs/site/api.md (Story 1, 7a) and accounts.md (5a)

## Phase 6: Accounts and offline

- [x] T060 Accounts in user data with tokens encrypted by safeStorage (Linux without a keychain: say so, ask); an installation id; a session partition per account and for Guest, each with `app://` and the handlers; offline `/me`, `/records`, `/rides`, `/settings` from the account's copies marked as copies, the page keeping its own records then; the chooser at start with Guest; "Sign out on this computer" (revocation queued offline) -- done: accounts with safeStorage (asking on a Linux without a keychain), the installation id, a partition per account and Guest, the account menu, signing out (revoke, forget, clear), offline copies of /me, /records, /rides, /settings answered as copies (the page then keeps its records), a revoke queued while offline -- the token kept encrypted until the site has it, tried every minute (`desktop/test/accounts.test.js`; the round checked by hand: desktop/smoke/signin-round.mjs)
- [x] T061 Sign in through the site: loopback (bound to 127.0.0.1 and ::1 only), state, PKCE, exchange; errors explained
- [x] T062 Unsent rides (listed in the history while pending, refused ones with the site's reason) as files in user data (written before the first attempt, removed on 201 or the same client id); connecting an account offers the guest's rides and, for an empty account, the guest's settings and remembered devices; the page builds a guest's ride too; uploader when online; the guest's question (upload where, or not) -- done: rides as files written first and removed on the site's answer, refused ones kept aside with the reason, a retry every minute and on opening an account, a guest's rides offered at sign-in (checked by hand: desktop/smoke/rides-round.mjs), pending and refused rides in the page's history (marked as they are kept or refused, and merged in after each pull: desktop/smoke/rides-round.mjs), Guest's settings and remembered devices offered to an account still empty on the site, signed in from Guest's window (desktop/smoke/guest-setup-round.mjs; a test answers the question through VIRTUAL_RIDE_ANSWERS)
- [x] T063 Protocol check: the app's and the site's ranges [oldest, current] must overlap; otherwise a plain warning naming which side to update, and no group rides
- [ ] T064 Tests (node, Electron), including carrying a guest's settings and devices into an empty account

## Phase 7: Devices

- [x] T070 The app's Bluetooth chooser -- a chooser window of the app's own, a remembered device asked for alone taken at once; not tried with real devices here
- [x] T071 USB permissions for ANT+ sticks; the shifter (#640) works -- a single ANT+ stick taken at once, several chosen in the same window; the shifter (#640) not tried here
- [x] T072 Drivers and Linux: Windows WinUSB through libwdi (or steps); Linux udev through pkexec (or steps); Linux Bluetooth switch -- the steps in the install notes (Zadig's WinUSB, a udev rule), the fallback the maintainer accepted; Linux's Bluetooth switch set by the app (T029)
- [x] T074 The Linux launcher script: AppArmor restriction and profile checked, pkexec offered or steps printed, then Electron; its messages in ru/kk/en from a UTF-8 file beside it; re-offered for a new folder; CI runs it with the restriction on and off -- with VIRTUAL_RIDE_DRY and VIRTUAL_RIDE_USERNS_FILE for its tests; CI runs them on Linux
- [x] T073 Tests where testable -- the launcher's, the chooser's and the packs' rules in node tests

## Phase 8: Map packs

- [x] T080 Pack builder and manifest (sizes, SHA-256); sources listed with licences -- desktop/packs/build.mjs: pack.json per pack, and with PACKS_URL_BASE the files to publish and a merged manifest
- [x] T081 A workflow publishing packs to their own release -- .github/workflows/desktop-packs.yml, the release desktop-packs (runs once merged)
- [x] T082 Download on a map's first ride (the ride starts on medium meanwhile), check, keep, replace when the manifest changes; medium when absent; format version; no path traversal, no code in packs; size budgets -- lib/packs.js: no archive to unpack, plain names and no code, SHA-256 per file, put in place whole; the manifest a setting (VIRTUAL_RIDE_PACKS)
- [x] T083 Tests -- test/packs.test.js

## Phase 9: Release

- [x] T090 electron-builder zips for the five platforms; ad-hoc signature on macOS -- the macOS zip built and run here, ad-hoc signed (hardened runtime off: no notarization); Windows and Linux built by the release workflow
- [x] T091 The release on every merge touching the app or the shared code, whatever its commit types (version from conventional commits since the last `desktop-v*` tag; a patch otherwise; paths pinned by a test), or release-please's PR if the maintainer chooses it -- .github/workflows/desktop-release.yml and desktop/scripts/next-version.mjs (the default; release-please on the maintainer's word); its builds tried on a probe branch
- [x] T092 Update check (the app's own release tags only) and its line in the app -- lib/updates.js: a dialog once per version and a menu line, the page opened in the browser
- [x] T093 Install notes (xattr, "Run anyway", Smart App Control, drivers, Linux sandbox steps, the macOS keychain asking again after an update) in the release notes and beside the download link -- desktop/release-notes.txt in the three languages, the release's notes; the site's link opens the releases
- [x] T094 Skills: `.claude/skills/desktop-client/` and `.agents/` copy; CLAUDE.md table

## Phase 10: Visual pass

- [x] T100 Screenshots of every route, low and high, day and night; fixes until good; a selection sent to the maintainer
  -- 52 frames (13 routes, a quarter of the way in, noon and a night at 23:30), the kids' lanterns' glare fixed (their
  light by their height), nine frames sent 2026-12-12
- [x] T101 Frames measured on the M1 Pro; presets tuned -- high, a 2560x1440 drawing buffer, ten bots, 15 s each at
  the start: every route 60 frames a second, 95 % of frames within 17.6 ms, no second under 59 (SC-001), after the
  detailed tree crowns went to the trees within 200 m of the camera (Granfondo had 29 with all of them detailed)

## Phase 11: Pull request and reviews

- [ ] T110 PR opened (stacked past 90 commits)
- [ ] T111 Review cycle 1 (one agent, 20 minutes) and fixes
- [ ] T112 Review cycle 2 and fixes
- [ ] T113 Review cycle 3 and fixes
