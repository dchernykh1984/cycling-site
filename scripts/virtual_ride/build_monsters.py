"""The two giants of the Sea of Monsters, as the desktop app draws them (ticket 814).

blender -b -P build_monsters.py -- <sea | land> <out.glb>

with node on the PATH. Made from scratch from the page's own table of their shapes
(trainer/static/trainer/virtual-ride/fairy/monsters.js), the same pieces its light figure is skinned with: cut finer,
those of flesh grown together into one skin a part -- an arm flows out of the body --, thinned, and coloured at their
points, darker in folds and hollows; teeth stand in it as they are. A mesh a part, named as the page's figure names it
and laid about its joint, so the page moves the one as the other; the right leg is the left one's mirror and is left to
the app (desktop/page/monsters.js). No pictures. Run in Blender 5.3; the files go to desktop/page/models/sea_monster.glb
and land_eater.glb.
"""

import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

import bpy
import numpy as np
import openvdb
from mathutils import Vector
from mathutils.bvhtree import BVHTree

KIND, OUT = sys.argv[sys.argv.index("--") + 1 :][:2]
PAGE = Path(__file__).resolve().parents[2] / "trainer" / "static" / "trainer" / "virtual-ride"
FINER = 4  # times as many rings and points round them as the page's figure has
VOXEL = 0.2  # metres: the field the flesh grows together in
JOIN = 0.35  # metres over which a piece flows into the rest where the table says no other
POINTS = {  # a part's points once thinned
    "sea": {"body": 3400, "seg1": 480, "seg2": 620, "tail": 900, "legL": 1300},
    "land": {"body": 5900, "seg1": 1100, "seg2": 620, "tail": 900, "legL": 1300},
}
RAYS, FAR, DARK = (
    64,
    9.0,
    0.38,
)  # how hollows are found: rays from a point, how far they look, the darkest a hollow gets


def pieces():
    """every piece of the monster as the page's own code lays it out, and where its parts turn"""
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("node is not on the PATH: the monsters' shapes are the page's (fairy/monsters.js)")
    code = (
        "const fs = require('fs'), vm = require('vm'), [, dir, kind, d] = process.argv;"
        " const js = f => fs.readFileSync(dir + '/' + f, 'utf8').replace(\"'use strict';\", '');"
        " const box = { clamp: (v, a, b) => Math.max(a, Math.min(b, v)) };"
        " console.log(JSON.stringify(vm.runInNewContext(js('js/helpers.js') + js('fairy/monsters.js')"
        " + `;({ pieces: monsterPieces('${kind}', ${d}), pivots: monsterPivots('${kind}') })`, box)));"
    )
    out = subprocess.run(  # noqa: S603 -- fixed argv, no shell
        [node, "-e", code, str(PAGE), KIND, str(FINER)], capture_output=True, text=True, check=False
    )
    if out.returncode:
        raise RuntimeError(f"fairy/monsters.js: {out.stderr.strip()}")
    return json.loads(out.stdout)


def surface(piece):
    """a piece's points (Blender's axes), its triangles and the points' colours"""
    rings = np.array(piece["rings"], dtype=float)
    many, n = rings.shape[:2]
    flat = rings.reshape(-1, 4)
    a, b = np.meshgrid(np.arange(many - 1) * n, np.arange(n), indexing="ij")
    a, b, c = a.ravel(), b.ravel(), (b.ravel() + 1) % n
    faces = np.concatenate([np.stack([a + b, a + c, a + n + c], 1), np.stack([a + b, a + n + c, a + n + b], 1)])
    # a ring left open at either end is closed by a fan about its middle
    for ring, way in ((0, -1), (many - 1, 1)):
        if np.ptp(rings[ring], axis=0).max() > 1e-6:
            k = np.arange(n)
            fan = [np.full(n, len(flat)), ring * n + k, ring * n + (k + 1) % n]
            faces = np.concatenate([faces, np.stack(fan[::way], 1)])
            flat = np.concatenate([flat, rings[ring].mean(0)[None]])
    row = np.array([[h >> 16, h >> 8 & 255, h & 255] for h in piece["colours"]]) / 255
    at = np.clip(flat[:, 3], 0, len(row) - 1)
    low = np.minimum(at.astype(int), max(0, len(row) - 2))
    part = (at - low)[:, None]
    colours = row[low] * (1 - part) + row[np.minimum(low + 1, len(row) - 1)] * part
    return np.stack([flat[:, 0], -flat[:, 2], flat[:, 1]], 1), faces, colours


def grown(parts):
    """the pieces of flesh of one part as one closed skin: its points and its faces. Each piece's distance field joined
    to the rest over its `join`, a slit taken out"""
    points = np.concatenate([p for _, (p, _, _) in parts])
    reach = max(piece.get("join", JOIN) for piece, _ in parts) + 2 * VOXEL
    low = np.floor((points.min(0) - reach) / VOXEL).astype(int)
    size = np.ceil((points.max(0) + reach) / VOXEL).astype(int) - low
    frame = openvdb.createLinearTransform(voxelSize=VOXEL)
    field = None
    for piece, (p, faces, _) in parts:
        # a ring drawn to a point leaves faces of no area, which have no side to be on
        area = np.linalg.norm(np.cross(p[faces[:, 1]] - p[faces[:, 0]], p[faces[:, 2]] - p[faces[:, 0]]), axis=1)
        grid = openvdb.FloatGrid.createLevelSetFromPolygons(
            p.astype(np.float32),
            triangles=faces[area > 1e-9].astype(np.uint32),
            transform=frame,
            halfWidth=reach / VOXEL,
        )
        one = np.empty(size, dtype=np.float32)
        grid.copyToArray(one, ijk=tuple(int(v) for v in low))
        if piece.get("cut"):
            field = np.maximum(field, -one)
        elif field is None:
            field = one
        else:
            join = piece.get("join", JOIN)
            near = np.maximum(join - np.abs(field - one), 0) / join
            field = np.minimum(field, one) - near * near * join / 4
    whole = openvdb.FloatGrid(float(field.max()))
    whole.copyFromArray(field, ijk=tuple(int(v) for v in low))
    whole.transform = frame
    p, triangles, quads = whole.convertToPolygons(isovalue=0.0)
    return p, [tuple(map(int, f)) for f in triangles] + [tuple(map(int, f)) for f in quads]


def mesh(name, points, faces):
    data = bpy.data.meshes.new(name)
    data.from_pydata([tuple(map(float, p)) for p in points], [], [tuple(map(int, f)) for f in faces])
    data.update()
    thing = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(thing)
    return thing


def points_of(thing):
    out = np.empty(len(thing.data.vertices) * 3)
    thing.data.vertices.foreach_get("co", out)
    return out.reshape(-1, 3)


def thinned(name, points, faces, many):
    """the skin thinned to about `many` points, each as lit as the skin was there before"""
    whole = mesh(name + "_whole", points, faces)
    tree = BVHTree.FromObject(whole, bpy.context.evaluated_depsgraph_get())
    normals = np.array([tuple(v.normal) for v in whole.data.vertices])
    thing = mesh(name, points, faces)
    less = thing.modifiers.new("less", "DECIMATE")
    less.ratio = min(1.0, many * 2 / (len(faces) * 2))
    bpy.context.view_layer.objects.active = thing
    bpy.ops.object.modifier_apply(modifier="less")
    lit = []
    for p in points_of(thing):
        where, _, face, _ = tree.find_nearest(Vector(p))
        corners = list(whole.data.polygons[face].vertices)
        near = 1 / (np.linalg.norm(points[corners] - np.array(where), axis=1) + 1e-4)
        lit.append(tuple((normals[corners] * near[:, None]).sum(0) / near.sum()))
    for face in thing.data.polygons:
        face.use_smooth = True
    thing.data.normals_split_custom_set_from_vertices(lit)
    thing.data.validate()
    bpy.data.objects.remove(whole)
    return thing


def openness(points, normals, tree):
    """how much of the sky over each point nothing of the monster hides, 0 to 1"""
    golden = math.pi * (3 - math.sqrt(5))
    up = [(1 - (i + 0.5) / RAYS, i * golden) for i in range(RAYS)]
    rays = [Vector((math.cos(a) * math.sqrt(1 - z * z), math.sin(a) * math.sqrt(1 - z * z), z)) for z, a in up]
    out = []
    for p, n in zip(points, normals, strict=True):
        n = Vector(n).normalized()
        turn = Vector((0, 0, 1)).rotation_difference(n)
        seen = total = 0.0
        for ray in rays:
            _, _, _, far = tree.ray_cast(Vector(p) + n * 0.08, turn @ ray, FAR)
            total += ray.z
            seen += ray.z * (1 if far is None else (far / FAR) ** 2)
        out.append(seen / total)
    return np.array(out)


def painted(thing, colours):
    layer = thing.data.color_attributes.new("Color", "FLOAT_COLOR", "POINT")
    layer.data.foreach_set("color", np.c_[colours, np.ones(len(colours))].ravel().astype(np.float32))
    thing.data.color_attributes.render_color_index = 0


def nearest_colours(points, fleshy):
    """the colour of the piece nearest each point, where it is nearest"""
    offsets, all_points, all_faces, all_colours = 0, [], [], []
    for p, faces, colours in fleshy:
        all_points.append(p)
        all_faces.append(faces + offsets)
        all_colours.append(colours)
        offsets += len(p)
    p, faces, colours = np.concatenate(all_points), np.concatenate(all_faces), np.concatenate(all_colours)
    tree = BVHTree.FromPolygons([tuple(v) for v in p], [tuple(map(int, f)) for f in faces])
    out = []
    for q in points:
        where, _, face, _ = tree.find_nearest(Vector(q))
        corners = faces[face]
        near = 1 / (np.linalg.norm(p[corners] - np.array(where), axis=1) + 1e-4)
        out.append((colours[corners] * near[:, None]).sum(0) / near.sum())
    return np.array(out)


def parts_of(said):
    """each part's skin, its flesh grown together and thinned, with the pieces it grew of; and the teeth in it"""
    by_part, skins, hard = {}, {}, []
    for piece in said["pieces"]:
        if piece["part"] != "legR":
            by_part.setdefault(piece["part"], []).append((piece, surface(piece)))
    for part, both in by_part.items():
        # the slits last: they are cut out of what has grown
        flesh = sorted((b for b in both if not b[0].get("hard")), key=lambda b: bool(b[0].get("cut")))
        points, faces = grown(flesh)
        skins[part] = thinned(part, points, faces, POINTS[KIND][part]), [laid for _, laid in flesh]
        hard += [(part, mesh(part, p, f), c) for piece, (p, f, c) in both if piece.get("hard")]
    return skins, hard


def tree_of(things):
    """what hides the sky from a point: all of the monster as it stands at rest, its right leg aside"""
    corners, faces = [], []
    for thing in things:
        first = len(corners)
        corners += [tuple(p) for p in points_of(thing)]
        faces += [tuple(first + v for v in f.vertices) for f in thing.data.polygons]
    return BVHTree.FromPolygons(corners, faces)


def shaded(thing, colours, tree):
    for face in thing.data.polygons:
        face.use_smooth = True
    normals = [tuple(v.normal) for v in thing.data.vertices]
    painted(thing, colours * (DARK + (1 - DARK) * openness(points_of(thing), normals, tree))[:, None])


def joined(things, name, joint):
    """a part's things as one mesh laid about its joint"""
    bpy.ops.object.select_all(action="DESELECT")
    for thing in things:
        thing.select_set(True)
    bpy.context.view_layer.objects.active = things[0]
    if len(things) > 1:
        bpy.ops.object.join()
    whole = things[0]
    whole.name = whole.data.name = name
    x, y, z = joint
    for v in whole.data.vertices:
        v.co -= Vector((x, -z, y))
    whole.location = (x, -z, y)
    print(name, len(whole.data.vertices), "points", len(whole.data.polygons), "faces")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    said = pieces()
    skins, hard = parts_of(said)
    tree = tree_of([thing for thing, _ in skins.values()] + [thing for _, thing, _ in hard])
    for thing, flesh in skins.values():
        shaded(thing, nearest_colours(points_of(thing), flesh), tree)
    for _, thing, colours in hard:
        shaded(thing, colours, tree)
    for part, (skin, _) in skins.items():
        joined([skin] + [thing for of, thing, _ in hard if of == part], part, said["pivots"][part])
    bpy.ops.export_scene.gltf(
        filepath=OUT,
        export_format="GLB",
        export_apply=True,
        export_yup=True,
        export_materials="NONE",
        export_vertex_color="ACTIVE",
        export_all_vertex_colors=True,
        export_animations=False,
    )
    print(OUT, Path(OUT).stat().st_size, "bytes")


main()
