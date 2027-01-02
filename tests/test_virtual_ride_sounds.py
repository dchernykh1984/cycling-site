"""The virtual ride's sounds (tmp/tasks.txt task 25): every route comes with its sounds, every sound with its file.

The table of what is heard where is the page's (trainer/static/trainer/virtual-ride/audio/zones.js), apart from its
drawing; the files are made by scripts/virtual_ride/sounds.py -- the web's in audio/sounds/, the desktop app's pack's
pinned in desktop/packs/sources.json -- and credited in audio/CREDITS.txt.
"""

import itertools
import json
import math
import re
from pathlib import Path

from django.conf import settings

from tests.trainer_page import PAGE, maps

AUDIO = PAGE.parent / "virtual-ride" / "audio"
SOURCES = Path(settings.BASE_DIR) / "desktop" / "packs" / "sources.json"
APP_SOUNDS = Path(settings.BASE_DIR) / "desktop" / "page" / "sounds.js"


def _table() -> dict:
    text = (AUDIO / "zones.js").read_text(encoding="utf-8")
    found = re.search(r"const SOUND_TABLE = (\{.*\});\s*$", text, re.DOTALL)
    assert found, "audio/zones.js is one SOUND_TABLE of JSON"
    return json.loads(found.group(1))


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _routes():
    for found in maps().values():
        yield from found["routes"]


def test_every_kids_biome_is_heard_in_a_zone_of_its_own_kind():
    # a route is added with its sounds: a new biome without a zone fails here (the maintainer, 2026-12-19)
    table = _table()
    missing = [
        f"{route['id']}: {biome['name']['en']}"
        for route in _routes()
        for biome in route.get("biomes", [])
        if table["biomes"].get(_slug(biome["name"]["en"])) not in table["zones"]
    ]
    assert not missing, missing


def test_every_real_route_is_heard_by_its_scenery_and_a_town_by_its_buildings():
    table = _table()
    sceneries = {route.get("scenery") for route in _routes() if not route.get("biomes")}
    assert sceneries, "no real route"
    missing = sorted(str(s) for s in sceneries if table["land"].get(s) not in table["zones"])
    assert not missing, missing
    assert table["land"]["built"] in table["zones"]


def test_a_real_route_s_own_zones_follow_one_another_from_its_start_to_its_end():
    # each stretch of a road heard by what is there (issue 741, 2026-12-25): a gap before the first zone or a name
    # misspelt would be a silent stretch, a zone past the route's end never heard
    table = _table()
    told = {route_id: own for route_id, own in table["routes"].items() if "zones" in own}
    for route_id, own in told.items():
        starts, zones = zip(*own["zones"], strict=True)
        assert starts[0] == 0 and list(starts) == sorted(set(starts)), route_id
        assert set(zones) <= set(table["zones"]), (route_id, sorted(set(zones) - set(table["zones"])))
        assert all(zone != following for zone, following in itertools.pairwise(zones)), route_id
    routes = list(_routes())
    # one whose surroundings lie in a file of their own has them, not its scenery's zone alone; a kids' one its biomes'
    assert not {route["id"] for route in routes if route.get("apart") and not route.get("biomes")} - set(told)
    measured = [route for route in routes if route["id"] in told]
    assert measured, "no route with zones of its own"
    for route in measured:
        own = told[route["id"]]
        length = sum(
            math.hypot((a[0] - b[0]) * 111_195, (a[1] - b[1]) * 111_195 * math.cos(math.radians(a[0])))
            for a, b in itertools.pairwise([*route["pts"], route["pts"][0]])
        )
        assert own["zones"][-1][0] < length / (2 if own.get("back") else 1), route["id"]


def test_no_zone_names_a_biome_no_route_has():
    # a biome renamed leaves its old line behind: it would be silent, its new name heard as the steppe
    biomes = {_slug(b["name"]["en"]) for route in _routes() for b in route.get("biomes", [])}
    assert set(_table()["biomes"]) == biomes


def _monsters_sounds(table: dict) -> set[str]:
    """What a kids' route's monsters are heard to do: each moment's sound, and what each says out of sight."""
    names: set[str] = set()
    for monster in table["monsters"].values():
        deep = monster["deep"]
        names |= {what[0] for what in monster.values() if isinstance(what, list)}
        names |= {*deep.get("calls", []), *([deep["loop"]] if "loop" in deep else [])}
    return names


def test_every_sound_a_zone_animal_or_thing_names_is_in_the_table():
    table = _table()
    sounds = table["sounds"]
    named = []
    for zone in table["zones"].values():
        named += [name for name, _ in zone.get("day", []) + zone.get("night", [])]
        spots = zone.get("spots") or {}
        named += spots.get("day", []) + spots.get("night", [])
    for kind in ("animals", "things"):
        for what in table[kind].values():
            voices = ("loop", "fire", "burst", "bed", "flap", "sail", "creak", "splash", "blow")
            named += [what[k] for k in voices if what.get(k)]
            named += what.get("calls", [])
    named += [*table["events"].values(), *_monsters_sounds(table)]
    for own in table["routes"].values():
        for what in own.get("animals", {}).values():
            named += [what[k] for k in ("loop", "fire", "flap") if what.get(k)] + what.get("calls", [])
    for bike in table["tyres"]["bikes"].values():
        named += [bike[k] for k in ("rustle", "buzz") if bike.get(k)]
    missing = sorted({n for n in named if n not in sounds})
    assert not missing, missing
    unheard = sorted(set(sounds) - set(named))
    assert not unheard, f"sounds no zone, animal or thing plays: {unheard}"


def test_a_zone_s_day_is_the_web_s_own_and_its_night_and_things_may_be_the_pack_s():
    # the web has no sky clock and no pack: a zone's day beds and day calls are its own files (2026-12-19)
    table = _table()
    sounds = table["sounds"]
    packed = sorted(
        {
            name
            for zone in table["zones"].values()
            for name in [n for n, _ in zone.get("day", [])] + (zone.get("spots") or {}).get("day", [])
            if sounds[name].get("pack")
        }
    )
    assert not packed, packed


def test_a_kids_route_s_tunnels_have_zones_of_their_own_and_its_monsters_are_heard_on_the_web_too():
    # #814: the sound follows the road into a rock and under the sea at their mouths, whatever biome they lie in, and a
    # monster's leap is heard where the app's pack is not
    table = _table()
    ways = {way["k"] for route in _routes() for way in route.get("through", [])}
    assert ways - {"bridge"} == set(table["through"]) - {"tube"}
    assert set(table["through"].values()) <= set(table["zones"])
    assert all(table["zones"][table["through"][way]]["blend"] < 100 for way in ("rock", "glass"))
    assert {m["k"] for route in _routes() for m in route.get("monsters", [])} == set(table["monsters"])
    for kind, monster in table["monsters"].items():
        assert {"in", "out", "cry", "deep"} <= set(monster) and 0 < monster["ref"] < monster["range"], kind
    assert not [name for name in _monsters_sounds(table) if table["sounds"][name].get("pack")]


def test_no_animal_that_lives_in_a_kids_biome_is_called_by_its_zone():
    # the cats of Kitty Town meowed off to one side, none of those walking there (the maintainer, 2027-01-02): an animal
    # drawn is heard from where it is, and a tunnel's zone names none of its own biome's either
    table = _table()
    found = []
    for route in _routes():
        through = [table["through"][k] for way in route.get("through", []) for k in way if k in table["through"]]
        through += [table["through"][way["k"]] for way in route.get("through", []) if way["k"] in table["through"]]
        for biome in route.get("biomes", []):
            kinds = {animal["k"] for animal in biome.get("animals", [])} | ({"bat"} if through else set())
            own = {call for kind in kinds for call in table["animals"].get(kind, {}).get("calls", [])}
            for zone in {table["biomes"][_slug(biome["name"]["en"])], *through}:
                spots = table["zones"][zone].get("spots", {})
                found += [(zone, call) for call in spots.get("day", []) + spots.get("night", []) if call in own]
    assert not found, sorted(set(found))


def test_every_web_sound_has_its_file_and_every_file_its_sound():
    sounds = _table()["sounds"]
    files = {p.name for p in (AUDIO / "sounds").iterdir()}
    web = {s["file"] for s in sounds.values() if not s.get("pack")}
    assert web - files == set(), sorted(web - files)
    assert files - web == set(), f"files no sound names: {sorted(files - web)}"
    assert all(name.endswith(".mp3") for name in files)  # one format for every sound


def test_every_bike_a_rider_may_choose_rolls_on_tyres_of_its_own_in_the_app():
    # the maintainer, 2026-12-21: a slick's rustle, a knobby tyre's buzz -- a bike added without its tyre fails here
    riders = (PAGE.parent / "virtual-ride" / "data" / "riders.js").read_text(encoding="utf-8")
    block = re.search(r"const BIKE_TYPES = \{(.*?)\n\};", riders, re.DOTALL)
    assert block, "data/riders.js has its BIKE_TYPES"
    bikes = set(re.findall(r"^\s+(\w+): \{ name:", block.group(1), re.MULTILINE))
    tyres = _table()["tyres"]
    assert bikes and set(tyres["bikes"]) == bikes, sorted(set(tyres["bikes"]) ^ bikes)
    sounds = _table()["sounds"]
    for bike in tyres["bikes"].values():
        assert bike["rustle"] in sounds and len(bike["body"]) == 3
        # the app's alone: its pack's files, looped between margins inside them
        assert all(sounds[bike[k]].get("pack") for k in ("rustle", "buzz") if bike.get(k))
    assert 0 < tyres["margin"] < tyres["period"]


def test_every_pack_sound_is_pinned_in_the_app_s_sounds_pack_with_a_licence_it_may_ship():
    sounds = _table()["sounds"]
    sources = json.loads(SOURCES.read_text(encoding="utf-8"))
    pinned = {f["name"]: f for f in sources["packs"]["sounds"]["files"]}
    packed = {s["file"] for s in sounds.values() if s.get("pack")}
    assert set(pinned) == packed, sorted(set(pinned) ^ packed)
    assert all(f["licence"] in sources["licences"] and f["credit"] for f in pinned.values())


def test_every_sound_file_is_credited():
    sounds = _table()["sounds"]
    credits = (AUDIO / "CREDITS.txt").read_text(encoding="utf-8")
    missing = sorted(s["file"] for s in sounds.values() if f"\n{s['file']}: " not in credits)
    assert not missing, missing


def test_the_animals_that_sound_are_animals_a_map_has():
    kinds = {a["k"] for route in _routes() for b in route.get("biomes", []) for a in b.get("animals", [])}
    kinds |= {
        thing[0] for route in _routes() for thing in route.get("things", [])
    }  # a waterfall moves as an animal does
    # the bats of a kids' route's tunnels in the rock are hung there by the tunnels (fairy/sea.js)
    kinds |= {"bat" for route in _routes() for way in route.get("through", []) if way["k"] == "rock"}
    strays = sorted(set(_table()["animals"]) - kinds)
    assert not strays, strays


def test_the_things_the_app_hears_are_the_table_s():
    # the app reads things by these names (desktop/page/sounds.js): one renamed in the table falls silent
    code = APP_SOUNDS.read_text(encoding="utf-8")
    used = set(re.findall(r"things\.([a-z]+)", code)) | {"lavapool", "fumarole"}  # and the plants it reads by kind
    missing = sorted(used - set(_table()["things"]))
    assert not missing, missing


def _moments_told() -> set[str]:
    """The moments the trainer's code tells: each rideEvent and soundEvent by its name, and the countdown's seconds."""
    code = "\n".join(p.read_text(encoding="utf-8") for p in (PAGE.parent / "virtual-ride").rglob("*.js"))
    told = set(re.findall(r"rideEvent\('([a-zA-Z]+)'", code))
    for call in re.findall(r"soundEvent\(([^)]*)\)", code):  # a call may choose between two: each counts
        told |= set(re.findall(r"'([a-zA-Z]+)'", call))
    return told | {"count"}  # the countdown's seconds, told by audio/sound.js itself


def test_every_moment_told_with_a_sound_is_one_the_code_tells_and_each_is_heard_on_the_web():
    # a ride's moments, a quiet sound each on the web and in the app (the maintainer, 2026-12-19)
    table = _table()
    told = _moments_told()
    stray = sorted(set(table["events"]) - told)
    assert not stray, f"moments no code tells: {stray}"
    for wanted in (
        "count",
        "go",
        "lap",
        "lapRecord",
        "finish",
        "lost",
        "back",
        "star",
        "planStep",
        "shot",
        "segmentBest",
    ):
        assert wanted in table["events"], wanted
    packed = sorted(n for n in table["events"].values() if table["sounds"][n].get("pack"))
    assert not packed, packed


def test_a_route_heard_at_a_scale_of_its_own_is_a_route_and_its_own_animals_live_on_it():
    # Thumbelina's: a rider a thumb tall hears a butterfly's wings as something big's (the maintainer, 2026-12-19)
    table = _table()
    routes = {route["id"]: route for route in _routes()}
    for route_id, own in table["routes"].items():
        assert route_id in routes, route_id
        assert 0 < own.get("scale", 1) <= 1, (route_id, own)
        kinds = {a["k"] for b in routes[route_id].get("biomes", []) for a in b.get("animals", [])}
        assert set(own.get("animals", {})) <= kinds, (route_id, sorted(set(own.get("animals", {})) - kinds))
    assert table["routes"]["thumbelina"]["scale"] < 1 and "butterfly" in table["routes"]["thumbelina"]["animals"]


def test_every_source_of_a_sound_is_public_domain_cc0_or_cc_by_never_sa_nc_nd():
    # FR-DSK-041 and the maintainer: no licence binding the site's or the app's own -- each source's, in the credits
    credits = (AUDIO / "CREDITS.txt").read_text(encoding="utf-8")
    licences = set(re.findall(r", (CC[-A-Z0-9.]+|LicenseRef-[A-Za-z-]+), https?://", credits))
    allowed = {"CC0-1.0", "CC-BY-3.0", "CC-BY-4.0", "LicenseRef-Public-Domain"}
    assert licences and licences <= allowed, sorted(licences - allowed)
    assert not re.search(r"\bCC-BY-(?:\d\.\d-)?(?:SA|NC|ND)", credits)


def test_the_app_s_credits_name_every_source_of_its_sounds():
    # the Credits menu opens desktop/CREDITS.txt: a CC BY author is named where a member reads it (review, 2026-12-19)
    app = (Path(settings.BASE_DIR) / "desktop" / "CREDITS.txt").read_text(encoding="utf-8")
    web = (AUDIO / "CREDITS.txt").read_text(encoding="utf-8")
    pages = set(re.findall(r"https://commons\.wikimedia\.org/wiki/File:[^ ,;]+", web))
    missing = sorted(p for p in pages if p not in app)
    assert pages and not missing, missing


def test_a_movement_drawn_sounds_its_beats_as_it_makes_them_never_a_loop_of_a_rhythm_of_its_own():
    # a dragon's loop of wings beat out of step with the wings drawn (the maintainer, 2026-12-19): a wing's beat, a
    # sail's sweep is one sound played as the movement drawn makes it (desktop/page/sounds.js beatsDue)
    table = _table()
    assert not [name for name, about in table["sounds"].items() if "loop" in about]
    beating = {**table["animals"], **table["routes"]["thumbelina"]["animals"]}
    assert beating["dragon"].get("flap") and not beating["dragon"].get("loop")
    # a dragon heard as a big thing: its wings from 300 m and more, whole within 30 m -- heard within 120 m, at its gain
    # within 10 m, it was "a little more than an eagle" (the maintainer, 2026-12-19)
    assert beating["dragon"]["range"] >= 300 and beating["dragon"]["ref"] >= 30
    # its fire louder and further still: the volcano's leader's, 0.7 to 1.7 km from the road, was not heard, or not told
    # for a flame (the maintainer, 2026-12-19) -- at its gain far off, yet heard on the volcano's side of the loop
    # alone: within 8 times its range it reached the start and the dark forest, the whole loop (review)
    assert beating["dragon"]["fireRef"] >= 6 and 2 <= beating["dragon"]["fireRange"] <= 4
    assert beating["butterfly"].get("flap") and not beating["butterfly"].get("loop")
    windmill = table["things"]["windmill"]
    assert windmill.get("sail") and windmill.get("creak") and not windmill.get("loop")
    # each started its loudest's seconds before the moment it marks: a slow wing's came early, a quick one's late
    for name in (beating["dragon"]["flap"], beating["butterfly"]["flap"], windmill["sail"]):
        assert 0 < table["sounds"][name]["peak"] < 1, name
