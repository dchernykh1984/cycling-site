"""The virtual ride's sounds (tmp/tasks.txt task 25): every file the page and the desktop app play, made from its
sources, in one format -- MP3, 44.1 kHz: a bed of a zone stereo, a call or a thing's sound mono (the page places it).

Recordings come from Wikimedia Commons (its own, the US National Park Service's Yellowstone sound library, PDSounds,
the British Library's) and the National Park Service's sound gallery: public domain, CC0 or CC BY, never SA, NC or ND.
Each is fetched once into a cache, cut, mixed, its loudness evened out; the noises of nature -- wind, leaves, fizz,
drips, a dragon's wings and fire -- are made by sound_synth.py, the site's own (CC0). Freesound refuses automated
clients in its robots.txt, OpenGameArt refuses this one; Commons is asked politely, one request every few seconds.

    python scripts/virtual_ride/sounds.py <cache> [--only name,name] [--publish]

Writes the web's files into trainer/static/trainer/virtual-ride/audio/sounds/ (the app carries them too), the pack's
into desktop/packs/build/sounds/, and every file's sources into audio/CREDITS.txt. Which file is the pack's is the
page's table's word (audio/zones.js "pack"). With --publish (gh signed in) each new or changed pack file goes up to the
release desktop-pack-sources under a name with its hash, and desktop/packs/sources.json pins it -- commit both.
Needs ffmpeg (on the path, or the imageio-ffmpeg package's), numpy, scipy, soundfile, soxr and pyloudnorm.
"""

import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import numpy as np
import pyloudnorm
import soundfile
import soxr
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sound_synth as synth

ROOT = Path(__file__).resolve().parents[2]
AUDIO = ROOT / "trainer" / "static" / "trainer" / "virtual-ride" / "audio"
WEB, PACK_OUT = AUDIO / "sounds", ROOT / "desktop" / "packs" / "build" / "sounds"
SOURCES_JSON = ROOT / "desktop" / "packs" / "sources.json"
PACK, RELEASE = "sounds", "desktop-pack-sources"
RATE = synth.RATE
UA = "sound-picker/1.0 (one-off script for picking free-licence nature sounds)"
# a bed's loudness (EBU R128, LUFS), a call's and a thing's: the table's gains mix them from here
BED_LUFS, CALL_LUFS = -22.0, -18.0
COMMONS = "https://upload.wikimedia.org/wikipedia/commons/"
NPS = "https://www.nps.gov/nps-audiovideo/legacy/mp3/nri/avElement/"

# Each source: its address, its licence as sources.json names it, its author, where a reader finds it
PD, CC0, BY3, BY4 = "LicenseRef-Public-Domain", "CC0-1.0", "CC-BY-3.0", "CC-BY-4.0"
YS = "NPS & MSU Acoustic Atlas, Yellowstone sound library"
BL = "British Library"
MYSID = "Oona R\u00e4is\u00e4nen (Mysid)"


def commons(path: str, licence: str, author: str) -> dict:
    """A Commons file: its upload path (the hash folders and the name as Commons keeps it). A WAV or a FLAC is fetched
    as Commons's own MP3 of it: its originals run to 80 MB, and its file servers refuse them to a script (429)."""
    name = path.rsplit("/", 1)[1]
    url, copy = COMMONS + path, f"{COMMONS}transcoded/{path}/{name}.mp3"
    if name.lower().endswith((".wav", ".flac")):
        url = copy
    return {
        "url": url,
        "copy": None if name.lower().endswith(".mp3") else copy,  # Commons's MP3 of it, where an original is refused
        "licence": licence,
        "author": author,
        "page": "https://commons.wikimedia.org/wiki/File:" + name,
    }


def nps(file: str, title: str) -> dict:
    return {
        "url": NPS + file,
        "licence": PD,
        "author": "National Park Service",
        "page": "https://www.nps.gov/subjects/sound/gallery.htm",
        "title": title,
    }


def glacier_bay(path: str, title: str) -> dict:
    """A hydrophone's clip of Glacier Bay: what lives and blows there, as it is heard under the water."""
    return {
        "url": "https://www.nps.gov/" + path,
        "licence": PD,
        "author": "National Park Service, C. Gabriele",
        "page": "https://www.nps.gov/glba/learn/nature/soundclips.htm",
        "title": title,
    }


SOURCES = {
    "sheep-field": commons("5/51/Corner_of_a_sheep_field_in_summer.ogg", PD, "earthcalling (PDSounds)"),
    "mediterranean": commons("9/96/Walking_in_a_mediterran.ogg", PD, "aldor (PDSounds)"),
    "night-village": commons("f/fb/Country_night_noise.ogg", PD, "hc (PDSounds)"),
    "rainforest": commons("b/b4/Walk_in_the_rainforest.ogg", PD, "ezwa (PDSounds)"),
    # a city's street (the maintainer, 2026-12-21: a city route heard jungle birds, and a town's cars made of noise
    # swelled and fell as surf): Berlin by an S-Bahn station, cars, trucks and motorbikes going by; a motorway's roar
    "berlin-street": commons("8/8c/184809_qubodup_first-day-of-urban-spring-in-berlin-2013-04-14.flac", CC0, "qubodup"),
    "autobahn": commons("8/89/Bundesautobahn_A6.flac", BY3, "Erdie"),
    "chachalacas": commons(
        "d/d1/Herd_of_Ortalis_ruficauda_Guacharacas_in_Henri_Pittier_national_park_Venezuela.ogg", BY4, "Bobjgalindo"
    ),
    "natal-dawn": commons("d/d7/Royal_Natal_National_Park_dawn_chorus_%28W1CDR0001146_BD3%29.ogg", BY4, BL),
    "creek": commons("9/9e/Forest_lawn_creek.ogg", PD, "Dsw4"),
    "waves": commons("1/1f/Waves.ogg", PD, "Dsw4"),
    "pebble-beach": commons("7/73/On_a_pebble_beach.ogg", PD, "earthcalling (PDSounds)"),
    "dordogne-pond": commons("f/fe/Nature_sounds_ambience_in_a_Dordogne_pond.ogg", BY3, "Glaneur de sons"),
    "lamington": commons("a/a5/Short_nature_soundscape%2C_Lamington_National_Park%2C_Australia.ogg", BY3, "ssimple"),
    "bees-cologne": commons("7/7f/Bee_sounds_near_Cologne%2C_Germany_-_reinsamba.wav", BY3, "reinsamba"),
    "campfire": commons("b/b1/Campfire_sound_ambience.ogg", BY3, "Glaneur de sons"),
    "hedgehog": commons("3/3d/Hedgehog_O.ogg", CC0, "Ullus"),
    "purr": commons("4/4c/Purr_%2810_sec_loopable%29.ogg", PD, "Insanejeff at English Wikipedia"),
    "chorus-frogs": commons("b/b3/Pseudacris_triseriata_chorus.wav", CC0, "Dawn VanDeman"),
    "whinnies": commons(
        "7/7d/Segregation-of-information-about-emotional-arousal-and-valence-in-horse-whinnies-srep09989-s3.oga",
        BY4,
        "Briefer E, Maigrot A, Mandel R, Freymond S, Bachmann I, Hillmann E",
    ),
    "grasshopper": commons(
        "8/86/Stridulation_of_Chorthippus_albomarginatus.wav", BY3, "Natural History Museum, London"
    ),
    "coots": commons("c/c0/Yellowstone_sound_library_-_American_Coots_-_001.mp3", PD, YS),
    "paint-pots": commons("4/44/Yellowstone_sound_library_-_Artist_Paint_Pots_-_001.mp3", PD, YS),
    "beryl-spring": commons("6/61/Yellowstone_sound_library_-_Beryl_Spring_-_001.mp3", PD, YS),
    "beehive-geyser": commons("c/c6/Yellowstone_sound_library_-_Beehive_Geyser_-_001.mp3", PD, YS),
    "anemone-geysers": commons("3/35/Yellowstone_sound_library_-_Anemone_Group_-_001.mp3", PD, YS),
    "grizzly-roar": commons("e/ef/Yellowstone_sound_library_-_Grizzly_Bears_Roar_-_001.mp3", PD, YS),
    "grizzly-growl": commons("4/41/Yellowstone_sound_library_-_Grizzly_Bear_vocalizations_-_001.mp3", PD, YS),
    "loon": commons("4/4d/Yellowstone_sound_library_-_Common_Loon_-_001.mp3", PD, YS),
    "bald-eagle": commons("d/d1/Yellowstone_sound_library_-_Bald_Eagle_-_001.mp3", PD, YS),
    "nightjar": commons("d/d8/Caprimulgus_europaeus.ogg", CC0, "ElsaDono"),
    "stony-river": commons("2/21/Shallow_small_river_with_stony_riverbed.ogg", PD, "stephan (PDSounds)"),
    "sheep": commons("1/13/Sheep_bleating.ogg", PD, "earthcalling (PDSounds)"),
    "scops-owl": commons("0/04/African_Scops_Owl_%28Otus_senegalensis%29_%28022A-WA03044X0041-0006M0%29.ogg", BY4, BL),
    "hyena": commons("0/07/Spotted_Hyaena_%28Crocuta_crocuta%29_%28W1CDR0000381_BD12%29.ogg", BY4, BL),
    "turaco": commons("c/c8/Great_Blue_Turaco_%28Corythaeola_cristata%29_%28022A-WA03044X0043-0035M0%29.ogg", BY4, BL),
    "howler": commons(
        "8/81/Mantled_Howler_Monkey_%28Alouatta_palliata%29_%28W_ALOUATTA_PALLIATA_R1_C2%29.ogg", BY4, BL
    ),
    "goaway": commons(
        "b/b5/Bare-faced_go-away_Bird_%28Corythaixoides_personata%29_%28022A-WA03044X0032-0005M0%29.ogg", BY4, BL
    ),
    "cisticola": commons("7/76/Wailing_Cisticola_%28Cisticola_lais%29_%28W1CDR0001145_BD25%29.ogg", BY4, BL),
    "kingfisher": commons(
        "0/03/Grey-headed_Kingfisher_%28Halcyon_leucocephala%29_%28022A-WA03044X0041-0008M0%29.ogg", BY4, BL
    ),
    "swallow": commons(
        "f/f4/Lesser_Striped_Swallow_%28Cecropis_abyssinica%29_%28022A-WA03044X0032-0002M0%29.ogg", BY4, BL
    ),
    "penguin": commons(
        "2/29/Vocal-individuality-cues-in-the-African-penguin-%28Spheniscus-demersus%29-a-source-filter-theory-srep17255-s2.oga",
        BY4,
        "Favaro L, Gamba M, Alfieri C, Pessani D, McElligott A",
    ),
    "cicadas": commons("9/90/%E8%9D%89%E9%B8%A3.ogg", CC0, "Ngguls"),
    "bluebird": commons("c/c7/Yellowstone_sound_library_-_Mountain_Bluebird_-_001.mp3", PD, YS),
    "robin-ys": commons("d/d8/Yellowstone_sound_library_-_American_Robin_-_001.mp3", PD, YS),
    "blackbird": commons("c/c1/Yellowstone_sound_library_-_Red-Winged_Blackbird_-_001.mp3", PD, YS),
    "grouse": commons("b/b6/Yellowstone_sound_library_-_Ruffed_Grouse_-_001.mp3", PD, YS),
    "raven": commons("9/91/Yellowstone_sound_library_-_Common_Raven_-_001.mp3", PD, YS),
    "nutcracker": commons("7/7b/Yellowstone_sound_library_-_Clark%E2%80%99s_Nutcracker_-_001.mp3", PD, YS),
    "dipper-geese": commons("2/2a/Yellowstone_sound_library_-_American_Dipper_%26_Canada_Geese_-_001.mp3", PD, YS),
    "crane": commons("a/a1/Yellowstone_sound_library_-_Sandhill_Crane_-_002.mp3", PD, YS),
    "killdeer": commons("4/40/Yellowstone_sound_library_-_Killdeer_-_001.mp3", PD, YS),
    "yellowthroat": commons("1/17/Yellowstone_sound_library_-_Common_Yellowthroat_-_001.mp3", PD, YS),
    "bunting": commons("0/0c/Yellowstone_sound_library_-_Lazuli_Bunting_-_001.mp3", PD, YS),
    "magpie": commons("8/84/Yellowstone_sound_library_-_Pica_hudsonia_-_001.mp3", PD, YS),
    "meow": commons("c/c0/Maullido_de_gata_hembra_joven.ogg", CC0, "George Miquilena"),
    "cooing-cat": commons("5/59/Gurren_einer_Katze.ogg", PD, "Mattes"),
    "elephant": commons(
        "4/40/Elephant_voice_-_trumpeting.ogg", CC0, "\u0ba4\u0b95\u0bb5\u0bb2\u0bc1\u0bb4\u0bb5\u0ba9\u0bcd"
    ),
    "kea": commons("7/74/Kea_%28Nestor_notabilis%29_song.ogg", BY4, "Department of Conservation, New Zealand"),
    "guinea-pig": commons("6/61/Guinea_Pig_Defense_Sound.ogg", BY3, "Guineapigmanual"),
    "donkey": commons(
        "2/25/157763_felix-blume_a-donkey-is-braying-in-his-enclosure-in-south-of-france.wav", CC0, "Felix Blume"
    ),
    "ducks": commons("f/f1/Ducks_snatching.ogg", CC0, "Bert76"),
    "kookaburra": commons("c/ca/LaughingKookaburra.ogg", PD, "Kuco"),
    "lion": commons(
        "d/d3/Lionroar.wav", BY4, "Growcott J, Lobora A, Markham A, Searle CE, Wahlstrom J, Wijers M, Simmons BI"
    ),
    "crickets-nps": nps("nri-Cricket.mp3", "Crickets, Mojave National Preserve"),
    "treefrog": nps("nri-GreenTreeFrogEvergladesNP.mp3", "Green treefrog, Everglades National Park"),
    "spotted-owl": nps("nri-SpottedOwlYOSE.mp3", "Spotted owl, Yosemite National Park"),
    "coyotes": nps("nri-CoyotesMOJA.mp3", "Coyotes, Mojave National Preserve"),
    "bear-cubs": nps("nri-BearwithCubsDENA.mp3", "Bear with cubs, Denali National Park"),
    "thrush": nps("nri-HermitThrushYOSE.mp3", "Hermit thrush, Yosemite National Park"),
    "sparrow": nps("nri-SparrowGRTE.mp3", "White-crowned sparrow, Grand Teton National Park"),
    "warbler": nps("nri-YellowRumpedWarblerGRTE.mp3", "Yellow-rumped warbler, Grand Teton National Park"),
    "flicker": nps("nri-NorthernFlickerYOSE.mp3", "Northern flicker, Yosemite National Park"),
    "nuthatch": nps("nri-RedbreastedNuthatchYOSE.mp3", "Red-breasted nuthatch, Yosemite National Park"),
    "jay": nps("nri-StellerJay2.mp3", "Steller's jay"),
    "gull": {
        "url": "https://www.nps.gov/nps-audiovideo/audiovideo/588a7add-3839-4eb9-86f1-66cfd867224a.mp3",
        "licence": PD,
        "author": "National Park Service",
        "page": "https://www.nps.gov/subjects/sound/sounds-western-gull.htm",
        "title": "Western gull",
    },
    "chickens": nps("nri-ChickensMIMA.mp3", "Chickens, Minute Man National Historical Park"),
    "rockslide": nps("nri-RockslideYOSE.mp3", "Rockslide, Yosemite National Park"),
    "bee-nps": nps("nri-BeeYOSE.mp3", "Bee, Yosemite National Park"),
    "robin": nps("nri-AmericanRobinYELL.mp3", "American robin, Yellowstone National Park"),
    "eagle-nps": nps("nri-BaldEagleYELL.mp3", "Bald eagle, Yellowstone National Park"),
    "pigfrog": nps("nri-PigFrogEvergladesNP.mp3", "Pig frog, Everglades National Park"),
    # Cyprus' and Almaty's roads (issue 741, 2026-12-25): birds that live there, a village's sparrows, a chapel's bell
    "april-woods": commons("7/75/Birdsong_mild_sunny_day.ogg", PD, "stephan (PDSounds)"),
    "little-wood": commons("0/0a/20090610_0_ambience.ogg", PD, "nille (PDSounds)"),
    "house-sparrows": commons("3/33/R%C3%A9veil_des_oiseaux.ogg", CC0, "Joseph Sardin"),
    "chaffinch": commons("b/bb/Fringilla_coelebs_song.ogg", BY3, "Amada44"),
    "corn-bunting": commons("4/48/Miliaria_calandra.ogg", PD, "Qwertzuiop71"),
    "great-tit": commons("d/df/Parus_major.ogg", PD, MYSID),
    "eurasian-jay": commons("4/4f/Eichelh%C3%A4her_ruf.ogg", BY3, "Amada44"),
    "hooded-crow": commons("9/91/Corvus_cornix.ogg", PD, MYSID),
    "eurasian-magpie": commons("b/b6/Pica_pica.ogg", PD, MYSID),
    "eurasian-blackbird": commons("7/7c/Turdus_merula_2.ogg", PD, MYSID),
    "chapel-bell": commons(
        "f/f5/Totenglocke_aus_der_Friedhofskapelle_am_Friedhof_2016.ogg", BY4, "Thirunavukkarasye-Raveendran"
    ),
    # the Sea of Monsters (#814): under its water, on its rocks, and what its two monsters are made of
    "under-water": glacier_bay(
        "nps-audiovideo/audiovideo/0f9867d8-fcf7-40d1-b846-3f7fb8100eb7.mp3",
        "Light wind at the sea surface, underwater recording, Glacier Bay National Park",
    ),
    "feeding-call": glacier_bay(
        "nps-audiovideo/audiovideo/cde82ded-68b8-4c67-b6c3-9ab190908357.mp3",
        "Humpback whale feeding call, Glacier Bay National Park",
    ),
    "whale-moo": glacier_bay(
        "glba/learn/nature/upload/Humpback_whale_moo_etc_25Sep01-0840.mp3",
        "Humpback whale contact calls, Glacier Bay National Park",
    ),
    "killer-whales": nps("nri-KillerWhaleGLBA.mp3", "Killer whales, Glacier Bay National Park"),
    "alligator": nps("nri-AlligatorEVER1.mp3", "American alligator, Everglades National Park"),
    "bison": nps("nri-BisonYELL.mp3", "Bison, Yellowstone National Park"),
    "avalanche": nps("nri-AvalancheDENA.mp3", "Avalanche, Denali National Park"),
    "spotted-bat": nps("nri-SpottedBatYOSE.mp3", "Spotted bat, Yosemite National Park"),
    "dolphins": commons(
        "5/5a/161691_felixblume_dolphin-screaming-underwater-in-caribbean-sea-mexico.wav", CC0, "Felix Blume"
    ),
    "goats": commons("b/bc/Herd_of_goats_bleating.ogg", PD, "stephan (PDSounds)"),
    "sink-bubbles": commons("4/4b/Water_bubbles_chortling.ogg", PD, "stephan (PDSounds)"),
    "bathtub": commons("8/83/Bathtub_water_splashes.ogg", PD, "gradha (PDSounds)"),
    "foghorn": commons("1/14/Original_foghorn_at_East_Brother_Island_Lighthouse.ogg", CC0, "Elwood P. Dowd"),
}

# ---- how each sound is made ----
# kind: "bed" (stereo, a zone's loop), "call" (mono, a call now and then), "loop" (mono, a thing's all the while),
#   "tyre" (stereo, a rider's tyre: as loud as it was made -- a bike's rustle to its buzz, one bike to another)
# parts: [{src, at: seconds into the source (or "loud": its loudest stretch, "steady": its most even), dur, gain: dB,
#          speed: times as fast (and as high), hp/lp: Hz, place: seconds into the sound, pan: -1..1 for a mono part}]
# synth: a sound_synth maker's call, for what the site makes itself -- or for one of its parts, in its "src"'s place


def part(src: str, dur: float, at: float | str = "steady", **kw) -> dict:
    return {"src": src, "dur": dur, "at": at, **kw}


SOUNDS: dict[str, dict[str, Any]] = {
    # beds
    "birds-meadow": {
        "kind": "bed",
        "seconds": 40,
        "parts": [
            part("sheep-field", 28, 0, gain=-6, hp=180),
            part("bunting", 12.9, 0, place=3, gain=-8, pan=-0.5),
            part("bluebird", 25, 0, place=14, gain=-9, pan=0.4),
            part("yellowthroat", 23, 0, place=6, gain=-10, pan=0.6),
            part("robin-ys", 36, 0, place=1, gain=-10, pan=-0.2),
        ],
    },
    "birds-forest": {
        "kind": "bed",
        "seconds": 40,
        "parts": [
            part("rainforest", 30, 0, gain=-4, hp=150, pan=-0.3),
            part("thrush", 7, "loud", place=4, gain=-8, pan=0.5),
            part("thrush", 7, "loud", place=24, gain=-10, pan=-0.6),
            part("nuthatch", 4, "loud", place=12, gain=-10, pan=0.7),
            part("robin-ys", 36, 0, place=2, gain=-12, pan=0.1),
        ],
    },
    "grasshoppers": {
        "kind": "bed",
        "seconds": 36,
        "parts": [part("grasshopper", 36, 120, hp=1500, pan=-0.6), part("grasshopper", 36, 300, hp=1500, pan=0.6)],
    },
    "bees": {"kind": "bed", "seconds": 36, "parts": [part("bees-cologne", 36, "steady", hp=90)]},
    "wind": {"kind": "bed", "synth": lambda: synth.wind(1, 30)},
    "wind-cold": {"kind": "bed", "synth": lambda: synth.wind(2, 30, whistle=1.0)},
    "wind-sand": {"kind": "bed", "synth": lambda: synth.wind(3, 30, sand=1.0)},
    "leaves": {"kind": "bed", "synth": lambda: synth.leaves(4, 30)},
    "creek": {
        "kind": "bed",
        "seconds": 36,
        "parts": [part("creek", 36, "steady", hp=120, pan=-0.6), part("creek", 36, "steady2", hp=120, pan=0.6)],
    },  # a shotgun microphone's: one stretch each side
    "waves": {"kind": "bed", "seconds": 36, "parts": [part("waves", 36, "steady", hp=60)]},
    "marsh": {
        "kind": "bed",
        "seconds": 36,
        "width": 0.5,
        "parts": [part("coots", 36, "steady", hp=120)],
    },  # its channels half out of phase
    "jungle": {
        "kind": "bed",
        "seconds": 36,
        "parts": [
            part("rainforest", 30, 0, gain=-3, hp=150, pan=0.3),
            part("chachalacas", 36, 0, gain=-10, hp=200),
            part("cicadas", 33, 0, gain=-14, hp=2000),
        ],
    },
    "savanna": {
        "kind": "bed",
        "seconds": 36,
        "parts": [
            part("natal-dawn", 36, "steady", hp=150, pan=-0.25),
            part("natal-dawn", 36, "steady2", hp=150, pan=0.35, gain=-3),
        ],
    },
    "cicadas": {"kind": "bed", "seconds": 36, "parts": [part("mediterranean", 36, "steady", hp=1200)]},
    "australia": {"kind": "bed", "seconds": 36, "parts": [part("lamington", 36, "steady", hp=100)]},
    "geysers": {"kind": "bed", "seconds": 36, "parts": [part("anemone-geysers", 36, "steady", hp=60)]},
    "hotspring": {"kind": "bed", "seconds": 36, "parts": [part("beryl-spring", 36, "steady", hp=60)]},
    "fire-crackle": {
        "kind": "bed",
        "seconds": 36,
        "parts": [
            part("campfire", 36, "steady", hp=150, pan=-0.6),
            # the other side the same stretch from another moment: a minute's recording has no second stretch apart
            part("campfire", 36, "steady", hp=150, pan=0.6, gain=-2, rotate=17),
        ],
    },
    "rumble": {"kind": "bed", "synth": lambda: np.stack([synth.rumble(10, 30), synth.rumble(11, 30)], axis=1)},
    "drips": {"kind": "bed", "synth": lambda: synth.drips(6, 30)},
    "chimes": {"kind": "bed", "synth": lambda: synth.chimes(7, 30)},
    "fizz": {"kind": "bed", "synth": lambda: synth.fizz(5)},
    "knocks": {"kind": "bed", "synth": lambda: synth.knocks(13, 30)},
    # a city's street as it is (the maintainer, 2026-12-21): cars made of noise swelled and fell as surf
    "town": {
        "kind": "bed",
        "seconds": 36,
        "parts": [part("berlin-street", 36, "steady"), part("autobahn", 36, "steady", gain=-12, lp=1500)],
    },
    # a road of six lanes and more: the same roar all along, no street's cars one by one
    "highway": {
        "kind": "bed",
        "seconds": 36,
        "parts": [part("autobahn", 36, "steady", hp=50, pan=-0.6), part("autobahn", 36, "steady2", hp=50, pan=0.6)],
    },
    # small waves drawing back over pebbles, the sea further out between them; the pebbles laid twice, 7 s apart -- of 3
    # to 33 s, where they swell least and keep the least of a pace
    "shingle": {
        "kind": "bed",
        "seconds": 36,
        "parts": [
            part("pebble-beach", 36, 3, hp=150),
            part("pebble-beach", 36, 3, hp=150, rotate=7),
            part("waves", 29, 134, hp=150, gain=16),
            part("waves", 9, 250, place=27, hp=150, gain=16),
        ],
    },
    # Europe's woods in April; the rainforest under "birds-forest" was heard as a jungle (the maintainer, 2026-12-21)
    "wood-birds": {
        "kind": "bed",
        "seconds": 36,
        "parts": [
            part("april-woods", 27, 9.4, hp=300, fade=2),
            part("little-wood", 36, 3, hp=300, gain=-6),  # its breeze under them, and between their songs
            part("eurasian-blackbird", 2.6, 13.5, place=30, hp=1000, gain=-18, pan=0.5),
        ],
    },
    # a village's sparrows and pigeons
    "village-birds": {"kind": "bed", "seconds": 36, "parts": [part("house-sparrows", 36, "steady", hp=200)]},
    # calls of a zone, heard left or right
    "robin": {"kind": "call", "parts": [part("robin", 3.5, 0)]},
    "sparrow": {"kind": "call", "parts": [part("sparrow", 3.5, "loud")]},
    "thrush": {"kind": "call", "parts": [part("thrush", 4.5, "loud")]},
    "warbler": {"kind": "call", "parts": [part("warbler", 1.9, 0)]},
    "bluebird": {"kind": "call", "parts": [part("bluebird", 4, "loud")]},
    "flicker": {"kind": "call", "parts": [part("flicker", 4.2, 0)]},
    "nuthatch": {"kind": "call", "parts": [part("nuthatch", 4.2, 0)]},
    "raven": {"kind": "call", "parts": [part("raven", 3.5, "loud")]},
    "nutcracker": {"kind": "call", "parts": [part("nutcracker", 3, "loud")]},
    "jay": {"kind": "call", "parts": [part("jay", 4, 0)]},
    "grouse": {"kind": "call", "parts": [part("grouse", 12, 0, hp=40)]},
    "killdeer": {"kind": "call", "parts": [part("killdeer", 4, "loud")]},
    "blackbird": {"kind": "call", "parts": [part("blackbird", 4, "loud")]},
    "geese": {"kind": "call", "parts": [part("dipper-geese", 5, "loud")]},
    "crane": {"kind": "call", "parts": [part("crane", 5, "loud")]},
    "gull": {"kind": "call", "parts": [part("gull", 4.7, 0)]},
    "eagle-far": {"kind": "call", "parts": [part("bald-eagle", 3.5, "loud", lp=6000)]},
    "turaco": {"kind": "call", "parts": [part("turaco", 5, "loud")]},
    "chachalaca": {"kind": "call", "parts": [part("chachalacas", 5, "loud")]},
    "howler": {"kind": "call", "parts": [part("howler", 6, "loud", lp=3500)]},
    "goaway": {"kind": "call", "parts": [part("goaway", 4, "loud")]},
    "cisticola": {"kind": "call", "parts": [part("cisticola", 4, "loud")]},
    "kingfisher": {"kind": "call", "parts": [part("kingfisher", 4, "loud")]},
    "rooster": {"kind": "call", "parts": [part("chickens", 5.3, 0)]},
    "sheep": {"kind": "call", "parts": [part("sheep", 3, "loud")]},
    "pebbles": {"kind": "call", "parts": [part("rockslide", 5, "loud", gain=-4)]},
    "ice-crack": {"kind": "call", "synth": lambda: synth.ice(12)},
    "chaffinch": {"kind": "call", "parts": [part("chaffinch", 2.9, 47, hp=1500)]},
    "corn-bunting": {"kind": "call", "parts": [part("corn-bunting", 2.7, 4.45, hp=2000)]},
    "great-tit": {"kind": "call", "parts": [part("great-tit", 1.7, 0.5, hp=2800, fade=0.2)]},
    "eurasian-jay": {"kind": "call", "parts": [part("eurasian-jay", 2.3, 0.4, hp=600)]},
    "crow": {"kind": "call", "parts": [part("hooded-crow", 2.7, 0.85, hp=500, lp=5000)]},
    "magpie": {"kind": "call", "parts": [part("eurasian-magpie", 2.6, 11.9, hp=700)]},
    # two of its phrases, as it sings them
    "eurasian-blackbird": {"kind": "call", "parts": [part("eurasian-blackbird", 8.3, 1.2, hp=1000)]},
    "church-bell": {"kind": "call", "parts": [part("chapel-bell", 7, 6.6, hp=450, lp=2500, fade=3)]},
    "owl": {"kind": "call", "parts": [part("spotted-owl", 5.3, 0)]},
    "nightjar": {"kind": "call", "parts": [part("nightjar", 6, "loud")]},
    "scops-owl": {"kind": "call", "parts": [part("scops-owl", 5, "loud")]},
    "hyena": {"kind": "call", "parts": [part("hyena", 6, "loud", lp=5000)]},
    "coyote": {"kind": "call", "parts": [part("coyotes", 9.9, 0, lp=7000)]},
    "loon": {"kind": "call", "parts": [part("loon", 7, "loud")]},
    # night beds
    "crickets": {
        "kind": "bed",
        "seconds": 29,
        "parts": [
            part("crickets-nps", 29, 0, hp=1500, pan=-0.7),
            # the other side: the same crickets a little faster, as other crickets are -- shifted alone, it stayed mono
            part("crickets-nps", 28, 0, hp=1500, pan=0.7, rotate=12, speed=1.04),
            part("night-village", 33, 0, gain=-10, hp=200),
        ],
    },
    "frogs": {
        "kind": "bed",
        "seconds": 30,
        "parts": [
            part("chorus-frogs", 30, 0, hp=300, pan=-0.6),
            part("chorus-frogs", 30, 0, hp=300, pan=0.6, rotate=13),
        ],
    },
    "pond-night": {"kind": "bed", "seconds": 36, "parts": [part("dordogne-pond", 36, "steady", hp=150)]},
    # a thing's own, where it stands
    "river": {"kind": "loop", "seconds": 18, "parts": [part("stony-river", 17.8, 0, hp=100)]},
    "chocolate": {"kind": "loop", "seconds": 30, "parts": [part("paint-pots", 40, "steady", speed=0.75, lp=2500)]},
    "pond": {"kind": "loop", "seconds": 30, "parts": [part("pebble-beach", 30, "steady", gain=-6, lp=3000)]},
    "lemonade": {"kind": "loop", "synth": lambda: synth.fizz(15).mean(axis=1)},
    "geyser-pool": {"kind": "loop", "seconds": 30, "parts": [part("beryl-spring", 30, "steady", lp=6000)]},
    "geyser-burst": {"kind": "call", "parts": [part("beehive-geyser", 6, "loud", fade=1.5)]},
    # a windmill's sail as it sweeps past, its wood once a turn: each played as the windmill drawn turns
    "sail": {"kind": "call", "synth": lambda: synth.sail(11)},
    "creak": {"kind": "call", "synth": lambda: synth.creak(11)},
    "lava": {"kind": "loop", "seconds": 30, "parts": [part("paint-pots", 40, "steady2", speed=0.6, lp=1800)]},
    "fumarole": {"kind": "loop", "seconds": 30, "parts": [part("beryl-spring", 30, "steady2", hp=400)]},
    "volcano": {"kind": "loop", "synth": lambda: synth.rumble(20)},
    # a wing's downstroke, played as the wing drawn starts down: a dragon's, a butterfly's to a thumb
    "flap": {
        "kind": "call",
        "synth": lambda: synth.flap(8, seconds=1.1, low=45, high=320, attack=0.1, thump=0.9, flutter_hz=14),
    },
    "flap-light": {"kind": "call", "synth": lambda: synth.flap(18, seconds=0.45, low=140, high=900, attack=0.03)},
    "squelch": {"kind": "loop", "synth": lambda: synth.squelch(19)},  # a snail's, to a thumb
    # a rider's own tyres, by the bike chosen (the app's): its rustle and, with knobs, their buzz; one seed for both
    **{
        f"{layer}-{bike}": {
            "kind": "tyre",
            "synth": lambda bike=bike, part=part, i=i: synth.tyre(bike, part, table()["tyres"], 30 + i),
        }
        for i, bike in enumerate(synth.TYRES)
        for layer, part in (("tyre", "rustle"), ("knobs", "buzz"))
        if part == "rustle" or "knobs" in synth.TYRES[bike]
    },
    "fire": {"kind": "call", "synth": lambda: synth.fire(9)},
    # a dragon's roar: a grizzly's and a lion's together, both slowed -- lower, bigger
    "roar": {
        "kind": "call",
        "parts": [
            part("grizzly-roar", 3.5, "loud", speed=0.62, lp=4000),
            part("lion", 3.5, "loud", speed=0.8, gain=-4, lp=3000),
        ],
    },
    "baby-roar": {"kind": "call", "parts": [part("bear-cubs", 2.5, "loud", speed=1.25)]},
    "buzz": {"kind": "loop", "seconds": 20, "parts": [part("bees-cologne", 20, "steady2", hp=120)]},
    # a bumblebee to a thumb: its drone, the low of it, a heavy thing flying by (the route's scale lowers it an octave)
    "buzz-big": {
        "kind": "loop",
        "seconds": 20,
        "parts": [part("bees-cologne", 20, "steady2", hp=50, lp=1800)],
    },
    "song": {"kind": "call", "parts": [part("bunting", 4, "loud")]},
    # nine tenths of a purr lie under 80 Hz, which neither a phone nor a laptop plays, and a room's hum was louder than
    # the meow in it: nothing of either was heard on a ride (the maintainer, issue #845)
    "purr": {"kind": "call", "parts": [part("purr", 6, 0, drive=4, hp=400)]},
    "meow": {"kind": "call", "parts": [part("meow", 1.2, 0, hp=400)]},
    "chirrup": {"kind": "call", "parts": [part("cooing-cat", 0.62, 22.42, hp=250)]},
    "quack": {"kind": "call", "parts": [part("ducks", 2, "loud")]},
    "trumpet": {"kind": "call", "parts": [part("elephant", 1.4, 0)]},
    # a zebra barks between a bark and a bray: a donkey's, its nearest kin with a free recording, a little higher
    "zebra": {"kind": "call", "parts": [part("donkey", 2.5, "loud", speed=1.2)]},
    "parrot": {"kind": "call", "parts": [part("kea", 2.5, "loud")]},
    # a mouse's squeak: a guinea pig's, higher (a mouse's own are mostly beyond hearing)
    "squeak": {"kind": "call", "parts": [part("guinea-pig", 1.2, "loud", speed=1.5)]},
    "kookaburra": {"kind": "call", "parts": [part("kookaburra", 5, "loud")]},
    "croak": {"kind": "call", "parts": [part("treefrog", 3, "loud")]},
    "whinny": {"kind": "call", "parts": [part("whinnies", 3, "loud")]},
    "growl": {"kind": "call", "parts": [part("grizzly-growl", 4, "loud")]},
    "penguin": {"kind": "call", "parts": [part("penguin", 1.58, 0)]},
    "eagle": {"kind": "call", "parts": [part("eagle-nps", 2.5, 0)]},
    "swallow": {"kind": "call", "parts": [part("swallow", 3, "loud")]},
    "snuffle": {"kind": "call", "parts": [part("hedgehog", 3, "loud")]},
    # the Sea of Monsters (#814). Under its water: the sea's own hush as a hydrophone hears it, its hiss taken off as
    # by the water over one's head, and bubbles going up here and there
    "undersea": {
        "kind": "bed",
        "seconds": 30,
        "parts": [
            part("under-water", 30, 0.5, hp=60, lp=1300, pan=-0.6),
            part("under-water", 30, 0.5, hp=60, lp=1300, pan=0.6, rotate=13),
            part("sink-bubbles", 4, 32, place=3, hp=150, lp=1600, gain=-15, pan=-0.5, rise=0.3, fade=1),
            part("sink-bubbles", 1.2, 39.3, place=10.5, hp=150, lp=1600, gain=-15, pan=0.2, rise=0.2, fade=0.4),
            part("sink-bubbles", 3.5, 25, place=17, hp=150, lp=1300, gain=-16, pan=0.6, rise=0.3, fade=1),
            part("sink-bubbles", 1.3, 7.9, place=24.5, hp=150, lp=1600, gain=-16, pan=-0.2, rise=0.2, fade=0.4),
        ],
    },
    "whale": {"kind": "call", "parts": [part("feeding-call", 5.2, 0.8, hp=420, lp=5000, speed=0.8, fade=1)]},
    "whale-moan": {"kind": "call", "parts": [part("whale-moo", 2.6, 24.5, hp=45, lp=1200, speed=0.7, fade=0.5)]},
    "bubbles": {"kind": "call", "parts": [part("sink-bubbles", 3.4, 33, hp=120, lp=3500, fade=1.2)]},
    "dolphin": {"kind": "call", "parts": [part("dolphins", 2.2, 11.4, hp=900, fade=0.3)]},
    "goat": {"kind": "call", "parts": [part("goats", 1.5, 13.3, hp=180, fade=0.3)]},
    # as the app's own draw it: a dolphin falling back into the sea, a whale's breath as its spout rises
    "splash": {"kind": "call", "parts": [part("bathtub", 1.1, 3.5, speed=0.75, hp=120, fade=0.5)]},
    "blow": {"kind": "call", "synth": lambda: synth.blow(46)},
    "bat": {"kind": "call", "parts": [part("spotted-bat", 3, 1.5, hp=5000)]},
    "foghorn": {"kind": "call", "parts": [part("foghorn", 4.5, 0.35, hp=70, lp=2500, fade=0.6)]},
    # its monsters, each thirty metres tall: what is heard as the sea one breaks out of the water, calls on its way
    # over the bridge and falls in again, and as the land one bursts out of the earth, roars and lands; "land-dig" all
    # the while it tunnels
    "sea-rise": {
        "kind": "call",
        "parts": [
            {"synth": lambda: synth.splash(41, 4, boom=0.25, swell=0.9)},
            part("bathtub", 2.6, 6.55, place=0.7, speed=0.5, gain=6, hp=60, fade=1),
        ],
    },
    "sea-fall": {
        "kind": "call",
        "parts": [
            {"synth": lambda: synth.splash(42, 5.5)},
            part("bathtub", 2.6, 3.5, speed=0.38, gain=8, hp=40, fade=1),
            part("bathtub", 3.6, 24.9, place=0.5, speed=0.45, gain=4, hp=60, fade=1.5),
        ],
    },
    "sea-cry": {
        "kind": "call",
        "parts": [
            part("killer-whales", 5, 3.6, speed=0.58, gain=14, hp=170, lp=4000, fade=1),
            part("alligator", 2.9, 8.7, place=0.3, speed=0.85, gain=-2, hp=45, lp=900, fade=0.6),
        ],
    },
    "land-burst": {
        "kind": "call",
        "parts": [
            {"synth": lambda: synth.thud(43, 3, stones=1.0)},
            part("avalanche", 3.6, 0.55, speed=0.8, gain=-4, hp=40, fade=1.5),
            part("rockslide", 3.2, "loud", place=0.3, gain=-4, hp=120, fade=1),
        ],
    },
    "land-roar": {
        "kind": "call",
        "parts": [
            part("bison", 2.9, 0.85, speed=0.56, gain=-3, hp=50, lp=5000, fade=0.4),
            part("alligator", 2.8, 15.2, speed=0.8, gain=4, hp=45, lp=1200, fade=0.5),
        ],
    },
    "land-thud": {"kind": "call", "synth": lambda: synth.thud(44, 1.6, stones=0.35)},
    "land-dig": {
        "kind": "loop",
        "seconds": 12,
        "parts": [
            part("avalanche", 6, 0.7, speed=0.75, lp=1400, gain=-4, fade=0.8),
            part("avalanche", 6.8, 0.9, place=5.2, speed=0.68, lp=1400, gain=-4, rise=0.8),
            {"synth": lambda: synth.rumble(45, 12), "gain": -3},
        ],
    },
    # a ride's moments, the site's own
    "beep": {"kind": "moment", "synth": lambda: synth.moment("beep")},
    "go": {"kind": "moment", "synth": lambda: synth.moment("go")},
    "lap": {"kind": "moment", "synth": lambda: synth.moment("lap")},
    "record": {"kind": "moment", "synth": lambda: synth.moment("record")},
    "checkpoint": {"kind": "moment", "synth": lambda: synth.moment("checkpoint")},
    "finish": {"kind": "moment", "synth": lambda: synth.moment("finish")},
    "step": {"kind": "moment", "synth": lambda: synth.moment("step")},
    "soon": {"kind": "moment", "synth": lambda: synth.moment("soon")},
    "star": {"kind": "moment", "synth": lambda: synth.moment("star")},
    "lost": {"kind": "moment", "synth": lambda: synth.moment("lost")},
    "back": {"kind": "moment", "synth": lambda: synth.moment("back")},
    "done": {"kind": "moment", "synth": lambda: synth.moment("done")},
    "warn": {"kind": "moment", "synth": lambda: synth.moment("warn")},
    "shutter": {"kind": "moment", "synth": lambda: synth.moment("shutter")},
}


# ---- the work ----
def _ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg  # a wheel with ffmpeg in it, for a computer without one

    return imageio_ffmpeg.get_ffmpeg_exe()


def fetch(cache: Path, key: str) -> Path:
    """A source's file, fetched once: politely, a few seconds apart, never while the API is walked, under a plain
    client's name (no one's contact in it); a refusal waits minutes. By curl where there is one: Wikimedia's file
    servers answer Python's own requests with 429 where curl's, with the same name, get the file."""
    src = SOURCES[key]
    name = hashlib.sha1(src["url"].encode(), usedforsecurity=False).hexdigest()[:16]  # a cache's name, no secret
    path = cache / (name + Path(src["url"].split("?")[0]).suffix)
    curl = shutil.which("curl")
    for attempt in range(6):
        if path.exists():
            return path
        time.sleep(5 if attempt == 1 and src.get("copy") else 5 + 120 * attempt)  # its copy at once, a refusal waits
        # an original refused once is asked for as Commons's own MP3 of it: some answer 429 for hours
        url = src["copy"] if attempt and src.get("copy") else src["url"]
        try:
            if curl:
                part_file = path.with_suffix(path.suffix + ".part")  # a download stopped half way is no file
                got = subprocess.run(  # noqa: S603 -- curl, on the fixed addresses above
                    [curl, "-sSfL", "-A", UA, "-H", "Accept: */*", "-o", str(part_file), url], check=False
                )
                if got.returncode:
                    part_file.unlink(missing_ok=True)
                    raise OSError(f"curl {got.returncode}")
                part_file.rename(path)
            else:
                req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})  # noqa: S310
                with urllib.request.urlopen(req, timeout=120) as answer:  # noqa: S310 -- the fixed addresses above
                    data = answer.read()
                path.write_bytes(data)
        except OSError as error:
            print(f"{key}: {error}, again", file=sys.stderr)
    raise SystemExit(f"{key}: not fetched from {src['url']}")


def decode(path: Path) -> np.ndarray:
    """A file's samples at RATE, (n, channels) as it has them."""
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "x.wav"
        subprocess.run(  # noqa: S603 -- ffmpeg on the sources above
            [_ffmpeg(), "-v", "error", "-y", "-i", str(path), "-ar", str(RATE), "-c:a", "pcm_f32le", str(wav)],
            check=True,
        )
        data, _ = soundfile.read(wav, dtype="float32", always_2d=True)
    return data


def _loudness_track(x: np.ndarray, step: float = 0.1) -> np.ndarray:
    """Its loudness every step seconds, dB."""
    mono = x.mean(axis=1)
    n = int(step * RATE)
    k = max(1, len(mono) // n)
    frames = mono[: k * n].reshape(k, n)
    return 10 * np.log10(np.mean(frames**2, axis=1) + 1e-12)


def pick(x: np.ndarray, dur: float, how: float | str) -> np.ndarray:
    """A stretch of dur seconds: from a given second; "loud", round its loudest moment; "steady" (or "steady2", the
    next best, apart from it), the most even stretch -- no handling noise, no gap."""
    n = int(dur * RATE)
    if len(x) <= n:
        return x
    if not isinstance(how, str):
        a = int(how * RATE)
        return x[a : a + n]
    track = _loudness_track(x)
    w = max(1, int(dur / 0.1))
    if how == "loud":
        peak = int(np.argmax(track))
        a = min(max(0, int((peak * 0.1 - dur * 0.3) * RATE)), len(x) - n)
        return x[a : a + n]
    scores = []
    for i in range(0, len(track) - w + 1, 5):
        t = track[i : i + w]
        scores.append((np.std(t) + 0.5 * max(0, np.max(t) - np.median(t) - 12), i))
    scores.sort()
    i = scores[0][1]
    if how == "steady2":  # apart from the best by its length at least, else as far from it as the source allows
        i = next(
            (j for _, j in scores if abs(j - scores[0][1]) >= w), max((j for _, j in scores), key=lambda j: abs(j - i))
        )
    a = int(i * 0.1 * RATE)
    return x[a : a + n]


def _filter(x: np.ndarray, hp: float | None, lp: float | None) -> np.ndarray:
    if hp:
        x = signal.sosfilt(signal.butter(2, hp, "highpass", fs=RATE, output="sos"), x, axis=0)
    if lp:
        x = signal.sosfilt(signal.butter(2, lp, "lowpass", fs=RATE, output="sos"), x, axis=0)
    return x


def _rotate(x: np.ndarray, k: int, m: int = int(0.05 * RATE)) -> np.ndarray:
    """A stretch begun k samples in and going round to its start, the seam faded over m samples."""
    a, b = x[k:], x[:k]
    fade = np.sin(np.linspace(0, np.pi / 2, m))[:, None]
    return np.concatenate([a[:-m], a[-m:] * fade[::-1] + b[:m] * fade, b[m:]])


def take_of(cache: Path, p: dict) -> np.ndarray:
    """A part's stretch of its source: as long as it is to sound at its speed, filtered, at its gain, turned round."""
    if "synth" in p:
        return np.asarray(p["synth"](), dtype=np.float64)[:, None] * 10 ** (p.get("gain", 0) / 20)
    take = pick(decode(fetch(cache, p["src"])), p["dur"] * p.get("speed", 1), p["at"])
    if p.get("speed", 1) != 1:
        take = soxr.resample(take, RATE * p["speed"], RATE)
    take = take.astype(np.float64)
    if p.get("drive"):  # rounded hard: a beat too low for small speakers is heard in the overtones that makes
        take = np.tanh(p["drive"] * take / np.max(np.abs(take)))
    take = _filter(take, p.get("hp"), p.get("lp")) * 10 ** (p.get("gain", 0) / 20)
    if p.get("rotate"):  # the same stretch from another moment: the other side of a mono recording's stereo
        take = _rotate(take, int(p["rotate"] * RATE))
    return take


def placed(p: dict, take: np.ndarray, stereo: bool) -> np.ndarray:
    """A part as the sound has it: a bed's stereo -- a mono part, or one given a pan, set there -- else mono."""
    if not stereo:
        return take.mean(axis=1)
    if take.shape[1] == 1 or "pan" in p:
        a, m = (p.get("pan", 0) + 1) * np.pi / 4, take.mean(axis=1)
        return np.stack([m * np.cos(a), m * np.sin(a)], axis=1)
    return take


def mixed(cache: Path, spec: dict) -> np.ndarray:
    """A sound's parts laid where each goes, each faded in over its "rise" and out over its "fade", where it asks."""
    stereo = spec["kind"] == "bed"
    parts = [(p, placed(p, take_of(cache, p), stereo)) for p in spec["parts"]]
    n = int(spec.get("seconds", 0) * RATE) or max(int(p.get("place", 0) * RATE) + len(t) for p, t in parts)
    out = np.zeros((n, 2) if stereo else n)
    for p, take in parts:
        at = int(p.get("place", 0) * RATE)
        end = min(n, at + len(take))
        rise, fade = (min(end - at, int(p.get(k, 0) * RATE)) for k in ("rise", "fade"))
        loud = np.ones(end - at)
        loud[:rise] *= np.linspace(0, 1, rise)
        loud[end - at - fade :] *= np.linspace(1, 0, fade)
        out[at:end] += take[: end - at] * (loud[:, None] if stereo else loud)
    return out


def render(cache: Path, name: str) -> np.ndarray:
    spec = SOUNDS[name]
    out = np.asarray(spec["synth"](), dtype=np.float64) if "synth" in spec else mixed(cache, spec)
    stereo = spec["kind"] in ("bed", "tyre")
    if stereo and out.ndim == 1:
        out = np.stack([out, out], axis=1)
    if spec.get("width") is not None:  # a pair half out of phase made narrower: a phone's one speaker keeps it
        mid, side = (out[:, 0] + out[:, 1]) / 2, (out[:, 0] - out[:, 1]) / 2 * spec["width"]
        out = np.stack([mid + side, mid - side], axis=1)
    if not stereo and out.ndim == 2:
        out = out.mean(axis=1)
    return finish(out, spec["kind"])


def finish(x: np.ndarray, kind: str) -> np.ndarray:
    """Its ends trimmed (a call's silence) and faded, its loudness evened out, its sharpest peaks rounded."""
    two = x if x.ndim == 2 else x[:, None]
    if kind == "tyre":  # as loud as made, its ends left alone: the app loops between its margins (sound_synth.tyre)
        peak = float(np.max(np.abs(two)))
        if peak > 0.85:
            raise SystemExit(f"a tyre made too loud for its MP3 (peak {peak:.2f}): lower sound_synth.TYRE_LUFS")
        return two.astype(np.float32)
    if kind == "moment":  # as quiet as each was made: a moment is heard over the world, never loud
        return (two[:, 0] / (np.max(np.abs(two)) or 1) * 0.6).astype(np.float32)
    if kind == "call":
        env = np.abs(two).max(axis=1)
        loud = np.nonzero(env > env.max() * 10 ** (-40 / 20))[0]
        if len(loud):
            two = two[max(0, loud[0] - int(0.01 * RATE)) : loud[-1] + int(0.05 * RATE)]
    fade = int((0.01 if kind == "call" else 0.05) * RATE)
    ramp = np.linspace(0, 1, fade)[:, None]
    two = two.copy()
    two[:fade] *= ramp
    two[-fade:] *= ramp[::-1]
    meter = pyloudnorm.Meter(RATE)
    if len(two) > RATE * 0.5:
        # as loud as the others, its sharpest peaks -- a fire's crackle, an insect's stridulation -- softly rounded
        # rather than the whole made quieter for them: scaled down, a campfire came out 15 LUFS under the rest
        for _ in range(3):
            lufs = meter.integrated_loudness(two)
            if not np.isfinite(lufs):
                break
            two = two * 10 ** (((BED_LUFS if kind == "bed" else CALL_LUFS) - lufs) / 20)
            two = 0.9 * np.tanh(two / 0.9)
    else:
        two = two / (np.max(np.abs(two)) or 1) * 0.7
    peak = np.max(np.abs(two)) or 1
    if peak > 0.85:  # the MP3 overshoots its source's peaks a little: room for it
        two = two * 0.85 / peak
    return (two if kind == "bed" else two[:, 0]).astype(np.float32)


def encode(x: np.ndarray, path: Path) -> None:
    """The MP3: a crackle's or a jaw's sharp peak overshoots in it, so it is read back and made again quieter where its
    peaks would clip; one that still would, after a few times, stops the build rather than ship clipped."""
    for _ in range(4):
        with tempfile.TemporaryDirectory() as tmp:
            wav, back = Path(tmp) / "x.wav", Path(tmp) / "back.wav"
            soundfile.write(wav, x, RATE, subtype="FLOAT")
            rate = "96k" if x.ndim == 2 else "64k"  # stereo beds and mono calls: about 10 MB for the web's all
            ffmpeg = _ffmpeg()
            subprocess.run(  # noqa: S603 -- ffmpeg on the files made here
                [
                    ffmpeg,
                    "-v",
                    "error",
                    "-y",
                    "-i",
                    str(wav),
                    "-map_metadata",
                    "-1",
                    "-c:a",
                    "libmp3lame",
                    "-b:a",
                    rate,
                    "-ar",
                    str(RATE),
                    str(path),
                ],
                check=True,
            )
            subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(path), "-c:a", "pcm_f32le", str(back)], check=True)  # noqa: S603
            peak = float(np.max(np.abs(soundfile.read(back, dtype="float32")[0])))
        if peak <= 0.97:
            return
        x = x * 0.95 / peak
    raise SystemExit(f"{path.name}: its MP3 still clips (peak {peak:.2f}) after four tries")


def table() -> dict:
    """The page's table of sounds (audio/zones.js): which file is the pack's."""
    text = (AUDIO / "zones.js").read_text(encoding="utf-8")
    found = re.search(r"const SOUND_TABLE = (\{.*\});\s*$", text, re.DOTALL)
    if not found:
        raise SystemExit("audio/zones.js is not one SOUND_TABLE of JSON")
    return json.loads(found.group(1))


def credits_of(name: str) -> list[dict]:
    spec = SOUNDS[name]
    return [SOURCES[k] for k in dict.fromkeys(p["src"] for p in spec.get("parts", []) if "src" in p)]


def licence_of(name: str) -> str:
    """The file's licence: a CC BY source's, whose credit it carries (its credit names every source with its own); else
    public domain, else CC0 -- the site's own included."""
    got = [s["licence"] for s in credits_of(name)]
    by = [licence for licence in got if licence.startswith("CC-BY")]
    return by[0] if by else PD if PD in got else CC0


def credit_line(name: str, file: str) -> str:
    """A file's credit: its sources, each with its author, licence and page; or the site's own."""
    found = credits_of(name)
    if not found:
        return f"{file}: made by the site (scripts/virtual_ride/sound_synth.py), CC0"
    said = "; ".join(f"{_title(s)}, {s['author']}, {s['licence']}, {s['page']}" for s in found)
    return f"{file}: {said} -- cut, mixed and made as loud as the others"


def _title(src: dict) -> str:
    """A source's title: its own, else its Commons file's name."""
    return src.get("title") or urllib.parse.unquote(Path(src["page"]).name).replace("File:", "").replace("_", " ")


def write_credits(sounds: dict) -> None:
    lines = [
        "The virtual ride's sounds and whose each is: made by scripts/virtual_ride/sounds.py (tmp/tasks.txt task 25).",
        "Public domain, CC0 or CC BY; the site's own made by scripts/virtual_ride/sound_synth.py (CC0).",
        LICENCES,
        "",
    ]
    lines += [
        credit_line(n, about["file"]) for n, about in sorted(sounds.items(), key=lambda i: i[1]["file"]) if n in SOUNDS
    ]
    (AUDIO / "CREDITS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


APP_CREDITS = ROOT / "desktop" / "CREDITS.txt"
# the licences' own words, as CC BY asks a credit to point to them
LICENCES = (
    "CC-BY-3.0: https://creativecommons.org/licenses/by/3.0/ -- CC-BY-4.0: https://creativecommons.org/licenses/by/4.0/"
    " -- CC0-1.0: https://creativecommons.org/publicdomain/zero/1.0/"
)
APP_SOUNDS_HEAD = "Sounds (the page's and the sounds pack's"


def write_app_credits(sounds: dict) -> None:
    """The app's credits' sounds section, its last, rewritten: every source by its title, author, licence and page and
    the files made of it -- the Credits menu opens this file, so a CC BY author is named where a member reads it."""
    text = APP_CREDITS.read_text(encoding="utf-8")
    head = text.index(APP_SOUNDS_HEAD)
    uses: dict[str, list[str]] = {}
    for name, about in sorted(sounds.items(), key=lambda i: i[1]["file"]):
        for src in credits_of(name) if name in SOUNDS else []:
            uses.setdefault(src["page"] + "|" + src["url"], []).append(about["file"])
    lines = [
        APP_SOUNDS_HEAD + ": public domain, CC0 or CC BY; tmp/tasks.txt task 25)",
        "- Each file with its sources: trainer/static/trainer/virtual-ride/audio/CREDITS.txt (in the app under",
        "  trainer/virtual-ride/audio/); all cut, mixed and made as loud as the others by",
        "  scripts/virtual_ride/sounds.py",
        "- The rest made by the site itself (scripts/virtual_ride/sound_synth.py, CC0): wind, leaves, bamboo knocking,",
        "  fizz, drips, chimes, a dragon's wings and fire, a butterfly's wings and a snail's squelch to a thumb, a",
        "  volcano, a windmill, ice, a monster's weight falling on the sea or the ground, a ride's moments, a rider's",
        "  tyres",
        "- " + LICENCES,
    ]
    for key, files in uses.items():
        src = next(s for name in SOUNDS for s in credits_of(name) if s["page"] + "|" + s["url"] == key)
        lines.append(f"- {_title(src)}, {src['author']} ({src['licence']}) -- {src['page']}: {', '.join(files)}")
    APP_CREDITS.write_text(text[:head] + "\n".join(lines) + "\n", encoding="utf-8")


def main(cache: Path, only: set[str] | None, publishing: bool) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    sounds = table()["sounds"]
    missing = sorted((set(sounds) & only if only else set(sounds)) - set(SOUNDS))
    if missing:
        raise SystemExit(f"no recipe for {', '.join(missing)}")
    WEB.mkdir(parents=True, exist_ok=True)
    PACK_OUT.mkdir(parents=True, exist_ok=True)
    for name, about in sorted(sounds.items()):
        if only and name not in only:
            continue
        out = (PACK_OUT if about.get("pack") else WEB) / about["file"]
        x = render(cache, name)
        encode(x, out)
        kind = "stereo" if x.ndim == 2 else "mono"
        print(f"{name}: {len(x) / RATE:.1f} s, {kind}, {out.stat().st_size // 1024} KB -> {out.relative_to(ROOT)}")
    write_credits(sounds)
    write_app_credits(sounds)
    if publishing:
        publish(sounds)


def publish(sounds: dict) -> None:
    from creatures_pack import _gh, credited, plan  # the creatures pack's own steps, the same release

    base = f"{_gh('repo', 'view', '--json', 'url', '--jq', '.url')}/releases/download/{RELEASE}"
    sources = json.loads(SOURCES_JSON.read_text(encoding="utf-8"))
    built = []
    for name, about in sorted(sounds.items()):
        if not about.get("pack"):
            continue
        data = (PACK_OUT / about["file"]).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        stem = about["file"].rsplit(".", 1)[0]
        found = credits_of(name)
        built.append(
            {
                "name": about["file"],
                "url": f"{base}/{PACK}-{stem}-{sha[:12]}.mp3",
                "sha256": sha,
                "licence": licence_of(name),
                "source": found[0]["page"]
                if found
                else "https://github.com/dchernykh1984/cycling-site/blob/main/scripts/virtual_ride/sound_synth.py",
                "credit": credit_line(name, about["file"]).split(": ", 1)[1],
            }
        )
    refused = [f"{f['name']} ({f['licence']})" for f in built if f["licence"] not in sources["licences"]]
    if refused:
        raise SystemExit(f"not a licence {SOURCES_JSON.name} lists: {', '.join(refused)}")
    pack, uploads = plan(sources["packs"].get(PACK), built)
    if pack == sources["packs"].get(PACK):
        print(f"{PACK}: version {pack['version']} is these files already, nothing to publish")
        return
    have = set(_gh("release", "view", RELEASE, "--json", "assets", "--jq", ".assets[].name").split())
    notes = _gh("release", "view", RELEASE, "--json", "body", "--jq", ".body")
    with tempfile.TemporaryDirectory() as tmp:
        for f in uploads:
            asset = Path(tmp) / f["url"].rsplit("/", 1)[1]
            if asset.name not in have:
                asset.write_bytes((PACK_OUT / f["name"]).read_bytes())
                _gh("release", "upload", RELEASE, str(asset))
            if f"`{asset.name}`" not in notes:
                notes = credited(notes, f"- `{asset.name}`: {f['credit']}")
            print(f"{asset.name}: in {RELEASE}")
        (Path(tmp) / "notes.md").write_text(notes + "\n", encoding="utf-8")
        _gh("release", "edit", RELEASE, "--notes-file", str(Path(tmp) / "notes.md"))
    sources["packs"][PACK] = pack
    SOURCES_JSON.write_text(json.dumps(sources, indent=2) + "\n", encoding="utf-8")
    print(f"{PACK}: version {pack['version']} pinned in {SOURCES_JSON} -- commit it")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        raise SystemExit(__doc__)
    only = None
    if "--only" in args:
        only = set(args[args.index("--only") + 1].split(","))
    main(Path(args[0]), only, "--publish" in args)
