#! python3
r"""PushBlender - one-command push from Rhino (run by the user, no agent needed).

Install once (the agent does this with the user's OK): a Rhino alias
    PushBlender  ->  _-RunPythonScript "<library>\\skills\\rhino-blender-sync\\scripts\\fr_push_go.py"

What it does:
  1. Reads push groups from "<model name>.blender.json" next to the .3dm. On first run it creates one:
       {"exports_dir": "<model folder>\\_exports", "also_fbx": true,
        "groups": {"Existing": ["_MODELING::EXISTING CONDITIONS"], "Design": ["DESIGN"], "All": [<top layers>]}}
     (groups are guessed from the top-level layer names; edit the JSON - or ask Claude - to change them,
      e.g. "Walls": ["14TH FLOOR::WALLS 3D"], "Ceilings": ["CEILINGS"])
  2. Asks which group to push (command-line options; Enter repeats the last one) and, with the Preset dropdown, how
     Blender should set the scene up: Architecture - Standard, Product - Standard / Vivid / Rays. The preset is kept
     per project in the .blender.json; picking another one later rebuilds the Blender scene's lighting with it.
  3. Writes _exports\RHINO TO BLENDER - <Group>.rbx (the sync file Blender's "Rhino Link" add-on pulls) and,
     with also_fbx, _exports\RHINO TO BLENDER - <Group>.fbx as before.
  4. If Blender isn't running: opens it (exe from _Agents\studio-machine.json) with the project's .blend
     (_Outputs\O_<project>\To Blender\<model>.blend), or a new file in the STUDIO layout that is saved there,
     and pulls the push - studio defaults applied on the first pull. Set "open_blender": false to turn this off.
A push never changes the Rhino model.
"""
import Rhino, System, json, os
doc = Rhino.RhinoDoc.ActiveDoc
LIB = r"C:\Users\Forma Rosa Studio\Documents\FORMA ROSA STUDIO\_CREATIVE Rhino\_Agents\creative-skills"
HERE = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.path.join(LIB, "skills", "rhino-blender-sync", "scripts")
if not doc.Path:
    Rhino.RhinoApp.WriteLine("PushBlender: save the Rhino file first (the push settings live next to it)."); raise SystemExit
folder, base = os.path.dirname(doc.Path), os.path.splitext(os.path.basename(doc.Path))[0]
cfg_path = os.path.join(folder, base + ".blender.json")

tops = [L.FullPath for L in doc.Layers if not L.IsDeleted and L.ParentLayerId == System.Guid.Empty]
if os.path.exists(cfg_path):
    cfg = json.load(open(cfg_path))
else:
    def pick(words): return [t for t in tops if any(w in t.upper() for w in words)]
    existing = pick(["EXISTING", "_MODELING", "SITE", "CONTEXT"])
    design = pick(["DESIGN", "PROPOSED"])
    cfg = {"exports_dir": os.path.join(folder, "_exports"), "also_fbx": True, "open_blender": True, "groups": {}, "last": None}
    if existing: cfg["groups"]["Existing"] = existing
    if design: cfg["groups"]["Design"] = design
    cfg["groups"]["All"] = [t for t in tops if not any(w in t.upper() for w in ("DRAFTING", "UNDERLAY", "DEFPOINTS")) and t != "0"]
    json.dump(cfg, open(cfg_path, "w"), indent=2)
    Rhino.RhinoApp.WriteLine("PushBlender: created %s - edit it to change the push groups." % cfg_path)

# Blender scene presets (labels from references/blender-scene-defaults.json): Architecture - Standard, Product - Vivid, ...
import re
try:
    D = json.load(open(os.path.join(os.path.dirname(HERE), "references", "blender-scene-defaults.json"), encoding="utf-8"))
    PRESETS = [(k, v.get("label", k)) for k, v in D.get("presets", {}).items()] or [("architecture-standard", "Architecture - Standard")]
    default_preset = D.get("preset_default", PRESETS[0][0])
except Exception:
    PRESETS = [("architecture-standard", "Architecture - Standard")]; default_preset = PRESETS[0][0]
keys = [k for k, _ in PRESETS]
pi = keys.index(cfg.get("preset")) if cfg.get("preset") in keys else (keys.index(default_preset) if default_preset in keys else 0)
opt_names = [re.sub(r"[^A-Za-z0-9]", "", lab) for _, lab in PRESETS]          # command-line option names: letters/digits only

names = list(cfg["groups"].keys())
by_opt = dict((re.sub(r"[^A-Za-z0-9_]", "", n.replace(" ", "")), n) for n in names)
while True:
    go = Rhino.Input.Custom.GetOption()
    go.SetCommandPrompt("Push to Blender as %s (Enter = %s)" % (PRESETS[pi][1], cfg.get("last") or names[0]))
    go.AddOptionList("Preset", System.Array[System.String](opt_names), pi)
    for o in by_opt: go.AddOption(o)
    go.AcceptNothing(True)
    r = go.Get()
    if r == Rhino.Input.GetResult.Option:
        op = go.Option()
        if op.EnglishName == "Preset": pi = op.CurrentListOptionIndex; continue      # picked from the dropdown
        choice = by_opt[op.EnglishName]; break
    elif r == Rhino.Input.GetResult.Nothing:
        choice = cfg.get("last") or names[0]; break
    else:
        raise SystemExit
preset = PRESETS[pi][0]

layers = [l for l in cfg["groups"][choice] if doc.Layers.FindByFullPath(l, -1) >= 0]
if not layers:
    Rhino.RhinoApp.WriteLine("PushBlender: group %s has no existing layers - edit %s" % (choice, cfg_path)); raise SystemExit
exp = cfg.get("exports_dir") or os.path.join(folder, "_exports")
if not os.path.isdir(exp): os.makedirs(exp)
stem = os.path.join(exp, "RHINO TO BLENDER - %s" % choice)
P = os.path.join(HERE, "rhino_push.py")
exec(compile(open(P).read(), P, "exec"), {"__rhino_doc__": doc, "ARGS": {"layers": layers, "out": stem + ".rbx", "preset": preset}})
if cfg.get("also_fbx", True):                      # the FBX the studio has always used, for anything else
    def in_scope(path): return any(path == r or path.startswith(r + "::") for r in layers)
    prev = [o.Id for o in doc.Objects.GetSelectedObjects(False, False)]
    doc.Objects.UnselectAll(); n = 0
    for o in doc.Objects:
        Lr = doc.Layers[o.Attributes.LayerIndex]
        if in_scope(Lr.FullPath) and Lr.IsVisible and not o.IsHidden and o.ObjectType != Rhino.DocObjects.ObjectType.Curve:
            n += o.Select(True) and 1 or 0
    if n: Rhino.RhinoApp.RunScript('-_Export "%s.fbx" _Enter' % stem, False)
    doc.Objects.UnselectAll()
    for g_ in prev: doc.Objects.Select(g_)
    doc.Views.Redraw()
cfg["last"] = choice; cfg["preset"] = preset; json.dump(cfg, open(cfg_path, "w"), indent=2)
Rhino.RhinoApp.WriteLine("PushBlender: pushed '%s' (%s) as %s -> %s.rbx" % (choice, ", ".join(layers), PRESETS[pi][1], stem))

# ---------------------------------------------------------------- open Blender (if it isn't already)
def _blender_running():
    import subprocess
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq blender.exe", "/NH"], capture_output=True, text=True,
                             creationflags=0x08000000).stdout
        return "blender.exe" in out.lower()
    except Exception:
        return False

if cfg.get("open_blender", True):
    machine = os.path.join(os.path.dirname(LIB), "studio-machine.json")
    exe = cfg.get("blender_exe") or (json.load(open(machine)).get("blender_exe") if os.path.exists(machine) else "")
    if not cfg.get("blend_file"):
        # _CREATIVE Rhino/_Projects/P_<name>/<model>.3dm  ->  _CREATIVE Rhino/_Outputs/O_<name>/To Blender/<model>.blend
        proj = os.path.basename(folder)
        root = os.path.dirname(os.path.dirname(folder))
        if proj.startswith("P_") and os.path.basename(os.path.dirname(folder)) == "_Projects":
            cfg["blend_file"] = os.path.join(root, "_Outputs", "O_" + proj[2:], "To Blender", base + ".blend")
        else:
            cfg["blend_file"] = os.path.join(folder, base + ".blend")
        json.dump(cfg, open(cfg_path, "w"), indent=2)
    if _blender_running():
        Rhino.RhinoApp.WriteLine("PushBlender: Blender is open - click Pull new pushes in its Rhino tab (or turn on Auto-pull).")
    elif not exe or not os.path.isfile(exe):
        Rhino.RhinoApp.WriteLine("PushBlender: Blender not found - set blender_exe in %s" % machine)
    else:
        import subprocess
        opener = os.path.join(HERE, "fr_blender_open.py")
        args = [exe] + ([cfg["blend_file"]] if os.path.isfile(cfg["blend_file"]) else []) + ["--python", opener, "--", exp, cfg["blend_file"]]
        subprocess.Popen(args, close_fds=True)
        Rhino.RhinoApp.WriteLine("PushBlender: opening Blender (%s)" % (os.path.basename(cfg["blend_file"]) if os.path.isfile(cfg["blend_file"]) else "new file in the STUDIO layout"))
