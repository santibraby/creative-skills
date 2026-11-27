"""Create or rebuild a Physically Based material in Rhino from texture maps, with box mapping.

ARGS:
  name        material name as the user gave it ("third floor - wood floor", "RED VELVET")
  maps        {"base": path, "metallic": path, "roughness": path, "normal": path, "ao": path,
               "height": path, "bump": path}   any subset; absolute Windows paths on the PC
  tile_in     real size one texture image covers, in model units (inches): box mapping repeat
  amounts     optional {"height": 0.001, "bump": 30, ...}; default 100 for every map, height 0.001
  pbr         optional base values: {"base_color": [r,g,b], "roughness": 0.5, "metallic": 0.0,
               "specular": 0.5, "clearcoat": 0.0, "clearcoat_roughness": 0.0, "sheen": 0.0,
               "sheen_tint": 0.0, "opacity": 1.0}
  replace     True (default) rebuilds a material of the same name; False refuses if it exists
  assign_layer  optional full layer path; sets the layer's material (objects using "material from layer" follow)

Map -> slot: base -> pbr-base-color, metallic -> pbr-metallic, roughness -> pbr-roughness,
normal or bump -> pbr-bump, ao -> pbr-ambient-occlusion, height -> pbr-displacement.

Lessons baked in:
- Slot amounts are PERCENT (100 = full). 1.0 shows as "1%".
- SetRepeat on a texture before the material is in the document is stored in metres:
  a 24" tile came out 944.9". Repeats are set again AFTER the material is added, then read back.
- RenderMaterial.MakeCopy() of a material does not bring its texture children; build fresh.
- Displacement (height) at 100 is enormous; the studio default is 0.001.
- Rhino caches bitmaps by path: when a texture image is regenerated, save it under a NEW file name
  (e.g. _v2) or the viewport keeps showing the old one.
"""
import Rhino, System, json
from Rhino.Render import RenderContentType, ContentUuids, RenderContent, TextureProjectionMode, RenderMaterial
from Rhino.Display import Color4f
doc = __rhino_doc__
A = ARGS; CC = RenderContent.ChangeContexts.Program
SLOTS = {"base": "pbr-base-color", "metallic": "pbr-metallic", "roughness": "pbr-roughness", "normal": "pbr-bump",
         "bump": "pbr-bump", "ao": "pbr-ambient-occlusion", "height": "pbr-displacement"}
name = A["name"]; maps = A.get("maps", {}); tile = float(A["tile_in"])
amounts = {"height": 0.001}; amounts.update(A.get("amounts", {}))
for k, p in maps.items():
    if k not in SLOTS: raise Exception("unknown map %r (use %s)" % (k, list(SLOTS)))
    if not System.IO.File.Exists(p): raise Exception("missing texture file: %s" % p)
existing = [m for m in doc.RenderMaterials if m.Name == name]
if existing and not A.get("replace", True): raise Exception("material %r exists; pass replace=True to rebuild" % name)
for m in existing: doc.RenderMaterials.Remove(m)

mat = Rhino.DocObjects.Material(); mat.Name = name; mat.ToPhysicallyBased(); pb = mat.PhysicallyBased
P = A.get("pbr", {})
if "base_color" in P: pb.BaseColor = Color4f(System.Drawing.Color.FromArgb(*P["base_color"]))
for key, attr in (("roughness", "Roughness"), ("metallic", "Metallic"), ("specular", "Specular"), ("clearcoat", "Clearcoat"),
                  ("clearcoat_roughness", "ClearcoatRoughness"), ("sheen", "Sheen"), ("sheen_tint", "SheenTint"), ("opacity", "Opacity")):
    if key in P: setattr(pb, attr, float(P[key]))
rm = RenderMaterial.FromMaterial(mat, doc); rm.Name = name
doc.RenderMaterials.Add(rm)
rm = [m for m in doc.RenderMaterials if m.Name == name][0]

rm.BeginChange(CC)
for k, p in maps.items():
    slot = SLOTS[k]
    tex = RenderContentType.NewContentFromTypeId(ContentUuids.BitmapTextureType)
    tex.BeginChange(CC); tex.Name = "%s %s" % (name, k); tex.SetParameter("filename", p)
    tex.SetProjectionMode(TextureProjectionMode.WcsBox, CC); tex.EndChange()
    rm.SetChild(tex, slot); rm.SetChildSlotOn(slot, True, CC)
rm.EndChange()
rm = [m for m in doc.RenderMaterials if m.Name == name][0]       # now in the document: set repeats + amounts
rm.BeginChange(CC)
for k in maps:
    slot = SLOTS[k]; rm.SetChildSlotAmount(slot, float(amounts.get(k, 100.0)), CC)
    t = rm.FindChild(slot); t.BeginChange(CC)
    t.SetProjectionMode(TextureProjectionMode.WcsBox, CC)
    t.SetRepeat(Rhino.Geometry.Vector3d(1/tile, 1/tile, 1/tile), CC); t.SetOffset(Rhino.Geometry.Vector3d(0, 0, 0), CC)
    t.EndChange()
rm.EndChange()

rm = [m for m in doc.RenderMaterials if m.Name == name][0]
check = {}
for k in maps:
    slot = SLOTS[k]; t = rm.FindChild(slot)
    check[k] = {"on": rm.ChildSlotOn(slot), "amount": rm.ChildSlotAmount(slot), "tile": round(1/t.GetRepeat().X, 3),
                "mapping": str(t.GetProjectionMode()), "file": System.IO.Path.GetFileName(t.GetParameter("filename").ToString())}
bad = [k for k, v in check.items() if not v["on"] or abs(v["tile"] - tile) > 0.01]
if A.get("assign_layer"):
    li = doc.Layers.FindByFullPath(A["assign_layer"], -1)
    if li < 0: raise Exception("layer %r not found" % A["assign_layer"])
    doc.Layers[li].RenderMaterial = rm
doc.Views.Redraw()
print("RESULT " + json.dumps({"material": name, "type": rm.TypeName, "maps": check, "problems": bad, "layer": A.get("assign_layer")}))
