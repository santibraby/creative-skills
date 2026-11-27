"""Extrude every closed curve on a walls layer into capped solids on a sibling layer (rebuildable).

ARGS:
  source   "14TH FLOOR::WALLS"            closed planar curves (walls and holes)
  target   "14TH FLOOR::WALLS 3D"         created if missing; its old solids are replaced
  height   wall height in model units (ask the user; venue ceiling heights are usually 120-180")
  base_z   optional, default 0

Holes become voids because CreatePlanarBreps nests inner curves inside outer ones.
"""
import Rhino, System, json
from System.Drawing import Color
doc = __rhino_doc__
A = ARGS; tol = doc.ModelAbsoluteTolerance
src = doc.Layers.FindByFullPath(A["source"], -1)
if src < 0: raise Exception("source layer missing")
ti = doc.Layers.FindByFullPath(A["target"], -1)
if ti < 0:
    parent, name = A["target"].rsplit("::", 1) if "::" in A["target"] else (None, A["target"])
    Lt = Rhino.DocObjects.Layer(); Lt.Name = name; Lt.Color = Color.FromArgb(0, 120, 255)
    if parent: Lt.ParentLayerId = doc.Layers[doc.Layers.FindByFullPath(parent, -1)].Id
    ti = doc.Layers.Add(Lt)
old = list(doc.Objects.FindByLayer(doc.Layers[ti]))
crvs = [o.Geometry.DuplicateCurve() for o in doc.Objects.FindByLayer(doc.Layers[src])
        if o.ObjectType == Rhino.DocObjects.ObjectType.Curve and o.Geometry.IsClosed and o.Geometry.IsPlanar()]
breps = Rhino.Geometry.Brep.CreatePlanarBreps(crvs, tol) or []
z0 = float(A.get("base_z", 0)); H = float(A["height"])
path = Rhino.Geometry.LineCurve(Rhino.Geometry.Point3d(0, 0, z0), Rhino.Geometry.Point3d(0, 0, z0 + H))
new = []; failed = 0
for b in breps:
    for f in b.Faces:
        e = f.CreateExtrusion(path, True)
        if e is None: failed += 1; continue
        if e.SolidOrientation == Rhino.Geometry.BrepSolidOrientation.Inward: e.Flip()
        if abs(z0) > 1e-9: e.Translate(0, 0, z0)
        a = doc.CreateDefaultAttributes(); a.LayerIndex = ti; a.Name = "wall"
        g = doc.Objects.AddBrep(e, a)
        if g != System.Guid.Empty: new.append(g)
if new:                                   # replace the previous extrusions only once the new ones exist
    for o in old: doc.Objects.Delete(o, True)
doc.Views.Redraw()
print("RESULT " + json.dumps({"curves": len(crvs), "faces": len(breps), "solids": len(new), "failed": failed,
                              "replaced": len(old) if new else 0, "height": H}))
