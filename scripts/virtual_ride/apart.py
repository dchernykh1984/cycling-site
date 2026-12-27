"""A route's heavy surroundings kept out of its map's file (js/maps.js "apart"), or put back for the other tools here,
which work on a map's file alone:

python -I apart.py split map.js route_id     its KEYS moved to route_id.js beside the map's file
python -I apart.py join  map.js route_id     back into the map's file, route_id.js removed

Every other entry's text stays as it is, byte for byte.
"""

import json
import re
import sys
from pathlib import Path

what, map_path, rid = sys.argv[1:4]
KEYS = (
    "relief",
    "fine",
    "land",
    "buildings",
    "roads",
    "over",
    "under",
    "lines",
    "water",
    "sea",
    "trees",
    "blocks",
    "grounds",
    "track",
)
src = Path(map_path).read_text(encoding="utf-8")
beside = Path(map_path).with_name(f"{rid}.js")


def dump(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


# the route's own text in the map's file: its first field and the end of its object
start = src.index(f'{{"id": "{rid}"')
entry, end = json.JSONDecoder().raw_decode(src, start)
if what == "split":
    parts = {k: entry.pop(k) for k in KEYS if k in entry}
    if not parts:
        raise SystemExit(f"{rid} has nothing to keep apart")
    entry = {"id": entry.pop("id"), "apart": True, **{k: v for k, v in entry.items() if k != "apart"}}
    lines = ",\n".join(f"  {dump(k)}: {dump(v)}" for k, v in parts.items())
    note = f'/* What stands round {entry["name"]["en"]} (js/maps.js "apart"): scripts/virtual_ride/apart.py */'
    beside.write_text(f"'use strict';\n{note}\naddSurroundings(\"{rid}\", {{\n{lines}\n}});\n", encoding="utf-8")
elif what == "join":
    call = re.search(r"addSurroundings\(\"[a-z0-9-]+\", (\{.*\})\);\n$", beside.read_text(encoding="utf-8"), re.DOTALL)
    if call is None:
        raise SystemExit(f"{beside} is not one addSurroundings()")
    entry.pop("apart", None)
    entry.update(json.loads(call.group(1)))
    beside.unlink()
else:
    raise SystemExit("split or join")
FIRST = ("id", "apart", "name", "loop", "width", "lanes", "oneway", "scenery", "origin", "mountains")
text = [", ".join(f"{dump(k)}: {dump(entry[k])}" for k in FIRST if k in entry)]
text += [f"{dump(k)}: {dump(v)}" for k, v in entry.items() if k not in FIRST]
Path(map_path).write_text(src[:start] + "{" + ",\n     ".join(text) + "}" + src[end:], encoding="utf-8")
