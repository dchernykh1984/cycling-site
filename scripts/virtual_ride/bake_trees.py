"""Bakes the desktop app's trees (issue #618): blender -b -P bake_trees.py -- <models dir> <out dir> [names...]

Each tree -- a model as it is, or one put together from a model's parts -- is drawn in thin upright slabs from three
sides, the slabs set into one picture: the app stands them where they were cut (desktop/page/trees.js, SLICED, whose
reach is this script's "reach" over its "tall"). The models are Poly Haven's (CC0), each in <models dir>/<id>/ as its
1k glTF: fir_sapling and island_tree_02 (https://api.polyhaven.com/files/<id>). Run in Blender 5.3; the pictures go
to desktop/page/textures/trees/.
"""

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
    bpy.ops.import_scene.gltf(filepath=f"{MODELS}/{name}/{name}_1k.gltf")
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
                own = parts[which].matrix_world.to_3x3().to_4x4()  # the import's turn, its place left out
                m = (
                    Matrix.Translation((0, 0, h + rnd.uniform(-0.1, 0.1)))
                    @ along(way)
                    @ Matrix.Rotation(rnd.uniform(0, math.tau), 4, "Z")
                    @ Matrix.Scale(size, 4)
                    @ own
                    @ Matrix.Translation(-base)
                )
                made.append(copy_of(parts[which], m, hold))
        h += step * rnd.uniform(0.85, 1.2)
    base, _, tall = feet[0]
    own = parts[0].matrix_world.to_3x3().to_4x4()
    made.append(
        copy_of(
            parts[0],
            Matrix.Translation((0, 0, height - 1.3)) @ Matrix.Scale(1.25 / tall, 4) @ own @ Matrix.Translation(-base),
            hold,
        )
    )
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


def bake(name, scene, objs, cell_w):
    pts = points_of(objs)
    lo, hi = Vector(pts.min(axis=0)), Vector(pts.max(axis=0))
    cx, cy = (lo.x + hi.x) / 2, (lo.y + hi.y) / 2
    reach = float(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy).max()) * 1.02
    tall = hi.z - lo.z
    cam = bpy.data.cameras.new("c")
    cam.type = "ORTHO"
    eye = bpy.data.objects.new("c", cam)
    scene.collection.objects.link(eye)
    scene.camera = eye
    # the picture's frame is the tree's own box: as wide as its reach both ways, as tall as it stands
    cam.ortho_scale = max(2 * reach, tall)
    cell_h = round(cell_w * tall / (2 * reach))
    scene.render.resolution_x, scene.render.resolution_y = cell_w, cell_h
    sheet = np.zeros((cell_h * SLABS, cell_w * SIDES, 4), dtype=np.float32)
    for side in range(SIDES):
        a = side * math.pi / SIDES
        way = Vector((math.cos(a), math.sin(a), 0))
        eye.location = Vector((cx, cy, lo.z + tall / 2)) + way * (reach + 2)
        eye.rotation_euler = (math.pi / 2, 0, a + math.pi / 2)
        for slab in range(SLABS):
            cam.clip_start = 2 + slab * 2 * reach / SLABS
            cam.clip_end = cam.clip_start + 2 * reach / SLABS
            scene.render.filepath = f"{OUT}/_{name}_{side}_{slab}.png"
            bpy.ops.render.render(write_still=True)
            img = bpy.data.images.load(scene.render.filepath)
            px = np.empty(cell_w * cell_h * 4, dtype=np.float32)
            img.pixels.foreach_get(px)
            bpy.data.images.remove(img)
            Path(scene.render.filepath).unlink()  # a slab's own picture is of no use once it is in the sheet
            sheet[slab * cell_h : (slab + 1) * cell_h, side * cell_w : (side + 1) * cell_w] = spread(
                px.reshape(cell_h, cell_w, 4)
            )
    out = bpy.data.images.new(name, cell_w * SIDES, cell_h * SLABS, alpha=True)
    out.pixels.foreach_set(sheet.ravel())
    scene.render.image_settings.file_format = "WEBP"
    scene.render.image_settings.quality = 78
    out.save_render(f"{OUT}/{name}.webp", scene=scene)
    print(
        "BAKED",
        name,
        "cell",
        cell_w,
        cell_h,
        "reach",
        round(reach, 3),
        "tall",
        round(tall, 3),
        "tris",
        sum(len(o.data.polygons) for o in objs),
    )


TREES = {
    "spruce_a": (lambda: spruce(1), 320),
    "spruce_b": (lambda: spruce(2, height=15.0, wide=2.4, step=0.62, boughs=5), 320),
    "broadleaf_a": (lambda: whole("island_tree_02"), 640),
    "broadleaf_b": (round_tree, 512),
    "poplar": (poplar, 224),
}
for tree, (make, w) in TREES.items():
    if ONLY and tree not in ONLY:
        continue
    made_scene, made_objs = make()
    bake(tree, made_scene, made_objs, w)
