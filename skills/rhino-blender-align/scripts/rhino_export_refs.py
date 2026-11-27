"""Export a few reference objects from Rhino to FBX, to register a Blender file on the Rhino model.

ARGS:
  layer   full layer path holding the shared model (e.g. "14TH FLOOR::MODELING::FBX IMPORT")
  names   object names to export; pick 3-5 large, distinct, uniquely named objects that span the model
          in x, y AND z (floor slab, end walls, roof/vault). Omit to auto-pick the 4 largest uniquely named.
  out     absolute .fbx path (e.g. _Outputs/O_<project>/To Blender/<name> - reference.fbx)

Prints the exact bounding boxes so the Blender side can be checked against them.
Rhino's FBX also carries layer empties and named-view cameras - blender_align.py removes those.
"""
import Rhino, System, json
doc = __rhino_doc__
A = ARGS
li = doc.Layers.FindByFullPath(A["layer"], -1)
if li < 0: raise Exception("layer %r not found" % A["layer"])
objs = list(doc.Objects.FindByLayer(doc.Layers[li]))
counts = {}
for o in objs: counts[o.Attributes.Name] = counts.get(o.Attributes.Name, 0) + 1
if A.get("names"):
    pick = [o for o in objs if o.Attributes.Name in A["names"]]
else:
    uniq = [o for o in objs if o.Attributes.Name and counts[o.Attributes.Name] == 1]
    pick = sorted(uniq, key=lambda o: -o.Geometry.GetBoundingBox(True).Diagonal.Length)[:4]
dupes = [o.Attributes.Name for o in pick if counts[o.Attributes.Name] > 1]
if dupes: raise Exception("names are not unique on the layer, pairing would be ambiguous: %s" % dupes)
if len(pick) < 2: raise Exception("need at least 2 named reference objects")
out = A["out"]; System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(out))
if System.IO.File.Exists(out): System.IO.File.Delete(out)
prev = [o.Id for o in doc.Objects.GetSelectedObjects(False, False)]
doc.Objects.UnselectAll()
for o in pick: o.Select(True)
ok = Rhino.RhinoApp.RunScript('-_Export "%s" _Enter' % out, False)
doc.Objects.UnselectAll()
for g in prev: doc.Objects.Select(g)
doc.Views.Redraw()
fi = System.IO.FileInfo(out)
bbs = {}
for o in pick:
    b = o.Geometry.GetBoundingBox(True)
    bbs[o.Attributes.Name] = [round(v, 3) for v in (b.Min.X, b.Min.Y, b.Min.Z, b.Max.X, b.Max.Y, b.Max.Z)]
print("RESULT " + json.dumps({"exported": ok and fi.Exists, "bytes": fi.Length if fi.Exists else 0, "units": str(doc.ModelUnitSystem), "bboxes": bbs}))
