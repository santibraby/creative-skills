"""Headless tests for the Rhino -> Blender pull (no Rhino needed).

    python3 -m venv bpyenv && bpyenv/bin/pip install bpy numpy pillow
    cd tests && ../bpyenv/bin/python test_pull.py

Writes synthetic .rbx pushes into a temp folder and checks: objects arrive separately, materials are rebuilt
from Rhino and shared, user edits survive re-pushes, deleted objects are parked, other push groups and lights
are untouched, vertices are welded and faces flat.
"""
import os, sys, tempfile
LIB = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PULL = os.path.join(LIB, "skills", "rhino-blender-sync", "scripts", "blender_pull.py")
os.chdir(tempfile.mkdtemp())
import json, struct, array, sys
def box(x0, y0, z0, s):   # Rhino-style: each face meshed separately -> 24 unwelded verts, 6 quads
    c = [(x0+dx*s, y0+dy*s, z0+dz*s) for dx in (0,1) for dy in (0,1) for dz in (0,1)]
    quads = [(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
    V, N, F = [], [], []
    normals = [(-1,0,0),(1,0,0),(0,-1,0),(0,1,0),(0,0,-1),(0,0,1)]
    for qi, q in enumerate(quads):
        base = len(V)
        for k in q: V.append(c[k]); N.append(normals[qi])
        F.append((base, base+1, base+2, base+3))
    return V, N, F
def write(path, layers, objs):
    V = array.array('f'); NN = array.array('f'); FF = array.array('i'); recs = []
    for o in objs:
        v, n, f = box(*o["box"]); v0, f0 = len(V)//3, len(FF)//4
        for p in v: V.extend(p)
        for p in n: NN.extend(p)
        for q in f: FF.extend(q)
        recs.append({"id": o["id"], "name": o.get("name", ""), "layer": o["layer"], "material": "", "color": [200, 100, 50], "v": [v0, len(v)], "f": [f0, len(f)]})
    H = {"version": 1, "units": "Inches", "to_m": 0.0254, "layers": layers, "pushed": "test", "objects": recs,
         "bytes": {"v": len(V)*4, "n": len(NN)*4, "f": len(FF)*4}}
    hb = json.dumps(H).encode()
    open(path, "wb").write(b"RBX1" + struct.pack("<I", len(hb)) + hb + V.tobytes() + NN.tobytes() + FF.tobytes())
write("push1.rbx", ["DESIGN"], [{"id": "A", "layer": "DESIGN::BAR", "box": (0,0,0,40)}, {"id": "B", "layer": "DESIGN::BAR", "box": (100,0,0,40)}])
write("push2.rbx", ["DESIGN"], [{"id": "A", "layer": "DESIGN::BAR", "box": (0,0,10,40)}, {"id": "C", "layer": "DESIGN::STAGE", "box": (200,0,0,40)}])
write("push_ex.rbx", ["EXISTING"], [{"id": "E", "layer": "EXISTING", "box": (0,200,0,400)}])

import bpy
bpy.ops.wm.read_factory_settings(use_empty=True)
g = {}; exec(open(PULL).read().replace('RBX = r"C:\\path\\to\\RHINO TO BLENDER - Group.rbx"', 'RBX = ""'), g)
pull = g["pull"]
light = bpy.data.objects.new("Sun", bpy.data.lights.new("Sun", "SUN")); bpy.context.scene.collection.objects.link(light)
print("existing :", pull("push_ex.rbx"))
print("push 1   :", pull("push1.rbx"))
A = [o for o in bpy.data.objects if o.get("rhino_id") == "A"][0]
velvet = bpy.data.materials.new("RED VELVET"); A.data.materials[0] = velvet          # user sets a material in Blender
print("A verts after weld:", len(A.data.vertices), "| smooth faces:", sum(p.use_smooth for p in A.data.polygons))
print("dry run  :", pull("push2.rbx", DRY_RUN=True))
print("push 2   :", pull("push2.rbx"))
A = [o for o in bpy.data.objects if o.get("rhino_id") == "A"][0]
B = [o for o in bpy.data.objects if o.get("rhino_id") == "B"][0]
E = [o for o in bpy.data.objects if o.get("rhino_id") == "E"][0]
zmin = min((A.matrix_world @ v.co).z for v in A.data.vertices)
print("A keeps material:", A.data.materials[0].name, "| A moved to z=%.4f m (expect %.4f)" % (zmin, 10*0.0254))
print("B parked in:", [c.name for c in B.users_collection], "| existing untouched:", [c.name for c in E.users_collection])
print("Sun untouched:", light.name in bpy.context.scene.collection.objects)
print("collections:", sorted(c.name for c in bpy.data.collections))

# ---------------- materials
from PIL import Image
for n, c in (('RedVelvet_BaseColor', (120,10,20)), ('RedVelvet_Normal', (128,128,255)), ('GreenDrape_BaseColor', (9,70,42))): Image.new('RGB', (8,8), c).save(n + '.png')
for n in ('RedVelvet_Roughness', 'GreenDrape_Bump'): Image.new('L', (8,8), 160).save(n + '.png')
cwd = os.getcwd()
def write_m(path, layers, objs, mats):
    write(path, layers, objs)
    raw = open(path, "rb").read(); hl = struct.unpack("<I", raw[4:8])[0]; H = json.loads(raw[8:8+hl]); body = raw[8+hl:]
    H["materials"] = mats
    for o, spec in zip(H["objects"], objs): o["material"] = spec.get("material", "")
    hb = json.dumps(H).encode(); open(path, "wb").write(b"RBX1" + struct.pack("<I", len(hb)) + hb + body)
mats = {"RED VELVET": {"type": "Physically Based", "base_color": [0.44, 0.035, 0.086], "roughness": 0.82, "metallic": 0.0, "sheen": 1.0, "clearcoat": 0.0, "opacity": 1.0,
          "textures": {"base": {"file": cwd + "/RedVelvet_BaseColor.png", "tile": 24.0, "amount": 100},
                       "bump": {"file": cwd + "/RedVelvet_Normal.png", "tile": 24.0, "amount": 15},
                       "roughness": {"file": cwd + "/RedVelvet_Roughness.png", "tile": 24.0, "amount": 100}}},
        "GREEN DRAPE": {"type": "Custom", "base_color": [0.035, 0.27, 0.16], "roughness": 0.13, "metallic": 0.0, "opacity": 1.0,
          "textures": {"base": {"file": cwd + "/GreenDrape_BaseColor.png", "tile": 12.0, "amount": 100},
                       "bump": {"file": cwd + "/GreenDrape_Bump.png", "tile": 12.0, "amount": 15}}}}
objs = [{"id": "S1", "layer": "DESIGN::FURNITURE", "box": (0,0,0,30), "material": "RED VELVET"},
        {"id": "S2", "layer": "DESIGN::FURNITURE", "box": (50,0,0,30), "material": "RED VELVET"},
        {"id": "D1", "layer": "DESIGN::DRAPE", "box": (0,80,0,30), "material": "GREEN DRAPE"},
        {"id": "N1", "layer": "DESIGN::DRAPE", "box": (60,80,0,30)}]
write_m("pm1.rbx", ["DESIGN"], objs, mats)
bpy.ops.wm.read_factory_settings(use_empty=True)
g = {}; exec(open(PULL).read().replace('RBX = r"C:\\path\\to\\RHINO TO BLENDER - Group.rbx"', 'RBX = ""'), g)
r = g["pull"]("pm1.rbx"); print("pull 1:", {k: r[k] for k in ("added", "materials_created", "placeholders")})
by = {o["rhino_id"]: o for o in bpy.data.objects if o.get("rhino_id")}
print("separate objects:", sorted(by), "| S1/S2 share:", by["S1"].data.materials[0] == by["S2"].data.materials[0], by["S1"].data.materials[0].name)
rv = bpy.data.materials["RED VELVET"]; nodes = {n.bl_idname for n in rv.node_tree.nodes}
bs = rv.node_tree.nodes["Principled BSDF"]
print("RED VELVET nodes:", sorted(nodes))
print("  base linked:", bs.inputs["Base Color"].is_linked, "| normal linked:", bs.inputs["Normal"].is_linked, "| rough linked:", bs.inputs["Roughness"].is_linked, "| sheen:", round(bs.inputs["Sheen Weight"].default_value, 2))
mp = [n for n in rv.node_tree.nodes if n.bl_idname == "ShaderNodeMapping"][0]; print("  box tile m:", round(1/mp.inputs["Scale"].default_value[0], 4), "(24in = 0.6096)")
gd = bpy.data.materials["GREEN DRAPE"]; print("GREEN DRAPE bump node:", any(n.bl_idname == "ShaderNodeBump" for n in gd.node_tree.nodes), "| N1 ->", by["N1"].data.materials[0].name)
bs.inputs["Roughness"].links and rv.node_tree.links.remove(bs.inputs["Roughness"].links[0]); bs.inputs["Roughness"].default_value = 0.33   # user tweaks in Blender
write_m("pm2.rbx", ["DESIGN"], [dict(objs[0], box=(0,0,5,30)), objs[1], objs[2], objs[3], {"id": "S3", "layer": "DESIGN::FURNITURE", "box": (100,0,0,30), "material": "RED VELVET"}], mats)
r = g["pull"]("pm2.rbx"); print("pull 2:", {k: r[k] for k in ("updated", "added", "materials_created")})
by = {o["rhino_id"]: o for o in bpy.data.objects if o.get("rhino_id")}
print("user tweak kept:", round(bpy.data.materials["RED VELVET"].node_tree.nodes["Principled BSDF"].inputs["Roughness"].default_value, 2), "| new S3 uses:", by["S3"].data.materials[0].name, "| duplicates:", [m.name for m in bpy.data.materials if m.name.startswith("RED VELVET.")])
