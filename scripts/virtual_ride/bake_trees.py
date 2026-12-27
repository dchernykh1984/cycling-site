"""Bakes the desktop app's trees (issues #618, #741): blender -b -P bake_trees.py -- <models dir> <out dir> [names...]

Each tree -- a model as it is, or one put together from a model's parts -- is drawn in thin upright slabs from three
sides, the slabs set into one picture: the app stands them where they were cut (desktop/page/trees.js, SLICED and
GROWN, whose reach is this script's "reach" over its "tall"). A piece of a vineyard's row is drawn from its side and
across it (ROW). The models are Poly Haven's (CC0), each in <models dir>/<id>/ as its 1k glTF with the files it names
(https://api.polyhaven.com/files/<id>), refused if their bytes are not the ones pinned in SHA256; a palm is drawn
here. A kind a route's data plants (js/roadside.js GROWS) has its leaves toned until its picture's crown is, in the
mean, the web's colour of that kind: a tree far off, still the web's, and one near by agree. Run in Blender 5.3; the
pictures go to desktop/page/textures/trees/.
"""

import hashlib
import json
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :]
MODELS, OUT, ONLY = ARGS[0], ARGS[1], ARGS[2:]
SIDES, SLABS = 3, 2
ROW = 3  # metres of a vineyard's row in one piece of it (js/roadside.js VINE_M)
TRIES = 3  # how many times a crown's colour is put right before it is drawn
SAMPLES = 48
TRUNK_SHARE = 0.15  # so much of a tree's height, from the ground, is its trunk alone
LEAF = 0.05  # how much greener than grey a leaf is, of its light: bark is under it
# each model's glTF and the files it names, in its own order: the SHA-256 of all their bytes together
SHA256 = {
    "didelta_spinosa": "7abba4bad853e1cac6726a50cbf5c083fdfd2d044596f604922a90d6739b3454",
    "fir_sapling": "6c12629afb0b73d511daa23823f15aeff496958fd38bbce59fe5dc56d4fe1c73",
    "island_tree_01": "7f94f5180e9496e38e954b5d4cd59b5c8e20209d7bc3e16da3d8650aa694bf64",
    "island_tree_02": "fd148b46e293773baf47e988e9045e372f404c20552714295d0a50fcbb96eb77",
    "pine_sapling_small": "c9f024d1216ed2983d06ba3694ce2a3819e50541d4efbb9e0ad5d91228542e34",
    "searsia_lucida": "743db7b289869bdf8d21ce0737ed707095e88693dc83e3b8406d1d935d6402a7",
}


def clean():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    back = world.node_tree.nodes["Background"]
    back.inputs[0].default_value = (1, 1, 1, 1)
    back.inputs[1].default_value = 0.85
    sun = bpy.data.lights.new("s", "SUN")
    sun.energy = 1.6
    lamp = bpy.data.objects.new("s", sun)
    scene.collection.objects.link(lamp)
    lamp.rotation_euler = (math.radians(25), 0, math.radians(40))
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.film_transparent = True
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    return scene


def load(name):
    before = set(bpy.context.scene.objects)
    source = Path(MODELS, name, f"{name}_1k.gltf")
    whole = hashlib.sha256(source.read_bytes())
    model = json.loads(source.read_text())
    for part in model["buffers"] + model["images"]:
        whole.update((source.parent / part["uri"]).read_bytes())
    if whole.hexdigest() != SHA256.get(name):
        raise SystemExit(f"{source}: not the pinned files, {whole.hexdigest()}")
    bpy.ops.import_scene.gltf(filepath=str(source))
    return sorted((o for o in bpy.context.scene.objects if o not in before and o.type == "MESH"), key=lambda o: o.name)


def foot(obj):
    """where a plant stands: the middle of its lowest points, in its own frame"""
    pts = np.empty(len(obj.data.vertices) * 3)
    obj.data.vertices.foreach_get("co", pts)
    pts = pts.reshape(-1, 3)
    up = 1 if abs(obj.matrix_world.to_3x3()[2][1]) > 0.5 else 2  # glTF's y up comes as a turned object
    low = pts[:, up].min()
    near = pts[pts[:, up] < low + 0.03]
    base = near.mean(axis=0)
    base[up] = low
    return Vector(base), up, pts[:, up].max() - low


def copy_of(obj, matrix, hold):
    twin = bpy.data.objects.new(obj.name + ".i", obj.data)
    hold.objects.link(twin)
    twin.matrix_world = matrix
    return twin


def along(direction):
    """a turn that lays a plant's up along a direction"""
    return Vector((0, 0, 1)).rotation_difference(Vector(direction).normalized()).to_matrix().to_4x4()


def laid(part, base, at, way, size, spin):
    """where a plant stands laid along a way: its foot at a point, so many times its size, spun round itself"""
    own = part.matrix_world.to_3x3().to_4x4()  # the import's turn, its place left out
    return (
        Matrix.Translation(at)
        @ along(way)
        @ Matrix.Rotation(spin, 4, "Z")
        @ Matrix.Scale(size, 4)
        @ own
        @ Matrix.Translation(-base)
    )


def trunk(height, low, high, material, hold):
    bpy.ops.mesh.primitive_cone_add(vertices=12, radius1=low, radius2=high, depth=height, location=(0, 0, height / 2))
    stem = bpy.context.active_object
    stem.data.materials.append(material)
    return stem


def spruce(seed, height=16.0, wide=2.9, step=0.5, boughs=6):
    """a Tian Shan spruce of fir saplings as its boughs: narrow, dense, drooping, its crown down to near the ground"""
    rnd = random.Random(seed)  # noqa: S311 -- a tree's shape, the same on every run
    scene = clean()
    parts = load("fir_sapling")
    hold = scene.collection
    made = []
    feet = [foot(p) for p in parts]
    made.append(trunk(height, 0.24, 0.03, parts[0].data.materials[0], hold))
    h = 1.1
    while h < height - 0.5:
        share = (h - 1.1) / (height - 1.6)
        reach = wide * (1 - share) ** 0.85 + 0.3
        droop = math.radians(28 - 22 * share + rnd.uniform(-5, 5))
        turn = rnd.uniform(0, math.tau)
        for layer, part_of in ((1.0, boughs), (0.5, boughs - 2)):
            for k in range(part_of):
                which = rnd.randrange(len(parts))
                base, _, tall = feet[which]
                a = turn + k * math.tau / part_of + rnd.uniform(-0.25, 0.25) + (0.4 if layer < 1 else 0)
                way = (math.cos(a) * math.cos(droop), math.sin(a) * math.cos(droop), -math.sin(droop))
                size = reach * layer * rnd.uniform(0.85, 1.12) / tall
                at = (0, 0, h + rnd.uniform(-0.1, 0.1))
                made.append(
                    copy_of(parts[which], laid(parts[which], base, at, way, size, rnd.uniform(0, math.tau)), hold)
                )
        h += step * rnd.uniform(0.85, 1.2)
    base, _, tall = feet[0]
    made.append(copy_of(parts[0], laid(parts[0], base, (0, 0, height - 1.3), (0, 0, 1), 1.25 / tall, 0), hold))
    for p in parts:
        p.hide_render = True
    return scene, made


def crown_of(tree):
    """a tree's leaves and twigs without its trunk and limbs, as a mesh of its own, and where its middle is"""
    import bmesh

    mesh = tree.data.copy()
    stem = [i for i, m in enumerate(mesh.materials) if not m.name.endswith(("_leaves", "_branches"))]
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.material_index in stem], context="FACES")
    bm.to_mesh(mesh)
    bm.free()
    crown = bpy.data.objects.new(tree.name + ".crown", mesh)
    crown.matrix_world = tree.matrix_world
    pts = points_of([crown])
    return crown, pts.min(axis=0), pts.max(axis=0)


def of_crowns(places, height, low, high=0.05):
    """a tree of a trunk and the island tree's crowns set on it: places are each crown's (x, y, z, size, squeeze)"""
    scene = clean()
    tree = load("island_tree_02")[0]
    crown, lo, hi = crown_of(tree)
    mid = (lo + hi) / 2
    made = [trunk(height, low, high, tree.data.materials[0], scene.collection)]
    rnd = random.Random(len(places))  # noqa: S311 -- a tree's shape, the same on every run
    for x, y, z, size, squeeze in places:
        m = (
            Matrix.Translation((x, y, z))
            @ Matrix.Rotation(rnd.uniform(0, math.tau), 4, "Z")
            @ Matrix.Diagonal((size * squeeze, size * squeeze, size, 1))
            @ Matrix.Translation(-Vector(mid))
            @ tree.matrix_world
        )
        made.append(copy_of(crown, m, scene.collection))
    tree.hide_render = True
    return scene, made


def poplar():
    """a Lombardy poplar: a tall narrow spindle of leaves on upright twigs"""
    places, z = [], 3.2
    while z < 19:
        share = (z - 3.2) / 15.8
        places.append((0, 0, z, 1.25, (0.42 + 0.3 * math.sin(math.pi * min(1, share * 1.25 + 0.12))) * 0.8))
        z += 1.25
    return of_crowns(places, 19.5, 0.34)


def round_tree():
    """an elm's round crown on a short trunk"""
    ring = [
        (math.cos(a) * 1.9, math.sin(a) * 1.9, 3.9 + 0.5 * math.sin(a * 2), 1.15, 0.8)
        for a in (0.3, 1.6, 2.9, 4.1, 5.3)
    ]
    return of_crowns([(0, 0, 4.3, 1.3, 0.85), (0, 0, 5.9, 1.2, 0.8), *ring], 5.3, 0.3, 0.12)


def stem(points, radii, material, hold, sides=9, grain=1.0):
    """a trunk or a limb: a tube through points, as thick at each as radii say, its bark by the metre (grain: so many
    times its picture to one)"""
    verts, faces, uvs, run = [], [], [], 0.0
    for i, (x, y, z) in enumerate(points):
        a, b = Vector(points[max(0, i - 1)]), Vector(points[min(len(points) - 1, i + 1)])
        turn = (b - a).to_track_quat("Z", "Y")
        run += (Vector(points[i]) - Vector(points[max(0, i - 1)])).length
        for k in range(sides + 1):
            t = k * math.tau / sides
            verts.append(Vector((x, y, z)) + turn @ Vector((math.cos(t) * radii[i], math.sin(t) * radii[i], 0)))
            uvs.append((k / sides, run * grain))
        if i:
            at = (i - 1) * (sides + 1)
            faces += [(at + k, at + k + 1, at + k + sides + 2, at + k + sides + 1) for k in range(sides)]
    mesh = bpy.data.meshes.new("stem")
    mesh.from_pydata(verts, [], faces)
    mesh.uv_layers.new().data.foreach_set("uv", [c for f in faces for v in f for c in uvs[v]])
    mesh.polygons.foreach_set("use_smooth", [True] * len(faces))
    mesh.materials.append(material)
    tube = bpy.data.objects.new("stem", mesh)
    hold.objects.link(tube)
    return tube


def elm(seed, tall=13.0, bare=3.4, wide=3.9):
    """a street's tall tree, an elm or a maple: a trunk bare to over a rider's head, limbs climbing from it, and an egg
    of leaves, the island tree's crowns in storeys at the limbs' ends"""
    rnd = random.Random(seed)  # noqa: S311 -- a tree's shape, the same on every run
    scene = clean()
    tree = load("island_tree_02")[0]
    crown, lo, hi = crown_of(tree)
    bark, half = tree.data.materials[0], 2.5  # half a crown's width, metres
    bend = [
        Vector((0.25 * math.sin(2.4 * t + seed), 0.25 * math.sin(1.9 * t), t * (tall - 1.2)))
        for t in (k / 8 for k in range(9))
    ]
    bend = [p - Vector((bend[0].x, bend[0].y, 0)) for p in bend]
    made = [stem(bend, [0.25 * (1 - 0.85 * k / 8) for k in range(9)], bark, scene.collection, grain=0.12)]

    def leaves(at, size, squeeze):
        turn = Matrix.Rotation(rnd.uniform(0, math.tau), 4, "Z")
        spot = Matrix.Translation(at) @ turn @ Matrix.Diagonal((size * squeeze, size * squeeze, size, 1))
        made.append(
            copy_of(crown, spot @ Matrix.Translation(-Vector((lo + hi) / 2)) @ tree.matrix_world, scene.collection)
        )

    z = bare + 1.1
    while z < tall - 0.9:
        share = (z - bare) / (tall - bare)
        across, on = wide * math.sin(math.pi * (0.16 + 0.8 * share)) ** 0.6, bend[min(8, round(z / (tall - 1.2) * 8))]
        size, turn = rnd.uniform(0.8, 1.0), rnd.uniform(0, math.tau)
        out = max(0, across - half * size * 0.72)
        for k in range(5 if out > 1 else 3 if out > 0.4 else 0):
            a = turn + k * math.tau / (5 if out > 1 else 3) + rnd.uniform(-0.3, 0.3)
            at = Vector((on.x + math.cos(a) * out, on.y + math.sin(a) * out, z + rnd.uniform(-0.45, 0.45)))
            root = Vector((on.x * 0.8, on.y * 0.8, max(bare - 0.4, at.z - 1.2 - 0.5 * out)))
            limb = [root.lerp(at, t) + Vector((0, 0, 0.25 * out * math.sin(math.pi * t))) for t in (0, 0.35, 0.7, 1)]
            made.append(stem(limb, [0.085, 0.065, 0.045, 0.02], bark, scene.collection, 5))
            leaves(at, size * rnd.uniform(0.9, 1.1), 0.72)
        leaves(Vector((on.x, on.y, z)), 0.95, 0.6 if out > 1 else 0.5)
        z += 1.35
    leaves(Vector((bend[8].x, bend[8].y, tall - 1.1)), 0.85, 0.42)
    tree.hide_render = True
    return scene, made


def pine(seed, tall, bare, limbs, reach, rise, shape, thick=0.17, lean=0.3, spray=1.1, lift=0.35, pale=(1, 1, 1)):
    """a pine of small pines as its sprays: a trunk bare to a height, and from there limbs, their needles at their ends

    rise: how steeply a limb climbs, degrees at the crown's foot and at its top; shape: how much of reach a limb has at
    a share of the crown's height; spray: a spray's length, metres; lift: how much steeper than its limb it climbs;
    pale: how much lighter its bark is than the small pines', channel by channel
    """
    rnd = random.Random(seed)  # noqa: S311 -- a tree's shape, the same on every run
    scene = clean()
    hold = scene.collection
    parts = load("pine_sapling_small")
    feet = [foot(p) for p in parts]
    bark = parts[0].data.materials[0]
    leaning(bark).default_value = pale
    top = tall - 0.7
    bend = [Vector((lean * t**1.6, 0.4 * lean * math.sin(t * 4), t * top)) for t in (k / 8 for k in range(9))]
    made = [stem(bend, [thick * (1 - 0.8 * k / 8) for k in range(9)], bark, hold)]

    def on_trunk(z):
        k = min(7, int(z / top * 8))
        return bend[k].lerp(bend[k + 1], z / top * 8 - k)

    def sprayed(at, turn, up, size):
        which = rnd.randrange(len(parts))
        base, _, high = feet[which]
        way = (math.cos(turn) * math.cos(up), math.sin(turn) * math.cos(up), math.sin(up))
        spot = laid(parts[which], base, at, way, size * rnd.uniform(0.85, 1.15) / high, rnd.uniform(0, math.tau))
        made.append(copy_of(parts[which], spot, hold))

    for k in range(limbs):
        share = (k + rnd.uniform(0.1, 0.9)) / limbs
        root = on_trunk(bare + (tall - 1.0 - bare) * share)
        turn, up = k * 2.4 + rnd.uniform(-0.5, 0.5), math.radians(rise[0] + (rise[1] - rise[0]) * share)
        long = reach * shape(share) * rnd.uniform(0.7, 1.1) - spray * 0.6
        if long < 0.3:
            sprayed(root, turn, up + lift, spray)
            continue
        way = Vector((math.cos(turn) * math.cos(up), math.sin(turn) * math.cos(up), math.sin(up)))
        sag = Vector((0, 0, rnd.uniform(0.0, 0.2) * long))
        across = Vector((-math.sin(turn), math.cos(turn), 0)) * rnd.uniform(-0.2, 0.2) * long
        out = [root + way * long * t + sag * t * t + across * math.sin(t * math.pi) for t in (0, 0.25, 0.5, 0.75, 1)]
        made.append(stem(out, [thick * r for r in (0.36, 0.28, 0.21, 0.14, 0.07)], bark, hold, 5))
        # its sprays: thick at its end, fewer back along it, to both sides
        for t in (1.0, 1.0, 1.0, 0.85, 0.8, 0.68, 0.6, 0.45):
            if long * t < 0.4:
                continue  # none against the trunk
            at = out[int(t * 4)].lerp(out[min(4, int(t * 4) + 1)], t * 4 - int(t * 4))
            side = rnd.choice((-1, 1)) * rnd.uniform(0.15, 1.0)
            sprayed(at, turn + side, up + rnd.uniform(0.2, 1.8) * lift, spray * (1.05 if t > 0.7 else 0.85))
    for k in range(7):
        sprayed(on_trunk(top - 0.12 * k), k * 2.4, math.radians(75 - 8 * k), spray * 0.95)
    for p in parts:
        p.hide_render = True
    return scene, made


def cypress(seed, height=10.3, wide=0.9):
    """a Mediterranean cypress: a narrow dark spindle of fir saplings set all but upright round its trunk"""
    rnd = random.Random(seed)  # noqa: S311 -- a tree's shape, the same on every run
    scene = clean()
    parts = load("fir_sapling")
    hold = scene.collection
    feet = [foot(p) for p in parts]
    made = [trunk(height - 0.6, 0.16, 0.02, parts[0].data.materials[0], hold)]
    h = 0.15
    while h < height - 1.1:
        share = h / (height - 1.1)
        across = wide * (0.55 + 0.45 * min(1, share / 0.3)) * (1 - share**2.2) + 0.1
        for k in range(10):
            which = rnd.randrange(len(parts))
            base, _, tall = feet[which]
            a = h * 5 + k * math.tau / 10 + rnd.uniform(-0.3, 0.3)
            size = rnd.uniform(0.9, 1.2)
            tilt = math.radians(rnd.uniform(6, 16))
            out = max(0.02, across - 0.42) * rnd.uniform(0.8, 1.05)
            at = (math.cos(a) * out, math.sin(a) * out, h + rnd.uniform(-0.15, 0.15))
            way = (math.cos(a) * math.sin(tilt), math.sin(a) * math.sin(tilt), math.cos(tilt))
            spot = laid(parts[which], base, at, way, size / tall, rnd.uniform(0, math.tau))
            made.append(copy_of(parts[which], spot @ thinned(parts[which], 0.75), hold))
        h += 0.34
    base, _, tall = feet[0]
    top = laid(parts[0], base, (0, 0, height - 1.35), (0, 0, 1), 1.35 / tall, 0)
    made.append(copy_of(parts[0], top @ thinned(parts[0], 0.6), hold))
    for p in parts:
        p.hide_render = True
    return scene, made


def thinned(part, by):
    """a plant drawn in across its own up"""
    base, up, _ = foot(part)
    return (
        Matrix.Translation(base)
        @ Matrix.Diagonal([1 if k == up else by for k in range(3)] + [1])
        @ Matrix.Translation(-base)
    )


def olive():
    """an old olive: the island tree with the thick trunk as it stands, its leaves toned grey green"""
    return whole("island_tree_01")


def citrus():
    """an orange tree: a dense round crown, the short trunk seen under it -- leaves at the ground showed the picture's
    squares as a cross there"""
    places = [(0, 0, 1.75, 0.82, 0.92), (0, 0, 2.3, 0.56, 0.95)]
    for k in range(7):
        a = k * math.tau / 7
        places.append((math.cos(a) * 0.8, math.sin(a) * 0.8, 1.4 + 0.4 * (k % 2), 0.55, 0.8))
    return of_crowns(places, 1.7, 0.1, 0.05)


def bush(seed, stems, wide):
    """a rounded bush of the shiny-leaved shrub's plants leaning out from one foot, its leaves down to the ground"""
    rnd = random.Random(seed)  # noqa: S311 -- a bush's shape, the same on every run
    scene = clean()
    parts = load("searsia_lucida")
    feet = [foot(p) for p in parts]
    made = []
    for k in range(stems):
        which = rnd.randrange(4)
        base, _, tall = feet[which]
        a = k * 2.4 + rnd.uniform(-0.3, 0.3)
        tilt = math.radians(66) * (k / max(1, stems - 1)) ** 0.7
        way = (math.cos(a) * math.sin(tilt), math.sin(a) * math.sin(tilt), math.cos(tilt))
        size = (1.0 + (wide - 1.0) * math.sin(tilt)) * rnd.uniform(0.85, 1.1)
        spot = laid(parts[which], base, (0, 0, -0.04), way, size / tall, rnd.uniform(0, math.tau))
        made.append(copy_of(parts[which], spot, scene.collection))
    for p in parts:
        p.hide_render = True
    return scene, made


def plain(name, colour, rough=0.6):
    """a material of one colour"""
    made = bpy.data.materials.new(name)
    made.use_nodes = True
    shader = next(n for n in made.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Roughness"].default_value = rough
    return made


def blades(name, triangles, material, hold):
    """leaves drawn here, each a few triangles, as one mesh"""
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(
        [p for t in triangles for p in t], [], [(k, k + 1, k + 2) for k in range(0, 3 * len(triangles), 3)]
    )
    mesh.materials.append(material)
    leaf = bpy.data.objects.new(name, mesh)
    hold.objects.link(leaf)
    return leaf


def arched(start, turn, up, long, droop, steps=12):
    """a leaf's rib: from where it starts, climbing up radians and bending down by droop over its length"""
    points, at = [Vector(start)], Vector(start)
    for k in range(steps):
        a = up - droop * ((k + 0.5) / steps) ** 1.3
        at = at + Vector((math.cos(turn) * math.cos(a), math.sin(turn) * math.cos(a), math.sin(a))) * (long / steps)
        points.append(at.copy())
    return points


def feather(rib, turn, leaf, pairs, rnd):
    """a date palm's leaf: narrow leaflets to both sides of its rib, raised in a V, longest before its middle"""
    out, across = [], Vector((-math.sin(turn), math.cos(turn), 0))
    for k in range(pairs):
        t = 0.12 + 0.88 * k / pairs
        i = min(len(rib) - 2, int(t * (len(rib) - 1)))
        ahead = (rib[i + 1] - rib[i]).normalized()
        at = rib[i].lerp(rib[i + 1], t * (len(rib) - 1) - i)
        over = across.cross(ahead) * -1
        for side in (-1, 1):
            long = leaf * math.sin(math.pi * (0.14 + 0.8 * t)) * rnd.uniform(0.85, 1.1)
            way = (across * side * 0.8 + ahead * 0.65 + over * rnd.uniform(0.15, 0.4)).normalized()
            tip = at + way * long - Vector((0, 0, 0.18 * long))
            out.append((at - ahead * 0.016, at + ahead * 0.016, tip))
    return out


def fan(rib, turn, size, rnd, parts=26):
    """a fan palm's leaf at its stalk's end: narrow parts spread round it, their ends hanging"""
    at, ahead = rib[-1], (rib[-1] - rib[-2]).normalized()
    across, out, roll = Vector((-math.sin(turn), math.cos(turn), 0)), [], rnd.uniform(-0.8, 0.8)
    across = across * math.cos(roll) + across.cross(ahead) * math.sin(roll)  # no two of a crown lie alike
    for k in range(parts):
        a = math.radians(-115 + 230 * (k + 0.5) / parts)
        way = ahead * math.cos(a) + across * math.sin(a)
        side = across * math.cos(a) - ahead * math.sin(a)
        long = size * rnd.uniform(0.85, 1.05) * (0.8 + 0.2 * math.cos(a))
        mid = at + way * long * 0.62
        tip = at + way * long - Vector((0, 0, 0.22 * long))
        w = 0.62 * long * math.tan(math.radians(115 / parts)) * 1.05
        out += [(at, mid - side * w, mid + side * w), (mid - side * w, tip, mid + side * w)]
    return out


def palm(kind, tall=8.4, crown=6.3):
    """a palm by the sea, drawn here: a date palm's feathers over a trunk of cut leaves' stumps, or a fan palm's fans
    over the skirt of its dead ones"""
    rnd = random.Random(kind)  # noqa: S311 -- a tree's shape, the same on every run
    scene = clean()
    hold = scene.collection
    green, dead, wood = (
        plain("palm_leaves", (0.09, 0.14, 0.04)),
        plain("palm_dead", (0.23, 0.15, 0.08)),
        plain("palm_wood", (0.12, 0.085, 0.06), 0.9),
    )
    made = [stem([(0, 0, 0), (0.05, 0, 2), (0.08, 0.02, 4.2), (0.04, 0, crown)], [0.25, 0.19, 0.18, 0.2], wood, hold)]
    stumps = []
    for k in range(230):  # what is left of cut leaves, in a spiral up the trunk
        z, a = 0.1 + (crown - 0.15) * k / 230, k * 2.4
        root = Vector((math.cos(a), math.sin(a), 0)) * 0.17 + Vector((0.07 * math.sin(z / 2), 0, z))
        side = Vector((-math.sin(a), math.cos(a), 0)) * 0.075
        tip = root + Vector((math.cos(a) * 0.12, math.sin(a) * 0.12, 0.17))
        stumps += [(root - side, root + side, tip), (root - side, tip, root + Vector((0, 0, 0.1)))]
    made.append(blades("stumps", stumps, plain("palm_stumps", (0.2, 0.15, 0.1), 0.9), hold))
    fresh, dry, ribs = [], [], []
    leaves = 46 if kind == "date" else 40
    for k in range(leaves):
        share, turn = k / leaves, k * 2.4 + rnd.uniform(-0.2, 0.2)  # from the newest, upright, to the oldest, hanging
        start = (0.04 + 0.1 * math.cos(turn), 0.1 * math.sin(turn), crown + 0.1 - 0.25 * share)
        up = math.radians(82 - 98 * share + rnd.uniform(-6, 6))
        if kind == "date":
            rib = arched(start, turn, up, rnd.uniform(2.4, 2.75), math.radians(62 + rnd.uniform(-10, 14)))
            (dry if share > 0.93 else fresh).extend(feather(rib, turn, 0.46, 56, rnd))
        else:
            rib = arched(start, turn, up, rnd.uniform(1.0, 1.25), math.radians(30))
            (dry if share > 0.86 else fresh).extend(fan(rib, turn, 1.15, rnd))
        ribs.append(stem(rib, [0.03 - 0.022 * i / (len(rib) - 1) for i in range(len(rib))], green, hold, 4))
    if kind == "fan":
        for k in range(46):  # the skirt
            turn = k * 2.4
            start = (0.04 + 0.16 * math.cos(turn), 0.16 * math.sin(turn), crown - 0.1 - 1.3 * (k / 46))
            rib = arched(start, turn, math.radians(rnd.uniform(-62, -40)), 0.6, math.radians(32), 5)
            dry += fan(rib, turn, 0.85, rnd, 18)
    made += [blades("fresh", fresh, green, hold), blades("dry", dry, dead, hold), *ribs]
    low, high = points_of(made)[:, 2].min(), points_of(made)[:, 2].max()
    if abs(high - low - tall) > 0.4:
        print("NOTE a palm", round(high - low, 2), "m tall, not", tall)
    return scene, made


def vine(seed):
    """ROW metres of a vineyard's row along y: low bushes of vine, no wires, their leaves meeting along it"""
    rnd = random.Random(seed)  # noqa: S311 -- a row's shape, the same on every run
    scene = clean()
    parts = load("didelta_spinosa")
    feet = [foot(p) for p in parts]
    made = []
    for k in range(7):
        y = -ROW / 2 + ROW * (k + 0.5) / 7
        which = rnd.choice((0, 1))
        base, _, tall = feet[which]
        way = (rnd.uniform(-0.25, 0.25), rnd.uniform(-0.25, 0.25), 1)
        spot = laid(parts[which], base, (0, y, 0), way, rnd.uniform(0.95, 1.25) / tall, rnd.uniform(0, math.tau))
        # a row goes on past its piece's ends: what leans over one comes in at the other
        for on in (-ROW, 0, ROW):
            made.append(copy_of(parts[which], Matrix.Translation((0, on, 0)) @ spot, scene.collection))
    for p in parts:
        p.hide_render = True
    return scene, made


def whole(name):
    scene = clean()
    return scene, load(name)


def points_of(objs):
    """a sample of the tree's points where they stand"""
    out = []
    for o in objs:
        n = len(o.data.vertices)
        pts = np.empty(n * 3)
        o.data.vertices.foreach_get("co", pts)
        pts = pts.reshape(-1, 3)[:: max(1, n // 3000)]
        m = np.array(o.matrix_world)
        out.append(pts @ m[:3, :3].T + m[:3, 3])
    return np.vstack(out)


def spread(pixels):
    """the colour of the picture's edge carried out into what is see-through, so a far tree's edge is not dark"""
    rgb, a = pixels[..., :3].copy(), pixels[..., 3]
    known = a > 0.5
    for _ in range(24):
        if known.all():
            break
        total, count = np.zeros_like(rgb), np.zeros(a.shape)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            total += np.roll(rgb * known[..., None], (dy, dx), (0, 1))
            count += np.roll(known, (dy, dx), (0, 1))
        fill = (~known) & (count > 0)
        rgb[fill] = total[fill] / count[fill][:, None]
        known = known | fill
    return np.dstack([rgb, a])


def shot(scene, eye, at, turn, near, far, size):
    """what stands between near and far metres ahead of a point, looking the way it is turned, as its pixels"""
    eye.location = at
    eye.rotation_euler = (math.pi / 2, 0, turn + math.pi / 2)
    eye.data.clip_start, eye.data.clip_end = near, far
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = f"{OUT}/_shot.png"
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(scene.render.filepath)
    px = np.empty(size[0] * size[1] * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    Path(scene.render.filepath).unlink()  # a slab's own picture is of no use once it is in the sheet
    return spread(px.reshape(size[1], size[0], 4))


def tree_sheet(scene, eye, mid, tall, reach, cell_w, slabs):
    """the tree's slabs, so many from each of SIDES sides, in one picture; each as wide as its reach, as tall as it"""
    eye.data.ortho_scale = max(2 * reach, tall)
    cell_h = round(cell_w * tall / (2 * reach))
    sheet = np.zeros((cell_h * slabs, cell_w * SIDES, 4), dtype=np.float32)
    for side in range(SIDES):
        a = side * math.pi / SIDES
        at = mid + Vector((math.cos(a), math.sin(a), 0)) * (reach + 2)
        for slab in range(slabs):
            near = 2 + slab * 2 * reach / slabs
            px = shot(scene, eye, at, a, near, near + 2 * reach / slabs, (cell_w, cell_h))
            sheet[slab * cell_h : (slab + 1) * cell_h, side * cell_w : (side + 1) * cell_w] = px
    return sheet


# a vine's old wood, and how green is a leaf and how pale a stem of the plant its row is made of, as LEAF has it
VINE_BARK, VINE_LEAF, VINE_STEM = np.array((0.72, 0.58, 0.46)), 0.34, 0.26


def wooded(sheet, want):
    """a vine's stems brown -- the plant they are taken from has them pale green, of one material with its leaves --,
    and what is left as leaves of the wanted colour in the mean"""
    rgb = sheet[..., :3]
    light = rgb.sum(axis=2, keepdims=True)
    green = (3 * rgb[..., 1:2] - light) / np.maximum(light, 1e-3)
    stem = np.clip((VINE_LEAF - green) / (VINE_LEAF - VINE_STEM), 0, 1)
    leaf = leaf_colour(np.dstack([rgb, np.where(stem[..., 0] > 0, 0, sheet[..., 3])]))
    sheet[..., :3] = rgb * (want / leaf) * (1 - stem) + stem * light / 3 * VINE_BARK
    return sheet


def row_sheet(scene, eye, objs, tall, cell_w):
    """a piece of a vineyard's row, ROW metres of it along y: its near half and its far one from its side, and over them
    ROW pieces of it seen along it, the bushes of a metre each -- whole, for a bush cut open is dark inside --, side by
    side"""
    eye.data.ortho_scale = ROW
    cell_h, part = round(cell_w * tall / ROW), cell_w // ROW
    sheet = np.zeros((cell_h * 3, cell_w, 4), dtype=np.float32)
    for half in range(2):
        px = shot(scene, eye, Vector((3, 0, tall / 2)), 0, 2 + half, 3 + half, (cell_w, cell_h))
        sheet[half * cell_h : (half + 1) * cell_h] = px
    eye.data.ortho_scale = max(1, tall)
    along_row = {o: points_of([o])[:, 1].mean() for o in objs}
    for k in range(ROW):
        for o, y in along_row.items():
            o.hide_render = not ROW / 2 - k - 1 <= y < ROW / 2 - k
        px = shot(scene, eye, Vector((0, ROW / 2 + 2, tall / 2)), math.pi / 2, 0.1, ROW + 4, (part, cell_h))
        sheet[2 * cell_h :, k * part : (k + 1) * part] = px
    for o in objs:
        o.hide_render = False
    return sheet


def leaf_colour(sheet):
    """the mean colour of the leaves drawn: what is green rather than bark, as the app tells them too (LEAF)"""
    px = sheet[sheet[..., 3] > 0.5][:, :3]
    return px[(3 * px[:, 1] - px.sum(axis=1)) > LEAF * px.sum(axis=1)].mean(axis=0)


def leaning(material):
    """a gain on a material's own colour, channel by channel: the numbers to set"""
    nodes, links = material.node_tree.nodes, material.node_tree.links
    colour = next(n for n in nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"]
    gain = nodes.new("ShaderNodeVectorMath")
    gain.operation = "MULTIPLY"
    if colour.links:
        links.new(colour.links[0].from_socket, gain.inputs[0])
    else:
        gain.inputs[0].default_value = colour.default_value[:3]
    gain.inputs[1].default_value = (1, 1, 1)
    links.new(gain.outputs[0], colour)
    return gain.inputs[1]


def bake(name, scene, objs, cell_w, toned=None):
    colour, leaves, uncut = toned or (None, None, False)
    pts = points_of(objs)
    if toned:
        pts = pts[pts[:, 2] >= 0]  # it stands on the ground, at nought: what hangs lower is in it
    lo, hi = Vector(pts.min(axis=0)), Vector(pts.max(axis=0))
    tall = hi.z - lo.z
    cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    if uncut:
        cx, cy = pts[pts[:, 2] < TRUNK_SHARE * tall].mean(axis=0)[:2]  # its pictures cross where its trunk stands
    reach = float(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy).max()) * 1.02
    cam = bpy.data.cameras.new("c")
    cam.type = "ORTHO"
    eye = bpy.data.objects.new("c", cam)
    scene.collection.objects.link(eye)
    scene.camera = eye

    # the picture's frame is the tree's own box: as wide as its reach both ways, as tall as it stands
    def drawn(width):
        if name == "vine":
            return row_sheet(scene, eye, objs, tall, width)
        return tree_sheet(scene, eye, Vector((cx, cy, lo.z + tall / 2)), tall, reach, width, 1 if uncut else SLABS)

    if toned:
        # drawn by paths of light, a crown is dark in its depths; and its leaves' own colour is raised or lowered until
        # their mean is the web's of its kind: tried small
        scene.render.engine = "CYCLES"
        scene.cycles.samples = SAMPLES
        want = np.array([int(colour[k : k + 2], 16) / 255 for k in (1, 3, 5)])
        gains = [leaning(m) for m in {s.material for o in objs for s in o.material_slots} if m.name.endswith(leaves)]
        for _ in range(TRIES):
            seen = leaf_colour(drawn(cell_w // 4))
            for gain in gains:
                gain.default_value = [
                    g * (w / v) ** 2.2 for g, w, v in zip(gain.default_value, want, seen, strict=True)
                ]
    sheet = drawn(cell_w)
    if name == "vine":
        sheet = wooded(sheet, want)
    if toned:
        print("TONED", name, "wanted", want.round(3), "is", leaf_colour(sheet).round(3))
    out = bpy.data.images.new(name, sheet.shape[1], sheet.shape[0], alpha=True)
    out.pixels.foreach_set(sheet.ravel())
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.quality = 78
    out.save_render(f"{OUT}/{name}.webp", scene=scene)
    print(
        "BAKED",
        name,
        "sheet",
        sheet.shape[1],
        sheet.shape[0],
        "reach",
        round(reach, 3),
        "tall",
        round(tall, 3),
        "tris",
        sum(len(o.data.polygons) for o in objs),
    )


# a tree's maker, how many pixels wide each of its pictures is, and for a kind of js/roadside.js GROWS its colour there,
# which of its materials (by their names' ends) are its leaves, and whether it is drawn whole from each side instead of
# in slabs: a trunk seen bare, cut into two slabs, stood there twice, and a dense crown was dark where it was cut
PINE, BLACKPINE = ("#5f6f38", ("_twig",), True), ("#34452f", ("_twig",), True)
GREY_BARK, BROWN_BARK = (2.6, 2.9, 3.1), (1.7, 1.6, 1.5)
TREES: dict[str, tuple] = {
    "spruce_a": (lambda: spruce(1), 320),
    "spruce_b": (lambda: spruce(2, height=15.0, wide=2.4, step=0.62, boughs=5), 320),
    "broadleaf_a": (lambda: whole("island_tree_02"), 640),
    "broadleaf_b": (round_tree, 512),
    "poplar": (poplar, 224),
    "elm_a": (lambda: elm(2), 448, ("#4d6730", ("_leaves",), True)),
    "elm_b": (lambda: elm(7, 12.6, 3.3, 4.2), 448, ("#4d6730", ("_leaves",), True)),
    # a Calabrian pine: a trunk bare to a third or half its height, an open, uneven, rounded crown
    "pine_a": (
        lambda: pine(
            11, 9.6, 3.6, 24, 3.0, (2, 50), lambda t: 0.72 + 0.42 * math.sin(3.6 * t) - 0.3 * t, pale=BROWN_BARK
        ),
        560,
        PINE,
    ),
    "pine_b": (
        lambda: pine(
            5, 9.6, 4.5, 18, 3.1, (14, 45), lambda t: 0.66 + 0.4 * math.sin(3.1 * t), lean=-0.3, pale=BROWN_BARK
        ),
        560,
        PINE,
    ),
    # a black pine: old, its limbs level in storeys and its top flat; younger, a cone of limbs climbing
    "blackpine_a": (
        lambda: pine(3, 12.5, 5.2, 24, 3.4, (-6, 6), lambda t: 1.0 - 0.3 * t**3, 0.25, 0.15, 1.2, 0.5, GREY_BARK),
        512,
        BLACKPINE,
    ),
    "blackpine_b": (
        lambda: pine(8, 12.5, 3.6, 34, 3.1, (4, 40), lambda t: 1.0 - 0.7 * t, 0.2, 0.1, pale=GREY_BARK),
        512,
        BLACKPINE,
    ),
    "cypress": (lambda: cypress(4), 320, ("#2f3f2a", ("_twigs",), True)),
    "olive": (olive, 720, ("#7f8a68", ("_leaves",), True)),
    "citrus": (citrus, 640, ("#35501f", ("_leaves",), True)),
    "palm_date": (lambda: palm("date"), 640, ("#5c6f3a", ("_leaves",), True)),
    "palm_fan": (lambda: palm("fan"), 448, ("#5c6f3a", ("_leaves",), True)),
    "vine": (lambda: vine(6), 768, ("#5f7a30", ("didelta_spinosa",), False)),
    "bush_a": (lambda: bush(2, 12, 1.25), 448, ("#5d6638", ("_leaves",), False)),
    "bush_b": (lambda: bush(9, 9, 1.45), 448, ("#5d6638", ("_leaves",), False)),
}
for tree, (make, w, *tone) in TREES.items():
    if ONLY and tree not in ONLY:
        continue
    made_scene, made_objs = make()
    bake(tree, made_scene, made_objs, w, *tone)
