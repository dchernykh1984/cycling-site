"""The bikes of the desktop app's riders (issue #618).

blender -b -P build_bike.py -- <bike gltf> <out.glb> [preview.png] [kind]

"B'Twin Triban 100 Road Bike" by Tomaso (CC BY 4.0), changed: brought to the page's frame of a rider (js/riders.js:
metres, the ground at 0, forward its +z, the rear axle at z -0.48 and the front at 0.52), its meshes thinned, its
pictures -- the maker's name among them -- left out for plain colours the app gives (desktop/page/riders.js), its
cranks, pedals and wheels parts of their own, its tyres and rims turned anew. Run in Blender 5.3; the file goes to
desktop/page/models/bike.glb.

With a kind, the bike a rider chooses in the settings (the page's BIKE_TYPES; the maintainer, 2026-12-13: a bike for
each type, found or drawn): the road bike drawn over into it -- "road" as it is; "aero" with deep rims; "tt" with a
base bar and extensions with pads for the forearms, a deep front rim and a disc behind; "gravel" on wider tyres and disc
brakes; "hybrid" as it with a flat bar; "mtb" with a wide flat bar, fat tyres, disc brakes and a suspension fork;
"fs" as it, a shock from its seat tube to its top tube. A flat bar's grip and a time trial's pads and tips are left in
the file as empty nodes ("grip", "pad", "tip": those of the +x side), where build_rider.py puts the hands. Written to
bike_<kind>.glb.
"""

import math
import sys
from itertools import pairwise

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :]
REAR_Z, FRONT_Z = -0.48, 0.52
# barsNear: the same bars kept whole enough to be seen before the eyes (the app's first person): thinned as far as
# the riders' bars, a drop bar was all holes up close (the maintainer, 2026-12-14); every rider near the camera draws
# the light ones. The road fork is thin shells too: thinned as the small parts are, its blades parted along their length
KEEP = {
    "frame": 0.12,
    "parts": 0.045,
    "fork": 0.3,
    "bars": 0.04,
    "barsNear": 0.3,
    "seat": 0.12,
    "crank": 0.1,
    "pedal": 0.2,
    "wheel": 0.085,
}
KIND = ARGS[3] if len(ARGS) > 3 else "road"
# what a kind changes: its tyres -- how wide, how far their tread is from the axle --, its rims' depth and a disc
# behind, metres; its bars -- "drop" as they are, "flat" (how wide, how far risen) or "aero"; disc brakes; a fork with
# travel; a shock. A fat tyre goes on a smaller rim, as a 27.5 inch wheel's does: on a road rim it ran into the frame
ROAD_TYRE = (0.023, 0.340)
KINDS: dict[str, dict] = {
    "road": {},
    "aero": {"rim": 0.05},
    "tt": {"rim": 0.08, "disc": True, "bars": "aero"},
    "gravel": {"tyre": (0.034, 0.345), "brakes": True},
    # each flat bar its own seated figure (build_rider.py)
    "hybrid": {"tyre": (0.030, 0.345), "bars": ("flat", 0.7, 0.0), "brakes": True},
    "mtb": {"tyre": (0.044, 0.350), "bars": ("flat", 0.74, 0.025), "brakes": True, "fork": True},
    "fs": {"tyre": (0.046, 0.352), "bars": ("flat", 0.76, 0.03), "brakes": True, "fork": True, "shock": True},
}
LOOK = KINDS[KIND]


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


def put_points(obj, pts):
    """the object's points where world_points gave them, moved: its mesh is in the world's frame"""
    obj.data.vertices.foreach_set("co", pts.ravel())
    obj.data.update()


def eased(share):
    """0 to 1 and there, slowly at both ends"""
    share = np.clip(share, 0, 1)
    return share * share * (3 - 2 * share)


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


def loose_parts(obj):
    """the object's loose parts, each as the numbers of its points"""
    ends = np.empty(len(obj.data.edges) * 2, dtype=int)
    obj.data.edges.foreach_get("vertices", ends)
    own = np.arange(len(obj.data.vertices))
    while True:
        new = own.copy()
        np.minimum.at(new, ends, np.repeat(own[ends].reshape(-1, 2).min(axis=1), 2))
        new = new[new]
        if (new == own).all():
            break
        own = new
    order = np.argsort(own, kind="stable")
    return np.split(order, np.flatnonzero(np.diff(own[order])) + 1)


def dropped(obj, points):
    """takes points, by their numbers, out of the object's mesh, and the faces on them"""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.verts[i] for i in points], context="VERTS")
    bm.to_mesh(obj.data)
    bm.free()


def copied(obj):
    """an object's copy of its own mesh, in the scene"""
    twin = obj.copy()
    twin.data = obj.data.copy()
    bpy.context.scene.collection.objects.link(twin)
    return twin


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


def box(pts):
    """the middle and the size of the points' box"""
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    return (lo + hi) / 2, hi - lo


# What goes round goes round its own middle (the maintainer, 2026-12-30: "the cassette wobbles as the wheels turn"). The
# source's cassette stands 6.7 mm ahead of the rear wheel's axle, and so do the hub's body in it, the axle's nut beside
# it and the chain round its smallest cog: they go back onto the axle, the chain drawn out from the chainring to there
# above, from the changer's upper wheel below
CASSETTE = (-0.05, -0.0155)  # where it lies across: right of the hub's flange
CHAIN = (-0.043, -0.0365)  # and the chain on its smallest cog
RING_Y, CHANGER_Y = 0.05, 0.437  # where the chain leaves the chainring and the changer's upper wheel
wheel_pts, cogs = world_points(parts["Back Wheel"]), []
for own in loose_parts(parts["Back Wheel"]):
    if CASSETTE[0] < wheel_pts[own, 0].min() and wheel_pts[own, 0].max() < CASSETTE[1]:
        cogs.append(own)
largest, _ = max((box(wheel_pts[own]) for own in cogs), key=lambda b: b[1][2])
astray = np.array([0, largest[1] - axle["rear"].y, largest[2] - axle["rear"].z])
wheel_pts[np.concatenate(cogs)] -= astray
put_points(parts["Back Wheel"], wheel_pts)


def follows(mid, size):
    """how far a piece of the bike's small parts goes along with the cassette, 0 to 1"""
    off = math.hypot(mid[1] - axle["rear"].y - astray[1], mid[2] - axle["rear"].z - astray[2])
    if mid[0] < CASSETTE[1] and off < 0.0095 and max(size[1:]) < 0.035:
        return 1  # the hub's body, the nut
    if not (CHAIN[0] < mid[0] < CHAIN[1] and max(size) < 0.02):
        return 0
    start = RING_Y if mid[2] > axle["rear"].z else CHANGER_Y
    return 1 if off < 0.022 else min(1, max(0, (mid[1] - start) / (axle["rear"].y - start)))


for name in ("Various bike parts", "Various bike parts 2"):
    pts = world_points(parts[name])
    for own in loose_parts(parts[name]):
        pts[own] -= astray * follows(*box(pts[own]))
    put_points(parts[name], pts)
print(f"cassette: {len(cogs)} pieces, {np.hypot(*astray[1:]) * 1000:.1f} mm off the axle, put on it")

# Room for the tyre: the stays and the fork's blades stand this near the middle by its tread, for the source's tyre of
# 17 mm, and a wider one went through them
STAYS_M, BLADES_M, CLEAR_M = 0.0098, 0.0131, 0.002
tyre_wide, tread = LOOK.get("tyre", ROAD_TYRE)


def spread(pts, key, room):
    """moves the points out from the middle: most beside the tyre, none by the axle and none past the wheel"""
    r = np.hypot(pts[:, 1] - axle[key].y, pts[:, 2] - axle[key].z)
    out_by = max(0, tyre_wide / 2 + CLEAR_M - room) * np.minimum(eased((r - 0.17) / 0.13), eased((0.375 - r) / 0.053))
    pts[:, 0] += np.sign(pts[:, 0]) * out_by * (np.abs(pts[:, 0]) > 0.004)


def finer(obj, step=0.015):
    """points put in along the object's long edges by the wheels: a stay of two points a side does not bend"""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    while long := [
        e
        for e in bm.edges
        if e.calc_length() > step and any(all((v.co - a).yz.length < 0.45 for v in e.verts) for a in axle.values())
    ]:
        bmesh.ops.subdivide_edges(bm, edges=long, cuts=1)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
    bm.to_mesh(obj.data)
    bm.free()


for name in ("Frame", "Various bike parts", "Various bike parts 2") if tyre_wide > ROAD_TYRE[0] else ():
    finer(parts[name])
frame_pts = world_points(parts["Frame"])
spread(frame_pts, "rear", STAYS_M)
put_points(parts["Frame"], frame_pts)
for name in ("Various bike parts", "Various bike parts 2"):  # the fork, the cables along the stays: what is long there
    pts = world_points(parts[name])
    for own in loose_parts(parts[name]):
        moved = pts[own]
        if max(box(moved)[1]) > 0.1:
            spread(moved, "rear", STAYS_M)
            spread(moved, "front", BLADES_M)
            pts[own] = moved
    put_points(parts[name], pts)

# A rim's brakes come off a bike with discs, and the road fork off one with a fork that travels: told by where they lie.
# On the others the brakes go up a little, over a tyre wider than the source's
RIM_BRAKES = {
    "front": ((-0.05, -0.47, 0.6), (0.05, -0.345, 0.715)),
    "rear": ((-0.05, 0.13, 0.55), (0.05, 0.36, 0.715)),
}
ROAD_FORK = ((-0.05, -0.55, 0.3), (0.05, -0.34, 0.71))
BRAKES_UP_M = 0.005


def within(pts, corners):
    return bool((pts.min(axis=0) > corners[0]).all() and (pts.max(axis=0) < corners[1]).all())


blades = []
for name in ("Various bike parts", "Various bike parts 2"):
    pts, gone, fork = world_points(parts[name]), [], []
    for own in loose_parts(parts[name]):
        brake = next((key for key, corners in RIM_BRAKES.items() if within(pts[own], corners)), None)
        in_fork = within(pts[own], ROAD_FORK)
        if (brake and LOOK.get("brakes")) or (in_fork and LOOK.get("fork")):
            gone.append(own)
        elif brake:
            up = Vector(np.mean(RIM_BRAKES[brake], axis=0)) - axle[brake]
            pts[own] += np.array(up.normalized()) * BRAKES_UP_M
        elif in_fork and np.ptp(pts[own, 2]) > 0.1:
            fork.append(own)
    put_points(parts[name], pts)
    if fork:
        blade = copied(parts[name])
        dropped(blade, np.setdiff1d(np.arange(len(pts)), np.concatenate(fork)))
        blades.append(blade)
    dropped(parts[name], np.concatenate([*gone, *fork, np.empty(0, dtype=int)]))

# The cranks with their ring, and each pedal. They turn about the ring's middle: the middle of the whole system's box,
# 2.8 mm ahead of it, had the ring wobble. A pedal is what lies outboard of the crank's arm, its own middle its
# spindle: told by how far from the axle it lies, its cage's near plate went round with the arm, across the pedal
ARM_X = 0.056  # the arms' outer faces, from the middle
system = islands(parts["Pedal system"])
ring_box = max((box(world_points(piece)) for piece in system), key=lambda b: b[1][2])
bb = Vector((0, float(ring_box[0][1]), float(ring_box[0][2])))
crank_pieces: list = []
pedals: dict[str, list] = {"L": [], "R": []}
spindle: dict[str, tuple] = {}
for piece in system:
    mid, size = box(world_points(piece))
    if abs(mid[0]) < ARM_X:
        crank_pieces.append(piece)
        continue
    side = "L" if mid[0] > 0 else "R"
    pedals[side].append(piece)
    is_round = abs(size[1] - size[2]) < 0.001 and size[1] > 0.02
    if is_round and (side not in spindle or abs(mid[0]) < abs(spindle[side][0])):
        spindle[side] = tuple(float(v) for v in mid)  # the round collar next to the arm
crank = joined(crank_pieces, "crank")
pedal = {side: joined(group, "pedal" + side) for side, group in pedals.items()}
pedal_at = {side: Vector((float(box(world_points(p))[0][0]), *spindle[side][1:])) for side, p in pedal.items()}
reach = math.hypot(*(pedal_at["L"] - bb).yz)
# the right stay moved out for the tyre is flattened where the ring runs beside it, as a bike's with fat tyres is
RING_X = -0.0265
frame_pts = world_points(parts["Frame"])
beside = (frame_pts[:, 1] > bb.y + 0.045) & (np.hypot(*(frame_pts[:, 1:] - bb.yz).T) < ring_box[1][2] / 2 + 0.004)
frame_pts[beside, 0] = np.maximum(frame_pts[beside, 0], RING_X)
put_points(parts["Frame"], frame_pts)

dark, metal, tyre, rim = (
    flat("dark", (0.03, 0.035, 0.04)),
    flat("metal", (0.55, 0.57, 0.6)),
    flat("tyre", (0.02, 0.02, 0.022)),
    flat("rim", (0.7, 0.7, 0.72)),
)
paint = flat("frame", (0.8, 0.8, 0.8))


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
for name, (obj, mats) in list(out.items()):
    obj.name = name
    for m in mats:
        obj.data.materials.append(m)
    if name.startswith("wheel"):
        # its spokes and its hub alone: the tyre and the rim, all that lies whole past them, are turned anew (wheels) --
        # the source's are thin shells one in another, and thinned one saw through between them. A disc has no spokes
        off = world_points(obj) - np.array(axle["rear" if name == "wheelRear" else "front"])
        r, bare = np.hypot(off[:, 1], off[:, 2]), LOOK.get("disc") and name == "wheelRear"
        far = [own for own in loose_parts(obj) if r[own].min() > radius * 0.79 or (bare and r[own].max() > 0.1)]
        dropped(obj, np.concatenate(far))
    thinned(obj, KEEP["pedal" if name.startswith("pedal") else "wheel" if name.startswith("wheel") else name])
    if name == "parts" and blades:
        fork = joined(blades, "fork")
        fork.data.materials.append(dark)
        thinned(fork, KEEP["fork"])
        joined([obj, fork], name)
    if name.startswith("wheel"):
        origin_at(obj, axle["rear" if name == "wheelRear" else "front"])
    for poly in obj.data.polygons:
        poly.use_smooth = True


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


def turned(centre, outline, sides=48):
    """an outline round the axle, a mesh object closed all round: its points as how far across, how far out"""
    bm = bmesh.new()
    turns = [i * math.tau / sides for i in range(sides)]
    rows = [[bm.verts.new(centre + Vector((x, math.cos(a) * r, math.sin(a) * r))) for a in turns] for x, r in outline]
    for row, after in pairwise([*rows, rows[0]]):
        for i in range(sides):
            bm.faces.new((row[i], row[i - 1], after[i - 1], after[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("turned")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("turned", mesh)
    scene.collection.objects.link(obj)
    return obj


# a new piece is smooth round and keeps its edges: smooth over them, a brake's disc read as a lifebuoy
SHARP = math.radians(50)


def onto(name, extras, slot=0):
    """joins new pieces, made where they are in the world, into a part, in one of its materials"""
    obj, mats = out[name]
    for extra in extras:
        extra.data.transform(obj.matrix_world.inverted())
        extra.matrix_world = obj.matrix_world.copy()
        extra.data.materials.append(mats[slot])
        for poly in extra.data.polygons:
            poly.use_smooth = True
        extra.data.set_sharp_from_angle(angle=SHARP)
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


def wheels():
    """the tyres, round in section, and the rims under them; a time trial's or an aero bike's carbon in from the rim"""
    half = tyre_wide / 2
    tyre_line = [(math.cos(a) * half, tread - half + math.sin(a) * half) for a in (i * math.tau / 8 for i in range(8))]
    flange = max(0.0085, tyre_wide * 0.28)  # the rim, wider for a wide tyre

    def both(line):  # an outline's left half and its mirror
        return [*line, *((-x, r) for x, r in reversed(line))]

    for name, key, deep in (
        ("wheelFront", "front", LOOK.get("rim")),
        ("wheelRear", "rear", radius if LOOK.get("disc") else LOOK.get("rim")),
    ):
        onto(name, [turned(axle[key], tyre_line)], 1)
        onto(name, [turned(axle[key], both([(0.0025, 0.277), (flange, 0.297), (flange, tread - half * 1.5)]))], 2)
        if deep:
            inner = max(0.024, radius * 0.9 - deep)
            line = [(0.0145, inner), (0.0145, 0.1)] if LOOK.get("disc") and key == "rear" else [(0.003, inner)]
            out[name] = (out[name][0], [*out[name][1], dark])
            out[name][0].data.materials.append(dark)
            onto(name, [turned(axle[key], both([*line, (0.012, 0.29), (0.0095, 0.311)]))], 3)


def disc_brakes():
    """a disc on six arms on each hub's left, its caliper behind the fork's blade or over the chain's stay: a rim's
    brake, made for the road bike's tyre, was drowned in a wider one"""
    blade, stay = Vector((0, 0.115, 0.4)).normalized(), Vector((0, -1, -0.1)).normalized()
    for name, key, across, at, along in (
        ("wheelFront", "front", 0.0175, Vector((0, 0.05, 0.05)), blade),
        ("wheelRear", "rear", 0.0225, Vector((0, -0.069, 0.02)), stay),
    ):
        hub = axle[key] + Vector((across, 0, 0))
        edge = [(across - 0.0008, 0.064), (across + 0.0008, 0.064), (across + 0.0008, 0.08), (across - 0.0008, 0.08)]
        turns = [Vector((0, math.cos(a), math.sin(a))) for a in (i * math.tau / 6 for i in range(6))]
        onto(name, [turned(axle[key], edge), *(tube(hub + t * 0.012, hub + t * 0.066, 0.003, 4) for t in turns)])
        body = hub + Vector((0.005, 0, 0)) + at
        caliper = [tube(body - along * 0.024, body + along * 0.024, 0.014)]
        if key == "front":  # its hose, from where the rim brake's cable ends, over the tyre and down the blade
            way = [Vector((-0.026, -0.391, 0.705)), Vector((0.03, -0.388, 0.655)), body + along * 0.024]
            caliper += [tube(a, b, 0.0025, 6) for a, b in pairwise(way)]
        onto("parts", caliper)


def suspension_fork():
    """a fork with travel in the road fork's place: its lower legs with their arch over the tyre, bright uppers up into
    a crown, the crown under the frame's head"""
    up, ahead = Vector((0, 0.115, 0.4)).normalized(), Vector((0, -0.4, 0.115)).normalized()
    foot = axle["front"]
    lowers = [tube(foot - Vector((0.06, 0, 0)), foot + Vector((0.06, 0, 0)), 0.007)]  # the axle, through the hub
    uppers, shoulders = [], []
    for side in (-1, 1):
        leg = Vector((side * 0.052, 0, 0))
        lowers.append(tube(foot + leg, foot + leg + up * 0.3, 0.019))
        uppers.append(tube(foot + leg + up * 0.29, foot + leg + up * 0.39, 0.0145))
        shoulders.append(foot + Vector((side * 0.034, 0, 0)) + up * 0.366 + ahead * 0.02)
        lowers.append(tube(foot + leg * 0.92 + up * 0.285 + ahead * 0.012, shoulders[-1], 0.008))
    lowers.append(tube(*shoulders, 0.008))
    crown = foot + up * 0.394
    lowers.append(tube(crown - Vector((0.067, 0, 0)), crown + Vector((0.067, 0, 0)), 0.0165))
    lowers.append(tube(crown, (0, -0.362, 0.692), 0.0175))
    onto("parts", lowers)
    out["parts"] = (out["parts"][0], [*out["parts"][1], metal])
    out["parts"][0].data.materials.append(metal)
    onto("parts", uppers, 1)


def restyle():
    bars = LOOK.get("bars")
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
    if LOOK.get("brakes"):
        disc_brakes()
    if LOOK.get("fork"):
        suspension_fork()
    if LOOK.get("shock"):  # from its seat tube to its top tube
        low, high = Vector((0, 0.108, 0.5)), Vector((0, -0.005, 0.765))
        onto("parts", [tube(low, low.lerp(high, 0.6), 0.021), tube(low.lerp(high, 0.55), high, 0.011)])


wheels()
restyle()
origin_at(out["crank"][0], bb)
for side, p in pedal.items():
    origin_at(p, pedal_at[side])
    p.parent = out["crank"][0]
    p.matrix_parent_inverse = out["crank"][0].matrix_world.inverted()
print(
    "BIKE tris",
    sum(len(poly.vertices) - 2 for obj, _ in out.values() for poly in obj.data.polygons),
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
