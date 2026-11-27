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
  2. Asks which group to push (command-line options; Enter repeats the last one).
  3. Writes _exports\RHINO TO BLENDER - <Group>.rbx (the sync file Blender's "Rhino Link" add-on pulls) and,
     with also_fbx, _exports\RHINO TO BLENDER - <Group>.fbx as before.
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
    cfg = {"exports_dir": os.path.join(folder, "_exports"), "also_fbx": True, "groups": {}, "last": None}
    if existing: cfg["groups"]["Existing"] = existing
    if design: cfg["groups"]["Design"] = design
    cfg["groups"]["All"] = [t for t in tops if not any(w in t.upper() for w in ("DRAFTING", "UNDERLAY", "DEFPOINTS")) and t != "0"]
    json.dump(cfg, open(cfg_path, "w"), indent=2)
    Rhino.RhinoApp.WriteLine("PushBlender: created %s - edit it to change the push groups." % cfg_path)

names = list(cfg["groups"].keys())
go = Rhino.Input.Custom.GetOption()
go.SetCommandPrompt("Push to Blender (Enter = %s)" % (cfg.get("last") or names[0]))
for n in names: go.AddOption(n.replace(" ", ""))
go.AcceptNothing(True)
r = go.Get()
if r == Rhino.Input.GetResult.Option: choice = names[go.OptionIndex() - 1]
elif r == Rhino.Input.GetResult.Nothing: choice = cfg.get("last") or names[0]
else: raise SystemExit

layers = [l for l in cfg["groups"][choice] if doc.Layers.FindByFullPath(l, -1) >= 0]
if not layers:
    Rhino.RhinoApp.WriteLine("PushBlender: group %s has no existing layers - edit %s" % (choice, cfg_path)); raise SystemExit
exp = cfg.get("exports_dir") or os.path.join(folder, "_exports")
if not os.path.isdir(exp): os.makedirs(exp)
stem = os.path.join(exp, "RHINO TO BLENDER - %s" % choice)
P = os.path.join(HERE, "rhino_push.py")
exec(compile(open(P).read(), P, "exec"), {"__rhino_doc__": doc, "ARGS": {"layers": layers, "out": stem + ".rbx"}})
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
cfg["last"] = choice; json.dump(cfg, open(cfg_path, "w"), indent=2)
Rhino.RhinoApp.WriteLine("PushBlender: pushed '%s' (%s) -> %s.rbx" % (choice, ", ".join(layers), stem))
