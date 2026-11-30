"""Headless test of the studio presets (Rhino Link add-on), no Rhino needed.

    cd tests && ../bpyenv/bin/python test_presets.py <folder with the PRESET 'SCENES'>

The PRESET scene files are licensed and not in this repo: pass the SCENES folder of a licensed copy.
Checks: a Product preset brings the template's lights/camera/backdrop (not the placeholder), copies its look, keeps
the studio sampling settings, fits the rig to the model (light power x scale^2); switching preset replaces the rig;
going back to Architecture removes it; a file set up before presets existed is left alone.
"""
import os, sys, json, struct, array, tempfile
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCENES = sys.argv[-1]
tmp = tempfile.mkdtemp(); agents = os.path.join(tmp, "_Agents"); os.makedirs(agents)
os.symlink(REPO, os.path.join(agents, "creative-skills"))
json.dump({"preset_scenes": SCENES}, open(os.path.join(agents, "studio-machine.json"), "w"))
LIB = os.path.join(agents, "creative-skills"); EXP = os.path.join(tmp, "_exports"); os.makedirs(EXP)

def box_push(path, preset, size_in):
    s = size_in; c = [(dx*s - s/2, dy*s - s/2, dz*s) for dx in (0, 1) for dy in (0, 1) for dz in (0, 1)]
    quads = [(0,1,3,2),(4,6,7,5),(0,4,5,1),(2,3,7,6),(0,2,6,4),(1,5,7,3)]
    V = array.array('f'); N = array.array('f'); F = array.array('i')
    for q in quads:
        b = len(V)//3
        for k in q: V.extend(c[k]); N.extend((0, 0, 1))
        F.extend((b, b+1, b+2, b+3))
    H = {"version": 1, "units": "Inches", "to_m": 0.0254, "layers": ["PRODUCT"], "pushed": "t", "preset": preset,
         "view": {"name": "Perspective", "location": [100, -100, 60], "target": [0, 0, 10], "lens_35mm": 50},
         "objects": [{"id": "P1", "name": "LAMP", "layer": "PRODUCT", "material": "", "color": [200, 200, 200], "v": [0, 24], "f": [0, 6]}],
         "materials": {}, "bytes": {"v": len(V)*4, "n": len(N)*4, "f": len(F)*4}}
    hb = json.dumps(H).encode()
    open(path, "wb").write(b"RBX1" + struct.pack("<I", len(hb)) + hb + V.tobytes() + N.tobytes() + F.tobytes())
    t = os.path.getmtime(path) - 5; os.utime(path, (t, t))          # older than the 1 s "still writing" guard

import bpy, importlib.util
bpy.ops.wm.read_homefile(use_factory_startup=True)
spec = importlib.util.spec_from_file_location("fr_rhino_link_addon", os.path.join(REPO, "skills/rhino-blender-sync/scripts/fr_rhino_link_addon.py"))
m = importlib.util.module_from_spec(spec); sys.modules["fr_rhino_link_addon"] = m; spec.loader.exec_module(m)
m.DEFAULT_LIB = LIB; m.register()
sc = bpy.context.scene; sc.fr_rhino_link.exports_dir = EXP + os.sep
rbx = os.path.join(EXP, "RHINO TO BLENDER - All.rbx")
ok = True
def check(label, cond, extra=""):
    global ok; ok &= bool(cond); print(("PASS " if cond else "FAIL ") + label, extra)
def state():
    rig = next((o for o in sc.objects if o.get("fr_preset_rig")), None)
    lights = {o.name: round(o.data.energy, 2) for o in sc.objects if o.type == 'LIGHT'}
    return rig, lights

# 1. new file, Product - Vivid, a 30" (0.762 m) object
box_push(rbx, "product-vivid", 30)
m._pull_pending(bpy.context); print(" ", sc.fr_rhino_link.last_result)
rig, lights = state()
check("vivid: preset recorded", sc.get("fr_preset") == "product-vivid" and sc.fr_rhino_link.preset == "product-vivid")
check("vivid: factory cube/light gone, placeholder not brought in", not bpy.data.objects.get("Cube") and not bpy.data.objects.get("Light")
      and not any("PLACEHOLDER" in o.name for o in bpy.data.objects), [o.name for o in sc.objects])
check("vivid: scene camera is the preset camera", sc.camera and "DEFAULT CAM" in sc.camera.name, sc.camera and sc.camera.name)
check("vivid: look copied", sc.view_settings.look.endswith("High Contrast"), sc.view_settings.look)
check("vivid: resolution kept from preset", (sc.render.resolution_x, sc.render.resolution_y) == (2000, 2500))
check("vivid: studio viewport samples", sc.cycles.preview_samples == 25 and abs(sc.cycles.time_limit - 60) < 1e-6)
s = 30*0.0254/0.4
check("vivid: rig fitted", rig and abs(rig.scale.x - s) < 1e-3, rig and round(rig.scale.x, 3))
check("vivid: key light x scale^2", abs(lights.get("KEY LIGHT", 0) - 80*s*s) < 0.05, lights)
# 2. same file, PushBlender sends Product - Rays
box_push(rbx, "product-rays", 30)
m._pull_pending(bpy.context); print(" ", sc.fr_rhino_link.last_result)
rig, lights = state()
vol = next((o for o in sc.objects if "VOLUME" in o.name and o.type == 'MESH'), None)
dens = vol and [n.inputs["Density"].default_value for n in vol.active_material.node_tree.nodes if n.bl_idname == "ShaderNodeVolumePrincipled"][0]
check("rays: vivid replaced", "COLOR FILL" not in lights and "VOLUME EMITTER" in lights and len([o for o in sc.objects if o.get("fr_preset_rig")]) == 1, sorted(lights))
check("rays: volume density / scale", dens is not None and abs(dens - 0.75/s) < 1e-3, dens)
check("rays: model untouched", [o for o in sc.objects if o.get("rhino_id")][0].name == "LAMP")
# 3. back to Architecture - Standard
box_push(rbx, "architecture-standard", 30)
m._pull_pending(bpy.context); print(" ", sc.fr_rhino_link.last_result)
rig, lights = state()
check("arch: product rig removed", rig is None and not lights and not any(c.get("fr_preset_part") for c in bpy.data.collections), [o.name for o in sc.objects])
check("arch: rhino camera + 1920x1080", sc.camera and sc.camera.name.startswith("RHINO -") and sc.render.resolution_x == 1920)
# 4. a file set up before presets existed keeps its set-up when the push says architecture
bpy.ops.wm.read_homefile(use_factory_startup=True); sc = bpy.context.scene
sc["fr_scene_setup"] = True; sc.fr_rhino_link.exports_dir = EXP + os.sep; sc.render.resolution_x = 1234
box_push(rbx, "architecture-standard", 30); m._pull_pending(bpy.context)
check("old file: not set up again", sc.render.resolution_x == 1234 and bpy.data.objects.get("Cube") is not None)
print("ALL PASS" if ok else "SOME FAILED")
