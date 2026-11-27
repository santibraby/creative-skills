"""Create (or update) layers by full path. Never renames, deletes or moves objects.

ARGS:
  layers  [{"path": "14TH FLOOR::WALLS::MARKUP", "color": [255,0,255], "print_color": [255,0,255],
            "print_weight": 0.35, "linetype": "WALL TYPE A", "visible": true, "locked": false}, ...]
          only "path" is required; parents are created as needed (black, default settings).

Lesson: Layer(name) / Layers.Add(name) / FindByFullPath(name) with one string argument fail in Rhino 9
("No overload") - always build a Layer object and use FindByFullPath(path, -1).
"""
import Rhino, json
from System.Drawing import Color
doc = __rhino_doc__

def ensure(path):
    i = doc.Layers.FindByFullPath(path, -1)
    if i >= 0: return i, False
    parts = path.split("::"); parent = None; made = False
    for k in range(len(parts)):
        sub = "::".join(parts[:k+1]); j = doc.Layers.FindByFullPath(sub, -1)
        if j < 0:
            L = Rhino.DocObjects.Layer(); L.Name = parts[k]
            if parent is not None: L.ParentLayerId = parent
            j = doc.Layers.Add(L); made = True
        parent = doc.Layers[j].Id
    return doc.Layers.FindByFullPath(path, -1), made

report = []
for spec in ARGS["layers"]:
    i, made = ensure(spec["path"]); L = doc.Layers[i]
    if "color" in spec: L.Color = Color.FromArgb(*spec["color"])
    if "print_color" in spec: L.PlotColor = Color.FromArgb(*spec["print_color"])
    if "print_weight" in spec: L.PlotWeight = float(spec["print_weight"])
    if "linetype" in spec:
        t = doc.Linetypes.Find(spec["linetype"])
        if t < 0: raise Exception("linetype %r not found" % spec["linetype"])
        L.LinetypeIndex = t
    if "visible" in spec: L.IsVisible = bool(spec["visible"])
    if "locked" in spec: L.IsLocked = bool(spec["locked"])
    report.append({"path": spec["path"], "created": made})
doc.Views.Redraw()
print("RESULT " + json.dumps(report))
