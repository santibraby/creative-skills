"""Dump the curves on one or more layers as JSON (read-only).

ARGS:
  layers   ["14TH FLOOR::WALLS", "14TH FLOOR::WALLS::MARKUP"]
  out      optional absolute path for the JSON (else it is printed - fine for small layers)

Writes {"<layer>": [{"id", "name", "closed", "type", "pts": [[x,y],...] or null}, ...]}.
"name" is empty for curves the user drew; generated walls are named "wall" / "hole".
Curves that are not polylines get pts = null (report them; never silently convert).
"""
import Rhino, json
doc = __rhino_doc__
res = {}
for path in ARGS["layers"]:
    i = doc.Layers.FindByFullPath(path, -1)
    if i < 0: res[path] = None; continue
    rows = []
    for o in doc.Objects.FindByLayer(doc.Layers[i]):
        if o.ObjectType != Rhino.DocObjects.ObjectType.Curve: continue
        c = o.Geometry; ok, pl = c.TryGetPolyline()
        rows.append({"id": str(o.Id), "name": o.Attributes.Name or "", "closed": c.IsClosed,
                     "type": c.GetType().Name, "pts": [[round(p.X, 3), round(p.Y, 3)] for p in pl] if ok else None})
    res[path] = rows
txt = json.dumps(res)
if ARGS.get("out"):
    open(ARGS["out"], "w").write(txt)
print("RESULT " + json.dumps({k: (None if v is None else len(v)) for k, v in res.items()}) + ("" if ARGS.get("out") else "\n" + txt))
