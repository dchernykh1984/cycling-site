"""The bikes of the desktop app's riders (issue #618).

blender -b -P build_bike.py -- <bike gltf> <out.glb> [preview.png] [kind]

"B'Twin Triban 100 Road Bike" by Tomaso (CC BY 4.0), changed: brought to the page's frame of a rider (js/riders.js:
metres, the ground at 0, forward its +z, the rear axle at z -0.48 and the front at 0.52), its meshes thinned, its
pictures -- the maker's name among them -- left out for plain colours the app gives (desktop/page/riders.js), its
cranks, pedals and wheels parts of their own. Run in Blender 5.3; the file goes to desktop/page/models/bike.glb.

With a kind, the bike a rider chooses in the settings (the page's BIKE_TYPES; the maintainer, 2026-12-13: a bike for
each type, found or drawn): the road bike drawn over into it -- "road" as it is; "aero" with deep rims; "tt" with a
base bar and extensions with pads for the forearms, a deep front rim and a disc behind; "gravel" on wider tyres;
"hybrid" with a flat bar on wider tyres; "mtb" with a wide flat bar, fat tyres and a suspension fork; "fs" as it, a
shock behind its seat tube. A flat bar's grip and a time trial's pads and tips are left in the file as empty nodes
("grip", "pad", "tip": those of the +x side), where build_rider.py puts the hands. Written to bike_<kind>.glb.
"""

import math
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :]
REAR_Z, FRONT_Z = -0.48, 0.52
# barsNear: the same bars kept whole enough to be seen before the eyes (the app's first person): thinned as far as
# the riders' bars, a drop bar was all holes up close (the maintainer, 2026-12-14); every rider near the camera draws
# the light ones
KEEP = {
    "frame": 0.12,
    "parts": 0.045,
    "bars": 0.04,
    "barsNear": 0.3,
    "seat": 0.12,
    "crank": 0.1,
    "pedal": 0.2,
    "wheel": 0.085,
}
KIND = ARGS[3] if len(ARGS) > 3 else "road"
# what a kind changes: its tyres' width and height over the road bike's (a share), its rims' depth and a disc behind,
# metres; its bars -- "drop" as they are, "flat" (how wide, how far risen) or "aero"; a fork with travel; a shock
KINDS = {
    "road": {},
    "aero": {"rim": 0.05},
    "tt": {"rim": 0.08, "disc": True, "bars": "aero"},
    "gravel": {"tyre": (1.55, 1.25)},
    "hybrid": {"tyre": (1.4, 1.15), "bars": ("flat", 0.7, 0.0)},  # each flat bar its own seated figure (build_rider.py)
    "mtb": {"tyre": (2.2, 1.7), "bars": ("flat", 0.74, 0.025), "fork": True},
    "fs": {"tyre": (2.3, 1.8), "bars": ("flat", 0.76, 0.03), "fork": True, "shock": True},
}


def world_points(obj):
    n = len(obj.data.vertices)
    pts = np.empty(n * 3)
    obj.data.vertices.foreach_get("co", pts)
    m = np.array(obj.matrix_world)
    return pts.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def flat(name, colour):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Roughness"].default_value = 0.6
    return mat


def thinned(obj, keep):
    mod = obj.modifiers.new("thin", "DECIMATE")
    mod.ratio = keep
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)


def islands(obj):
    """the object's loose parts as objects of their own"""
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.mesh.separate(type="LOOSE")
    return [o for o in bpy.context.selected_objects]


def joined(objs, name):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    out = bpy.context.view_layer.objects.active
    out.name = name
    return out


def origin_at(obj, point):
    """the object's own middle moved to a point of the world, its mesh where it was"""
    shift = obj.matrix_world.inverted() @ Vector(point)
    obj.data.transform(Matrix.Translation(-shift))
    obj.matrix_world = obj.matrix_world @ Matrix.Translation(shift)


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=ARGS[0])
scene = bpy.context.scene
parts = {
    o.name.split("_Material")[0] + ("" if not o.name.endswith(".001") else " 2"): o
    for o in scene.objects
    if o.type == "MESH"
}
# free of their parents, their meshes in the world's frame
for o in parts.values():
    m = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = Matrix.Identity(4)
    o.data.transform(m)
    o.data.materials.clear()
for o in list(scene.objects):
    if o.type != "MESH":
        bpy.data.objects.remove(o)
rear, front = world_points(parts["Back Wheel"]), world_points(parts["Front Wheel"])
rear_mid, front_mid = (rear.min(axis=0) + rear.max(axis=0)) / 2, (front.min(axis=0) + front.max(axis=0)) / 2
k = (FRONT_Z - REAR_Z) / (front_mid[0] - rear_mid[0])
ground = rear[:, 2].min()
# the model's (forward x, left y, up z) to Blender's for the page's frame: its -y the page's forward z
to_page = Matrix(((0, k, 0, 0), (-k, 0, 0, k * rear_mid[0] - REAR_Z), (0, 0, k, -k * ground), (0, 0, 0, 1)))
for o in parts.values():
    o.data.transform(to_page)
# Upright: the source's bike leans 0.84 degrees to its left -- its frame's middle across rises with its height, 1.5 cm
# at the saddle -- and the riders, built upright on the middle, sat to the right of their saddle's middle (the
# maintainer, 2026-12-19). The frame's middle across, slice by slice up its height, gives the lean; the bike is turned
# upright about its length at the ground, its middle put on the page's. What goes round only goes along: the source's
# wheels and cranks stood upright beside its leaning frame, and turned with it they ran as buckled ones do -- the tyre
# 9 mm from side to side, a mountain bike's wide one 19, the chainring 3 (the maintainer, 2026-12-24)
ROUND = ("Back Wheel", "Front Wheel", "Pedal system")
frame_pts = world_points(parts["Frame"])
mids = []
for h in np.arange(frame_pts[:, 2].min() + 0.02, frame_pts[:, 2].max() - 0.02, 0.04):
    band = frame_pts[np.abs(frame_pts[:, 2] - h) < 0.02]
    if len(band) > 20:
        mids.append((h, (band[:, 0].min() + band[:, 0].max()) / 2))
lean, across = np.polyfit([m[0] for m in mids], [m[1] for m in mids], 1)
upright = Matrix.Translation((-across, 0, 0)) @ Matrix.Rotation(-math.atan(lean), 4, "Y")
for name, o in parts.items():
    pts = world_points(o)
    mid = Vector((pts.min(axis=0) + pts.max(axis=0)) / 2)
    o.data.transform(Matrix.Translation(upright @ mid - mid) if name in ROUND else upright)
# and its saddle's top on the middle, the post with it: the source's saddle sits 3 mm off its own post, and the
# rider's seat is on the middle
seat_pts = world_points(parts["Seat"])
seat_top = seat_pts[seat_pts[:, 2] > seat_pts[:, 2].max() - 0.04]
seat_off = (seat_top[:, 0].min() + seat_top[:, 0].max()) / 2
parts["Seat"].data.transform(Matrix.Translation((-seat_off, 0, 0)))
# and its tyres, 3 mm off it in the source -- 7 once a mountain bike's are drawn as wide as they are
for name in ("Back Wheel", "Front Wheel"):
    pts = world_points(parts[name])
    tread = pts[pts[:, 2] > pts[:, 2].max() - 0.02]
    parts[name].data.transform(Matrix.Translation((-(tread[:, 0].min() + tread[:, 0].max()) / 2, 0, 0)))
print(f"upright: it leaned {math.degrees(math.atan(lean)):.2f} degrees, {across * 100:+.2f} cm across at the ground;")
print(f"  its saddle then {seat_off * 100:+.2f} cm off the middle, put on it")
radius = (rear[:, 2].max() - ground) * k / 2
axle = {"rear": Vector((0, -REAR_Z, radius)), "front": Vector((0, -FRONT_Z, radius))}

# the cranks with their ring, and each pedal: the pedal system's loose parts by how far from the bottom bracket
system = world_points(parts["Pedal system"])
bb = Vector(
    (0, float((system[:, 1].min() + system[:, 1].max()) / 2), float((system[:, 2].min() + system[:, 2].max()) / 2))
)
reach = float(system[:, 1].max() - system[:, 1].min()) / 2
crank_pieces: list = []
pedals: dict[str, list] = {"L": [], "R": []}
for piece in islands(parts["Pedal system"]):
    pts = world_points(piece)
    mid = pts.mean(axis=0)
    far = math.hypot(mid[1] - bb.y, mid[2] - bb.z)
    (crank_pieces if far < reach * 0.72 else pedals["L" if mid[0] > 0 else "R"]).append(piece)
crank = joined(crank_pieces, "crank")
pedal = {side: joined(group, "pedal" + side) for side, group in pedals.items() if group}
pedal_at = {}
for side, p in pedal.items():
    pts = world_points(p)
    pedal_at[side] = Vector(
        (
            (pts[:, 0].min() + pts[:, 0].max()) / 2,
            (pts[:, 1].min() + pts[:, 1].max()) / 2,
            (pts[:, 2].min() + pts[:, 2].max()) / 2,
        )
    )

dark, metal, tyre, rim = (
    flat("dark", (0.03, 0.035, 0.04)),
    flat("metal", (0.55, 0.57, 0.6)),
    flat("tyre", (0.02, 0.02, 0.022)),
    flat("rim", (0.7, 0.7, 0.72)),
)
paint = flat("frame", (0.8, 0.8, 0.8))


def copied(obj):
    """an object's copy of its own mesh, in the scene"""
    twin = obj.copy()
    twin.data = obj.data.copy()
    scene.collection.objects.link(twin)
    return twin


out = {
    "frame": (parts["Frame"], [paint]),
    "parts": (joined([parts["Various bike parts"], parts["Various bike parts 2"]], "parts"), [dark]),
    "bars": (parts["Steering wheel"], [dark]),
    "barsNear": (copied(parts["Steering wheel"]), [dark]),
    "seat": (parts["Seat"], [dark]),
    "crank": (crank, [metal]),
    "wheelRear": (parts["Back Wheel"], [metal, tyre, rim]),
    "wheelFront": (parts["Front Wheel"], [metal, tyre, rim]),
}
for side, p in pedal.items():
    out["pedal" + side] = (p, [dark])
total = 0
for name, (obj, mats) in list(out.items()):
    obj.name = name
    for m in mats:
        obj.data.materials.append(m)
    if name.startswith("wheel"):
        # the tyre: what lies in the wheel's outer ring -- told before the mesh is thinned, where the line is clean
        centre = axle["rear" if name == "wheelRear" else "front"]
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        for f in bm.faces:  # a face is the tyre's, or the rim's, when every corner of it is out in that ring
            inner = min(math.hypot(v.co.y - centre.y, v.co.z - centre.z) for v in f.verts)
            f.material_index = 1 if inner > radius * 0.9 else 2 if inner > radius * 0.8 else 0
        bm.to_mesh(obj.data)
        bm.free()
    if name.startswith("wheel"):
        # thinned apart, so the line between tyre and rim stays the wheel's own, then one again
        bpy.ops.object.select_all(action="DESELECT")
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.mesh.separate(type="MATERIAL")
        pieces = list(bpy.context.selected_objects)
        for piece in pieces:
            thinned(piece, KEEP["wheel"])
        obj = joined(pieces, name)
        out[name] = (obj, mats)
    else:
        thinned(obj, KEEP["pedal" if name.startswith("pedal") else name])
    if name.startswith("wheel"):
        origin_at(obj, axle["rear" if name == "wheelRear" else "front"])
    for poly in obj.data.polygons:
        poly.use_smooth = True
    total += len(obj.data.polygons)


def tube(a, b, radius, sides=10):
    """a round bar from a to b, a mesh object"""
    a, b = Vector(a), Vector(b)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=sides, radius1=radius, radius2=radius, depth=(b - a).length)
    bmesh.ops.transform(
        bm,
        matrix=Matrix.Translation((a + b) / 2) @ (b - a).to_track_quat("Z", "Y").to_matrix().to_4x4(),
        verts=bm.verts,
    )
    mesh = bpy.data.meshes.new("tube")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("tube", mesh)
    scene.collection.objects.link(obj)
    return obj


def ring(centre, inner, outer, half, sides=40):
    """a wheel's deep rim or disc: two faces from inner to outer, a hand apart, round the axle"""
    bm = bmesh.new()
    for x in (-half, half):
        rows = [
            [
                bm.verts.new(
                    (
                        centre.x + x,
                        centre.y + math.cos(i * math.tau / sides) * r,
                        centre.z + math.sin(i * math.tau / sides) * r,
                    )
                )
                for i in range(sides)
            ]
            for r in (inner, outer)
        ]
        for i in range(sides):
            bm.faces.new((rows[0][i], rows[0][(i + 1) % sides], rows[1][(i + 1) % sides], rows[1][i]))
    mesh = bpy.data.meshes.new("ring")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("ring", mesh)
    scene.collection.objects.link(obj)
    return obj


def onto(name, extras, slot=0):
    """joins new pieces into a part, in one of its materials"""
    obj, mats = out[name]
    for extra in extras:
        extra.data.materials.append(mats[slot])
        for poly in extra.data.polygons:
            poly.use_smooth = True
    bpy.ops.object.select_all(action="DESELECT")
    for o in [obj, *extras]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.join()
    obj.name = name


def marker(name, at):
    """an empty node the rider's builder reads a hand's place from"""
    empty = bpy.data.objects.new(name, None)
    empty.location = at
    scene.collection.objects.link(empty)


def restyle(kind):  # noqa: C901 -- one branch for each thing a kind changes
    look = KINDS[kind]
    if "tyre" in look:  # wider, and taller over the rim: a wheel's points out past its rim
        wide, tall = look["tyre"]
        for name, key in (("wheelRear", "rear"), ("wheelFront", "front")):
            obj = out[name][0]
            to_world = obj.matrix_world
            for v in obj.data.vertices:
                p = to_world @ v.co
                r = math.hypot(p.y - axle[key].y, p.z - axle[key].z)
                if r > radius * 0.9:
                    k = (radius * 0.9 + (r - radius * 0.9) * tall) / r
                    p = Vector(
                        (p.x * wide, axle[key].y + (p.y - axle[key].y) * k, axle[key].z + (p.z - axle[key].z) * k)
                    )
                    v.co = to_world.inverted() @ p
    for name, key, deep in (
        ("wheelFront", "front", look.get("rim")),
        ("wheelRear", "rear", radius if look.get("disc") else look.get("rim")),
    ):
        if deep:  # carbon between the rim and so far in; a disc, to the hub
            piece = ring(axle[key], max(0.03, radius * 0.9 - deep), radius * 0.9, 0.012)
            piece.data.transform(Matrix.Translation(-Vector(out[name][0].matrix_world.translation)))
            piece.matrix_world = out[name][0].matrix_world.copy()
            out[name] = (out[name][0], [*out[name][1], dark])
            out[name][0].data.materials.append(dark)
            onto(name, [piece], len(out[name][1]) - 1)
    bars = look.get("bars")
    for name in ("bars", "barsNear") if bars else ():
        # the stem kept, the drop bar taken off it: what lies to either side of the stem, and forward of its clamp
        obj = out[name][0]
        pts = world_points(obj)
        stem = pts[np.abs(pts[:, 0] - pts[:, 0].mean()) < 0.03]
        mid = float(pts[:, 0].mean())
        clamp_z = float(stem[:, 2].max()) - 0.02
        near = stem[np.abs(stem[:, 2] - clamp_z) < 0.03]
        clamp = Vector((mid, float(near[:, 1].min()) + 0.015, clamp_z))
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        gone = [
            v
            for v in bm.verts
            if abs((obj.matrix_world @ v.co).x - mid) > 0.03 or (obj.matrix_world @ v.co).y < clamp.y - 0.02
        ]
        bmesh.ops.delete(bm, geom=gone, context="VERTS")
        bm.to_mesh(obj.data)
        bm.free()
        marks = name == "bars"  # the hands' places, once
        if bars == "aero":
            # a base bar across, its ends turned forward; two extensions out ahead of it, their tips turned up; pads
            half, reach = 0.2, 0.3
            pieces = [tube(clamp + Vector((-half, 0, 0)), clamp + Vector((half, 0, 0)), 0.013)]
            for side in (-1, 1):
                end = clamp + Vector((side * half, 0, 0))
                pieces.append(tube(end, end + Vector((0, -0.1, 0.005)), 0.013))
                root = clamp + Vector((side * 0.055, 0.02, 0.03))
                tip = root + Vector((0, -reach, 0.01))
                pieces += [tube(root, tip, 0.011), tube(tip, tip + Vector((0, -0.05, 0.045)), 0.011)]
                pad = clamp + Vector((side * 0.095, 0.035, 0.05))
                pieces.append(tube(pad + Vector((0, -0.045, 0)), pad + Vector((0, 0.045, 0)), 0.032, 8))
            onto(name, pieces)
            if marks:
                marker("pad", clamp + Vector((0.095, 0.035, 0.085)))
                marker("tip", clamp + Vector((0.055, 0.02 - reach - 0.03, 0.07)))
        else:
            _, wide, rise = bars
            a, b = clamp + Vector((-wide / 2, 0.02, rise)), clamp + Vector((wide / 2, 0.02, rise))
            pieces = [tube(a, b, 0.0125)]
            pieces += [
                tube(end, end + Vector((side * -0.13, 0, 0)), 0.017) for side, end in ((-1, a), (1, b))
            ]  # its grips
            onto(name, pieces)
            if marks:
                marker("grip", b + Vector((-0.065, 0, 0.02)))
    if look.get("fork"):  # a fork with travel: its legs thick up from the axle, their uppers bright
        top = Vector((0, axle["front"].y + 0.115, axle["front"].z + 0.4))
        legs, uppers = [], []
        for side in (-1, 1):
            foot = axle["front"] + Vector((side * 0.062, 0, 0))
            knee = foot + (top - axle["front"]) * 0.55
            legs.append(tube(foot, knee, 0.021))
            uppers.append(tube(knee, foot + (top - axle["front"]), 0.016))
        legs.append(
            tube(
                axle["front"] + (top - axle["front"]) * 0.55 + Vector((-0.062, 0, 0)),
                axle["front"] + (top - axle["front"]) * 0.55 + Vector((0.062, 0, 0)),
                0.012,
            )
        )
        onto("parts", legs)
        out["parts"] = (out["parts"][0], [*out["parts"][1], metal])
        out["parts"][0].data.materials.append(metal)
        onto("parts", uppers, 1)
    if look.get("shock"):  # a shock in the frame, from its seat tube up to its top tube
        onto("parts", [tube((0, 0.09, 0.44), (0, 0.01, 0.54), 0.02), tube((0, 0.01, 0.54), (0, -0.05, 0.61), 0.012)])


restyle(KIND)
origin_at(out["crank"][0], bb)
for side, p in pedal.items():
    origin_at(p, pedal_at[side])
    p.parent = out["crank"][0]
    p.matrix_parent_inverse = out["crank"][0].matrix_world.inverted()
print(
    "BIKE tris",
    total,
    "radius",
    round(radius, 3),
    "bb",
    [round(v, 3) for v in bb],
    "crank",
    round(reach, 3),
    "pedals",
    {s: [round(v, 3) for v in p] for s, p in pedal_at.items()},
)
for name in ("seat", "bars", "barsNear"):
    pts = world_points(out[name][0])
    print("PART", name, "lo", np.round(pts.min(axis=0), 3), "hi", np.round(pts.max(axis=0), 3))
if len(ARGS) > 2:
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.6, 0.75, 1)
    sun = bpy.data.lights.new("s", "SUN")
    sun.energy = 3
    lamp = bpy.data.objects.new("s", sun)
    scene.collection.objects.link(lamp)
    lamp.rotation_euler = (math.radians(50), 0, math.radians(120))
    cam = bpy.data.cameras.new("c")
    cam.type = "ORTHO"
    cam.ortho_scale = 1.9
    eye = bpy.data.objects.new("c", cam)
    scene.collection.objects.link(eye)
    scene.camera = eye
    eye.location = (-10, -0.02, 0.5)
    eye.rotation_euler = (math.pi / 2, 0, -math.pi / 2)
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x, scene.render.resolution_y = 900, 560
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = ARGS[2]
    bpy.ops.render.render(write_still=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(
    filepath=ARGS[1],
    export_format="GLB",
    export_apply=True,
    export_yup=True,
    export_materials="EXPORT",
    export_animations=False,
)
