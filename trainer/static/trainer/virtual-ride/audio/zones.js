'use strict';
/* What the virtual ride's world sounds like, and where (the maintainer, 2026-12-19, tmp/tasks.txt task 25) -- the
   sound's own table, apart from the drawing: a sound is changed here and in its file, a map's look elsewhere, and
   neither touches the other. audio/sound.js plays it; the desktop app's things (desktop/page/sounds.js) read "animals"
   and "things"; scripts/virtual_ride/sounds.py makes every file from its sources (credited in audio/CREDITS.txt).
   sounds: a name's file -- in audio/sounds/ for the web and the app alike, or ("pack") in the app's sounds pack alone
     (desktop/packs/sources.json) --, its gain, "fly": a call crossing from one side to the other as it sounds. A
     sound of a movement drawn -- a wing's beat, a sail's sweep -- is one beat, played as the movement drawn makes it
     (desktop/page/sounds.js), never a loop of a rhythm of its own: a dragon's loop of wings beat out of step with the
     wings drawn (the maintainer, 2026-12-19). Its "peak": seconds into its file to its loudest, measured -- started so
     long before the moment it marks (a wing mid-way down, a sail at the bottom).
   zones: what a stretch of a route hears -- "day" and "night" its beds, [[sound, gain], ...], looped, faded into the
     next zone's; "spots" its calls now and then, left or right, by day and by night, "every" [s, s] between them.
     A zone's night is the desktop app's alone (the web has no sky clock): where its night's beds cannot be had, the
     day's sound round the clock -- and where it names none, under the sea and in a rock. "blend": metres it fades into
     its neighbours over, either side, where not as a meadow does into the next: a tunnel's mouth is passed at once.
   biomes: a kids' map's biome's zone, by its name in English as its point's id is (knights-meadow): a route is added
     with its sounds -- a biome without a zone fails tests/test_virtual_ride_sounds.py.
   through: the zones of what a kids' road runs through, laid over its biome's from mouth to mouth by the route's own
     "through" (js/maps.js): its tunnels in the "rock", its tunnel of "glass" under the sea, the "tube" of it over the rift.
   land: a real map's zone by its scenery -- a city's a town's, its streets' traffic (the maintainer, 2026-12-21: a city
     route as a park heard jungle birds) --; "built" the zone that rises as the road's buildings do, a town's.
   routes: a route heard at a scale of its own (the maintainer, 2026-12-19: on Thumbelina's the rider is a thumb tall):
     its zones, animals and things "scale" times as high and as fast -- an octave lower at 0.5 --, its things heard
     as many times as far, and "animals" of its own that sound there alone -- a butterfly's wings as something big's,
     a snail, a bumblebee droning past as something heavy does; or "zones", a real route's own from its start line to
     its end, by what stands there -- [[metres where one begins, zone], ...], each to the next, no "land" and no
     "built" beside them --, "back" where its road is ridden out and back: the zones of the way there, heard on the way back from the last to
     the first (issue 741, 2026-12-25).
   animals: what a kids' map's animal says where it is (the desktop app's; on the site those alone whose every call
     is the page's file, the cats, the gulls, the whales), by its kind; one missing is silent, as a
     butterfly is: "loop" a sound all the while, "calls" now and then, "every" [s, s], "range" metres it is heard
     within, "ref" metres within which it is at its gain; "flap" a wing's downstroke as its wings drawn start down,
     "up" its upstroke's share of it as they start up (none without); a dragon's "fire" as it breathes it, heard
     at its gain within "fireRef" times the dragon's ref, heard within "fireRange" times its range, softer toward that
     edge, and lowered by its size half as much (desktop/page/sounds.js fireHow); a dolphin's "splash" as it falls back
     into the water, a whale's "blow" as its spout rises.
     An animal larger than its kind's middle size is heard further and lower, as the square root of how many times
     larger it is (audio/sound.js soundBySize): the volcano's giant dragons from the road.
   things: the same for what stands on a map and sounds: a river, a pond, a geyser and its "burst", a windmill -- its
     "sail" as each sail drawn sweeps past the bottom, its "creak" once a turn --, a lava pool, a fumarole, a volcano; "leaves" the trees' rustle, as loud as the wind and the trees round the camera.
   monsters: what a kids' route's monster is heard to do as it does it (audio/sound.js soundMoments), on the web too, each
     [sound, gain, how many times as fast]: "out" and "in" as it breaks the water or the ground, its "cry" on its way
     over the road, "lands" and a "step" as the land one's weight comes down -- within "range" metres, at its gain
     within "ref" --; "deep" what it says out of sight: the land one tunnelling, the sea one to a rider under the water.
   tyres: the rider's own, by the bike chosen (the desktop app's, desktop/page/sounds.js; the maintainer, 2026-12-21):
     each bike's "rustle" and, a knobby tyre's, its knobs' "buzz" -- loops "period" seconds long with "margin" of them
     again on either side, made at "at" km/h --, played as much faster or slower as the speed is to "at" (the road's
     grain and the knobs' beat come as much faster), as loud as that to the power "louder" times "gain" up to "top"
     km/h -- 3.5: at 1.4 a road bike's rustle was not heard over a city's traffic at 50 km/h (the maintainer,
     2026-12-21) --, the buzz falling faster below "at" ("slow": at 10 km/h it hummed like a motor); a mountain bike's
     sounds at 0.7 of their files, so loud they were at the new gain; a peaking filter for the
     bike's frame and wheels ("body": Hz, Q, dB), a lowpass for the ear above them ("ear", Hz). The files are made
     with these -- their loop's length and margins, the speed they roll at, their loudness through the filters --: a
     change to "period", "margin", "at", "ear" or a "body" makes them again (scripts/virtual_ride/sounds.py --only
     tyre-...,knobs-... --publish), or the app loops them wrong or at the wrong loudness.
   events: a ride's moments, each a quiet sound of its own on the web and in the app (the maintainer, 2026-12-19): a
     countdown's seconds and the start, a lap and a lap record, a segment and a best on it, a checkpoint, the finish, a
     workout's next step and its warning, a kids' map's star, a device away and back, a snapshot, a calibration. */
const SOUND_TABLE = {
  "sounds": {
    "birds-meadow": {"file": "birds-meadow.mp3", "gain": 1},
    "birds-forest": {"file": "birds-forest.mp3", "gain": 1},
    "grasshoppers": {"file": "grasshoppers.mp3", "gain": 1},
    "bees": {"file": "bees.mp3", "gain": 1},
    "wind": {"file": "wind.mp3", "gain": 1},
    "wind-cold": {"file": "wind-cold.mp3", "gain": 1},
    "wind-sand": {"file": "wind-sand.mp3", "gain": 1},
    "leaves": {"file": "leaves.mp3", "gain": 1},
    "creek": {"file": "creek.mp3", "gain": 1},
    "waves": {"file": "waves.mp3", "gain": 1},
    "marsh": {"file": "marsh.mp3", "gain": 1},
    "jungle": {"file": "jungle.mp3", "gain": 1},
    "savanna": {"file": "savanna.mp3", "gain": 1},
    "cicadas": {"file": "cicadas.mp3", "gain": 1},
    "australia": {"file": "australia.mp3", "gain": 1},
    "geysers": {"file": "geysers.mp3", "gain": 1},
    "hotspring": {"file": "hotspring.mp3", "gain": 1},
    "fire-crackle": {"file": "fire-crackle.mp3", "gain": 1},
    "rumble": {"file": "rumble.mp3", "gain": 1},
    "drips": {"file": "drips.mp3", "gain": 1},
    "chimes": {"file": "chimes.mp3", "gain": 1},
    "fizz": {"file": "fizz.mp3", "gain": 1},
    "knocks": {"file": "knocks.mp3", "gain": 1},
    "town": {"file": "town.mp3", "gain": 1},
    "robin": {"file": "robin.mp3", "gain": 1},
    "sparrow": {"file": "sparrow.mp3", "gain": 1},
    "thrush": {"file": "thrush.mp3", "gain": 1},
    "warbler": {"file": "warbler.mp3", "gain": 1},
    "bluebird": {"file": "bluebird.mp3", "gain": 1},
    "flicker": {"file": "flicker.mp3", "gain": 1},
    "nuthatch": {"file": "nuthatch.mp3", "gain": 1},
    "raven": {"file": "raven.mp3", "gain": 1, "fly": true},
    "nutcracker": {"file": "nutcracker.mp3", "gain": 1},
    "jay": {"file": "jay.mp3", "gain": 1},
    "grouse": {"file": "grouse.mp3", "gain": 1},
    "killdeer": {"file": "killdeer.mp3", "gain": 1, "fly": true},
    "blackbird": {"file": "blackbird.mp3", "gain": 1},
    "geese": {"file": "geese.mp3", "gain": 1, "fly": true},
    "crane": {"file": "crane.mp3", "gain": 1, "fly": true},
    "gull": {"file": "gull.mp3", "gain": 1, "fly": true},
    "eagle-far": {"file": "eagle-far.mp3", "gain": 1, "fly": true},
    "turaco": {"file": "turaco.mp3", "gain": 1},
    "chachalaca": {"file": "chachalaca.mp3", "gain": 1},
    "howler": {"file": "howler.mp3", "gain": 1},
    "goaway": {"file": "goaway.mp3", "gain": 1},
    "cisticola": {"file": "cisticola.mp3", "gain": 1},
    "kingfisher": {"file": "kingfisher.mp3", "gain": 1},
    "rooster": {"file": "rooster.mp3", "gain": 1},
    "sheep": {"file": "sheep.mp3", "gain": 1},
    "meow": {"file": "meow.mp3", "gain": 1},
    "purr": {"file": "purr.mp3", "gain": 1},
    "chirrup": {"file": "chirrup.mp3", "gain": 1},
    "pebbles": {"file": "pebbles.mp3", "gain": 1},
    "ice-crack": {"file": "ice-crack.mp3", "gain": 1},
    "kookaburra": {"file": "kookaburra.mp3", "gain": 1},
    "highway": {"file": "highway.mp3", "gain": 1},
    "shingle": {"file": "shingle.mp3", "gain": 1},
    "wood-birds": {"file": "wood-birds.mp3", "gain": 1},
    "village-birds": {"file": "village-birds.mp3", "gain": 1},
    "chaffinch": {"file": "chaffinch.mp3", "gain": 0.7},
    "corn-bunting": {"file": "corn-bunting.mp3", "gain": 0.6},
    "great-tit": {"file": "great-tit.mp3", "gain": 0.7},
    "eurasian-jay": {"file": "eurasian-jay.mp3", "gain": 0.6},
    "crow": {"file": "crow.mp3", "gain": 0.6},
    "magpie": {"file": "magpie.mp3", "gain": 0.5},
    "eurasian-blackbird": {"file": "eurasian-blackbird.mp3", "gain": 0.8},
    "church-bell": {"file": "church-bell.mp3", "gain": 0.45},
    "undersea": {"file": "undersea.mp3", "gain": 1},
    "whale": {"file": "whale.mp3", "gain": 1},
    "whale-moan": {"file": "whale-moan.mp3", "gain": 1},
    "bubbles": {"file": "bubbles.mp3", "gain": 1},
    "dolphin": {"file": "dolphin.mp3", "gain": 1},
    "goat": {"file": "goat.mp3", "gain": 1},
    "bat": {"file": "bat.mp3", "gain": 1},
    "foghorn": {"file": "foghorn.mp3", "gain": 1},
    "sea-rise": {"file": "sea-rise.mp3", "gain": 1, "peak": 0.9},
    "sea-fall": {"file": "sea-fall.mp3", "gain": 1},
    "sea-cry": {"file": "sea-cry.mp3", "gain": 1},
    "land-burst": {"file": "land-burst.mp3", "gain": 1},
    "land-roar": {"file": "land-roar.mp3", "gain": 1},
    "land-thud": {"file": "land-thud.mp3", "gain": 1},
    "land-dig": {"file": "land-dig.mp3", "gain": 1},
    "splash": {"file": "splash.mp3", "gain": 1},
    "blow": {"file": "blow.mp3", "gain": 1},
    "crickets": {"file": "crickets.mp3", "gain": 1, "pack": true},
    "frogs": {"file": "frogs.mp3", "gain": 1, "pack": true},
    "pond-night": {"file": "pond-night.mp3", "gain": 1, "pack": true},
    "owl": {"file": "owl.mp3", "gain": 1, "pack": true},
    "nightjar": {"file": "nightjar.mp3", "gain": 1, "pack": true},
    "scops-owl": {"file": "scops-owl.mp3", "gain": 1, "pack": true},
    "hyena": {"file": "hyena.mp3", "gain": 1, "pack": true},
    "coyote": {"file": "coyote.mp3", "gain": 1, "pack": true},
    "loon": {"file": "loon.mp3", "gain": 1, "pack": true},
    "river": {"file": "river.mp3", "gain": 1, "pack": true},
    "chocolate": {"file": "chocolate.mp3", "gain": 1, "pack": true},
    "pond": {"file": "pond.mp3", "gain": 1, "pack": true},
    "lemonade": {"file": "lemonade.mp3", "gain": 1, "pack": true},
    "geyser-pool": {"file": "geyser-pool.mp3", "gain": 1, "pack": true},
    "geyser-burst": {"file": "geyser-burst.mp3", "gain": 1, "pack": true},
    "sail": {"file": "sail.mp3", "gain": 1, "pack": true, "peak": 0.38},
    "creak": {"file": "creak.mp3", "gain": 0.6, "pack": true},
    "lava": {"file": "lava.mp3", "gain": 1, "pack": true},
    "fumarole": {"file": "fumarole.mp3", "gain": 1, "pack": true},
    "volcano": {"file": "volcano.mp3", "gain": 1, "pack": true},
    "flap": {"file": "flap.mp3", "gain": 1, "pack": true, "peak": 0.15},
    "fire": {"file": "fire.mp3", "gain": 1, "pack": true},
    "roar": {"file": "roar.mp3", "gain": 1, "pack": true},
    "baby-roar": {"file": "baby-roar.mp3", "gain": 1, "pack": true},
    "buzz": {"file": "buzz.mp3", "gain": 1, "pack": true},
    "song": {"file": "song.mp3", "gain": 1, "pack": true},
    "quack": {"file": "quack.mp3", "gain": 1, "pack": true},
    "croak": {"file": "croak.mp3", "gain": 1, "pack": true},
    "trumpet": {"file": "trumpet.mp3", "gain": 1, "pack": true},
    "zebra": {"file": "zebra.mp3", "gain": 1, "pack": true},
    "whinny": {"file": "whinny.mp3", "gain": 1, "pack": true},
    "growl": {"file": "growl.mp3", "gain": 1, "pack": true},
    "penguin": {"file": "penguin.mp3", "gain": 1, "pack": true},
    "parrot": {"file": "parrot.mp3", "gain": 1, "pack": true},
    "eagle": {"file": "eagle.mp3", "gain": 1, "pack": true},
    "swallow": {"file": "swallow.mp3", "gain": 1, "pack": true},
    "snuffle": {"file": "snuffle.mp3", "gain": 1, "pack": true},
    "squeak": {"file": "squeak.mp3", "gain": 1, "pack": true},
    "flap-light": {"file": "flap-light.mp3", "gain": 1, "pack": true, "peak": 0.03},
    "buzz-big": {"file": "buzz-big.mp3", "gain": 1, "pack": true},
    "squelch": {"file": "squelch.mp3", "gain": 1, "pack": true},
    "tyre-road": {"file": "tyre-road.mp3", "gain": 1, "pack": true},
    "tyre-aero": {"file": "tyre-aero.mp3", "gain": 1, "pack": true},
    "tyre-tt": {"file": "tyre-tt.mp3", "gain": 1, "pack": true},
    "tyre-gravel": {"file": "tyre-gravel.mp3", "gain": 1, "pack": true},
    "tyre-hybrid": {"file": "tyre-hybrid.mp3", "gain": 1, "pack": true},
    "tyre-mtb": {"file": "tyre-mtb.mp3", "gain": 0.7, "pack": true},
    "tyre-fs": {"file": "tyre-fs.mp3", "gain": 0.7, "pack": true},
    "knobs-gravel": {"file": "knobs-gravel.mp3", "gain": 1, "pack": true},
    "knobs-hybrid": {"file": "knobs-hybrid.mp3", "gain": 1, "pack": true},
    "knobs-mtb": {"file": "knobs-mtb.mp3", "gain": 0.7, "pack": true},
    "knobs-fs": {"file": "knobs-fs.mp3", "gain": 0.7, "pack": true},
    "beep": {"file": "moment-beep.mp3", "gain": 0.6},
    "go": {"file": "moment-go.mp3", "gain": 0.6},
    "lap": {"file": "moment-lap.mp3", "gain": 0.6},
    "record": {"file": "moment-record.mp3", "gain": 0.6},
    "checkpoint": {"file": "moment-checkpoint.mp3", "gain": 0.6},
    "finish": {"file": "moment-finish.mp3", "gain": 0.6},
    "step": {"file": "moment-step.mp3", "gain": 0.6},
    "soon": {"file": "moment-soon.mp3", "gain": 0.6},
    "star": {"file": "moment-star.mp3", "gain": 0.6},
    "lost": {"file": "moment-lost.mp3", "gain": 0.6},
    "back": {"file": "moment-back.mp3", "gain": 0.6},
    "done": {"file": "moment-done.mp3", "gain": 0.6},
    "warn": {"file": "moment-warn.mp3", "gain": 0.6},
    "shutter": {"file": "moment-shutter.mp3", "gain": 0.6}
  },
  "zones": {
    "meadow": {"day": [["birds-meadow", 1], ["grasshoppers", 0.45], ["wind", 0.3]], "night": [["crickets", 1], ["wind", 0.2]], "spots": {"every": [6, 16], "day": ["robin", "sparrow", "warbler", "bluebird"], "night": ["nightjar", "owl"]}},
    "flowers": {"day": [["birds-meadow", 0.8], ["bees", 0.7], ["grasshoppers", 0.35], ["wind", 0.25]], "night": [["crickets", 1]], "spots": {"every": [7, 18], "day": ["robin", "sparrow", "warbler"], "night": ["nightjar"]}},
    "orchard": {"day": [["birds-meadow", 0.9], ["bees", 0.6], ["leaves", 0.3]], "night": [["crickets", 1]], "spots": {"every": [6, 15], "day": ["robin", "thrush", "sparrow", "warbler", "flicker"], "night": ["owl"]}},
    "garden": {"day": [["birds-forest", 0.6], ["leaves", 0.35], ["wind", 0.2]], "night": [["crickets", 0.9]], "spots": {"every": [7, 18], "day": ["warbler", "thrush", "sparrow"], "night": ["owl"]}},
    "grove": {"day": [["birds-forest", 1], ["leaves", 0.45]], "night": [["crickets", 0.8]], "spots": {"every": [6, 16], "day": ["flicker", "nuthatch", "thrush", "robin"], "night": ["owl"]}},
    "forest-dark": {"day": [["wind", 0.5], ["leaves", 0.5], ["birds-forest", 0.25]], "night": [["crickets", 0.5], ["wind", 0.4]], "spots": {"every": [8, 20], "day": ["raven", "jay", "nutcracker"], "night": ["owl"]}},
    "stony": {"day": [["wind", 0.8]], "night": [["wind", 0.7], ["crickets", 0.25]], "spots": {"every": [10, 26], "day": ["pebbles", "raven"], "night": ["pebbles"]}},
    "fire": {"day": [["hotspring", 0.7], ["rumble", 0.5], ["fire-crackle", 0.4]], "night": [["hotspring", 0.7], ["rumble", 0.5], ["fire-crackle", 0.4]]},
    "lair": {"day": [["drips", 1], ["wind", 0.25]], "night": [["drips", 1], ["wind", 0.2]], "spots": {"every": [12, 30], "day": ["pebbles"], "night": ["pebbles"]}},
    "pond": {"day": [["marsh", 1], ["birds-meadow", 0.3]], "night": [["pond-night", 1], ["frogs", 0.6]], "spots": {"every": [8, 20], "day": ["blackbird", "geese", "crane"], "night": ["loon"]}},
    "village": {"day": [["birds-meadow", 0.7], ["leaves", 0.3]], "night": [["crickets", 1]], "spots": {"every": [7, 18], "day": ["rooster", "robin", "sparrow"], "night": ["owl"]}},
    "gingerbread": {"day": [["birds-meadow", 0.5], ["chimes", 0.35], ["fire-crackle", 0.25]], "night": [["crickets", 0.8], ["fire-crackle", 0.3]], "spots": {"every": [9, 22], "day": ["rooster", "robin"]}},
    "tiny": {"day": [["grasshoppers", 1.1], ["bees", 0.5], ["leaves", 0.35]], "night": [["crickets", 1.2]], "spots": {"every": [8, 20], "day": ["warbler", "sparrow"]}},
    "tiny-flowers": {"day": [["bees", 1], ["grasshoppers", 0.5], ["birds-meadow", 0.3], ["wind", 0.2]], "night": [["crickets", 1.1]], "spots": {"every": [8, 20], "day": ["robin", "warbler"]}},
    "tiny-forest": {"day": [["drips", 0.7], ["leaves", 0.35], ["birds-forest", 0.35]], "night": [["crickets", 0.7], ["drips", 0.5]], "spots": {"every": [8, 20], "day": ["nuthatch", "thrush"], "night": ["owl"]}},
    "tiny-pond": {"day": [["marsh", 0.7], ["drips", 0.3], ["birds-meadow", 0.2]], "night": [["pond-night", 1], ["frogs", 0.8]], "spots": {"every": [8, 20], "day": ["blackbird"], "night": ["loon"]}},
    "tiny-field": {"day": [["wind", 0.7], ["grasshoppers", 0.7], ["birds-meadow", 0.3]], "night": [["crickets", 1]], "spots": {"every": [8, 20], "day": ["killdeer", "sparrow"], "night": ["owl"]}},
    "tiny-grove": {"day": [["leaves", 0.5], ["birds-forest", 0.5], ["grasshoppers", 0.4]], "night": [["crickets", 0.9]], "spots": {"every": [7, 18], "day": ["flicker", "thrush"], "night": ["owl"]}},
    "savanna": {"day": [["savanna", 1], ["cicadas", 0.3], ["wind", 0.25]], "night": [["crickets", 1]], "spots": {"every": [6, 16], "day": ["goaway", "cisticola", "kingfisher"], "night": ["hyena", "scops-owl", "nightjar"]}},
    "jungle": {"day": [["jungle", 1], ["cicadas", 0.35]], "night": [["frogs", 0.7], ["crickets", 0.7]], "spots": {"every": [6, 15], "day": ["turaco", "chachalaca", "howler"]}},
    "desert": {"day": [["wind-sand", 1]], "night": [["wind-sand", 0.6], ["crickets", 0.3]]},
    "fields": {"day": [["birds-meadow", 0.8], ["bees", 0.5], ["wind", 0.35]], "night": [["crickets", 1]], "spots": {"every": [7, 18], "day": ["robin", "sparrow"], "night": ["owl"]}},
    "lavender": {"day": [["cicadas", 1], ["bees", 0.5], ["wind", 0.2]], "night": [["crickets", 1]]},
    "ice": {"day": [["wind-cold", 1]], "night": [["wind-cold", 1]], "spots": {"every": [10, 25], "day": ["ice-crack"], "night": ["ice-crack"]}},
    "taiga": {"day": [["wind", 0.45], ["leaves", 0.45], ["birds-forest", 0.5]], "night": [["wind", 0.4], ["crickets", 0.3]], "spots": {"every": [7, 18], "day": ["flicker", "raven", "nutcracker", "jay", "grouse"], "night": ["owl"]}},
    "bamboo": {"day": [["knocks", 1], ["birds-forest", 0.35]], "night": [["knocks", 0.7], ["crickets", 0.5]], "spots": {"every": [9, 22], "day": ["warbler"]}},
    "beach": {"day": [["waves", 1], ["wind", 0.25]], "night": [["waves", 0.9], ["crickets", 0.3]], "spots": {"every": [8, 20], "day": ["gull"]}},
    "australia": {"day": [["australia", 1]], "night": [["crickets", 1]], "spots": {"every": [12, 30], "day": ["kookaburra"], "night": ["nightjar"]}},
    "prairie": {"day": [["wind", 0.55], ["grasshoppers", 0.6], ["birds-meadow", 0.35]], "night": [["crickets", 1], ["wind", 0.3]], "spots": {"every": [8, 20], "day": ["killdeer", "eagle-far"], "night": ["coyote"]}},
    "steppe": {"day": [["wind", 0.6], ["grasshoppers", 0.5], ["birds-meadow", 0.35]], "night": [["crickets", 1], ["wind", 0.3]], "spots": {"every": [8, 20], "day": ["killdeer", "sheep", "eagle-far"], "night": ["nightjar"]}},
    "candy": {"day": [["birds-meadow", 0.55], ["chimes", 0.5], ["wind", 0.2]], "night": [["crickets", 0.6], ["chimes", 0.35]], "spots": {"every": [8, 20], "day": ["robin", "warbler"]}},
    "cloud": {"day": [["chimes", 0.7], ["wind", 0.35]], "night": [["chimes", 0.5], ["crickets", 0.4]]},
    "geysers": {"day": [["geysers", 1], ["birds-meadow", 0.2]], "night": [["geysers", 1], ["crickets", 0.4]]},
    "fizz": {"day": [["fizz", 1], ["chimes", 0.25]], "night": [["fizz", 0.9], ["crickets", 0.4]]},
    "icecream": {"day": [["wind-cold", 0.5], ["chimes", 0.45]], "night": [["wind-cold", 0.5], ["chimes", 0.3]], "spots": {"every": [14, 34], "day": ["ice-crack"], "night": ["ice-crack"]}},
    "park": {"day": [["birds-forest", 0.8], ["leaves", 0.35], ["town", 0.25]], "night": [["crickets", 0.8], ["town", 0.2]], "spots": {"every": [7, 18], "day": ["robin", "sparrow", "flicker"], "night": ["owl"]}},
    "town": {"day": [["town", 1]], "night": [["town", 0.7], ["crickets", 0.3]], "spots": {"every": [9, 22], "day": ["sparrow", "raven"]}},
    "mountain": {"day": [["wind", 0.55], ["birds-forest", 0.45], ["creek", 0.3]], "night": [["wind", 0.45], ["crickets", 0.3], ["creek", 0.3]], "spots": {"every": [8, 20], "day": ["raven", "nutcracker", "jay", "eagle-far"], "night": ["owl"]}},
    "highway": {"day": [["highway", 1]], "night": [["highway", 0.75]]},
    "highway-trees": {"day": [["highway", 0.8], ["leaves", 0.4]], "night": [["highway", 0.6], ["leaves", 0.3]], "spots": {"every": [14, 34], "day": ["magpie", "great-tit"]}},
    "cutting": {"day": [["highway", 1.25]], "night": [["highway", 0.95]]},
    "industrial": {"day": [["town", 0.65], ["wind", 0.4]], "night": [["town", 0.45], ["wind", 0.3], ["crickets", 0.35]], "spots": {"every": [14, 34], "day": ["crow", "sparrow", "magpie"]}},
    "industrial-road": {"day": [["highway", 0.6], ["wind", 0.4]], "night": [["highway", 0.45], ["crickets", 0.4]], "spots": {"every": [18, 42], "day": ["crow", "magpie"]}},
    "avenue": {"day": [["town", 0.8], ["leaves", 0.4]], "night": [["town", 0.55], ["crickets", 0.35]], "spots": {"every": [12, 30], "day": ["magpie", "great-tit", "crow"]}},
    "avenue-river": {"day": [["town", 0.7], ["creek", 0.55], ["leaves", 0.35]], "night": [["town", 0.5], ["creek", 0.5], ["crickets", 0.3]], "spots": {"every": [12, 30], "day": ["magpie", "great-tit"]}},
    "hamlet": {"day": [["village-birds", 0.5], ["leaves", 0.25], ["wind", 0.2]], "night": [["crickets", 0.9]], "spots": {"every": [12, 32], "day": ["rooster", "magpie", "crow"], "night": ["scops-owl"]}},
    "small-town": {"day": [["town", 0.5], ["village-birds", 0.35]], "night": [["town", 0.35], ["crickets", 0.5]], "spots": {"every": [14, 34], "day": ["crow", "magpie"]}},
    "belfry": {"day": [["village-birds", 0.5], ["leaves", 0.3], ["wind", 0.2]], "night": [["crickets", 0.9]], "spots": {"every": [25, 60], "day": ["church-bell"], "night": ["scops-owl"]}},
    "foothills": {"day": [["grasshoppers", 0.8], ["birds-meadow", 0.4], ["wind", 0.3]], "night": [["crickets", 1]], "spots": {"every": [10, 26], "day": ["corn-bunting", "magpie", "crow"], "night": ["scops-owl"]}},
    "plateau": {"day": [["wind", 0.6], ["grasshoppers", 0.6], ["birds-meadow", 0.3]], "night": [["crickets", 1], ["wind", 0.3]], "spots": {"every": [12, 30], "day": ["corn-bunting", "eagle-far", "raven"], "night": ["nightjar"]}},
    "streamside": {"day": [["creek", 0.6], ["wood-birds", 0.45], ["leaves", 0.2]], "night": [["creek", 0.55], ["crickets", 0.5]], "spots": {"every": [10, 26], "day": ["eurasian-blackbird", "great-tit"], "night": ["scops-owl"]}},
    "spring": {"day": [["creek", 0.6], ["wind", 0.35], ["grasshoppers", 0.25]], "night": [["creek", 0.55], ["crickets", 0.7]]},
    "scree": {"day": [["wind", 0.65], ["grasshoppers", 0.35]], "night": [["wind", 0.45], ["crickets", 0.4]], "spots": {"every": [14, 34], "day": ["pebbles", "raven", "eagle-far"], "night": ["pebbles"]}},
    "poplars": {"day": [["leaves", 0.9], ["wind", 0.4]], "night": [["leaves", 0.6], ["wind", 0.35], ["crickets", 0.3]]},
    "open-height": {"day": [["wind", 1]], "night": [["wind", 0.85]]},
    "wood": {"day": [["wood-birds", 0.65], ["leaves", 0.55]], "night": [["crickets", 0.7], ["leaves", 0.3]], "spots": {"every": [10, 26], "day": ["eurasian-blackbird", "great-tit"], "night": ["owl"]}},
    "wood-edge": {"day": [["wood-birds", 0.85], ["leaves", 0.25], ["wind", 0.2]], "night": [["crickets", 0.9]], "spots": {"every": [10, 26], "day": ["eurasian-blackbird", "great-tit", "magpie"], "night": ["owl"]}},
    "lake": {"day": [["marsh", 0.7], ["leaves", 0.3]], "night": [["pond-night", 1], ["frogs", 0.6]], "spots": {"every": [14, 34], "day": ["crow", "magpie"]}},
    "april-fields": {"day": [["birds-meadow", 0.5], ["bees", 0.3], ["wind", 0.3]], "night": [["crickets", 0.9]], "spots": {"every": [10, 26], "day": ["corn-bunting", "crow", "magpie"], "night": ["scops-owl"]}},
    "maquis": {"day": [["wind", 0.45], ["birds-meadow", 0.3], ["bees", 0.25]], "night": [["crickets", 0.7], ["wind", 0.3]], "spots": {"every": [12, 30], "day": ["corn-bunting", "chaffinch", "crow"], "night": ["scops-owl"]}},
    "pines": {"day": [["wind", 0.5], ["wood-birds", 0.5]], "night": [["wind", 0.4], ["crickets", 0.3]], "spots": {"every": [10, 28], "day": ["chaffinch", "great-tit", "eurasian-jay"], "night": ["scops-owl"]}},
    "high-pines": {"day": [["wind", 0.65], ["wood-birds", 0.25]], "night": [["wind", 0.5], ["crickets", 0.25]], "spots": {"every": [16, 40], "day": ["eurasian-jay", "great-tit", "crow"], "night": ["scops-owl"]}},
    "shore": {"day": [["shingle", 1], ["wind", 0.25]], "night": [["shingle", 0.9], ["crickets", 0.3]], "spots": {"every": [16, 40], "day": ["gull"]}},
    "seaside": {"day": [["shingle", 0.5], ["village-birds", 0.3], ["wind", 0.3]], "night": [["shingle", 0.5], ["crickets", 0.6]], "spots": {"every": [16, 40], "day": ["gull", "crow", "magpie"], "night": ["scops-owl"]}},
    "sea-cliffs": {"day": [["wind", 0.55], ["waves", 0.4]], "night": [["wind", 0.4], ["waves", 0.4], ["crickets", 0.3]], "spots": {"every": [18, 44], "day": ["gull", "crow"]}},
    "harbour": {"day": [["shingle", 0.5], ["wind", 0.4], ["village-birds", 0.2]], "night": [["shingle", 0.4], ["crickets", 0.5]], "spots": {"every": [8, 20], "day": ["gull"]}},
    "cicada-hills": {"day": [["wind", 0.45], ["cicadas", 0.35]], "night": [["crickets", 1]], "spots": {"every": [18, 44], "day": ["crow", "magpie"], "night": ["scops-owl"]}},
    "forest-station": {"day": [["wind", 0.4], ["village-birds", 0.35], ["leaves", 0.3]], "night": [["crickets", 0.8], ["wind", 0.3]], "spots": {"every": [16, 40], "day": ["eurasian-jay", "crow"], "night": ["scops-owl"]}},
    "dry-fields": {"day": [["wind", 0.5], ["grasshoppers", 0.5], ["village-birds", 0.2]], "night": [["crickets", 1]], "spots": {"every": [16, 40], "day": ["crow", "magpie"], "night": ["scops-owl"]}},
    "leafy-gorge": {"day": [["creek", 0.55], ["leaves", 0.5], ["wind", 0.2]], "night": [["creek", 0.5], ["leaves", 0.35], ["crickets", 0.25]], "spots": {"every": [14, 36], "day": ["magpie", "great-tit", "crow"], "night": ["owl"]}},
    "spruce-river": {"day": [["creek", 0.85], ["wind", 0.3]], "night": [["creek", 0.8], ["wind", 0.3]], "spots": {"every": [14, 36], "day": ["nutcracker", "great-tit", "raven"], "night": ["owl"]}},
    "spruces": {"day": [["wind", 0.6], ["creek", 0.25], ["leaves", 0.2]], "night": [["wind", 0.55], ["creek", 0.25]], "spots": {"every": [14, 36], "day": ["nutcracker", "great-tit", "raven"], "night": ["owl"]}},
    "snow-height": {"day": [["wind-cold", 0.8], ["wind", 0.35]], "night": [["wind-cold", 0.8], ["wind", 0.35]], "spots": {"every": [20, 48], "day": ["raven", "pebbles"], "night": ["pebbles"]}},
    "sunny-beach": {"day": [["waves", 1], ["wind", 0.25]], "night": [["waves", 0.9], ["crickets", 0.3]]},
    "sea-bridge": {"day": [["wind", 0.6], ["waves", 0.35]], "night": [["wind", 0.5], ["waves", 0.35]], "spots": {"every": [25, 60], "day": ["foghorn"], "night": ["foghorn"]}},
    "waste": {"day": [["wind-sand", 0.9], ["rumble", 0.25]], "night": [["wind-sand", 0.6], ["rumble", 0.25], ["crickets", 0.2]], "spots": {"every": [9, 24], "day": ["pebbles"], "night": ["pebbles", "coyote"]}},
    "sea-rocks": {"day": [["waves", 0.5], ["shingle", 0.45], ["wind", 0.3]], "night": [["waves", 0.5], ["shingle", 0.4], ["wind", 0.3]], "spots": {"every": [14, 36], "day": ["foghorn", "pebbles"], "night": ["foghorn", "pebbles"]}},
    "rock-tunnel": {"blend": 20, "day": [["drips", 1], ["waves", 0.12]], "spots": {"every": [9, 24], "day": ["pebbles"]}},
    "undersea": {"blend": 25, "day": [["undersea", 1]], "spots": {"every": [5, 14], "day": ["bubbles"]}},
    "rift": {"day": [["undersea", 0.8], ["rumble", 0.45]], "spots": {"every": [7, 18], "day": ["bubbles"]}}
  },
  "biomes": {
    "knights-meadow": "meadow", "dark-forest": "forest-dark", "stony-valley": "stony", "fire-fields": "fire", "dragon-s-lair": "lair",
    "flower-meadow": "flowers", "sakura-alley": "garden", "water-lily-pond": "pond", "berry-garden": "orchard", "kitty-town": "village", "birch-grove": "grove",
    "giant-grass": "tiny", "chamomile-field": "tiny-flowers", "mushroom-forest": "tiny-forest", "lily-on-the-pond": "tiny-pond", "field-mouse-s-burrow": "tiny-field", "hedgehog-glade": "tiny-grove",
    "savanna": "savanna", "jungle": "jungle", "desert": "desert", "tulip-fields": "fields", "lavender-fields": "lavender", "land-of-ice": "ice",
    "taiga": "taiga", "bamboo-forest": "bamboo", "tropical-island": "beach", "australia": "australia", "prairie": "prairie", "home-steppe": "steppe",
    "lollipop-forest": "candy", "candy-tree-grove": "candy", "chocolate-river": "candy", "cotton-candy-valley": "cloud", "marshmallow-hills": "candy",
    "valley-of-tea-geysers": "geysers", "gingerbread-village": "gingerbread", "sweet-drinks": "fizz", "ice-cream-mountains": "icecream",
    "sunny-beach": "sunny-beach", "bridge-over-the-abyss": "sea-bridge", "land-eater-s-waste": "waste", "rocky-shore": "sea-rocks", "undersea-tunnel": "sunny-beach"
  },
  "through": {"rock": "rock-tunnel", "glass": "undersea", "tube": "rift"},
  "land": {"city": "town", "gorge": "mountain", "steppe": "steppe", "racetrack": "steppe", "built": "town"},
  "routes": {
    "kosmostantsiya": {"back": true, "zones": [
      [0, "town"], [7460, "leafy-gorge"], [13100, "spruce-river"], [17450, "spruces"], [19250, "spruce-river"], [19950, "spruces"],
      [21650, "spruce-river"], [23100, "spruces"], [24250, "open-height"], [27000, "snow-height"]]},
    "medeu": {"back": true, "zones": [
      [0, "avenue"], [2500, "avenue-river"], [3320, "avenue"], [3620, "leafy-gorge"], [10860, "spruce-river"]]},
    "institute": {"zones": [
      [0, "wood-edge"], [346, "industrial-road"], [697, "dry-fields"], [2590, "hamlet"], [3157, "industrial-road"], [4353, "wood-edge"],
      [5570, "hamlet"], [5900, "wood-edge"]]},
    "sokol": {"zones": [[0, "steppe"]]},
    "thumbelina": {"scale": 0.5, "animals": {"butterfly": {"flap": "flap-light", "range": 18, "ref": 2, "gain": 0.7}, "snail": {"loop": "squelch", "range": 8, "ref": 1, "gain": 0.6}, "bee": {"loop": "buzz-big", "range": 28, "ref": 3, "gain": 1}}},
    "ushkonyr": {"back": true, "zones": [
      [0, "hamlet"], [310, "foothills"], [820, "spring"], [1010, "foothills"], [3050, "streamside"], [3500, "foothills"], [4050, "streamside"],
      [5300, "wood-edge"], [5780, "spring"], [5880, "scree"], [8190, "spring"], [8300, "scree"], [8890, "poplars"], [9240, "open-height"], [9640, "plateau"]]},
    "shirokaya-shchel": {"zones": [
      [0, "highway"], [4660, "hamlet"], [8830, "wood-edge"], [11700, "hamlet"], [12790, "wood"], [14300, "wood-edge"], [15700, "wood"], [22850, "lake"],
      [23250, "foothills"], [24950, "hamlet"], [26100, "lake"], [26700, "foothills"], [27800, "hamlet"], [28540, "wood-edge"], [29690, "avenue"],
      [29980, "avenue-river"], [30800, "avenue"], [33320, "highway"]]},
    "small-ring": {"zones": [
      [0, "highway"], [450, "highway-trees"], [1900, "highway"], [3780, "cutting"], [4240, "highway-trees"], [4900, "highway"], [5540, "highway-trees"],
      [7700, "highway"], [8350, "highway-trees"], [11900, "town"], [20150, "cutting"], [21000, "town"], [21550, "cutting"], [22700, "town"],
      [23400, "cutting"], [24450, "town"], [25650, "cutting"], [26350, "town"], [28400, "highway"], [32800, "highway-trees"], [34300, "highway"],
      [35700, "highway-trees"], [37080, "highway"], [37980, "highway-trees"]]},
    "granfondo-big": {"zones": [
      [0, "town"], [1900, "highway-trees"], [5500, "highway"], [6150, "highway-trees"], [8150, "highway"], [9300, "highway-trees"], [11230, "highway"],
      [11880, "highway-trees"], [15430, "town"]]},
    "industrialka": {"zones": [
      [0, "industrial"], [1160, "industrial-road"], [3970, "industrial"], [6200, "industrial-road"], [8720, "industrial"]]},
    "olympus": {"back": true, "zones": [
      [0, "april-fields"], [2700, "hamlet"], [3500, "april-fields"], [9400, "hamlet"], [9950, "april-fields"], [11000, "hamlet"], [11600, "april-fields"],
      [12650, "hamlet"], [13550, "april-fields"], [18100, "streamside"], [19500, "april-fields"], [20050, "hamlet"], [20400, "streamside"],
      [21450, "maquis"], [25700, "hamlet"], [26200, "maquis"], [29200, "april-fields"], [30300, "maquis"], [34400, "pines"], [38900, "hamlet"],
      [39700, "streamside"], [42550, "small-town"], [43000, "belfry"], [43560, "small-town"], [43850, "streamside"], [44750, "pines"],
      [49000, "high-pines"], [52240, "small-town"], [52580, "high-pines"], [55250, "open-height"]]},
    "polis": {"zones": [
      [0, "shore"], [3500, "seaside"], [9400, "sea-cliffs"], [12900, "seaside"], [15050, "harbour"], [15850, "sea-cliffs"], [17700, "seaside"],
      [18500, "cicada-hills"], [27300, "high-pines"], [52000, "forest-station"], [52900, "high-pines"], [59000, "cicada-hills"], [66900, "dry-fields"],
      [70000, "hamlet"], [70600, "belfry"], [71200, "hamlet"], [71400, "dry-fields"], [76700, "hamlet"], [77600, "dry-fields"], [81500, "hamlet"],
      [82280, "small-town"], [83400, "dry-fields"], [85200, "shore"]]}
  },
  "events": {"count": "beep", "go": "go", "lap": "lap", "lapRecord": "record", "segment": "lap", "segmentBest": "record",
    "control": "checkpoint", "crossing": "checkpoint", "finish": "finish", "planDone": "finish", "planStep": "step",
    "planSoon": "soon", "star": "star", "lost": "lost", "back": "back", "shot": "shutter", "zeroDone": "done", "zeroFailed": "warn"},
  "animals": {
    "dragon": {"flap": "flap", "up": 0.35, "calls": ["roar"], "every": [14, 32], "range": 300, "ref": 30, "gain": 1, "fire": "fire", "fireRef": 8, "fireRange": 3},
    "babydragon": {"calls": ["baby-roar"], "every": [8, 20], "range": 70, "ref": 5, "gain": 0.8},
    "bee": {"loop": "buzz", "range": 12, "ref": 1, "gain": 0.6},
    "bird": {"calls": ["song"], "every": [5, 14], "range": 70, "ref": 5, "gain": 0.8},
    "swallow": {"calls": ["swallow"], "every": [5, 14], "range": 60, "ref": 5, "gain": 0.8},
    "cat": {"calls": ["meow", "purr", "chirrup"], "every": [8, 20], "range": 45, "ref": 6, "gain": 1.2},
    "duck": {"calls": ["quack"], "every": [6, 16], "range": 45, "ref": 3, "gain": 0.9},
    "frog": {"calls": ["croak"], "every": [4, 12], "range": 35, "ref": 2, "gain": 0.8},
    "elephant": {"calls": ["trumpet"], "every": [25, 60], "range": 320, "ref": 30, "gain": 1},
    "zebra": {"calls": ["zebra"], "every": [20, 45], "range": 140, "ref": 10, "gain": 0.9},
    "horse": {"calls": ["whinny"], "every": [16, 40], "range": 140, "ref": 10, "gain": 0.9},
    "bear": {"calls": ["growl"], "every": [20, 45], "range": 90, "ref": 8, "gain": 0.9},
    "polarbear": {"calls": ["growl"], "every": [20, 45], "range": 90, "ref": 8, "gain": 0.9},
    "penguin": {"calls": ["penguin"], "every": [10, 25], "range": 60, "ref": 4, "gain": 0.9},
    "parrot": {"calls": ["parrot"], "every": [6, 18], "range": 90, "ref": 6, "gain": 0.9},
    "eagle": {"calls": ["eagle"], "every": [15, 40], "range": 260, "ref": 25, "gain": 0.9},
    "hedgehog": {"calls": ["snuffle"], "every": [8, 20], "range": 14, "ref": 1, "gain": 0.8},
    "mouse": {"calls": ["squeak"], "every": [6, 16], "range": 14, "ref": 1, "gain": 0.8},
    "gull": {"calls": ["gull"], "every": [14, 40], "range": 120, "ref": 8, "gain": 0.8},
    "raven": {"calls": ["raven"], "every": [14, 40], "range": 180, "ref": 12, "gain": 0.8},
    "bat": {"calls": ["bat"], "every": [8, 22], "range": 45, "ref": 4, "gain": 0.7},
    "goat": {"calls": ["goat"], "every": [10, 30], "range": 130, "ref": 10, "gain": 0.9},
    "dolphin": {"calls": ["dolphin"], "every": [14, 40], "splash": "splash", "range": 260, "ref": 20, "gain": 0.9},
    "whale": {"calls": ["whale-moan"], "every": [20, 50], "blow": "blow", "range": 500, "ref": 35, "gain": 0.9},
    "deepwhale": {"calls": ["whale", "whale-moan"], "every": [8, 20], "range": 260, "ref": 20, "gain": 0.9},
    "buoy": {"calls": ["church-bell"], "every": [14, 40], "range": 240, "ref": 20, "gain": 0.6, "rate": 1.9},
    "dustdevil": {"loop": "wind-sand", "range": 70, "ref": 6, "gain": 0.9},
    "waterfall": {"loop": "river", "range": 110, "ref": 8, "gain": 1}
  },
  "monsters": {
    "sea": {"range": 1400, "ref": 45, "in": ["sea-fall", 1, 1], "out": ["sea-rise", 1, 1], "cry": ["sea-cry", 1, 1],
      "deep": {"calls": ["whale-moan"], "every": [8, 18], "range": 500, "ref": 45, "gain": 1, "rate": 0.6}},
    "land": {"range": 1200, "ref": 40, "in": ["land-burst", 0.6, 0.85], "out": ["land-burst", 1, 1], "cry": ["land-roar", 1, 1], "lands": ["land-thud", 1, 1], "step": ["land-thud", 0.35, 1.2],
      "deep": {"loop": "land-dig", "range": 500, "ref": 40, "gain": 0.9}}
  },
  "things": {
    "river": {"loop": "river", "range": 90, "ref": 6, "gain": 1},
    "chocolate": {"loop": "chocolate", "range": 60, "ref": 5, "gain": 1},
    "pond": {"loop": "pond", "calls": ["croak"], "every": [5, 14], "range": 40, "ref": 3, "gain": 0.7},
    "lemonade": {"loop": "lemonade", "range": 30, "ref": 3, "gain": 0.8},
    "geyser": {"loop": "geyser-pool", "burst": "geyser-burst", "range": 140, "ref": 8, "gain": 1},
    "windmill": {"sail": "sail", "creak": "creak", "range": 80, "ref": 8, "gain": 0.8},
    "lavapool": {"loop": "lava", "range": 40, "ref": 3, "gain": 0.9},
    "fumarole": {"loop": "fumarole", "range": 50, "ref": 4, "gain": 0.9},
    "volcano": {"loop": "volcano", "range": 2600, "ref": 300, "gain": 1},
    "deepvent": {"calls": ["bubbles"], "every": [4, 11], "range": 60, "ref": 5, "gain": 0.7},
    "leaves": {"bed": "leaves", "gain": 0.8}
  },
  "tyres": {"gain": 3.5, "at": 30, "louder": 1.2, "top": 60, "slow": 1, "ear": 5000, "period": 8, "margin": 1, "bikes": {
      "road": {"rustle": "tyre-road", "body": [170, 2, 3]},
      "aero": {"rustle": "tyre-aero", "body": [250, 0.8, 3]},
      "tt": {"rustle": "tyre-tt", "body": [140, 0.8, 4]},
      "gravel": {"rustle": "tyre-gravel", "buzz": "knobs-gravel", "body": [160, 2, 3]},
      "hybrid": {"rustle": "tyre-hybrid", "buzz": "knobs-hybrid", "body": [150, 2, 4]},
      "mtb": {"rustle": "tyre-mtb", "buzz": "knobs-mtb", "body": [140, 2, 4]},
      "fs": {"rustle": "tyre-fs", "buzz": "knobs-fs", "body": [130, 2, 3]}
  }}
};
