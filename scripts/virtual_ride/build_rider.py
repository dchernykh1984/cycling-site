"""The desktop app's riders (issue #618).

blender -b -P build_rider.py -- <figures gltf> <bike.glb> <out dir> [preview] [seat]

with node on the PATH: the hands and where they hold are the app's own (desktop/page/hands.js, riders.js).

A man and a woman -- "PLANAR HUMAN BASE RIGS" by dacancino (CC BY 4.0), changed: smoothed, sat on the app's road bike
(build_bike.py), their hands gloves closed round its drops (desktop/page/hands.js's, as before the eyes: node runs it),
their feet turning its pedals through one turn of the cranks, and dressed:
each part of the body a material of its own (jersey, sleeve, forearm, glove, thigh, shin, shoe, skin) laid out as
the page's kit pictures are (js/riders.js: jerseyTex, sleeveTex, legTex, shinTex) -- a limb's beginning at its front,
which the app turns to the back (desktop/page/riders.js LIMB_TURN) --, with a helmet, glasses and, hers, a
ponytail. Run in Blender 5.3 after build_bike.py. Written as rider_m.glb and rider_f.glb (to desktop/page/models/),
the turn of the cranks their one animation, "ride": at its start the right foot is at the top, as the page's poseRider
has it at phase 0.

With a seat, how a rider sits by the kind of bike (the maintainer, 2026-12-13; SEATS): "drops" as above, "drops-high"
in the drops with the back less low, as on the hoods (2026-12-15), "flat" upright with the hands on a flat bar's
grips -- "flat-mtb" and "flat-fs" the same on a mountain bike's own bars --, "aero" laid out on a time trial's bars --
the forearms on their pads, the hands on the tips. Given the bike of that kind (build_bike.py's bike_<kind>.glb),
whose bars and marks it reads; written as rider_<m|f>_<seat>.glb.
"""

import json
import math
import shutil
import subprocess
import sys
from itertools import pairwise
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from mathutils.interpolate import poly_3d_calc

ARGS = sys.argv[sys.argv.index("--") + 1 :]
FIGURES, BIKE, OUT = ARGS[0], ARGS[1], ARGS[2]
PREVIEW = ARGS[3] if len(ARGS) > 3 and ARGS[3] != "-" else None
SEAT = ARGS[4] if len(ARGS) > 4 else "drops"
# a seat: where the hands hold (the bike's measure), where the torso leans as if to (the same, unless said: "torso"),
# how far it leans at the least -- degrees over the figure's own, the drops' being the riders' -- how far of their
# length the arms reach, how wide the hands are set (None: the figure's), and whether the elbows rest on pads.
# "drops-high", a road or gravel bike's: the torso as a rider on the hoods holds it, the arms turned down at the
# shoulders to the drops -- the riders held the hoods while the eyes held the drops (the maintainer, 2026-12-15)
# "grip": how the hand closes round that bar (desktop/page/hands.js GRIPS).
# "ahead": how far before the saddle's middle the hips sit, metres -- a time trialist toward its nose: with the back
# rounded (HUNCH) and the hips over the middle, the elbows did not reach the pads
SEATS = {
    "drops": {"hold": "drops", "lean": 0, "reach": 0.955, "hands": None, "pads": False, "grip": "drops"},
    "drops-high": {
        "hold": "drops",
        "torso": "hoods",
        "lean": -9,
        "reach": 0.99,
        "hands": None,
        "pads": False,
        "grip": "drops",
    },
    "flat": {"hold": "grip", "lean": -24, "reach": 0.93, "hands": "grip", "pads": False, "grip": "flat"},
    "aero": {"hold": "tip", "lean": 14, "reach": 1.0, "hands": "tip", "pads": True, "grip": "aero", "ahead": 0.04},
}
# a flat bar's seat on each flat-barred bike: their bars stand up to 3 cm apart in height and width, and a figure seated
# on one held the air over another's grips (the maintainer, 2026-12-15) -- a figure for each, sat as "flat"
SEATS["flat-mtb"] = SEATS["flat-fs"] = SEATS["flat"]
FRAMES = 24
# how far the leg is stretched at the pedal's lowest, 1 a straight knee: a rider's knee is all but straight there
# (about 155 degrees). The bike's saddle stood for a rider far shorter: these rode as if squatting, their thighs level
# (the maintainer, 2026-12-13) -- each figure's saddle goes up its tube until its legs reach as far as this
STRETCH = 0.975
BALL = 0.115  # the ankle behind the pedal's axle
# who rides: which of the file's two figures, how tall, how far the torso leans at the least, how wide the hands and
# feet are set
RIDERS = {
    "m": {"rig": 0, "tall": 1.77, "lean": 43, "hands": 0.19, "feet": 0.105, "hair": False},
    "f": {"rig": 1, "tall": 1.66, "lean": 42, "hands": 0.19, "feet": 0.1, "hair": True},
}
# In the drops (SEATS: the riders' first seat, the others set against it): the hands on the bars' lower bends, the
# wrists a little over them and behind their hooks, the elbows bent
X = Vector((1, 0, 0))


def name_of(bone):
    return bone.name.rsplit("_", 1)[0]


def surface(obj, step=0.003):
    """points over a mesh's faces about `step` apart, the same each build: a straight tube's corners are at its ends"""
    mesh = obj.data
    mesh.calc_loop_triangles()
    tris = np.empty(len(mesh.loop_triangles) * 3, dtype=np.int64)
    mesh.loop_triangles.foreach_get("vertices", tris)
    a, b, c = (world_points(obj)[tris.reshape(-1, 3)[:, k]] for k in range(3))
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) / 2
    rng = np.random.default_rng(618)
    pick = rng.choice(len(area), size=int(area.sum() / step**2), p=area / area.sum())
    r1, r2 = np.sqrt(rng.random((len(pick), 1))), rng.random((len(pick), 1))
    return (1 - r1) * a[pick] + r1 * (1 - r2) * b[pick] + r1 * r2 * c[pick]


def world_points(obj):
    n = len(obj.data.vertices)
    pts = np.empty(n * 3)
    obj.data.vertices.foreach_get("co", pts)
    m = np.array(obj.matrix_world)
    return pts.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


def flat(name, colour, rough=0.7):
    mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = mat.node_tree.nodes["Principled BSDF"]
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Roughness"].default_value = rough
    return mat


class Rig:
    """a figure's skeleton, its bones by their names without the file's numbers"""

    def __init__(self, arm):
        self.arm = arm
        self.bones = {name_of(b): b for b in arm.pose.bones}
        for b in arm.pose.bones:
            b.rotation_mode = "QUATERNION"

    def update(self):
        bpy.context.view_layer.update()

    def world(self, name):
        return self.arm.matrix_world @ self.bones[name].matrix

    def head(self, name):
        return self.world(name).translation.copy()

    def tail(self, name):
        b = self.bones[name]
        return self.arm.matrix_world @ b.tail

    def set_world(self, name, matrix):
        self.bones[name].matrix = self.arm.matrix_world.inverted() @ matrix
        self.update()

    def turn(self, name, axis, degrees):
        """turns a bone, and what hangs on it, about an axis of the world through its head"""
        m = self.world(name)
        at = m.translation.copy()
        self.set_world(
            name, Matrix.Translation(at) @ Matrix.Rotation(math.radians(degrees), 4, axis) @ Matrix.Translation(-at) @ m
        )

    def point(self, name, to):
        """turns a bone to point from its head at a place"""
        m = self.world(name)
        at = m.translation.copy()
        now = (m.to_3x3() @ Vector((0, 1, 0))).normalized()
        turn = now.rotation_difference((Vector(to) - at).normalized()).to_matrix().to_4x4()
        self.set_world(name, Matrix.Translation(at) @ turn @ Matrix.Translation(-at) @ m)

    def move(self, name, to):
        m = self.world(name)
        m.translation = Vector(to)
        self.set_world(name, m)

    def key(self, names, frame):
        for name in names:
            b = self.bones[name]
            b.keyframe_insert("rotation_quaternion", frame=frame)
            b.keyframe_insert("location", frame=frame)


def joint(start, end, first, second, toward):
    """where the joint of two bones of the given lengths lies between a start and an end, bent toward a side"""
    line = end - start
    far = min(line.length, first + second - 1e-4)
    along = line.normalized()
    a = (first * first - second * second + far * far) / (2 * far)
    up = math.sqrt(max(first * first - a * a, 0))
    side = toward - along * toward.dot(along)
    return start + along * a + side.normalized() * up


def posed_points(body):
    """the body's points where the skeleton has put them"""
    graph = bpy.context.evaluated_depsgraph_get()
    shown = body.evaluated_get(graph)
    mesh = shown.to_mesh()
    pts = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", pts)
    shown.to_mesh_clear()
    m = np.array(body.matrix_world)
    return pts.reshape(-1, 3) @ m[:3, :3].T + m[:3, 3]


PARTS = ["skin", "jersey", "sleeve", "forearm", "glove", "thigh", "shin", "shoe"]
SHOWN = {
    "skin": (0.78, 0.6, 0.47),
    "jersey": (0.85, 0.3, 0.1),
    "sleeve": (0.85, 0.3, 0.1),
    "forearm": (0.78, 0.6, 0.47),
    "glove": (0.05, 0.05, 0.06),
    "thigh": (0.04, 0.045, 0.05),
    "shin": (0.78, 0.6, 0.47),
    "shoe": (0.9, 0.9, 0.9),
}
SLEEVE = 0.72  # how far down the upper arm a short sleeve comes


# The cleft between the buttocks bridged as cycling shorts stretch across it: the figure's skin dipped deep there, the
# shorts down in it, the halves far apart (the maintainer, 2026-12-19). Standing, before the seat: at each height over
# the seat, the back's points between the buttocks' tops -- each side's back-most point within CLEFT_M of the
# middle -- are drawn back to the straight line between those tops, from CLEFT_BELOW_M under the hip joints up to the
# shorts' waist. Left as they are: the underside, facing down; the crotch, less than CLEFT_BEHIND_M behind the hip
# joints -- its points, 8-9 cm under the line, drawn out alone folded faces inside out over the saddle (review); and a
# point deeper than CLEFT_DEEP_M, the move fading to none over its last CLEFT_FADE_M -- a point skipped beside one moved
# all the way creased the cleft's bottom (review). As built, the cleft's points lie up to 5 cm deep, 7-9 cm behind the
# joints, the crotch's 0.3-3 cm behind them.
CLEFT_M, CLEFT_BELOW_M, CLEFT_BEHIND_M, CLEFT_DEEP_M, CLEFT_FADE_M = 0.12, 0.2, 0.05, 0.06, 0.01


def bridge_cleft(body, rig, who):
    """draws the back's points between the buttocks' tops out to the line between them; gives how many moved and how
    far, the most, in metres of the rider as built"""
    pts = world_points(body)
    mesh = body.data
    normals = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("normal", normals)
    normals = normals.reshape(-1, 3) @ np.array(body.matrix_world)[:3, :3].T
    normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-9)
    # the file's figure is not of a person's size yet (seat() makes it so): its metres are its height's share
    m = float(pts[:, 2].max() - pts[:, 2].min()) / who["tall"]
    hips = (rig.head("thigh.L") + rig.head("thigh.R")) / 2  # the back is +y: the bars are in front, at the least y
    waist = hips.z + 0.1 * (rig.head("neck1").z - hips.z)  # where dress() begins the jersey
    side = np.sign(pts[:, 0] - hips.x)
    # the cleft's own walls face sideways: anything behind the hips but the underside
    back = (pts[:, 1] > hips.y + CLEFT_BEHIND_M * m) & (normals[:, 2] > -0.75)
    band = (pts[:, 2] > hips.z - CLEFT_BELOW_M * m) & (pts[:, 2] < waist)
    near = back & band & (np.abs(pts[:, 0] - hips.x) < CLEFT_M * m)
    moved, most, inward = 0, 0.0, body.matrix_world.inverted().to_3x3()
    for i in np.nonzero(near)[0]:
        level = near & (np.abs(pts[:, 2] - pts[i, 2]) < 0.008 * m)
        tops = []
        for sign in (-1, 1):
            at = np.nonzero(level & (side == sign))[0]
            if len(at):
                top = at[np.argmax(pts[at, 1])]
                tops.append((float(pts[top, 0]), float(pts[top, 1])))
        if len(tops) < 2:
            continue
        (x0, y0), (x1, y1) = tops
        if not x0 < pts[i, 0] < x1:
            continue  # outside the tops: the buttocks' own round
        line = y0 + (y1 - y0) * (pts[i, 0] - x0) / (x1 - x0)
        out = line - pts[i, 1]
        fade = min(1.0, max(0.0, (CLEFT_DEEP_M * m - out) / (CLEFT_FADE_M * m)))
        if out > 0 and fade > 0:
            mesh.vertices[i].co += inward @ Vector((0.0, out * fade, 0.0))  # back in the world, however the body stands
            moved, most = moved + 1, max(most, out * fade / m)
    mesh.update()
    return moved, most


def dress(body, rig):  # noqa: C901 -- one pass over the faces, a branch for each part of the body
    """each face its part's material, its place in the part's picture as the page lays that picture out

    The figure stands at rest, upright: what a part is goes by height -- the shoes to over the ankles, the shorts from
    the waist to over the knees, the jersey from the waist to the collar -- and, for the arms, by the bone a face hangs
    on and how far along it. A part's picture runs round its bone from the front (the chest's middle, a leg's and an
    arm's front) towards the rider's left, and along it as the page's does: a jersey's from the hips up, a sleeve's to
    its cuff, the shorts' to their hem, a shin's to the foot.
    """
    body.data.materials.clear()
    for n in PARTS:
        body.data.materials.append(flat(n, SHOWN[n]))
    groups = {g.index: g.name.rsplit("_", 1)[0] for g in body.vertex_groups}
    inv = body.matrix_world.inverted()
    at = {n: inv @ rig.head(n) for n in rig.bones}
    bm = bmesh.new()
    bm.from_mesh(body.data)
    deform = bm.verts.layers.deform.verify()
    uv = bm.loops.layers.uv.verify()
    ground = min(v.co.z for v in bm.verts)
    hips, neck = (at["thigh.L"].z + at["thigh.R"].z) / 2, at["neck1"].z
    waist, collar = hips + 0.1 * (neck - hips), neck + 0.25 * (at["neck2"].z - neck)
    knee, ankle = (at["calf.L"].z + at["calf.R"].z) / 2, (at["footControl.L"].z + at["footControl.R"].z) / 2
    hem, cuff = knee + 0.16 * (hips - knee), ground + (ankle - ground) * 1.25

    # the spine's line: where the body's middle is at each height, for the angle round it
    def spine(z):
        low, high = at["pelvis_independent"].y, at["neck1"].y
        return low + (high - low) * min(1, max(0, (z - hips) / (neck - hips)))

    def part(v):
        best = max(v[deform].items(), key=lambda kv: kv[1], default=(None, 0))
        return groups.get(best[0], "")

    def along(p, a, b):
        line = b - a
        return (p - a).dot(line) / line.length_squared

    def around(p, a, b, front):
        line = (b - a).normalized()
        out = (p - a) - line * (p - a).dot(line)
        f = front - line * front.dot(line)
        return math.atan2(out.dot(line.cross(f)), out.dot(f)) / math.tau

    def hangs_on(f):
        votes = {}
        for v in f.verts:
            votes[part(v)] = votes.get(part(v), 0) + 1
        return max(votes, key=votes.get)

    def cut(at_point, normal, faces=None):
        """the mesh cut along a plane, so a hem is a line and not the faces' zigzag"""
        faces = list(bm.faces) if faces is None else faces
        among = set(faces)  # in the mesh's own order, so two builds give one file
        verts = [v for v in bm.verts if any(f in among for f in v.link_faces)]
        edges = [e for e in bm.edges if any(f in among for f in e.link_faces)]
        geom = verts + edges + faces
        bmesh.ops.bisect_plane(bm, geom=geom, dist=1e-6, plane_co=at_point, plane_no=normal)

    for z in (collar, waist, hem, cuff):
        cut(Vector((0, 0, z)), Vector((0, 0, 1)))
    for side, sign in ((".L", 1), (".R", -1)):
        a, b, wrist = at["upperArm" + side], at["foreArm" + side], at["hand" + side]
        cut(
            a + (b - a) * SLEEVE,
            (b - a).normalized(),
            [f for f in bm.faces if f.calc_center_median().x * sign > 0 and hangs_on(f).startswith("upperArm")],
        )
        cut(
            b + (wrist - b) * 0.96,
            (wrist - b).normalized(),
            [
                f
                for f in bm.faces
                if f.calc_center_median().x * sign > 0 and hangs_on(f).startswith(("foreArm", "hand"))
            ],
        )
    front = Vector((0, -1, 0))
    for f in bm.faces:
        c = f.calc_center_median()
        votes = {}
        for v in f.verts:
            votes[part(v)] = votes.get(part(v), 0) + 1
        bone = max(votes, key=votes.get)
        side = ".L" if c.x > 0 else ".R"
        uvs = None
        if bone.startswith(("upperArm", "foreArm", "hand")):
            a, b, wrist = at["upperArm" + side], at["foreArm" + side], at["hand" + side]
            if bone.startswith("upperArm") and along(c, a, b) < SLEEVE:
                kind, uvs = (
                    "sleeve",
                    [(around(corner.vert.co, a, b, front), along(corner.vert.co, a, b) / SLEEVE) for corner in f.loops],
                )
            else:
                kind = "glove" if along(c, b, wrist) > 0.96 else "forearm"
        elif c.z > collar:
            kind = "skin"
        elif c.z >= waist:
            kind = "jersey"
            uvs = [
                (
                    math.atan2(corner.vert.co.x, -(corner.vert.co.y - spine(corner.vert.co.z))) / math.tau,
                    (corner.vert.co.z - hips) / (collar - hips),
                )
                for corner in f.loops
            ]
        elif c.z >= hem:
            a, b = at["thigh" + side], at["calf" + side]
            kind, uvs = (
                "thigh",
                [(around(corner.vert.co, a, b, front), (a.z - corner.vert.co.z) / (a.z - hem)) for corner in f.loops],
            )
        elif c.z >= cuff:
            a, b = at["calf" + side], at["footControl" + side]
            kind, uvs = (
                "shin",
                [(around(corner.vert.co, a, b, front), (a.z - corner.vert.co.z) / (a.z - cuff)) for corner in f.loops],
            )
        else:
            kind = "shoe"
        f.material_index = PARTS.index(kind)
        f.smooth = True
        if uvs:
            # a face across the picture's seam keeps its corners together: the picture repeats
            first = uvs[0][0]
            for corner, (u, v) in zip(f.loops, uvs, strict=True):
                corner[uv].uv = (u - round(u - first), min(1, max(0, v)))
    bm.to_mesh(body.data)
    bm.free()


def ponytail(body, tie, thick, long):
    """hair tied under the helmet's back, hanging as straight down as the neck and the back under it let it: hung
    forward, it went through the neck and stood out on the chest"""
    skin = BVHTree.FromPolygons(
        [Vector(p) for p in posed_points(body)], [tuple(f.vertices) for f in body.data.polygons]
    )

    def room(way):  # the least there is between it and the skin
        least = math.inf
        for share in (0.5, 0.7, 0.9):
            p = tie + way * long * share
            at, out, _, far = skin.find_nearest(p)
            least = min(least, math.copysign(far, (p - at).dot(out)) - thick * math.sqrt(1 - (2 * share - 1) ** 2))
        return least

    ways = [Vector((0, math.sin(math.radians(lean)), -math.cos(math.radians(lean)))) for lean in range(0, 120, 2)]
    way = next((way for way in ways if room(way) >= 0), max(ways, key=room))
    print("HAIR", round(math.degrees(math.atan2(way.y, -way.z))), "degrees back from straight down, room", room(way))
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=10,
        ring_count=8,
        radius=1,
        location=tie + way * long / 2,
        rotation=way.to_track_quat("Z", "Y").to_euler(),
    )
    tail = bpy.context.active_object
    tail.scale = (thick, thick, long / 2)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    tail.name = "hair"
    tail.data.materials.append(flat("hair", (0.2, 0.12, 0.07), 0.8))
    return tail


def helmet_for(rig, body, hair):
    """a helmet, glasses and, where asked, a ponytail, parts that ride on the head: sized by the head as it is held"""
    groups = {g.index: g.name.rsplit("_", 1)[0] for g in body.vertex_groups}
    on_head = [
        i
        for i, v in enumerate(body.data.vertices)
        if v.groups and groups.get(max(v.groups, key=lambda g: g.weight).group, "") == "head"
    ]
    pts = posed_points(body)[on_head]
    lo, hi = pts.min(axis=0), pts.max(axis=0)
    mid, wide, deep, high = Vector((lo + hi) / 2), hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]
    made = []
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=24, ring_count=14, radius=1, location=mid + Vector((0, deep * 0.06, high * 0.2))
    )
    shell = bpy.context.active_object
    shell.scale = (wide * 0.6, deep * 0.66, high * 0.42)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bm = bmesh.new()
    bm.from_mesh(shell.data)
    # its rim: over the brow in front, lower at the back
    bmesh.ops.bisect_plane(
        bm,
        geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
        dist=1e-6,
        plane_co=(0, 0, 0.02 * high),
        plane_no=Vector((0, 0.16 * high / (deep * 0.66), 1)).normalized(),
        clear_inner=True,
    )
    bm.to_mesh(shell.data)
    bm.free()
    # a road helmet's shape: longer than the head, drawn out and down a little at the back
    for v in shell.data.vertices:
        if v.co.y > 0:
            v.co.y *= 1.28
            v.co.z -= 0.1 * high * (v.co.y / (deep * 0.66)) ** 2
    shell.name = "helmet"
    shell.data.materials.append(flat("helmet", (0.9, 0.9, 0.9), 0.4))
    made.append(shell)
    # its vents: dark slots along it, five across
    vents = []
    for k in range(-2, 3):
        for row, (y, long) in enumerate(((-0.3, 0.3), (0.12, 0.36), (0.58, 0.3))):
            if abs(k) == 2 and row != 1:
                continue
            x = k * wide * 0.2
            top = (
                high
                * 0.42
                * math.sqrt(
                    max(
                        0.05,
                        1 - (x / (wide * 0.6)) ** 2 - (y * deep * 0.66 / (deep * 0.66 * (1.28 if y > 0 else 1))) ** 2,
                    )
                )
            )
            bpy.ops.mesh.primitive_cube_add(
                size=1,
                location=shell.location + Vector((x, y * deep * 0.66, top - 0.1 * high * (max(y, 0) ** 2) - 0.004)),
            )
            slot = bpy.context.active_object
            slot.scale = (wide * 0.085, deep * long * 0.5, high * 0.05)
            slot.rotation_euler = (math.radians(-38 * y), math.radians(34 * x / (wide * 0.6)), 0)
            vents.append(slot)
    bpy.ops.object.select_all(action="DESELECT")
    for slot in vents:
        slot.select_set(True)
    bpy.context.view_layer.objects.active = vents[0]
    bpy.ops.object.join()
    slots = bpy.context.active_object
    bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)
    slots.name = "vents"
    slots.data.materials.append(flat("dark", (0.03, 0.035, 0.04)))
    made.append(slots)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=24, radius=1, depth=1, end_fill_type="NOTHING", location=mid + Vector((0, deep * 0.02, high * 0.07))
    )
    band = bpy.context.active_object
    band.scale = (wide * 0.53, deep * 0.55, high * 0.14)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bm = bmesh.new()
    bm.from_mesh(band.data)
    bmesh.ops.bisect_plane(
        bm,
        geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
        dist=1e-6,
        plane_co=(0, -deep * 0.2, 0),
        plane_no=(0, 1, 0),
        clear_outer=True,
    )
    bm.to_mesh(band.data)
    bm.free()
    band.name = "glasses"
    band.data.materials.append(flat("glass", (0.02, 0.02, 0.03), 0.2))
    made.append(band)
    if hair:
        made.append(ponytail(body, mid + Vector((0, deep * 0.52, -high * 0.12)), wide * 0.15, high * 0.5))
    bone = rig.bones["head"]
    held = (
        rig.arm.matrix_world @ bone.matrix @ Matrix.Translation((0, bone.bone.length, 0))
    )  # a bone holds a part at its tail
    bpy.context.view_layer.update()
    for obj in made:
        for poly in obj.data.polygons:
            poly.use_smooth = True
        world = obj.matrix_world.copy()
        obj.parent = rig.arm
        obj.parent_type = "BONE"
        obj.parent_bone = bone.name
        obj.matrix_parent_inverse = held.inverted()
        obj.matrix_basis = world
    return made


def ankle_at(who, bike, sign, turn):
    """where a foot's ankle is at a turn of the cranks, and how far its toes point down: the foot on its pedal"""
    axle = Vector(
        (
            sign * who["feet"],
            bike["bb"].y - math.sin(turn) * bike["crank"],
            bike["bb"].z + math.cos(turn) * bike["crank"],
        )
    )
    toe = math.radians(14 + 9 * math.sin(turn - 0.6))  # the toes lower through the push, level at the bottom
    return axle + Vector((0, BALL * math.cos(toe), bike["sole"] + 0.025 + BALL * math.sin(toe))), toe


# The seat stays on the saddle: over the hip joints the pelvis alone holds the body's points, and the thighs have
# theirs again HIPS_FREE under the joints, as the figure stands. The figure's own thighs carried its seat with them,
# and each stroke of a leg lifted its side: the rider wagged his behind as he pedalled, and children saw it (the
# maintainer, 2026-12-13). What he wagged most was the thigh itself, thrown out to the side at the top of each stroke
# (KNEE_OUT); held this far down, the seat's points stray 4 mm over a turn of the cranks, from 16 (seat_sway).
HIPS_HOLD, HIPS_FREE = 0.10, 0.24
# which way the knee leaves the line from hip to pedal: forward, a little up, and across the bike by this -- nothing:
# the leg works in one plane, as a rider's does. At 0.12 out the knees stood wide of the frame at the top of each
# stroke (the maintainer, 2026-12-13); a rider's go straight, or a touch inward.
KNEE_OUT = 0.0


def steady_hips(body, rig):
    """gives the pelvis the thighs' hold on the body's points over the hip joints, fading to the thighs' own below;
    returns the seat's points -- behind the joints, about their height -- for seat_sway to measure"""
    groups = {g.name.rsplit("_", 1)[0]: g for g in body.vertex_groups}
    pelvis, thighs = groups["pelvis_independent"], {groups["thigh.L"].index, groups["thigh.R"].index}
    hips = (rig.head("thigh.L") + rig.head("thigh.R")) / 2
    pts = world_points(body)
    for v in body.data.vertices:
        theirs = min(1, max(0, (hips.z - HIPS_HOLD - pts[v.index][2]) / (HIPS_FREE - HIPS_HOLD)))
        moved = 0
        for g in v.groups:
            if g.group in thighs:
                moved += g.weight * (1 - theirs)
                g.weight *= theirs
        if moved:
            pelvis.add([v.index], moved, "ADD")
    return np.nonzero((pts[:, 1] > hips.y) & (np.abs(pts[:, 2] - hips.z + 0.02) < 0.12))[0]


def seat_sway(scene, body, seat_pts):
    """how far the seat's points stray from their middle place over a turn of the cranks: the most, the mean (m)"""
    places = []
    for frame in range(FRAMES):
        scene.frame_set(frame)
        places.append(posed_points(body)[seat_pts])
    away = np.linalg.norm(np.array(places) - np.mean(places, axis=0), axis=2).max(axis=0)
    return float(away.max()), float(away.mean())


# The shorts' seat between the legs. The figure stands with a gap between them, and sitting down opened it: over the
# saddle one saw in between the buttocks, a black hole in white shorts (the maintainer, 2026-12-24); in the woman a fold
# of the skin stood out of it, held by the pelvis alone. A strip of the shorts closes it, as their own seat does:
# standing, from over the gap to where the saddle takes it in (GUSSET_M, down from the hip joints), GUSSET_HALF_M to
# either side of the middle, stretched from buttock to buttock. It hangs on the bones its two edges' skin hangs on, and
# so does the skin under it, that moves as one with it -- wholly along the strip, less and less over GUSSET_FADE_M past
# its ends; it is lit as the skin at its edges is, so no seam shows. It lies GUSSET_PROUD_M over the skin, its edges
# and its top as much under it, and the skin beneath is let in GUSSET_IN_M
GUSSET_M, GUSSET_FADE_M, GUSSET_HALF_M, GUSSET_PROUD_M = (0.09, 0.175), (0.01, 0.075), 0.035, 0.002
GUSSET_IN_M = 0.01
GUSSET_ROWS, GUSSET_COLUMNS = 10, 7


def mixed(holds):
    """the bones' hold of a place between several, each given with its share: {bone's group: weight}"""
    hold = {}
    for one, share in holds:
        for group, weight in one.items():
            hold[group] = hold.get(group, 0) + share * weight
    return hold


def seat_from_behind(body, pts, hips, m):
    """the shorts seen from straight behind at the strip's places, row by row: where the skin is, its bones' hold, its
    normal and its place in the shorts' picture -- where it is alone, through the gap"""
    mesh = body.data
    mesh.calc_loop_triangles()
    shorts = [t for t in mesh.loop_triangles if t.material_index == PARTS.index("thigh")]
    skin, uvs = BVHTree.FromPolygons(pts, [tuple(t.vertices) for t in shorts]), mesh.uv_layers.active.data

    def behind(x, down):
        place = Vector((hips.x + x * m, hips.y + m, hips.z - down * m))
        at, _, i, _ = skin.ray_cast(place, Vector((0, -1, 0)))
        if at is None:
            return (Vector((place.x, hips.y, place.z)),)
        corners = [mesh.vertices[c] for c in shorts[i].vertices]
        shares = poly_3d_calc([pts[c.index] for c in corners], at)
        hold = mixed([({g.group: g.weight for g in c.groups}, share) for c, share in zip(corners, shares, strict=True)])
        normal = sum((c.normal * share for c, share in zip(corners, shares, strict=True)), Vector())
        spot = sum((uvs[k].uv * share for k, share in zip(shorts[i].loops, shares, strict=True)), Vector((0, 0)))
        return at, hold, normal, spot

    across = np.linspace(-GUSSET_HALF_M, GUSSET_HALF_M, GUSSET_COLUMNS)
    return [[behind(x, down) for x in across] for down in np.linspace(*GUSSET_M, GUSSET_ROWS)]


def hang_as_strip(body, pts, hips, m, edges):
    """gives the skin under the strip the strip's own hold on the bones, and lets it in"""
    over, under = GUSSET_M
    inward = body.matrix_world.inverted()
    for v, p in zip(body.data.vertices, pts, strict=True):
        across, down = (p.x - hips.x) / m, (hips.z - p.z) / m
        share = min(1, 1 - (over - down) / GUSSET_FADE_M[0], 1 - (down - under) / GUSSET_FADE_M[1])
        if share <= 0 or abs(across) >= GUSSET_HALF_M:
            continue
        left, right = edges[min(GUSSET_ROWS - 1, max(0, round((down - over) / (under - over) * (GUSSET_ROWS - 1))))]
        t = (across / GUSSET_HALF_M + 1) / 2
        own = {g.group: g.weight for g in v.groups}
        for group, weight in mixed([(left[1], share * (1 - t)), (right[1], share * t), (own, 1 - share)]).items():
            body.vertex_groups[group].add([v.index], weight, "REPLACE")
        if down > over and p.y > hips.y:
            aside = min(1, 3 * (1 - abs(across) / GUSSET_HALF_M))
            v.co = inward @ (p - Vector((0, GUSSET_IN_M * m * share * aside, 0)))


def close_seat(body, rig, who):
    """closes the shorts between the buttocks with a strip, the figure standing"""
    mesh = body.data
    pts = [Vector(p) for p in world_points(body)]
    m = (max(p.z for p in pts) - min(p.z for p in pts)) / who["tall"]  # as in bridge_cleft
    hips = (rig.head("thigh.L") + rig.head("thigh.R")) / 2
    seen = seat_from_behind(body, pts, hips, m)
    edges = [(line[0], line[-1]) for line in seen]
    normals = [v.normal.copy() for v in mesh.vertices]
    hang_as_strip(body, pts, hips, m, edges)
    inward, bm = body.matrix_world.inverted(), bmesh.new()
    bm.from_mesh(mesh)
    deform, uv = bm.verts.layers.deform.verify(), bm.loops.layers.uv.active
    shares, middle, grid = np.linspace(0, 1, GUSSET_COLUMNS), GUSSET_COLUMNS // 2, []
    for (left, right), line in zip(edges, seen, strict=True):
        places = [left[0].lerp(right[0], t) for t in shares]
        for place, (skin, *_) in zip(places, line, strict=True):
            place.y = max(place.y, skin.y)
        # over the gap, whose own skin lies deep
        places[middle].y = max(places[middle].y, (places[middle - 1].y + places[middle + 1].y) / 2)
        row = []
        for t, place in zip(shares, places, strict=True):
            sunk = not grid or t in (0, 1)
            row.append(bm.verts.new(inward @ (place + Vector((0, (-m if sunk else m) * GUSSET_PROUD_M, 0)))))
            for group, weight in mixed([(left[1], 1 - t), (right[1], t)]).items():
                row[-1][deform][group] = weight
            normals.append(left[2].lerp(right[2], t).normalized())
        grid.append(row)
    for k, (above, below) in enumerate(pairwise(grid)):
        for column in range(GUSSET_COLUMNS - 1):
            face = bm.faces.new((above[column], above[column + 1], below[column + 1], below[column]))
            face.smooth, face.material_index = True, PARTS.index("thigh")
            side = 0 if column < middle else 1  # each half in its own leg's picture
            for loop, line in zip(face.loops, (k, k, k + 1, k + 1), strict=True):
                loop[uv].uv = edges[line][side][3]
    bm.to_mesh(mesh)
    bm.free()
    mesh.normals_split_custom_set_from_vertices(normals)


# A race's number, laid on the back as it bends: a flat plate stood 5 to 10 cm off it, or its corners sank in it. As
# wide and as high as the page's (js/riders.js setBib), its top NUMBER_DOWN of the way down the jersey's picture, under
# the team's name there; NUMBER_PROUD_M off the jersey
NUMBER_M, NUMBER_DOWN, NUMBER_PROUD_M, NUMBER_GRID = (0.24, 0.18), 85 / 256, 0.006, (13, 9)


def number_on(body, rig):
    """a race's number on the seated figure's back, its picture's top toward the head: the app shows it in a race"""
    arm, rest, posed = rig.arm, world_points(body), posed_points(body)
    body.data.calc_loop_triangles()
    jersey = [tuple(t.vertices) for t in body.data.loop_triangles if t.material_index == PARTS.index("jersey")]
    stood = BVHTree.FromPolygons([Vector(p) for p in rest], jersey)
    hips, neck, over = (arm.matrix_world @ rig.bones[n].bone.head_local for n in ("thigh.L", "neck1", "neck2"))
    middle, collar = (
        (hips.x + (arm.matrix_world @ rig.bones["thigh.R"].bone.head_local).x) / 2,
        neck.z + 0.25 * (over.z - neck.z),
    )

    def on_back(x, z):  # the back's place as it bends, for its place on the standing figure, seen from behind
        at, _, i, _ = stood.ray_cast(Vector((middle + x, neck.y + 1, z)), Vector((0, -1, 0)))
        if at is None:
            return None  # past the side of the waist
        a, b, c = corners = [Vector(posed[k]) for k in jersey[i]]
        shares = poly_3d_calc([Vector(rest[k]) for k in jersey[i]], at)
        out = (b - a).cross(c - a).normalized()
        return sum((p * share for p, share in zip(corners, shares, strict=True)), Vector()) + out * NUMBER_PROUD_M

    def way(line):  # how far along a line each of its points lies
        return np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])

    (wide, high), (columns, rows) = NUMBER_M, NUMBER_GRID
    heights = np.linspace(collar - NUMBER_DOWN * (collar - hips.z), hips.z + 0.1 * (neck.z - hips.z) + 0.01, 60)
    spine = np.array([on_back(0, z) for z in heights])
    half, points = np.linspace(0, wide / 2, columns // 2 + 1), []
    for z in np.interp(np.linspace(0, high, rows), way(spine), heights):
        sides = []
        for side in (1, -1):  # from the spine out to the rider's left and right, by the way over the back
            line = np.array([p for x in np.linspace(0, 0.14, 29) if (p := on_back(side * x, z)) is not None])
            sides.append([[np.interp(to, way(line), line[:, k]) for k in range(3)] for to in half])
        points += [*reversed(sides[0]), *sides[1][1:]]
    mesh = bpy.data.meshes.new("number")
    quads = [
        (i, i + columns, i + columns + 1, i + 1)
        for row in range(rows - 1)
        for i in range(row * columns, (row + 1) * columns - 1)
    ]
    mesh.from_pydata(points, [], quads)
    layer = mesh.uv_layers.new()
    for loop in mesh.loops:
        row, column = divmod(loop.vertex_index, columns)
        layer.uv[loop.index].vector = (column / (columns - 1), 1 - row / (rows - 1))
    mesh.shade_smooth()
    mesh.materials.append(flat("number", (0.96, 0.96, 0.92)))
    number = bpy.data.objects.new("number", mesh)
    bpy.context.scene.collection.objects.link(number)
    return number


def saddle_lift(rig, who, bike):
    """how far up its tube the saddle goes for this figure's legs: at their furthest the ankle is STRETCH of the
    thigh and the shin away from the hip"""
    thigh, shin = bike["leg"]
    out = abs(rig.head("thigh.L").x - rig.head("thigh.R").x) / 2  # the hip joint off the middle
    ankles = [ankle_at(who, bike, 1, math.tau * frame / FRAMES)[0] for frame in range(FRAMES)]
    low, high = -0.2, 0.5
    for _ in range(40):
        mid = (low + high) / 2
        hip = bike["hips"] + bike["tube"] * mid + Vector((out, 0, 0))
        if max((hip - ankle).length for ankle in ankles) < STRETCH * (thigh + shin):
            low = mid
        else:
            high = mid
    print("LEGS thigh", round(thigh, 3), "shin", round(shin, 3), "saddle up", round(low, 3))
    return low


# A rider's back is rounded a little on a bike, the small of it too: seated by the pelvis's lean alone the figure kept
# the hollow it stands with (the maintainer, 2026-12-30, #803). How much further each bone of the spine bends for it,
# degrees; the neck gives back what the shoulders lean by it, over two bones
HUNCH = (("lumbar1", 10), ("lumbar2", 20), ("ribcage", 8))


def torso_up(rig):
    """how far over the level the line from the hips to the shoulders stands, degrees"""
    hip, shoulder = rig.head("thigh.L"), rig.head("upperArm.L")
    return math.degrees(math.atan2(shoulder.z - hip.z, hip.y - shoulder.y))


def round_back(rig):
    """bends the spine by HUNCH and sets the pelvis back by as much as keeps the shoulders on their line from the hips,
    the head as it was held"""
    was = torso_up(rig)
    for bone, more in HUNCH:
        rig.turn(bone, X, more)
    back = was - torso_up(rig)
    rig.turn("pelvis_torsoControl", X, -back)
    for bone in ("neck1", "neck2"):
        rig.turn(bone, X, (back - sum(more for _, more in HUNCH)) / 2)


# The belly of a back so rounded folds: its skin goes over from the pelvis to the ribs within a few centimetres, and the
# jersey's edge stood there in ragged teeth. Seated, its points from BELLY_UNDER_M over the hip joints to BELLY_OVER_M
# over the ribs' foot, BELLY_BEFORE_M and more before the spine, are smoothed BELLY_ROUNDS times over, each time let out
# again by a little more than it was drawn in: the teeth go, the belly stays as round as it is
BELLY_UNDER_M, BELLY_OVER_M, BELLY_BEFORE_M, BELLY_ROUNDS = 0.02, 0.1, 0.03, 30


def smooth_belly(body, rig):
    """smooths the fold of the seated belly's skin"""
    arm, rest, posed = rig.arm, world_points(body), posed_points(body)
    stood = {n: arm.matrix_world @ rig.bones[n].bone.head_local for n in ("thigh.L", "lumbar2", "ribcage")}
    low, high = stood["thigh.L"].z + BELLY_UNDER_M, stood["ribcage"].z + BELLY_OVER_M
    belly = np.nonzero((rest[:, 2] > low) & (rest[:, 2] < high) & (rest[:, 1] < stood["lumbar2"].y - BELLY_BEFORE_M))[0]
    place = {i: k for k, i in enumerate(belly)}
    beside, round_it = np.zeros((len(belly), len(belly))), np.zeros((len(belly), 4))
    for edge in body.data.edges:
        for i, j in (edge.vertices, reversed(edge.vertices)):
            if i in place and j in place:
                beside[place[i], place[j]] = 1
            elif i in place:
                round_it[place[i]] += [*posed[j], 1]
    count = beside.sum(axis=1, keepdims=True) + round_it[:, 3:]
    skin = posed[belly]
    for _ in range(BELLY_ROUNDS):
        for step in (0.5, -0.53):
            skin = skin + step * ((beside @ skin + round_it[:, :3]) / count - skin)
    # each point's place as the figure stands, by the way its bones have carried it
    ways = {
        g.index: arm.matrix_world
        @ arm.pose.bones[g.name].matrix
        @ arm.pose.bones[g.name].bone.matrix_local.inverted()
        @ arm.matrix_world.inverted()
        for g in body.vertex_groups
        if g.name in arm.pose.bones
    }
    into = body.matrix_world.inverted()
    for i, to in zip(belly, skin, strict=True):
        v = body.data.vertices[i]
        way = sum(np.array(ways[g.group]) * g.weight for g in v.groups) / sum(g.weight for g in v.groups)
        v.co = into @ Vector(np.linalg.solve(way, [*to, 1])[:3])


def seat(rig, who, bike):
    """sits the figure on the bike: its saddle as high as its legs ask, its hips over it, its torso leant to the bars,
    its hands where its seat holds them"""
    arm = rig.arm
    tall = max(p[2] for p in world_points(bike["body"])) - min(p[2] for p in world_points(bike["body"]))
    arm.scale = arm.scale * (who["tall"] / tall)
    rig.update()
    ground = min(p[2] for p in world_points(bike["body"]))
    bike["sole"] = rig.head("footControl.L").z - ground  # the ankle over the ground
    # The thigh's and the shin's lengths, taken as the figure stands. Once the torso leans, the knee has gone with the
    # hips and the foot's own bone has not: measured then, the "shin" came out nearly twice its length, the knee was
    # set far forward for it, and the shin's mesh was drawn out to the foot (the maintainer, 2026-12-13: a shin twice
    # the thigh, ridden as if squatting)
    bike["leg"] = (
        (rig.head("calf.L") - rig.head("thigh.L")).length,
        (rig.head("footControl.L") - rig.head("calf.L")).length,
    )
    # the figure's measures, to hold against a rider's (a photograph's, a table of the body's proportions)
    hip, shoulder = rig.head("thigh.L"), rig.head("upperArm.L")
    top = max(p[2] for p in world_points(bike["body"]))
    measures = {
        "tall": top - ground,
        "hip up": hip.z - ground,
        "knee up": rig.head("calf.L").z - ground,
        "ankle up": bike["sole"],
        "thigh": bike["leg"][0],
        "shin": bike["leg"][1],
        "trunk": shoulder.z - hip.z,
        "upper arm": (rig.head("foreArm.L") - shoulder).length,
        "forearm": (rig.head("hand.L") - rig.head("foreArm.L")).length,
        "shoulders": abs(shoulder.x - rig.head("upperArm.R").x),
        "hips": abs(hip.x - rig.head("thigh.R").x),
        "neck up": rig.head("neck1").z - ground,
        "head up": rig.head("head").z - ground,
    }
    print("MEASURES", {k: round(v, 3) for k, v in measures.items()})
    print("SHARES", {k: round(v / measures["tall"], 3) for k, v in measures.items()})
    how = SEATS[SEAT]
    bike["hips"] = bike["hips"] - Vector((0, how.get("ahead", 0), 0))
    bike["lift"] = bike["tube"] * saddle_lift(rig, who, bike)
    bike["hips"] = bike["hips"] + bike["lift"]
    rig.turn("pelvis_torsoControl", X, who["lean"] + how["lean"])
    for bone, more in (("lumbar1", 7), ("lumbar2", 8), ("ribcage", 6)):
        rig.turn(bone, X, more)
    for bone, back in (("neck1", -16), ("neck2", -14), ("head", -20)):
        rig.turn(bone, X, back)

    def sit():  # the hip joints' middle over the saddle
        arm.location = arm.location + (bike["hips"] - (rig.head("thigh.L") + rig.head("thigh.R")) / 2)
        rig.update()

    sit()
    round_back(rig)
    sit()
    # leant further, a little, while the arms, a little bent, do not reach where the torso leans to; the head held up
    # by as much
    lean_to = bike[how.get("torso", how["hold"])]
    wide = who["hands"] if how["hands"] is None else abs(bike[how["hands"]].x)
    pad = bike.get("pad")
    for _ in range(16):
        shoulder, wrist = rig.head("upperArm.L"), Vector((wide, lean_to.y, lean_to.z))
        upper_arm = (rig.head("foreArm.L") - shoulder).length
        # on pads the upper arm alone must reach: from the shoulder down to the elbow's rest
        if how["pads"]:
            if (Vector((abs(pad.x), pad.y, pad.z)) - shoulder).length < upper_arm:
                break
        elif (wrist - shoulder).length < how["reach"] * (
            upper_arm + (rig.head("hand.L") - rig.head("foreArm.L")).length
        ):
            break
        rig.turn("pelvis_torsoControl", X, 2)
        rig.turn("neck1", X, -2)
        sit()
    print("TORSO up", round(torso_up(rig), 1), "degrees")
    # each wrist where the glove closed round the bar has its cuff (right_grip), the left the right's mirror
    pieces, place, right, middle = right_grip(bike, how["grip"])
    wrists = {".R": right, ".L": Vector((2 * middle - right.x, right.y, right.z))}
    bike["fist"] = (pieces, place, middle)
    for side, sign in ((".L", 1), (".R", -1)):
        shoulder, wrist = rig.head("upperArm" + side), wrists[side]
        upper = (rig.head("foreArm" + side) - shoulder).length
        fore = (rig.head("hand" + side) - rig.head("foreArm" + side)).length
        if how["pads"]:
            # the elbow on its pad -- as near it as the upper arm lets it be -- the forearm along the bars to the tip
            rest = Vector((sign * abs(pad.x), pad.y, pad.z))
            elbow = shoulder + (rest - shoulder).normalized() * upper
            wrist = elbow + (wrist - elbow).normalized() * fore
        else:
            elbow = joint(shoulder, wrist, upper, fore, Vector((sign * 0.5, 0.25, -1)))
        rig.point("upperArm" + side, elbow)
        rig.point("upperArm_rotate" + side, elbow)
        rig.point("foreArm" + side, wrist)
        rig.point("foreArm_rotate" + side, wrist)
        rig.point("hand" + side, wrist + (wrist - elbow).normalized() * 0.08)  # on along the forearm, the glove on it
        # on pads the forearm, its elbow on the pad, ends inside the glove: the man's by 3 cm, the woman's by 1.2
        print("WRIST from its cuff", side, f"{100 * (rig.head('hand' + side) - wrists[side]).length:.1f} cm")


def pedal(rig, who, bike):
    """a turn of the cranks in FRAMES steps: each foot on its pedal, its knee where its thigh and shin put it"""
    legs = ["thigh.L", "calf.L", "footControl.L", "thigh.R", "calf.R", "footControl.R"]
    rest = {side: (rig.world("footControl" + side).copy(), rig.head("footControl" + side)) for side in (".L", ".R")}
    for frame in range(FRAMES + 1):
        phase = math.tau * frame / FRAMES
        for side, sign, turn in ((".R", -1, phase), (".L", 1, phase + math.pi)):
            ankle, toe = ankle_at(who, bike, sign, turn)
            hip = rig.head("thigh" + side)
            knee = joint(hip, ankle, *bike["leg"], Vector((sign * KNEE_OUT, -1, 0.2)))
            rig.point("thigh" + side, knee)
            rig.point("calf" + side, ankle)
            m, at = rest[side]
            rig.set_world(
                "footControl" + side,
                Matrix.Translation(ankle) @ Matrix.Rotation(toe, 4, X) @ Matrix.Translation(-at) @ m,
            )
        rig.key(legs, frame)


# The hands (the maintainer, 2026-12-15: the figure's own were open, the fingers spread, beside the bar, not round it):
# the first person's glove closed round the bar where first person's rule holds it, set on the bar's own way there
# (desktop/page/riders.js holdOn and onBar, hands.js its pieces and its frame: one rule and one hand for both views),
# the figure's wrist brought to its cuff, the figure's own hand taken away and the glove riding on the hand's bone, as
# the helmet rides on the head's
PAGE = Path(__file__).resolve().parents[2] / "desktop" / "page"
FIST_PARTS = {"glove": 0, "pad": 0, "strap": 0, "skin": 1}  # hands.js's parts in the figure's materials: glove, skin


def node_run(code, *args, sent=None):
    """runs a piece of the app's own code in node, what it prints read as JSON"""
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("node is not on the PATH: the gloves and their places are the app's (desktop/page)")
    out = subprocess.run(  # noqa: S603 -- fixed argv, no shell
        [node, "-e", code, *args], input=sent, capture_output=True, text=True, check=False
    )
    if out.returncode:
        raise RuntimeError(f"desktop/page: {out.stderr.strip()}")
    return json.loads(out.stdout)


def to_bike(v):
    """a way before the eyes (x right, y up, z back to the eyes) in the bike's frame here (x left, y back, z up)"""
    return Vector((-v[0], v[2], v[1]))


def right_grip(bike, grip):
    """the right hand on its bar: its pieces in its own frame (hands.js), and (where a point of that frame is, the
    wrist, the bar's middle) -- placed by first person's rule and then on the bar's own way there, as first person
    holds every grip but a time trial's (riders.js holdOn, onBar): the figures' forearms are their own"""
    bars = bike["bar_pts"]
    middle = float(bars[:, 0].min() + bars[:, 0].max()) / 2
    code = (
        "let s = ''; process.stdin.on('data', d => { s += d; }).on('end', () => Promise.all([import(process.argv[1]),"
        " import(process.argv[2])]).then(([r, h]) => { const { grip, surface, marks } = JSON.parse(s);"
        " const held = r.gripOn(grip, surface, marks, true);"
        " const frame = h.handFrame(grip, r.turned(held.along));"
        " console.log(JSON.stringify({ at: held.at, frame, pieces: h.handPieces(grip, frame) })); }))"
    )

    def gltf(points):  # the bike's frame here as glTF has it: y up, the front +z
        return np.round(np.asarray(points, dtype=float).reshape(-1, 3)[:, [0, 2, 1]] * [1, 1, -1], 5).tolist()

    marks = {k: gltf(bike[k])[0] for k in ("grip", "tip") if k in bike}
    sent = json.dumps({"grip": grip, "surface": gltf(bike["bar_surface"]), "marks": marks})
    got = node_run(code, (PAGE / "riders.js").as_uri(), (PAGE / "hands.js").as_uri(), sent=sent)
    centre, axes = Vector((got["at"][0], -got["at"][2], got["at"][1])), [to_bike(got["frame"][k]) for k in "xyz"]
    bike["held"] = got["at"]
    # the bar runs through either fist -- the left the right's mirror through the bar's middle, which a bar not even
    # about its middle would put beside it --: its surface round the fist's middle on all sides but a gap
    flip = Vector((-1, 1, 1))
    left = Vector((2 * middle - centre.x, centre.y, centre.z)), [a * flip for a in axes]
    for side, (at, way) in (("right", (centre, axes)), ("left", left)):
        if (sides := round_bar(bike["bar_surface"], at, way, got["frame"]["grip"]["r"])) < 6:
            raise RuntimeError(f"{grip}: the bar round the {side} fist's middle on {sides} sides of 8")

    def place(p):
        return centre + axes[0] * p[0] + axes[1] * p[1] + axes[2] * p[2]

    return got["pieces"], place, place(got["frame"]["grip"]["wrist"]), middle


def round_bar(surface, at, axes, r):
    """on how many sides of 8 a bar's surface lies round a fist's middle, within its fingers' reach"""
    rel = surface - np.array(at)
    ring = rel[(np.abs(rel @ np.array(axes[0])) < 0.01) & (np.linalg.norm(rel, axis=1) < r + 0.006)]
    return len(
        {int((math.atan2(p @ np.array(axes[2]), p @ np.array(axes[1])) + math.pi) / (math.pi / 4)) % 8 for p in ring}
    )


def fist_mesh(name, pieces, place, materials):
    """the glove's pieces as one mesh in the bike's frame: its limbs cones with a ball at each end, its lumps balls
    stretched along their half-axes; the forearm left to the figure's own. Cut coarser than before the eyes, one ball
    at each joint: seen from a metre or more, and twelve figures carry them"""
    bm = bmesh.new()
    joints = set()
    for piece in pieces:
        if piece["part"] == "arm":
            continue
        before = set(bm.faces)
        if "axes" in piece:
            ax = [place(a) - place((0, 0, 0)) for a in piece["axes"]]
            m = Matrix.Translation(place(piece["at"])) @ Matrix((ax[0], ax[1], ax[2])).transposed().to_4x4()
            bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=9, radius=1.0, matrix=m)
        else:
            a, b = place(piece["a"]), place(piece["b"])
            way = b - a
            turn = way.to_track_quat("Z", "Y").to_matrix().to_4x4()
            m = Matrix.Translation((a + b) / 2) @ turn
            bmesh.ops.create_cone(
                bm, cap_ends=False, segments=10, radius1=piece["r"], radius2=piece["r2"], depth=way.length, matrix=m
            )
            for at, r in ((a, piece["r"]), (b, piece["r2"])):
                if (joint_at := tuple(round(v, 4) for v in at)) not in joints:
                    joints.add(joint_at)
                    bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=7, radius=r, matrix=Matrix.Translation(at))
        for f in set(bm.faces) - before:
            f.material_index = FIST_PARTS[piece["part"]]
            f.smooth = True
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    for mat in materials:
        mesh.materials.append(mat)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def mirrored(obj, middle, name):
    """the left hand: the right's mirror through the bar's middle, its faces turned to face out again"""
    copy = bpy.data.objects.new(name, obj.data.copy())
    copy.data.name = name
    bpy.context.scene.collection.objects.link(copy)
    bm = bmesh.new()
    bm.from_mesh(copy.data)
    for v in bm.verts:
        v.co.x = 2 * middle - v.co.x
    bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(copy.data)
    bm.free()
    return copy


def hands_on(rig, body, fists):
    """the gloves ride on the hands' bones, the figure's own hands taken away (its faces mostly the hands' bones')"""
    for side, obj in fists.items():
        bone = rig.bones["hand" + side]
        held = rig.arm.matrix_world @ bone.matrix @ Matrix.Translation((0, bone.bone.length, 0))
        world = obj.matrix_world.copy()
        obj.parent = rig.arm
        obj.parent_type = "BONE"
        obj.parent_bone = bone.name
        obj.matrix_parent_inverse = held.inverted() @ world
    groups = {g.index: g.name.rsplit("_", 1)[0] for g in body.vertex_groups}
    bm = bmesh.new()
    bm.from_mesh(body.data)
    deform = bm.verts.layers.deform.active
    gone = [
        v
        for v in bm.verts
        if v[deform] and groups.get(max(v[deform].items(), key=lambda g: g[1])[0], "") in ("hand.L", "hand.R")
    ]
    bmesh.ops.delete(bm, geom=gone, context="VERTS")
    bm.to_mesh(body.data)
    bm.free()


def marks(scene):
    """a flat bar's grip, a time trial's pad and tip: the marks a bike carries (build_bike.py), its +x side's"""
    found = ("grip", "pad", "tip")
    return {name: Vector(scene.objects[name].matrix_world.translation) for name in found if name in scene.objects}


def build(key, who):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.fps = FRAMES
    scene.frame_start, scene.frame_end = 0, FRAMES
    bpy.ops.import_scene.gltf(filepath=BIKE)
    bike_objs = [o for o in scene.objects if o.type == "MESH"]
    named = {o.name: o for o in bike_objs}
    seat_pts, bar_pts = world_points(named["seat"]), world_points(named["bars"])
    bb = Vector(named["crank"].matrix_world.translation)
    crank = math.hypot(*(Vector(named["pedalL"].matrix_world.translation) - bb).yz)
    bike = {
        "bb": bb,
        "crank": crank,
        # the hip joints: over the saddle's middle, a hand over its top
        "hips": Vector(
            (0, float(seat_pts[:, 1].min() * 0.5 + seat_pts[:, 1].max() * 0.5), float(seat_pts[:, 2].max()) + 0.115)
        ),
        # the hoods: the bars' front, a little under their top
        "hoods": Vector((0, float(bar_pts[:, 1].min()) + 0.045, float(bar_pts[:, 2].max()) - 0.005)),
    }
    bike.update(marks(scene))
    # the drops: the bars' lowest stretch, which runs back from their hooks -- a wrist a little over its front
    low = bar_pts[bar_pts[:, 2] < bar_pts[:, 2].min() + 0.03]
    bike["drops"] = Vector((0, float(low[:, 1].min()) + 0.03, float(low[:, 2].mean()) + 0.035))
    # the seat's tube: from the cranks' axle to the foot of the seat's post, the way the saddle goes up
    post = seat_pts[seat_pts[:, 2] < seat_pts[:, 2].min() + 0.01]
    foot = Vector((0, float(post[:, 1].mean()), float(post[:, 2].min())))
    bike["tube"] = (foot - Vector((0, bb.y, bb.z))).normalized()
    before = set(scene.objects)
    bpy.ops.import_scene.gltf(filepath=FIGURES)
    new = [o for o in scene.objects if o not in before]
    arms = sorted((o for o in new if o.type == "ARMATURE"), key=lambda o: o.name)
    arm = arms[who["rig"]]
    body = next(o for o in new if o.type == "MESH" and o.parent == arm and len(o.vertex_groups))
    for o in new:
        if o not in (arm, body):
            bpy.data.objects.remove(o)
    # free of the file's frame: the figure standing at the world's middle, facing the bike's way
    world = arm.matrix_world.copy()
    arm.parent = None
    arm.matrix_world = world
    # the file's figure stands in a pose over its skeleton's rest: that pose made the rest, the mesh as it stands in it,
    # so the mesh's points and the bones' places are one frame's
    bpy.context.view_layer.objects.active = body
    for mod in [m for m in body.modifiers if m.type == "ARMATURE"]:
        bpy.ops.object.modifier_apply(modifier=mod.name)
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode="OBJECT")
    body.modifiers.new("skeleton", "ARMATURE").object = arm
    pts = world_points(body)
    arm.location = arm.location - Vector(
        (float(pts[:, 0].mean()), float((pts[:, 1].min() + pts[:, 1].max()) / 2), float(pts[:, 2].min()))
    )
    bpy.context.view_layer.update()
    bike["body"] = body
    bike["bar_pts"] = bar_pts
    bike["bar_surface"] = surface(named["bars"])
    rig = Rig(arm)
    # the figure's faces each had corners of their own, for its faceted look: joined, then smoothed, then dressed
    bm = bmesh.new()
    bm.from_mesh(body.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bm.to_mesh(body.data)
    bm.free()
    smooth = body.modifiers.new("smooth", "SUBSURF")
    smooth.levels = 1
    body.modifiers.move(len(body.modifiers) - 1, 0)  # before the skeleton bends it
    bpy.context.view_layer.objects.active = body
    bpy.ops.object.modifier_apply(modifier=smooth.name)
    print("CLEFT bridged", *bridge_cleft(body, rig, who), "(points, the most in metres)")
    dress(body, rig)
    seat_pts = steady_hips(body, rig)
    close_seat(body, rig, who)
    seat(rig, who, bike)
    smooth_belly(body, rig)
    extras = helmet_for(rig, body, who["hair"])
    extras.append(number_on(body, rig))
    # the saddle's way up, for the app to move the bike's own seat by ("saddle"), and the post that much longer
    lift = bpy.data.objects.new("saddle", None)
    scene.collection.objects.link(lift)
    lift.location = bike["lift"]
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.0135, depth=bike["lift"].length + 0.06)
    post_obj = bpy.context.object
    post_obj.name = "post"
    post_obj.data.materials.append(flat("dark", (0.02, 0.022, 0.025)))
    post_obj.rotation_euler = bike["tube"].to_track_quat("Z", "Y").to_euler()
    post_obj.location = foot + bike["lift"] / 2
    for seat_part in (named["seat"],):
        seat_part.location = seat_part.location + bike["lift"]  # for the preview: the app moves its own
    extras = [*extras, lift, post_obj]
    arm.animation_data_create()
    action = bpy.data.actions.new("ride")
    arm.animation_data.action = action
    pedal(rig, who, bike)
    print("SEAT strays", *(f"{100 * v:.1f} cm" for v in seat_sway(scene, body, seat_pts)), "(the most, the mean)")
    scene.frame_set(0)
    pieces, place, middle = bike["fist"]
    worn = [next(m for m in body.data.materials if m.name == name) for name in ("glove", "skin")]
    right = fist_mesh("gloveR", pieces, place, worn)
    left = mirrored(right, middle, "gloveL")
    hands_on(rig, body, {".R": right, ".L": left})
    extras = [*extras, right, left]
    print(
        "RIDER",
        key,
        "tris",
        sum(len(p.vertices) - 2 for p in body.data.polygons),
        "hips",
        [round(v, 3) for v in bike["hips"]],
        "hoods",
        [round(v, 3) for v in bike["hoods"]],
        "bb",
        [round(v, 3) for v in bb],
        "crank",
        round(crank, 3),
    )
    if PREVIEW:
        back = bpy.data.worlds.new("w")
        scene.world = back
        back.use_nodes = True
        back.node_tree.nodes["Background"].inputs[0].default_value = (0.5, 0.6, 0.75, 1)
        sun = bpy.data.lights.new("s", "SUN")
        sun.energy = 3
        lamp = bpy.data.objects.new("s", sun)
        scene.collection.objects.link(lamp)
        lamp.rotation_euler = (math.radians(50), 0, math.radians(120))
        cam = bpy.data.cameras.new("c")
        cam.type = "ORTHO"
        cam.ortho_scale = 2.1
        eye = bpy.data.objects.new("c", cam)
        scene.collection.objects.link(eye)
        scene.camera = eye
        scene.render.engine = "BLENDER_EEVEE"
        scene.render.resolution_x, scene.render.resolution_y = 760, 760
        scene.view_settings.view_transform = "Standard"
        for view, loc, rot in (
            ("side", (-10, 0, 0.9), (math.pi / 2, 0, -math.pi / 2)),
            ("front", (0, -10, 0.9), (math.pi / 2, 0, 0)),
            ("back", (3, 9, 2.4), (math.radians(80), 0, math.radians(162))),
        ):
            for frame in (0, 6, 12):
                scene.frame_set(frame)
                eye.location, eye.rotation_euler = loc, rot
                scene.render.filepath = f"{PREVIEW}_{key}_{view}_{frame}.png"
                bpy.ops.render.render(write_still=True)
    scene.frame_set(0)  # written from the turn's start, whatever was looked at
    bpy.ops.object.select_all(action="DESELECT")
    for o in (arm, body, *extras):
        o.select_set(True)
    name = f"rider_{key}{'' if SEAT == 'drops' else '_' + SEAT}"
    bpy.ops.export_scene.gltf(
        filepath=f"{OUT}/{name}.glb",
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_animations=True,
        export_frame_range=True,
        export_force_sampling=True,
        export_apply=False,
        export_skins=True,
        export_materials="EXPORT",
    )
    seated(name, bar_pts, bike["held"])


def seated(name, bar_pts, held):
    """notes the bike a figure was seated on, its bars' box then and where its right fist closed on them, in glTF's
    frame (y up, the front +z), to the millimetre: a figure left as it was when its bike's bars or the rule of where a
    hand holds change, or seated on another bike, holds the air -- or the bar another way than before the eyes -- and
    the test holds the notes against the bikes and the rule (desktop/test/riders.test.js)"""
    path = Path(OUT) / "figures.json"
    notes = json.loads(path.read_text()) if path.exists() else {}
    lo, hi = bar_pts.min(axis=0), bar_pts.max(axis=0)
    box = [[lo[0], lo[2], -hi[1]], [hi[0], hi[2], -lo[1]]]
    notes[name] = {
        "bike": Path(BIKE).stem,
        "bars": [[round(float(v), 3) for v in corner] for corner in box],
        "hold": [round(float(v), 3) for v in held],
    }
    path.write_text(
        "{\n" + ",\n".join(f"  {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(notes.items())) + "\n}\n"
    )


for rider_key, rider in RIDERS.items():
    build(rider_key, rider)
