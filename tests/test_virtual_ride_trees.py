"""The pictures the desktop app draws a route's planted trees with (issue #741; scripts/virtual_ride/bake_trees.py)."""

import math
import re
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ROADSIDE = (ROOT / "trainer/static/trainer/virtual-ride/js/roadside.js").read_text(encoding="utf-8")
TREES = (ROOT / "desktop/page/trees.js").read_text(encoding="utf-8")
BAKER = (ROOT / "scripts/virtual_ride/bake_trees.py").read_text(encoding="utf-8")
LEAF = float(re.findall(r"^LEAF = ([\d.]+)", BAKER, re.M)[0])

COLOURS = dict(re.findall(r"^  (\w+): { shape: .*?c: '#([0-9a-f]{6})'", ROADSIDE, re.M))
GROWN = re.findall(r"^export const GROWN = {\n(.*?)^};", TREES, re.M | re.S)[0]
PICTURES = [
    (kind, file, "cuts: 1" in entry)
    for kind, entries in re.findall(r"^  (\w+): \[(.*)\],$", GROWN, re.M)
    for entry in re.findall(r"{[^}]*}", entries)
    for file in re.findall(r"file: '(\w+)'", entry)
]


def _picture(file):
    """every fourth pixel each way of a picture, as rows of (r, g, b, a)"""
    with Image.open(ROOT / f"desktop/page/textures/trees/{file}.webp") as im:
        small = im.convert("RGBA").resize((im.width // 4, im.height // 4), Image.Resampling.NEAREST)
    data, wide = small.tobytes(), small.width * 4
    return [[data[k : k + 4] for k in range(y, y + wide, 4)] for y in range(0, len(data), wide)]


def test_every_picture_is_looked_at():
    assert len(PICTURES) > len(COLOURS)
    assert {kind for kind, *_ in PICTURES} == set(COLOURS) - {"rock", "stone"}  # these are boulders, no pictures


@pytest.mark.parametrize(("kind", "file"), [(kind, file) for kind, file, _ in PICTURES])
def test_leaves_are_of_the_webs_colour(kind, file):
    """a tree far off is still the web's shape: one near by is of its colour in the mean, or it changed as it came"""
    drawn = [p for row in _picture(file) for p in row if p[3] > 127]
    leaves = [p for p in drawn if 3 * p[1] - sum(p[:3]) > LEAF * sum(p[:3])]
    wanted = [int(COLOURS[kind][k : k + 2], 16) for k in (0, 2, 4)]
    mean = [sum(p[k] for p in leaves) / len(leaves) for k in range(3)]
    assert mean == pytest.approx(wanted, abs=8), (file, mean, wanted)


@pytest.mark.parametrize(
    ("file", "reach", "tall", "slabs"),
    [
        (file, float(reach), float(tall), 1 if "cuts: 1" in entry else 2)
        for entry, file, reach, tall in re.findall(r"({ file: '(\w+)', reach: ([\d.]+) / ([\d.]+)[^}]*})", TREES)
    ],
)
def test_a_picture_is_drawn_as_wide_for_its_height_as_the_tree_was(file, reach, tall, slabs):
    """a tree baked anew, its reach left as it was in trees.js, stood drawn out or squat"""
    with Image.open(ROOT / f"desktop/page/textures/trees/{file}.webp") as im:
        assert im.height / slabs == pytest.approx(im.width / 3 * tall / (2 * reach), abs=1.5)


# a tree drawn whole from each side, or a leaning one: its picture, how far it reaches in metres and where its trunk is
# said to stand (SLICED, GROWN)
STANDS = [
    (file, float(reach), *map(float, trunk.split(",") if trunk else (0, 0)))
    for entry in re.findall(r"{ file: [^}]*}", TREES)
    for file, reach, trunk in re.findall(r"file: '(\w+)', reach: ([\d.]+)(?:.*trunk: \[(.*)\])?", entry)
    if trunk or "cuts: 1" in entry
]


@pytest.mark.parametrize(("file", "reach", "back", "aside"), STANDS)
def test_a_trunk_stands_where_it_is_said_to(file, reach, back, aside):
    """in each of the three pictures: beside its spot, a tree by the road had its trunk in the lane, or three of them"""
    foot = _picture(file)[-8:-2]
    third = len(foot[0]) // 3
    for side in range(3):
        at = [x for row in foot for x in range(third) if row[side * third + x][3] > 127]
        turned = side * math.pi / 3
        stands = aside * math.cos(turned) - back * math.sin(turned)
        assert (2 * sum(at) / len(at) / third - 1) * reach == pytest.approx(stands * reach, abs=0.12), (file, side)


def test_the_leaning_ones_are_among_them():
    assert {"broadleaf_a", "olive"} <= {file for file, _, back, aside in STANDS if back or aside}
    assert len(STANDS) == sum(uncut for *_, uncut in PICTURES) + 1  # and one of the web's own three kinds
