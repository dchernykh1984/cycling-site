---
name: virtual-ride-sounds
description: The virtual ride's sounds - the one volume, a route's zones with their beds and calls, the desktop app's night and things, where free sounds can be had and how to fetch them politely, how each file is made, credited and checked. Read before adding a route (it comes with its sounds), an animal or a thing that sounds, or changing a sound.
---

# The virtual ride's sounds

The maintainer asked for it on 2026-12-19 (tmp/tasks.txt task 25): every biome and every real route heard, the
things that sound in nature heard where they stand, real stereo layered, one zone fading into the next as the rider
rides from one into the other. **A route is added with its sounds** -- a biome without a zone fails
`tests/test_virtual_ride_sounds.py`.

## What plays where

- **One volume** (`settings.musicVol`, 0 for a new member, the web's and the app's alike): the menu's music in the
  menu, twice quieter than the volume says (`MENU_MUSIC_GAIN`; the maintainer, 2026-12-25), the world's sounds
  through a ride as loud as it says, no music in a ride. On a computer the one slider keeps to the bottom right
  (the maintainer, 2026-12-25: a control that jumps from corner to corner has to be looked for anew): beside Start in the
  menu, among a ride's controls (2026-12-24); it moves into the pause while that is open. A phone has it in the menu's
  top corner, and in a ride on the pause alone.
  Nothing is made for a volume of 0, not even an `AudioContext`: the maintainer hates pages that sound unasked. A
  volume kept from before sounds from the first touch on the web, a browser letting no page sound sooner; the app
  plays the menu's music from its start, and as an account's settings arrive (#823, `desktop/page/app.js`).
- **The table** is `trainer/static/trainer/virtual-ride/audio/zones.js`, apart from the drawing: a sound changes there
  and in its file, a map's look elsewhere. It is JSON inside `const SOUND_TABLE = ...;` (the Python tests read it):
  - `sounds`: a name's file and gain; `pack: true` for the desktop app's alone; `fly: true` for a call that crosses.
    **A sound of a movement drawn is one beat, played by the movement** -- never a loop of a rhythm of its own. A
    dragon's wings looped at their own pace beat out of step with the wings drawn (the maintainer, 2026-12-19), and a
    windmill's loop turned at one pace where each windmill turns at its own. So a wing's downstroke (`flap`, with its
    upstroke's share `up`) and a sail's sweep (`sail`, `creak` once a turn) are each a short file, and
    `desktop/page/sounds.js` plays one as the drawing makes it: `wingBeat` turns a wing's height frame by frame into
    beats timed for the whoosh to be loudest mid-way through each stroke, where the wing is quickest (a model's wing
    tip that beats most through its clip, `dragons.js wingTip`; a figure's left wing; a still model's cut wings),
    `sailBeat` a windmill's sails' turn into their sweeps past the bottom. Each beat's file carries its `peak` (seconds
    to its loudest, measured): it is started that much early, at its pace -- told at the turn, a slow figure's whoosh
    came a quarter of a second early and a butterfly's at the bottom --, and as much earlier again as the sound's way
    out is late (`AudioContext.outputLatency`: a Bluetooth headset's tenth or quarter of a second), as far as the
    stroke allows. A stroke is judged by the wing's whole swing: a hitch on the way is none, the stroke after it heard. A dragon is heard as the big thing it is
    (the maintainer, 2026-12-19: "a little more than an eagle"): its wings and roar from 300 m, whole within
    30 m, a heavy flap with a thud of air under it, and one larger than its kind further and lower (`soundBySize`: the
    volcano's giants from the road); its fire at its gain eight times as far as itself, heard within three times its
    range -- softer toward that edge, on the volcano's side of the loop: within eight it reached the whole loop --
    and lowered by its size half as much (`fireHow`, `fireRef`, `fireRange`, `soundBySize`'s `fireRate`): the leader's,
    0.7 to 1.7 km from the road, was not heard. The two loudest beating things are heard at a time, each coming in and going
    out over two seconds as it gains or loses its place -- cut at once, a flock's wings came and went in jumps. Things
    are placed round the head (HRTF): by left and right alone, a dragon passing over jumped from ear to ear.
    Whatever new moves and sounds -- hooves, a pump, a paddle -- is heard the same way, from what is drawn.
  - `zones`: `day` and `night` beds `[[sound, gain], ...]`, `spots` (calls) by day and by night, `every` [s, s].
    A zone's day is the web's own files -- the web has neither a sky clock nor the pack.
    `blend`: metres it fades into its neighbours over, for a tunnel's mouth, passed at once.
  - `biomes`: a kids' biome's zone by its English name as a slug (`Knights' Meadow` -> `knights-meadow`).
  - `through`: the zone of what a kids' road runs through -- rock, glass under the sea, a tube --, from mouth to mouth by
    the route's own `through`, over its biome's. A land's border just outside a mouth fades no further than that mouth:
    over its 150 m, the beach was still heard 110 m into the glass.
  - `land`: a real route's zone by its `scenery` -- a city's the town, a street's traffic recorded: a meadow's birds
    there were heard as a jungle (the maintainer, 2026-12-21) --; `built` the zone that rises with the road's
    buildings (a town's).
  - `animals` and `things`: what the desktop app hears where it stands (`desktop/page/sounds.js`).
  - `monsters`: what a kids' route's giant is heard to do, on the web too (issue #814): each moment of its round -- out of the
    water or the ground, its cry over the road, its weight coming down -- told ahead by its movement (`mnSaid`) and sounded
    as a call of the shared clock (`soundMoments`), its file's `peak` on the moment; `deep`, what it says out of sight.
    Whatever moves by the site's time and sounds is told so: never by watching, frame by frame, for it to happen.
  - `routes`: a route heard at a scale of its own -- Thumbelina's rider is a thumb tall: at `scale` 0.5 its zones'
    beds and calls (the web's too) and the app's things sound an octave lower and twice as slow, the things heard twice
    as far, and its own `animals` sound there alone (a butterfly's wings as something big's, a snail, a bumblebee).
    Its zones are its own too (`tiny-*`: insects close and loud). A file is never pre-lowered for it: lowered twice.
    A real route's own `zones` (issue 741, 2026-12-25), `[[metres from the start line, zone], ...]`, each to the next, say
    the whole of what it hears -- its scenery's land and the town by its buildings are not heard beside them --, and
    `"back": true` a road ridden out and back: the zones of the way there, from the last to the first on the way back.
    A stretch shorter than 300 m, a spring passed, is never heard whole: at its middle its share is its length to 300.
    A river 100 m off among trees is the wood's, one within 90 m the river's (the Cosmostation's, 2026-12-27); it stays a
    town through the city to the eco-post, its blocks too far from the road to be counted (the maintainer, 2026-12-21).
  - `events`: a ride's moments, a quiet synthesized sound each on the web too -- the countdown, the start, a lap and
    a lap record (the lap's own window, `js/segments.js`), a segment and its best, a checkpoint, the finish, a workout's step, a star, a
    device away and back, a snapshot, a calibration. A new moment: its `rideEvent` or `soundEvent('name')` and its line.
- **The engine** is `audio/sound.js` (Web Audio): a zone's beds looped with 3 s equal-power seams, faded into the next
  zone's over 150 m either side of where it begins; its calls panned left or right, a zone come back to waiting for its
  call anew (a road's fourteen villages would each greet the rider at its border); the app's things through panners,
  the ten loudest loops at a time (the nearest ten dropped a volcano's rumble for pools of lava beside the road). A
  thing grows louder all the way as the rider nears it, 3.9 dB as its distance halves (`SOUND_FALL`; the maintainer,
  2026-12-24): by the open air's own 6 dB what stands beside the road was heard over the rider's tyres (as loud, at
  30 km/h, as a river from its bank) only within some four of its `ref`s, all at once and not growing. A new thing's
  `ref` and `range`: heard over the tyres to some nine `ref`s, the range past that. `soundState()` tells a test what
  is heard. A thing's calls come by the clock all riders share (`soundTurn`: its `seed` and the site's time, no
  `Math.random`), each thing in its own time, so that riders in one place hear the same at the same moment, as they see
  the same animals (the maintainer, 2027-01-02); one under way as a rider comes near is heard from where it has got to.
  A zone's calls are each page's own dice.
- **A bed of two zones** is summed by power (`sqrt(sum share*gain^2)`): as loud at their border as inside either.
- **The app** adds a zone's night by the sky (`nightOf`), its things (animals, geysers bursting, dragons' fire, rivers
  along their ways, ponds, lava, fumaroles, windmills, the volcano) and the trees' rustle by the wind and the trees near.
- **The rider's own tyres** (the app's; `audio/zones.js` "tyres", `desktop/page/sounds.js tyreAt`; the maintainer,
  2026-12-21): each bike's rustle and a knobby tyre's buzz, loops made at 30 km/h and played as much faster as the
  speed is to it -- the road's grain and the knobs' beat come with it --, at a `gain` heard over a city's traffic
  (3.5; at 1.4 none was heard even at 50 km/h down Granfondo, the maintainer 2026-12-21; a mountain bike's files at
  0.7 of it), louder by 7 dB a speed doubled up to 60 km/h
  (no louder past it: the world's limiter would duck the rest), the buzz a further 6 dB down a speed halved below 30
  km/h; silent in a pause; stepped with the ride's sound (`Sound.steps`), so a hidden window's ticks move it too; a
  peaking filter for the bike, a lowpass for the ear. A bike added to `BIKE_TYPES` comes with its tyres (a test fails
  without). Listened to in a table of speeds before it went in: a swell once a wheel's turn chuffed like a locomotive;
  a mountain bike's knobs as a ringing slap each, its rows strong and weak by turns, hummed like a motor (the pattern
  a tone four times lower), and as puffs of noise at random crunched like snow; a mountain bike's buzz is an even
  pulse of the air its knobs squeeze out, slight under the rustle, with a little of the back wheel's tone (two wheels'
  tones beat: a locomotive again) -- and quiet when slow, or a motor's again; a gravel or city tyre's small knobs are
  a puff each, a little uneven, quieter still.
  A kids' stretch of plants keeps its `kind` (js/fairy.js): the app's volcano swaps a fire field's meshes for its own,
  and the sounds read the lava pools and fumaroles by the stretch's kind, never by a mesh's.

## Adding a route, an animal or a thing

1. Each biome gets the zone that sounds like it; a new zone only for a new kind of place. Its day beds and calls must
   be web files. A real route gets its own `zones` by its metres, from its research and its own data -- the houses
   within 100 m, a stream within 60 m, a lake, the metres to the sea: a stream the research had beside the road left it
   for its last 500 m, and a lake stood 100 m further on. What is heard there is what lives, flows and drives there in
   the season the route is drawn in: cicadas in September, not in April; a blackbird's or a chaffinch's song in spring
   and early summer alone; no bell but a church's by the road, no goats where no flock was seen.
2. A new animal that makes a sound in nature goes into `animals`; a silent one (a butterfly, a snail, a giraffe, a
   kangaroo, a gummy bear) is left out, and is silent. A sleeper is silent whatever it is. Its `every`, `range` and
   `ref` are set by a ride past it, 8 m off at 8 m/s: heard more often than not -- of a day's forty-odd cats one was heard
   in a whole ride, and the web, which has no things, had no cat's voice at all (the maintainer, issue #845). An animal
   its biome is about has its files among the web's: it is then heard where it walks on the site too (`soundAnimals`).
   Never among its zone's calls: the cats' were, and it was "just the background" meowing, no cat of those walking there
   (the maintainer, 2027-01-02; `test_no_animal_that_lives_in_a_kids_biome_is_called_by_its_zone`). A whole route's are set
   by a lap reckoned at 8 m/s, its calls counted by kind and biome: 4 a minute under the Sea of Monsters to 29 on its rocks.
3. A new thing that sounds (water, fire, a machine) goes into `things` and is read in `desktop/page/sounds.js`.
4. New files: a recipe in `scripts/virtual_ride/sounds.py`, then `python scripts/virtual_ride/sounds.py <cache>
   --only <names>`, `--publish` for pack files (uploads to the release `desktop-pack-sources`, pins
   `desktop/packs/sources.json`). Commit the files, `audio/CREDITS.txt` and `sources.json`.
5. Run `tests/test_virtual_ride_sounds.py`, `tests/e2e/test_virtual_ride_sounds.py` and `desktop/test/sounds.test.js`.

## Where free sounds can be had (what was learned on 2026-12-19 and 25)

- **Licences**: public domain, CC0, CC BY (credited); never SA, NC or ND (FR-DSK-041). Xeno-canto's are mostly
  BY-NC-SA: skip that category whole.
- **Freesound**: its robots.txt disallows `/search/` and ClaudeBot entirely; its API needs a member's key. Not used
  without the maintainer's own key.
- **OpenGameArt**: its robots.txt refuses Claude agents by name. **BigSoundBank** answers 403 to a script.
  **Internet Archive** timed out from here. **iNaturalist**'s API disallows everything but its docs in its robots.txt.
- **Wikimedia Commons** works through its API (`/w/api.php`, `list=categorymembers`; its search answered "too
  busy"): one request every 6 s with a plain client name (no one's personal data), or it answers 429; its media
  downloads (upload.wikimedia.org) answer 429 too while the API is walked -- fetch after. Read each file's
  `LicenseShortName` and refuse anything SA, NC or ND. The categories worth walking:
  - `Sounds of nature` (and its rivers, waterfalls, rainforest), `Audio files of animal sounds` (by genus inside),
    `Cat sounds`, `Sounds of fire`, `Sounds of wind`;
  - `PDsounds.org` (public domain ambiences: fields, beaches, night villages, rainforest);
  - `Yellowstone sound library` (public domain, the NPS's: long stereo geysers, mud pots, hot springs, birds, bears);
  - the British Library's African and other recordings (CC BY 4.0, credited "British Library").
  - Walk a category one level deep, by the animal's genus (`Audio files of Loxodonta`, `Audio files of Felis
    silvestris catus`): `Audio files of animal sounds` two levels deep is a thousand categories, hours at a request
    every 6 s. Cache every answer, so a walk stopped goes on where it was.
  - A WAV or FLAC original can be 80 MB, and upload.wikimedia.org refuses it to a script (429): fetch Commons's
    own MP3 of it, `.../wikipedia/commons/transcoded/<a>/<ab>/<File>/<File>.mp3` (`sounds.py` `commons()` does).
  - upload.wikimedia.org answers Python's own requests with 429 where curl's, with the same plain name, get the file:
    `sounds.py` fetches with curl, a few seconds apart, and waits two minutes after a 429 (some still come).
  - Europe's and Asia's birds: `Audio files of <Genus species>`, asked for one by one -- Mysid's (public domain) and
    Amada44's (CC BY) are the cleanest. A file with no author on its page: its page's text says whose ("own recording"
    is its uploader's), else it is not used.
  - `PDsounds.org` has water too: bubbles, a bathtub's splashes (slowed to .4, a giant's fall into the sea); `Foghorns`.
    Nothing there on 2027-01-02 of puffins, seals, sea lions or ibexes: a herd of goats, the rest silent.
  - Not found free on 2026-12-19: a camel (silent), a zebra (a donkey's bray, its nearest kin, a little higher), a
    mouse's squeak (a guinea pig's, higher; a mouse's own are mostly beyond hearing), a macaw (all BY-SA). On
    2026-12-25: a skylark (all BY-SA), a cow, a dog's bark, a train passing (noise alone), a cuckoo without a hiss.
- **The NPS sound gallery** (www.nps.gov/subjects/sound/gallery.htm): public domain, short clips (2-30 s) for calls; an
  avalanche, a rockslide, a bison and an alligator, slowed, are a giant. Glacier Bay's page
  (www.nps.gov/glba/learn/nature/soundclips.htm) has its hydrophone's: the sea from under, humpbacks, ships, seals.
- **Make what is noise**: wind, leaves, bamboo, fizz, cave drips, a wing's downstroke and a dragon's fire, a
  volcano's rumble, a windmill's sail and creak, ice cracking, chimes, a rider's tyres (Commons holds no tyre rolling;
  its bicycles are bells) -- but not a town: its made cars swelled as surf (2026-12-21), and a street's recording
  (Berlin's, CC0, a motorway's roar under it) is its bed --
  `scripts/virtual_ride/sound_synth.py`, seeded, the site's (CC0). A made swell keeps no pace and never falls near
  silence (`_gusts`): a wind swelling every 4.5 s from almost nothing was heard as surf on a mountain road (the
  maintainer, 2026-12-19), and the leaves' gusts, 17.8 dB deep at a steady pace, were surf by day again (2026-12-21;
  4.4 dB now) -- measure a bed's swings (dB) and how regular they are against `waves`.

## Making a file

- `sounds.py` recipes: `parts` [{`src`, `at`: seconds, `"loud"` (round its loudest moment) or `"steady"` /
  `"steady2"` (its most even stretches, no handling noise), `dur`, `gain` dB, `speed` (slower is lower: a dragon's
  roar is a grizzly's at 0.62), `drive` (rounded hard: a beat too low for small speakers is heard in the overtones
  that makes), `hp`/`lp` Hz, `place`, `pan`, `rise`/`fade`: seconds in and out}] or `synth`, which may be a part too: a
  recorded splash over a made thud.
- One format: MP3 at 44.1 kHz -- beds stereo at 96 kbit/s (30-40 s), calls and things mono at 64 kbit/s. Beds at
  -22 LUFS, calls at -18; the table's gains mix them. All the web's files are some 10 MB; a ride fetches its zones'.
  A tyre (`"kind": "tyre"`) is stereo and as loud as `sound_synth.tyre` made it -- a bike's rustle to its buzz, one
  bike to another --, its loop with a margin of itself on either side: the app loops between the margins, whatever the
  MP3 adds at its ends, with no seam. The table's `tyres` numbers the files are made with ("period", "margin", "at",
  "ear", a "body") are the app's too: change one and make the files again (`--only tyre-...,knobs-... --publish`).
- Real stereo where the recording is; a mono recording in a bed is laid twice, from two stretches, panned apart.
- **No one listened while choosing**: an agent cannot hear. Sounds were picked by description, by loudness tracks and
  by checks of level and stereo spread. Ask the maintainer to listen, and say so in the pull request.
- Credits: `sounds.py` writes `audio/CREDITS.txt` (each file and its sources; the page's credits line links it) and
  the sounds section of `desktop/CREDITS.txt` (every source: the app's Credits menu opens that file) -- a CC BY
  author named where a reader reads it.
- Checked by signal: a call is heard by what of it lies over some 200 Hz -- a phone and a laptop play next to nothing
  under that: nine tenths of a purr lay under 80 Hz, and a room's hum was louder than the meow in it (issue #845);
  a mono recording's two channels alike make no stereo (lay two stretches, or one turned round,
  panned apart); a crackle's sharp peaks are rounded rather than the whole made quieter; an MP3 is read back and
  made again quieter where its peaks would clip; a bed's level along its whole length -- its layers ending before it
  leave a hole at its end --, how far it swells and whether at a pace (waves laid over themselves 13 s on beat every
  12 s, 7 s on at none); a zone's beds summed at their gains, as loud as the others' (-27 to -21 LUFS), no call of it
  more than some 6 dB over them.

## Checks

- `tests/test_virtual_ride_sounds.py`: every biome has a zone, a real route's own zones in order from its start to its
  end, every sound its file and its credit, the pack pinned with
  licences it may ship, the day the web's own, the moments the code tells, the routes' scale, the sources' licences, the
  app's credits naming every source, a movement's sound played beat by beat and never looped.
- `tests/e2e/test_virtual_ride_sounds.py`: one volume and its place in the pause (shut by Resume or Quit), an old ride
  volume dropped, zones shared round a border and a shared bed as loud there, a town rising with its buildings, a real
  route's own zones by its metres and the same on its way back, a zone come back to waiting for its call, nothing
  made at volume 0, a ride heard and falling quiet, the countdown heard, a lap or segment record, a step's moments heard
  as one and a ride's own telling heard, a menu moment heard whole, a hidden page's zone, quiet results, Thumbelina's
  scale, a sound and a bed asked for again after a refusal, the ten things nearest the camera and their range's edge,
  a lost device heard from its own link's path, Bluetooth or ANT+.
- `desktop/test/sounds.test.js`: the night's share, the leaves', a river's nearest point, a kids' river's side on every
  lap, the scale (`scaled`), an animal's sound (`animalSource`), a stretch's sounding plants (`soundingChunk`), the pack
  asked for each ride (`packAsker`), the trees counted where they stand on high too (`treeCells`, `treesNear`), a real
  river's ways joined (`joinedWays`), a dragon's fire and a geyser's burst once each (`shotsDue`), a wing heard
  starting down once a stroke and mid-way down (`wingBeat`), a windmill's sails and creak at its own pace
  (`sailBeat`), the four nearest beating things (`beatsDue`), a wing's height drawn (`wingUp`), a tyre by its speed
  (`tyreAt`).
