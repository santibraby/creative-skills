"""Add closed wall polylines to a layer - add first, verify, then (optionally) remove what they replace.

ARGS:
  layer     "14TH FLOOR::WALLS"
  polys     [[is_hole, [[x, y], ...]], ...]   (extract_walls.py output; closing point not repeated)
            or a path to that JSON on the PC ("polys_file")
  replace   "none"       - only add (default)
            "generated"  - after adding and verifying, delete the old objects on the layer whose Name is
                           "wall" or "hole" (our previous pass). Curves the user drew have no name and stay.
            ["<id>", ...] - delete exactly these object ids after verifying
  z         elevation (default 0)

Rules this enforces (from an incident where walls vanished): fresh attributes per object, nothing is
deleted until every new polyline has been added and read back, polygons are validated first, counts logged.
"""
import Rhino, System, json
doc = __rhino_doc__
A = ARGS
li = doc.Layers.FindByFullPath(A["layer"], -1)
if li < 0: raise Exception("layer %r not found - create it first (lib/rhino_layers.py)" % A["layer"])
polys = A.get("polys") or json.load(open(A["polys_file"]))
z = float(A.get("z", 0))

def valid(pts):
    if len(pts) < 3: return "fewer than 3 points"
    area = 0.0
    for i in range(len(pts)):
        x1, y1 = pts[i]; x2, y2 = pts[(i+1) % len(pts)]; area += x1*y2 - x2*y1
    return None if abs(area) > 1.0 else "zero area"
problems = [(i, valid(p)) for i, (h, p) in enumerate(polys) if valid(p)]
if problems: raise Exception("invalid polygons, nothing added: %s" % problems)

L = doc.Layers[li]
before = list(doc.Objects.FindByLayer(L)); before_ids = set(o.Id for o in before)
new_ids = []
for hole, pts in polys:
    a = doc.CreateDefaultAttributes(); a.LayerIndex = li; a.Name = "hole" if hole else "wall"
    pl = Rhino.Geometry.Polyline([Rhino.Geometry.Point3d(x, y, z) for x, y in pts] + [Rhino.Geometry.Point3d(pts[0][0], pts[0][1], z)])
    g = doc.Objects.AddPolyline(pl, a)
    if g == System.Guid.Empty: raise Exception("AddPolyline failed - %d added so far, nothing deleted" % len(new_ids))
    new_ids.append(g)
ok = all(doc.Objects.FindId(g) is not None and doc.Objects.FindId(g).Geometry.IsClosed for g in new_ids)
if not ok: raise Exception("verification failed after adding - nothing deleted; new ids: %s" % [str(g) for g in new_ids])

removed = 0
rep = A.get("replace", "none")
if rep == "generated":
    for o in before:
        if o.Attributes.Name in ("wall", "hole") and doc.Objects.Delete(o, True): removed += 1
elif isinstance(rep, list):
    for s in rep:
        g = System.Guid(s)
        if g in before_ids and doc.Objects.Delete(g, True): removed += 1
after = len(list(doc.Objects.FindByLayer(L)))
user_drawn = len([o for o in doc.Objects.FindByLayer(L) if not o.Attributes.Name])
doc.Views.Redraw()
print("RESULT " + json.dumps({"layer": A["layer"], "before": len(before), "added": len(new_ids), "removed": removed,
                              "after": after, "user_drawn_kept": user_drawn}))
