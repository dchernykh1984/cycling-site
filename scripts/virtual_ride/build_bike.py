"""The road bike of the desktop app's riders (issue #618).

blender -b -P build_bike.py -- <bike gltf> <out.glb> [preview.png]

"B'Twin Triban 100 Road Bike" by Tomaso (CC BY 4.0), changed: brought to the page's frame of a rider (js/riders.js:
metres, the ground at 0, forward its +z, the rear axle at z -0.48 and the front at 0.52), its meshes thinned, its
pictures -- the maker's name among them -- left out for plain colours the app gives (desktop/page/riders.js), its
cranks, pedals and wheels parts of their own. Run in Blender 5.3; the file goes to desktop/page/models/bike.glb.
"""

import math
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector

ARGS = sys.argv[sys.argv.index("--") + 1 :]
REAR_Z, FRONT_Z = -0.48, 0.52
KEEP = {"frame": 0.12, "parts": 0.045, "bars": 0.04, "seat": 0.12, "crank": 0.1, "pedal": 0.2, "wheel": 0.085}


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
out = {
    "frame": (parts["Frame"], [paint]),
    "parts": (joined([parts["Various bike parts"], parts["Various bike parts 2"]], "parts"), [dark]),
    "bars": (parts["Steering wheel"], [dark]),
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
for name in ("seat", "bars"):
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
