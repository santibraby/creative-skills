"""Register the open Blender file on the Rhino model (run inside Blender: execute_blender_code).

Set the three values at the top, then run the whole file as the code string.
  FBX         the reference FBX exported by rhino_export_refs.py (absolute Windows path)
  APPLY       False = import + measure only (report the transform);  True = also move/scale the Blender file
  KEEP_REFS   keep the imported reference meshes in the "FROM RHINO" collection (default) or delete them

What it does:
 1. imports the FBX into a "FROM RHINO" collection, removes the empties and cameras Rhino packs into FBX,
    and un-parents the reference meshes keeping their world position;
 2. pairs each reference with the Blender object of the same name ("Vault_Glass.001" -> "Vault_Glass");
 3. solves one uniform scale + translation from the paired bounding boxes and reports the residual;
 4. (APPLY) applies that transform to every top-level object except the references, then re-measures.
A residual above ~1 cm means the files differ by a rotation or are not the same model: stop and ask.
Rotation is not solved on purpose - our files share axes; a rotated file is a different problem.
"""
FBX = r"C:\path\to\reference.fbx"
APPLY = False
KEEP_REFS = True

import bpy, statistics
from mathutils import Vector, Matrix

def wbb(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return (Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts))),
            Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts))))

before = set(bpy.data.objects)
bpy.ops.object.select_all(action='DESELECT')
bpy.ops.import_scene.fbx(filepath=FBX)
new = [o for o in bpy.data.objects if o not in before]
col = bpy.data.collections.get("FROM RHINO") or bpy.data.collections.new("FROM RHINO")
if col.name not in bpy.context.scene.collection.children: bpy.context.scene.collection.children.link(col)
refs = []
for o in new:
    if o.type != 'MESH': continue
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
    for c in list(o.users_collection): c.objects.unlink(o)
    col.objects.link(o); refs.append(o)
for o in new:
    if o.type != 'MESH': bpy.data.objects.remove(o, do_unlink=True)
bpy.context.view_layer.update()

pairs = []
for r in refs:
    base = r.name.rsplit('.', 1)[0] if r.name.rsplit('.', 1)[-1].isdigit() else r.name
    e = bpy.data.objects.get(base)
    if e is not None and e not in refs: pairs.append((e, r))
unpaired = [r.name for r in refs if r not in [p[1] for p in pairs]]
if not pairs:
    result = {"error": "no reference matched a Blender object by name", "refs": [r.name for r in refs]}
else:
    scales = []
    for e, r in pairs:
        emn, emx = wbb(e); rmn, rmx = wbb(r)
        de = (emx - emn).length
        if de > 1e-9: scales.append((rmx - rmn).length / de)
    s = statistics.mean(scales)
    ts = []
    for e, r in pairs:
        emn, emx = wbb(e); rmn, rmx = wbb(r); ts += [rmn - emn*s, rmx - emx*s]
    t = Vector((statistics.mean(v.x for v in ts), statistics.mean(v.y for v in ts), statistics.mean(v.z for v in ts)))
    resid = max((v - t).length for v in ts)
    result = {"pairs": [[e.name, r.name] for e, r in pairs], "unpaired_refs": unpaired,
              "scale": round(s, 6), "scale_spread": round(max(scales) - min(scales), 6),
              "translation_m": [round(v, 4) for v in t], "max_residual_m": round(resid, 4), "applied": False}
    if APPLY and resid < 0.01 and (max(scales) - min(scales)) < 1e-3:
        M = Matrix.Translation(t) @ Matrix.Scale(s, 4); moved = 0
        for o in bpy.data.objects:
            if o in refs or o.parent is not None: continue
            o.matrix_world = M @ o.matrix_world; moved += 1
        bpy.context.view_layer.update()
        result["applied"] = True; result["moved_objects"] = moved
        result["after_mismatch_m"] = [[e.name, round(max((wbb(e)[0] - wbb(r)[0]).length, (wbb(e)[1] - wbb(r)[1]).length), 5)] for e, r in pairs]
    elif APPLY:
        result["refused"] = "residual or scale spread too large - files differ by more than move/scale"
    if not KEEP_REFS and result.get("applied"):
        for r in refs: bpy.data.objects.remove(r, do_unlink=True)
