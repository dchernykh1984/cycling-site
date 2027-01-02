---
name: desktop-client
description: The virtual ride as a desktop app (Electron, desktop/) - the web trainer's own files over app://, its sky, lights and what glows at night, its graphics in Appearance, accounts, offline rides, device chooser, packs and releases, the rules that keep a member's token safe, and how to run, test, build, look at and release it. Read before changing desktop/ or the trainer code the app hooks into.
---

# The desktop client

Issue #618; the spec, plan and tasks are `specs/618-desktop-client/`. The app is Electron in `desktop/`. It loads the
web trainer's own files (`trainer/static/trainer/`), served over `app://trainer/`, and adds what the web does not do.

## Where things are

| What | Where |
| --- | --- |
| The main process: window, sessions, the bridge to the site, accounts, rides, menu, updates | `desktop/main.js` |
| The page's way to the app (`window.desktop`) | `desktop/preload.cjs` (CommonJS: a sandboxed preload) |
| Rules as pure functions, each with a node test | `desktop/lib/*.js`, `desktop/test/*.test.js` |
| The app's own part of the page (sky and stars, clouds, water, headlight, lamps, surfaces, grass, trees, buildings' fronts, riders, the kids' maps' creatures and things, post-processing) | `desktop/page/*.js`, loaded by `js/boot.js` |
| Its sounds: a zone's night, each thing's sound where it stands, the trees' rustle (the page plays the zones by day) | `desktop/page/sounds.js`, the sounds pack; the `virtual-ride-sounds` skill |
| Models and pictures the app carries, and how each is made | `desktop/page/models/` (the riders' bike and figures: `scripts/virtual_ride/build_bike.py`, `build_rider.py`; the Sea of Monsters' two: `build_monsters.py`), `desktop/page/textures/trees/` (`scripts/virtual_ride/bake_trees.py`) -- Blender run without its window, `blender -b -P <script> -- ...` (`build_rider.py` with node on the PATH: its hands are `hands.js`'s); the shoulders' pictures by `scripts/virtual_ride/shoulder_details.py`, plain Python; every maker in `desktop/CREDITS.txt` |
| Vendored libraries, each with its README and licence | `desktop/page/vendor/`, `trainer/static/trainer/vendor/` |
| Fonts, the site's page's and the app's alike | `trainer/static/trainer/virtual-ride/fonts/` |
| Asset packs: sources with licences and pinned SHA-256, the builder | `desktop/packs/sources.json`, `desktop/packs/build.mjs` |
| The Linux launcher and its words | `desktop/linux/` |
| Release builds and the release workflow | `desktop/package.json` (`build`), `.github/workflows/desktop-release.yml` |
| The site's side: app tokens, the allow page, the protocol | `trainer/app_tokens.py`, `trainer/app_views.py`, `trainer/protocol.py`, `api/auth.py` (`AppTokenAuth`) |

## The rules that keep the token safe

- The page never holds the member's token: the main process adds it to the bridge's calls (`callSite`).
- The bridge takes only `/api/v1/virtual-ride/` paths, with no dot segment in any encoding, and follows no redirect.
- The window loads the app's own page alone; other links open in the system browser, and only the site's and a short
  allow-list (`lib/rules.js`). No new windows, no webviews; permissions limited to the trainer's devices and a few more.
- `app://` serves only the bundle, the app's page scripts and packs, every path checked to stay inside them.
- Through an app token a member has a participant's powers only (`accounts.roles.member_powers`).
- What the app keeps of an account on the computer is deleted in one place, `main.js` `removeAccount` (the basket in the
  start's list; the maintainer, 2026-12-25). A file or a store newly kept per account is deleted there too, and laid
  down for its two members in the smoke test, which looks through the whole user data folder for the one deleted: it
  opens no member's window, so what it does not lay down it does not miss. A call about a member is made with
  `cache: 'no-store'`: Chromium's cache under the app keeps every other answer in files of its own.

## Shared code

The ride's views are shared (`js/camera.js` `VIEWS`; the maintainer, 2026-12-14): first person swaying with the pedals,
first person held steady (`steady`: no bob, no lean, no roll, the bars still but for the bike's lean), the near camera, the far one -- the
button and V in that order. A view's name in the setup page's select has about 125 px of text at 14 px (a `.field`'s
170 px column): the steady one is "No sway" there, after "First person", and its toast says it whole.
A rider leans into a bend and into another lane (issue #783; the maintainer, 2026-12-30): `leanOf` (`js/pack.js`) works
it out from the place and the speed, `placeFigure` puts any figure on the road by it, and in first person the world leans by
half the bike's angle, the bars by the other half -- in "No sway" the camera stays level and upright over the wheels, and
the bars alone lean, by the whole of it (the maintainer, 2027-01-01). So the swaying view's camera rolls: a picture that
faces it turns with the world's up, not the screen's (`clouds.js`: the clouds stood upright over a horizon that leant).

The app's own settings stand first in the setup page's sixth section, Appearance (`#graphicsBox`; Graphics, the app's
alone, until the maintainer made it the web's too, 2026-12-23), hidden on the web: under the view, which is the web's
too, the rider's headlight, switched with L in a ride (both with the rider until #786, 2027-01-02), and the lamps along
the route; beside them, in `#appLook`, the quality preset and the sky's date and time (2026-12-14). A new setting of
how the app draws goes there. After them, on the web too, what the ride's screen shows, each on a plate of its own
(`.sub`): "Sensor readings", which segments' windows to show, what they show, the Nearby table's figures (#786).
The page's last line, in the app alone, is the app's version (`#appVersion`, `desktop/page/app.js`; the maintainer,
2026-12-25) and what draws: the card's name, or that the processor does (issue #864). Ask for it first when somebody's
picture stutters.

A member may watch another rider through their eyes (#715, `js/watch.js`): the camera, the HUD, the riders drawn,
the name tags, the sounds of a place and of the tyres, the speed's blur and the watched rider's beam (on medium and
high: on low no other rider's beam lights) and the sun's shadows and the far ridges' shade, laid round their figure
(`figureInView()`), follow the rider in view, `inView()` -- the one watched, else `me`. What the screen shows or the ears hear is counted from
`inView()`; what the ride does (its power, its trainer, its laps, its track, a kids' map's stars taken) stays
`me`'s. The figure of the rider in view gives way to the bars in first person, one's own then posed on the road as
any other's; a control of one's own ride is hidden while watching (`#hud.watching`) and its key does nothing.

The web must look and behave as before. The app hooks in through `appHooks` (`js/helpers.js`: `frame`, `placed`, `render`,
and `filled` -- the setup page's fields filled anew, as when an account's copy of the settings arrives) and
`window.desktop`; shared code checks `window.desktop` only where the app does something else (the bridge, sign-in links,
kept rides, the protocol check). `quality()` is `low` on the web. A change that would alter the web's look is checked
with the route screenshots (`baseline2.py` in the issue's notes: the page's and three.js's `Math.random` as two streams).
`appHooks.detail` cuts the kids' round shapes finer; `appHooks.wide` (`desktop/page/scenery.js`, FR-DSK-074) carries
the scenery seen far on past the web's band, `OUTER_THICK` as thick there -- the web's 1 leaves its loops and its
random numbers as they were. More scenery costs frames: measure a place's frames before and after, uncapped
(`--disable-frame-rate-limit --disable-gpu-vsync` on the app's command line), at its densest -- a kids' jungle,
the Cosmostation's woods -- and the worst frame too: a kids' tree far off is its whole model, and the near trees are
worked out anew every 40 m.

## The window

- In a ride the app writes each control's key small in its corner (the maintainer, 2026-12-18: the mouse is not always
  in reach; `js/keys.js`, the page's own module, named after its scripts): V the view, L the headlight, P a snapshot, Space
  (its word in the page's language, one line across the button's top) the pause, E on the power plate's padlock, - and
  + its steps, [ and ] the gears, W/S by the demo's power; `aria-keyshortcuts` tells a screen reader. The web writes
  them too where a mouse is, none on a phone or a tablet (the maintainer, 2026-12-19). The
  brackets, W, S, V and P go by their letter, and by their place where a layout types another alphabet's
  letter there (`keyLetter` in `js/events.js`): a sign is never taken by its place. A new key in
  `js/events.js` gets its hint there too: a test holds each written key to its handler.
- The menu is in sight on Windows and Linux, as a Mac's is, but in a full screen (the maintainer, 2026-12-26; `open` in
  `main.js`): hidden behind Alt, what is in it -- the accounts, the language, an update put off -- was found by nobody.
- A double click where the page has no control -- the scene, the loading screen, the menu outside its sections -- turns
  the window full screen or back, as a video player's (the maintainer, 2026-12-16): `desktop/page/app.js` asks the main
  process (`desktop:toggle-full-screen`), whose full screen is the View menu's item's. A control, a section, a window
  over the page and the ride's own controls keep their double clicks (FR-DSK-067). Both clicks must fall where no
  control is: Start's first click shows the loading screen, and the second landed on it.
- A snapshot (the camera button, P; the page's `js/shots.js`) is the window as it is: `desktop:capture` photographs it,
  and "Save all" sends the ride's JPEGs to `desktop:save-shots`, which takes only names as the page makes them and JPEG
  bytes (`lib/shots.js`), asks for the folder in the system's window and writes over no file there (FR-DSK-070). A
  single "Save as" is the page's own download, the system's "save as" window, as a ride's file is.

## Run, test, build

- Run from the working tree: `cd desktop && npm ci && node node_modules/electron/install.js && npm start`
  (npm 11 does not run Electron's install script by itself). `VIRTUAL_RIDE_SITE` points it at another site (a local one,
  `http://127.0.0.1:8000`), `VIRTUAL_RIDE_USER_DATA` at a folder of its own. Its first window is always the list of who
  rides, not the page: a script answers it with `VIRTUAL_RIDE_ANSWERS=0`, the list's first row -- Guest, with nobody
  signed in.
- `npm run lint` (every file parses), `npm test` (node tests), `npm run smoke` (the app started under Playwright with
  no site). By hand against a running site of the branch: `smoke/signin-round.mjs`, `smoke/rides-round.mjs`.
- A zip for this computer: `npx electron-builder --mac zip --arm64 --publish never` (output in `desktop/dist/`).
- CI's `desktop` job runs lint, tests and the smoke test on Linux under xvfb; the release workflow builds every zip.
- An Intel Mac with macOS 10.15 to 12 has a zip of its own, `mac-x64-old-macos` (the maintainer, 2027-01-01; issue #833):
  the same app on Electron 32, the last that runs on Catalina (`oldMacosElectron` in `package.json`); no security fixes
  come for it. `npm run dist:old-macos` builds it; `npm run smoke:old-macos` runs the smoke test on that engine, in CI
  too. So whatever the page or the app uses must work in Chromium 128 and Electron 32 as well; where it cannot, ask the
  maintainer whether to go round it or to stop making that file: its last one is then deleted ten releases later
  (FR-DSK-080). The oldest macOS of the usual file is `MACOS` in `lib/updates.js` and in the site's `app-platform.js`,
  and in the release's notes (a test holds them together): raise it a release before an engine that needs a newer
  macOS, since an installed app picks its next file by the number it was built with.
- What draws on a Mac (issue #864; `lib/card.js`, `startedAnew` in `main.js`): where the engine has the processor draw, the
  app starts itself anew and asks for the card all the same. The processor's look: on low a frame in one or two seconds
  and a freeze of up to ten at each new thing on the road. To see the app find the card, have Electron 32 refuse it:
  `--gpu-blocklist-test-group=2`. GitHub's `macos-15-intel` has no card at all, only the processor.
- Low on a weak card is made cheaper by itself in a ride (`desktop/page/pace.js`): a picture measured or compared on low
  may be smaller than the window and not smoothed -- `window.appPace.step` says how far it went.
- The app updates itself (the maintainer, 2026-12-26; FR-DSK-061): the rules in `lib/updates.js`, the order in `main.js`
  (`update`, `handOver`, `finishUpdate`), the window `update.html`. The zip is unpacked into `.virtual-ride-*` beside the
  app; the new version, started from there, waits for the old one to go and takes its place. What the two say to each
  other -- `--finish-update` with its words in their order, `--update-failed`, the file `up` (there, with the new
  version's process number, while that is at work), the folder `new` -- is a protocol with versions already out: only
  add to it. Not Electron's own updater: on a Mac it takes only an app signed with Apple's certificate, on Windows only
  an installed one. To try one with no release: a listing as GitHub's at `VIRTUAL_RIDE_RELEASES`;
  `VIRTUAL_RIDE_PROGRAM` names the program whose place is taken in a working tree.
- Looking at it by eye -- a look the maintainer complains of (a blot, a bar, a size) is checked on screenshots before
  and after, at the same spot (2026-12-14): a scratch script with `playwright-core`'s `_electron` (in
  `desktop/node_modules`, as `smoke/start.test.js` starts it) launches the app with `VIRTUAL_RIDE_SITE` at a closed
  port and a `VIRTUAL_RIDE_USER_DATA` kept between runs -- the creatures pack is fetched during a first ride and drawn
  from the next. Then in the page: the moment through `#skyMode` (`at`), `#skyDate`, `#skyTime` and a `change` event;
  `selectOption('#bikeType', ...)` for a bike (its handler makes the figure anew); `pickRoute(id)`, `startRace()`, and
  once `phase === 'countdown' && world`, `phase = 'race'; cdT = -1; me.s = ...` to stand anywhere; `setView(v, true)`;
  `applyLook('bodycam')` for the wide lens that shows the whole bar; `#hud` hidden for a clean frame;
  `BrowserWindow.setContentSize` for the window. Count what matters -- clipped pixels in a box, a part's size -- rather
  than judge by eye alone, and send the maintainer the pairs.

## Models

- Only CC0 and CC BY (credited in `desktop/CREDITS.txt`) and permissive licences; never NC, ND or SA (FR-DSK-041).
- A model small enough rides in the app (`desktop/page/models/`, `textures/`); the kids' maps' creatures and things come
  in the creatures pack: `scripts/virtual_ride/creatures_pack.py <downloads> desktop/packs/build --publish` puts a new
  or changed model up to the release `desktop-pack-sources` under a name with its hash (a file there is never
  replaced) and pins it in `desktop/packs/sources.json`; in a working tree the app reads `desktop/packs/build/`.
- A model is posed every frame while it is across at least a hundredth of its distance (some seven pixels at the
  ride's 72-degree lens), else every fourth frame, its time made up then (`dragons.js posing`); its size is its
  figure's times the part's own size; wings beating faster than half a turn between such poses (a bee's) every frame.
  Posed so only within 250 m whatever their size, the ordinary dragons stuttered from 250 m on and the volcano's giants
  and their leader, 0.7 to 1.7 km off and filling the sky, always (the maintainer, 2026-12-19).
- A model stands in for what the web draws, where the web draws it and as the web moves it: the page's own figure
  stays for the web, for the lower presets and until the model has loaded. As large as the figure, unless its part
  says otherwise (`dragons.js` PARTS `size`): the volcano's leader is twice its figure, its fire too (the maintainer,
  2026-12-14), a sleeping dragon smaller.
- A still model's wings are cut from it to beat (`dragons.js` `winged`): by default every face past a thin middle,
  right for a butterfly's or a gull's; a bee's took its legs, feelers and the sides of its body too, all beating with
  its wings (the maintainer and their son, 2026-12-19). Where the wings are pieces of their own -- faces joined to
  nothing else, wholly to one side, above the model's middle and out to its side (an eye stops short) -- a part says
  `pieces: true` and they alone beat, each on its root: the middle of its inner end's corners (`wingPieces`,
  `wingRoot`; a box's middle stood a raised wing's hinge over its root). Look at a new flier's pieces before choosing:
  a model's islands, by side and height. A bird whose feathers are pieces says `pieces: 'feathers'`: each beats whole
  with the side its middle lies on, on the body's line (`featherPieces`), if its middle lies beyond the body's side
  and over the wings' line, a quarter of the body's height over its middle -- the body the largest piece of all the
  model's meshes (`birdBody`): the parrot's body is coated in small feathers, and those on its flanks and its back
  stay on it -- cut by the body's thin middle alone, they beat and slid over it (review).
- A flier's file askew is turned inside its model (`skew`, `placed`), before its wings are cut, so they are cut across
  its body and beat along its line; `turn` turns it outside, after the cut, and suits a walker. The parrot lay along
  its file's x: turned outside a quarter round, it flew backwards and beat its head and tail (2026-12-19). Check where
  a new flier's head is in its file -- the web's figures face +z -- and where its wings' roots lie.
- The kids' maps' crystals glow in the dark, each in its own colour (the maintainer and their daughter, 2026-12-12):
  too faintly to see by day, ever more visible as the sun sets, lights of many colours at night -- the page's own
  figures and the pack's models alike (`desktop/page/crystals.js`; a model's `glow: true` in `props.js`). Replacing
  the figures with models lost the glow once (2026-12-13): a model that stands in for a figure keeps what the figure
  did beyond its shape -- its glow, its colours, its movement -- so look at a replaced thing by night as well as by day.
- A kids' map's night is deep space (the maintainer, 2026-12-16; `desktop/page/deep-space.js`, FR-DSK-068): gas clouds,
  the galaxy's band, far galaxies and stars of many colours, made once on the graphics card into a cube's six faces the
  first time it shows -- that frame takes longer, once; a kids' map ridden by day makes none; worked out every frame its
  noise would cost a slow card the frame -- and turned with the stars; the night's dome a violet black there
  (`sky.js`). A real map keeps its real stars.
- A kids' map's start and finish, the old portal, glows round the clock as a crystal does (the maintainer, 2026-12-16;
  `desktop/page/portal.js`, FR-DSK-069): its runes in the colour carved down them, its stones faintly with them, slowly
  breathing; a trace by day, plain at night, spread round it by the bloom on high.
- In first person the bars are the chosen bike's own (the maintainer, 2026-12-14; `riders.js` `clampOf`, `gripOn`):
  its file's `barsNear` node (else `bars`), put where the page's drop bar has its middle by the stem's clamp -- every
  bike keeps the road bike's stem --, in an `own deck` with the page's computer on a mount out in front of the bar
  (`makeMount`, one on the stem's faceplate as the maintainer's own; lifted with the deck's tip, the computer stood in
  the air) showing the speed and the first of power, pulse, cadence, minutes (`computer.js`), lifted `BARS_LIFT_M`
  over the page's place and tipped `BARS_TILT` toward the eyes; the page's drop bar, round gloves, computer and tyre
  hidden (`PAGE_BARS`). The eyes before the bars stand far lower over them than a rider's do (the frame is a camera's,
  not a person's): untipped, they saw along the forearms and the bar fell under the route's profile, the round gloves
  all that showed -- read as a drop bar's horns. The bar and a short piece of its stem in sight, no more (the
  maintainer, 2026-12-15): `SEAT_RAISE_M` a little higher for the drops -- their hands stood under the profile
  otherwise --, lower for a time trial, and `liftFor` lower still as a lens widens (none does since the photo mode
  went, 2026-12-16). The smoke test
  finds every seat's hands in sight. A bar's model stands a centimetre off its stem: `clampOf` centres it, `bothHands`
  mirrors a hand through the bar's own middle -- through the stem, one hand held the air beside its drop and the
  computer stood beside the stem.
- The hands are `hands.js`, a cycling glove's, built round each bar (`GRIPS`: grip, drop, tip). A drop bar is held in
  its drops there (`OWN_SEAT`; the maintainer, 2026-12-15: hands on the hoods looked poor), and so do the figures seen
  from outside: a road or gravel bike's rider is `drops-high` (`build_rider.py`), the torso as on the hoods, the arms
  turned down at the shoulders to the drops. A time trial's forearms lie on its pads (`GRIPS.aero` `turn`, `elbow`,
  `upper`): the pads stand as high as the tips; turned down, the arms went under them. Its elbows lie on the pads'
  backs, the arms bent only past them: bent on the pads, the arms looked broken (the maintainer, 2026-12-15). Look at
  real photos of a rider's own hands before changing them, and keep them as hands go: the forearm on from the back of
  the hand, the wrist bent no more than a wrist bends (`armWay`, a test holds it under 35 degrees) -- a forearm sent
  straight down broke the wrist square, one sent along a hood's line rose to the eyes. The figure's own hands, made
  for a few metres off, are mittens up close: not for first person. A stretched ball's axes are square and
  right-handed: a left-handed set turned the back of a flat bar's glove inside out, dark, and axes taken from the
  knuckles' row fell flat where the wrist lies along the bar (a drop's), a rod for a hand's back (2026-12-15; a test
  checks every triangle faces out).
- A model seen up close is built with its mesh kept for it: the drop bar was thinned to 4 % (`build_bike.py` `KEEP`)
  and was all holes before the eyes; 30 % is whole. So a bike carries its bars twice: `bars` at 4 % for every
  rider near, `barsNear` at 30 % for the eyes alone (`real()` drops it from the riders' copies). A bike rebuilt
  goes through the first person's wide lens too.
- The bike stands upright on the riders' middle (the maintainer, 2026-12-19: a rider sat to the right of the saddle's
  middle). Its source leans 0.84 degrees to its left, its saddle 1.5 cm off: `build_bike.py` turns it upright by its
  frame's middle across, slice by slice up its height, and puts the saddle's top on the middle. What goes round is
  not turned with it (`ROUND`: the wheels, the cranks), only put on the middle: they stood upright in the source, and
  turned with the frame they ran buckled, 9 mm from side to side, a mountain bike's 19 (the maintainer, 2026-12-24;
  a test measures every bike's wheels). A rebuilt bike is followed by the figures rebuilt on it (`build_rider.py`):
  they take their hands from its bars.
- What turns on a bike turns on its own axle, and nothing that stands still goes through a tyre (the maintainer,
  2026-12-30, issue #803: "the cassette wobbles as the wheels turn"; the whole bike to be gone over, in every graphics
  preset). In the source the cassette stands 6.7 mm ahead of its wheel's axle, the cranks' whole box has its middle
  2.8 mm off the chainring's, and the tyres and rims are thin shells one sees between once thinned: `build_bike.py`
  puts the cassette, the nut and the chain beside it back on the axle, turns the cranks about the ring, and draws the
  tyres, rims and discs anew as closed bodies (`turned`). A wider tyre gets its room: the stays and the fork's blades
  bent out beside it (`finer` first: a stay of two points a side does not bend), disc brakes for the rim's.
  `desktop/test/bikes.test.js` measures it for every kind. After a rebuild look at each kind from both sides, from the
  front, and close at the hub, the cranks and the fork's crown.
- The page's own figure -- the web's, the lower presets', everybody's past 90 m -- keeps the same rules
  (`makeRider` in `js/riders.js`, `tests/e2e/test_virtual_ride_bike.py`): a flaw found on a model is looked for on it
  too, and the other way round. How far round the wheels are is one rule for both, `wheelTurn`: by the metres ridden,
  which `poseRider` is given last; only a picture, where nobody rides, turns them by the pedals.
- A rider's figure pedals as a rider does (the maintainer, 2026-12-13; `scripts/virtual_ride/build_rider.py`): the
  seat still on the saddle -- the pelvis holds the body's points round the hips, `steady_hips`, and the build prints
  how far they stray over a turn (`SEAT strays`, centimetres: 0.4 for the man, 0.6 for the woman) -- and each leg in one plane, the knee never thrown out
  (`KNEE_OUT`). Knees set wide made the figure wag its behind: look at a rebuilt figure from straight behind and
  straight in front at several moments of the turn, the man's and the woman's, before keeping it.
- Its back is rounded a little, the small of it too (the maintainer, 2026-12-30, issue #803: "slightly hollow in the
  small of the back, and it should round a little, as if hunched"). The figure stands with a hollow there, and leant by
  the pelvis alone it kept it. `HUNCH` bends the spine's bones, `round_back` sets the pelvis back by as much, so the line
  from the hips to the shoulders leans as each seat was agreed, and the head is held as before; the build prints that
  lean (`TORSO up`): 26 degrees over the level for the man on a road bike, 23 for the woman. `smooth_belly` takes the
  teeth out of the fold in front. A test measures the back's line of every figure. The page's own figure, on the web and
  on low, has its trunk's tube bent by `BACK_ROUND_M` (`js/riders.js`). In the app a race's number is a sheet of the
  figure's own, laid on the back as it bends, under the team's name (`number_on`; the app shows it in a race): a flat
  plate stood 5 to 10 cm off the back or sank in it by its corners. A woman's hair is hung where the neck and the back
  leave it room (`ponytail`): placed by the head alone it went through the neck and stood out on her chest.
- Its shorts run across the cleft between its buttocks, as cycling shorts do (the maintainer, 2026-12-19: the halves
  stood too far apart): standing, before the seat, `bridge_cleft` draws the back's points between each height's two
  buttock tops out to the line between them (`CLEFT_*`; the build prints how many and how far), from 20 cm under the
  hip joints -- lower, it drew the inner thighs into a notch by the saddle -- up to the shorts' waist. As built, the
  cleft's points lie up to 5 cm deep and 7-9 cm behind the hip joints, the crotch's 0.3-3 cm behind them and 8-9 cm
  deep: the crotch, nearer than 5 cm behind the joints, is left as it is -- drawn out, it folded faces inside out over
  the saddle (review) --, and so is a point deeper than 6 cm, the move fading to none over its last centimetre: a
  point skipped beside one moved all the way creased the cleft's bottom (review). Seated, the man's cleft still
  shows a little, folded by the skin's blend as one leg rises and one falls. Tried and dropped: bridging it again seated
  and taking each point's way back through its bones (the waistband went jagged), the cleft given to the pelvis (the
  shorts tore at the side), both thighs' weights evened across it (no change).
- Between the legs its shorts are closed by a strip (`close_seat`; the maintainer, 2026-12-24: "a black hole" there,
  most of all in a white kit): the figure stands with a gap between its legs, and seated it opened over the saddle,
  5-8 cm deep. The strip hangs on the bones its edges' skin hangs on, and the skin under it as the strip does: hung on
  the skin's own bones it went under the skin as the legs moved, a stiff one held by the pelvis showed as a patch.
  Look at a rebuilt figure from behind over the saddle, close, in the white kit, at four moments of the turn: a test
  does, for every figure -- no place there deeper than 1 cm behind what stands to both sides of it.
- A kit's picture in the setup page's list is the model on its bike, as the turning figure over the list (the
  maintainer, 2026-12-19: the pictures were the page's figures). The page draws it (`js/kits.js` `kitThumb`) and gives
  back what it drew through `dropKitRider`, which the app wraps to give back the model's own pictures alone: its
  shapes are every rider's, and given back with each picture they were loaded anew for the turning figure. The pictures
  show the bike and seat the turning figure has (`framePictures`), once that bike and both its figures are here, the
  view brought as much nearer as the man's model sits lower than the page's figure, measured: 0.82 of it on a time trial
  bike, as high upright on a mountain bike -- one ratio for every bike cut the upright heads (review). Pictures on
  another bike, or the page's figures drawn before the models came, are drawn again, in the menu alone: a list left
  open in a ride is drawn at the menu's first frame.
- A figure's hands are the first person's gloves (`hands.js`), closed round its bike's own bar where its seat holds it
  and riding on the hand's bone; the figure's own open hands are taken away (the maintainer, 2026-12-15: fingers spread
  beside the bar). Where a hand holds is one rule for both views (`riders.js` `holdOn`, `onBar`, which `build_rider.py`
  runs through node): a flat bar's grip and a time trial's tip as the bike marks them, a drop `DROP_HOLD_M` before its
  end -- nearer, the hands held the bar's very ends (the maintainer, 2026-12-15) --, then onto the bar's axis as the
  bar's surface shows it -- a straight tube's mesh has corners at its ends only, and a time trial's tip mark sits on
  its extension's turned-up end. First person keeps a time trial's own frame (`GRIPS.aero.fixed`): turned up the
  bend, its forearm went under the pad. The build fails if the bar does not run through either fist. A figure fits
  one bar: two kinds of bike share one only where their bars are the same (a test holds it), as a mountain bike's and
  a hybrid's are not. `desktop/page/models/figures.json` notes, for each figure, the bike, its bars' box and where its
  fist closed, and the tests hold them against the bikes and the rule: a change to either asks the figures rebuilt.
  Look at a rebuilt figure in the app, close up:
  Blender's own glTF import moves a part that rides on a bone -- the gloves stood 10 cm off the bar there and on it in
  the app.
- A look or a behaviour the maintainer describes is written here and in the spec with the code that makes it, in the
  same pull request: a rule kept in the js alone is lost at the next rework.
- A plant kind of the web's `GROWS` (`js/roadside.js`: pine, olive, vine ...) is the web's shape on low and a baked
  picture on medium and high (a rock a broken boulder). A new kind takes an entry in `TREES` of
  `scripts/virtual_ride/bake_trees.py` -- its Poly Haven models pinned by SHA-256, the web shape's height and width, its
  leaves toned to the kind's colour --, one in `GROWN` of `desktop/page/trees.js` with the reach the script prints, and
  its line in `desktop/CREDITS.txt`; `desktop/test/trees.test.js` fails for a kind without one, and
  `tests/test_virtual_ride_trees.py` holds the pictures' leaf colour and where their trunks stand. A bare trunk is drawn
  whole (`cuts: 1`, three squares crossing at it): cut into slabs as a thick crown is, a pine or a palm showed two to
  four trunks, some black inside. A leaning tree names its trunk's place (`trunk`), or it stands off its spot: an old
  broadleaf's stood in the lane. A tree's own colour tints its leaves alone (`LEAF`), its bark keeps its brown or grey.
  Near and far agree in light too (`PLANTED_LIGHT`): photograph the same trees as picture and as shape, by day and at
  dusk.

## Traps

- An app already released runs the page it was built with. An action whose side effect a person must agree to -- a
  ride's cancel that deletes its event -- is asked on the site: 428 naming what goes, until the request says yes
  (`?delete_event=true`); the page puts the question. An older app then shows the question as a refusal and does
  nothing unasked (2026-12-22).
- The presence and group schemas (`trainer/protocol.py` `SCHEMAS`: `GroupOut`, `PresenceOut`, `OnlineOut` and the
  rest) are the protocol the app and the site ride on, pinned by a hash (`tests/test_virtual_ride_protocol.py`): a
  field added to one moves `protocol.CURRENT` and `js/protocol.js` with it. Before adding a field there, ask whether
  the page needs it at all -- one only an API client would read belongs in an answer of its own, or comes from what
  the API already gives (2026-12-22: a room flag nobody read went again). A value added to one of their enums moves it
  too -- a group's kind, a workout together (specs/723-group-workouts): an app released before it would take the new
  kind for a race, so the calls that list groups and open one by its link name the page's version (`?protocol=`) and
  leave it out for an older one; and an app released at the merge, newer than its site till the night's deploy, offers
  the new kind only once `/me` names it in `APP_FEATURES` (`workout_together`), saying so till then. Two enums of one class name (`Kind`) are one schema in the API's description, the
  other's values standing for both and the pin blind to a value added: a schema's enum gets a name of its own
  (`GroupKind`).
- A street lamp's pool of light is worked out in the land's and the roads' shaders (`desktop/page/lamplight.js`),
  never laid as a mesh over the ground: such a mesh went under every kerb and bank between its points, in steps and
  triangles (the maintainer, 2026-12-19). And what is drawn as flat squares -- a baked tree on high -- shows its squares
  under a real light, the lamps' or the headlight's beam: it takes the pools' light on its colour instead. A bush or a
  vine, low enough to stand in the beam, keeps the headlight's (`beam`): one at the road's edge stood black on lit ground.
- The scene's depth is kept reversed, in floating point, where the browser has `EXT_clip_control`, and logarithmic where it
  has not (`js/render.js`; 2027-01-02): a logarithmic depth is written by each pixel's shader, and the card then draws whole
  all that something nearer hides -- up to three times a frame's work where the land lies behind itself. So no shader writes
  `gl_FragDepth`; a target the scene is drawn into takes a `depthTexture` of `FloatType`; a projected point's z runs from 1
  at the eye to 0 far off, so whether it is behind is asked of the view's z; and a frustum made of the camera's matrices is
  told `camera.reversedDepth`. A `polygonOffset` does nothing under the logarithmic depth and acts under this one: by a
  sheet's slope to the eye, so that Sokol's run-off showed through the kerb before it -- sheets lie centimetres apart
  instead, which both depths tell far off. three's shadows leave out only what lies past one end of their box, the near
  one now: `post.js` mends its shader, or a low sun blackens the land far behind. What a frame costs the card, `EXT_disjoint_timer_query_webgl2` says in the app: hide one thing
  after another and time the same frame.
- The sun's shadows follow the sun a little every frame (`shadows.js` `between`; the maintainer, 2026-12-18): the sky
  sets the sun every two seconds, and the light goes from its last setting to the newest over the time between them,
  one step behind. Set in steps, every shadow jumped each time; held for a degree and let go, a setting sun's shadows
  stood while it set. The picture's grid is counted from near the rider (`shadowMiddle`'s anchor, moved every few
  seconds onto the grid as drawn, so no edge moves): from the world's origin, 20 km off, a turn of a thousandth of a
  degree moved every edge. A turn of more than two degrees -- a moment picked anew, another place -- is taken at once.
- A thing a rider can see round, from a turn below or from far off past a bend, is a body closed all round: the snow
  banks were a strip, its face to the road alone, and hollow seen from anywhere else (the maintainer, 2026-12-18;
  `snowbanks.js` `closedRun`, a test counts every edge twice). On Cosmostation the strip had 3190 open edges.
- An upright sheet lit by the sky, its normals turned up (a barrier's beam, `litFromAbove`), shades itself in teeth while
  the sun stands near its line: the shadows' `normalBias` moves it along itself, not off itself. It casts its shadow from a
  little behind it (`rails.js`, a `customDepthMaterial` with a polygon offset; review, 2027-01-01).
- A far ridge's shade (`farsun.js`, medium and high) takes the sun's light -- the first directional light: the first
  casting a shadow on high, the first put into the scene on medium -- in every lit material, through an
  `onBeforeCompile` it adds to each (its program's key kept apart from the same material's without it) and a sweep that
  hooks a material added later -- in `appHooks.placed`, after every module's frame hook, so what a module adds on a new
  world's first frame is hooked before it is first drawn; one added in a later `placed` hook waits up to half a second.
  A field begun is begun again only for a sun that jumped a degree (`FAR_SUN.jump`): at the sun's own step a slow
  computer never finished one. A field shown for a sun since jumped shades nothing till the new one fades in from none:
  a sunset's shade lay over the valley at noon when a group ride took the site's clock. A new directional light put before the sun would be shaded in its stead; a new kind of
  lit material (not Lambert, Phong, Standard or Toon) is not hooked, and a shader of its own that draws the sun --
  the water's glint (`water.js`, `streams.js`) -- reads the field itself (`FAR_SUN_UNIFORMS`, `FIELD_GLSL`).
- A thing laid beside the road lies on the ground as drawn -- the land, or the fills of its banks and cuttings
  (`rocks.js` `drawnGround`) --, never on `terrainH` or the road's height: past a shoulder an embankment's fill falls
  away, and the snow banks' outer foot, kept at the road's foot, hung off the shoulder (the maintainer, 2026-12-19;
  `bankProfile`). A bank lower than 30 cm is none (`bankRuns`): it lay on the shoulder as a white sheet. White sheets on
  a shoulder can also be the shelf under it showing through (js/world.js `SHELF_UNDER_M`): look at what a ray from
  above meets first before blaming the banks.
- A drift on a slope (`rocks.js`) lies low enough for its whole rim to be under the land (`rimDrop`, a point a metre of it):
  laid along the slope at its middle, on land that bends its rim stood off the slope -- up to 9 m on the Cosmostation's
  descent -- and the dome, drawn from outside alone, was seen through from under it (review, 2026-12-18). A spot that
  bends so that it would sink past most of its height gets no drift.
- Electron's own `fs` takes an `app.asar` for a folder: what moves, copies or deletes a whole app goes through
  `original-fs` (`lib/updates.js`).
- The page, its files and the keys it keeps in the browser are named for the ride, `virtual-ride`, no place's (the
  maintainer, 2026-12-15): it was `alatau` until then. What a member kept under `alatau:` -- settings, devices,
  records, a ride to resume -- moves to `virtual-ride:` once (`js/helpers.js`); `main.js` reads Guest's settings
  under the new key. A key renamed without such a move loses every rider's settings.
- three.js is a module (`js/boot.js`); the page's scripts are `defer`red after it. An addon's `from 'three'` is rewritten
  to the vendored path (no import map), so it shares the page's three.js.
- Only a light glows on high (the maintainer, 2026-12-14: white blots where the lamps and the headlight lit the road's
  lines, half the sky blown at sunset): the frame is drawn to eight bits, where a lit white line and a lamp are the
  same white, so a light says so itself in the frame's alpha, and the bloom (`post.js`, `glow.js` `GLOW_PASS`) reads
  that and nothing else: an opaque light marks itself with `asLight` (a lamp's head, a headlight), one added to what
  lies behind it with `asAddedLight` (the moon, a flame). A new light that should glow is marked so; a bloom that
  reads brightness again brings the blots back.
- A surface the web draws in one colour gets its grain from a photo's brightness alone, over the web's colour
  (`surfaces.js` `withDetail`: the shoulders' gravel and paving stones, FR-DSK-075) -- a photo's own colours would
  part it from the route's palette and a kids' biome's -- laid by the ground's metres where a mesh has no texture
  coordinates (the roads going on); no relief on a long flat strip: a pebble's shimmered at a low sun.
- `r128`'s look: colour management off, linear output, lights times `LEGACY_LIGHT`; `farHaze` uses `vFogDepth`. A
  glTF's colours are linear light: shown as the page's are only after `pow(1 / 2.2)` (`props.js` shown), and its
  pictures need `NoColorSpace`.
- A mesh with a colour of its own at every point takes it in three.js's `color_fragment`: what the app's part of a shader
  paints over it goes after that chunk, not after `map_fragment`. Every side road lost its white lines in the app once
  the web gave the roads such colours for the unpaved ones (review, 2026-12-27).
- A part of the page's own that starts after the page's scripts: a test waits for `window.appReady`, not for the menu.
- A text the page asks for with `t('...')` must be written literally: `t(cond ? 'a' : 'b')` fails the test that every
  text is used; write `cond ? t('a') : t('b')`.
- What rides on a bike or follows the camera (a lamp, a beam) is placed in `appHooks.placed`, after the riders are
  moved; in `appHooks.frame` it stands where they were a frame before, a step behind at speed.
- The sign-in comes back two ways (the maintainer, 2027-01-02): by the loopback address, and in Safari on a Mac by the
  app's own (`lib/signin.js` `APP_SCHEME`, `package.json` `mac.protocols`, the site's `trainer/app_tokens.py`), which a
  built app alone has. Told to warn before a website over HTTP, Safari put "This Connection Is Not Secure" in the
  loopback address's place, and the member stayed a Guest; it had been checked in Chrome alone. What goes through the
  member's browser is tried in Safari, Firefox and Edge as well. Playwright's WebKit is not Safari and shows none of
  this: the real one is driven by `safaridriver` on a macOS runner, from a temporary branch.
- The app's files carry no space (`VirtualRide.app`, `VirtualRide.exe`: `build.productName`); its name stays
  "Virtual Ride" (`app.setName`), which names its user data folder and its keychain item. `CFBundleName` is left
  alone: Electron finds its helper apps by it.
- Of two merges one after the other only the later is released (`desktop-release.yml` cancels the earlier run); a
  word a person reads in release notes is one line per paragraph -- GitHub breaks a release's text at every newline.
- The Mac files, those for Apple's chip too, are built on GitHub's Intel Mac (`macos-15-intel`): Macs with Apple's chip
  ran short on 2027-01-02, and a job left without a machine ends after 15 minutes.
- The release's notes name a system's buttons as that system does, version by version: macOS's Russian for Open Anyway
  is another before macOS 15, and macOS has no Kazakh, so the Kazakh notes give its Russian and English (2027-01-02:
  they named buttons no Mac has). Apple's guide mh40616 has a page for each version and language; a Mac's own words
  stand in `CoreServicesUIAgent.app`'s `.loctable` files.
- Only the ten newest releases of the app stay, and the ten newest builds of each system: each release deletes the older
  ones (`keep-ten-builds`; issue #835). A release whose tag does not begin with `desktop-v` is never deleted: one that
  must stay, as the packs' do, is named otherwise, and made with `--latest=false`: the app's button of the download
  page opens the latest. A clean-up that ends red has harmed nothing: the release is out, and the next one deletes the
  rest. Never "Re-run all jobs" there: it releases the same app again under the next number.
- A Bluetooth device needs the app's own chooser (`select-bluetooth-device`); Linux needs Chromium's experimental switch.
- The app has no `navigator.bluetooth.getDevices()`: the page's "Connect automatically" works there through the
  app's own search (`Sensors.appSearch` -> `desktop.searchDevices` -> `main.js` answers `select-bluetooth-device`
  unseen, `lib/devices.js` `foundQuietly`), started with a gesture the app gives. No Bluetooth hardware is in
  reach of the tests, but Chromium's own stand-in adapter is (`BluetoothEmulation`, told by the browser's DevTools
  session): `smoke/start.test.js`, "a strap lost in the menu", goes the whole way with it, from the search to the
  asking for its readings (it sends none). Enable it before the page loads, and go no further where that fails: the
  computer's radio would be asked.
- A browser gives each frame one channel to its Bluetooth and, on a Mac, ends it for good when a device it was asked to
  connect has been silent for three minutes (issue #839: after ten minutes in the menu no sensor came back, and the
  button that searches did nothing). So each device is asked for in an empty hidden frame of its own (`js/bluetooth.js`
  `askFor`, `leave`), made before the press that needs it, and no wait for a device goes without an end (`TRY_MS`). A
  frame loading is no page loading: what the app does as a page goes hangs on its main frame's navigation.
- The app finds a route's meshes by their names (`land`, `glass`, `rails`, `bridge`, ...) and patches their materials. A
  new map's mesh of such a name is caught by a patch meant for another thing, and a kids' map draws half its figures with
  one material: the ribs of a tunnel, `glass` by name, got the light of a building's windows, the program did not compile,
  and the palms, gulls and lighthouse of the whole route were gone, only their shadows there (#814, 2027-01-02; nothing
  fails, the console alone tells). After a rebase over others' work in shared code a new route is looked at in the app on
  High once more, from its start to its finish.
- Land the sun only skims shades itself in teeth on High: its shadow is cast from a little behind it, by a
  `customDepthMaterial` with `polygonOffset` (`desktop/page/monsters.js`), the more the softer a shadow's edge.
- Ubuntu 24.04's AppArmor stops Electron's sandbox: the launcher offers a profile; CI lifts the restriction.
- "Save to a file" in a ride's results (the maintainer, 2026-12-14) is the page's own: a FIT activity built from the
  ride's track, message for message the site's (`js/strava.js` rideFit, `trainer/fit.py`: a change to one goes to the
  other, and a test holds them together), and handed over as a download. The app sets no `will-download` handler, so
  the system's own "save as" window opens; a smoke test that presses it sets the save path first, or it waits on that
  window for ever.
- In a working tree the app draws with `desktop/packs/build/` only until it has fetched the published packs into
  user data, a few seconds into a ride: a model built locally and not yet published is gone from then on. To look
  at a local build, start the app with `VIRTUAL_RIDE_PACKS` pointing at an address that answers nothing.
- Offline is also a site that answers but cannot serve: a 5xx or a 429 to a read the app keeps a copy of gives the
  copy (`lib/site.js` copyOf, issue #730) -- a deploy answers 502 for a minute, and the app opened then took its member
  for none. The web page keeps its own unsent rides in the browser (`js/records.js` Unsent); the app's stay files
  (`lib/rides.js`), and `Records.sendWaiting` leaves them to it.
