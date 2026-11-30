"""Rhino side of the round-trip: write chosen layers' geometry to a .rbx exchange file (read-only on the model).

ARGS:
  layers         ["DESIGN", "_MODELING::EXISTING CONDITIONS"]  - each layer AND its sublayers
  out            absolute path, e.g. _Outputs/O_<project>/To Blender/<project>.rbx  (overwritten each push)
  include_hidden False (default): hidden objects and objects on hidden layers are skipped
  mesh           "render" (default: the document's render-mesh settings) or "smooth" (finer)
  preset         studio scene preset for Blender, e.g. "product-vivid" (written to the header; Blender sets the scene up with it)

Exports Breps, Extrusions, Surfaces, SubDs, Meshes and block instances (exploded, transforms applied).
Curves, text, hatches, dimensions and pictures are skipped. The model is NOT changed.

Each object carries a stable key: its Rhino object id (block children: "<instance id>:<n>"), plus layer path,
object name, Rhino material name and display colour. Coordinates stay in model units; the header carries
the factor to metres, which is how Blender and Rhino share placement (see rhino-blender-align).

.rbx format: b"RBX1", uint32 header length, UTF-8 JSON header, then little-endian float32 vertices (xyz),
float32 vertex normals (xyz), int32 faces (a,b,c,d; d == c for triangles). Offsets are in the header.
"""
import Rhino, System, json, struct, array, time
doc = __rhino_doc__
A = ARGS; t0 = time.time()
TO_M = {"Inches": 0.0254, "Feet": 0.3048, "Millimeters": 0.001, "Centimeters": 0.01, "Meters": 1.0}
units = str(doc.ModelUnitSystem)
if units not in TO_M: raise Exception("unsupported model units %s" % units)

roots = A["layers"]
def in_scope(path): return any(path == r or path.startswith(r + "::") for r in roots)
for r in roots:
    if doc.Layers.FindByFullPath(r, -1) < 0: raise Exception("layer %r not found" % r)
if A.get("mesh", "render") == "smooth": mp = Rhino.Geometry.MeshingParameters.QualityRenderMesh
else: mp = doc.GetMeshingParameters(doc.MeshingParameterStyle)

def to_mesh(geo):
    if isinstance(geo, Rhino.Geometry.Mesh): return geo.DuplicateMesh()
    if isinstance(geo, Rhino.Geometry.Extrusion): geo = geo.ToBrep()
    elif isinstance(geo, Rhino.Geometry.Surface): geo = Rhino.Geometry.Brep.CreateFromSurface(geo)
    elif isinstance(geo, Rhino.Geometry.SubD): return Rhino.Geometry.Mesh.CreateFromSubD(geo, 3)
    if isinstance(geo, Rhino.Geometry.Brep):
        parts = Rhino.Geometry.Mesh.CreateFromBrep(geo, mp)
        if not parts: return None
        m = Rhino.Geometry.Mesh()
        for p in parts: m.Append(p)
        return m
    return None

V = array.array('f'); NRM = array.array('f'); F = array.array('i')
MATS = {}
PBR_SLOTS = {"pbr-base-color": "base", "pbr-roughness": "roughness", "pbr-metallic": "metallic", "pbr-bump": "bump",
             "pbr-ambient-occlusion": "ao", "pbr-opacity": "alpha"}
CUSTOM_SLOTS = {"bitmap-texture": "base", "bump-texture": "bump", "transparency-texture": "alpha"}
def describe_material(rm):
    """Rhino render material -> plain dict Blender can rebuild (values + texture files + box tile size)."""
    if rm is None or rm.Name in MATS: return
    d = {"type": rm.TypeName, "textures": {}}
    try:
        sm = rm.SimulatedMaterial(Rhino.Render.RenderTexture.TextureGeneration.Allow)
        if sm.IsPhysicallyBased:
            pb = sm.PhysicallyBased; c = pb.BaseColor
            d.update({"base_color": [c.R, c.G, c.B], "roughness": pb.Roughness, "metallic": pb.Metallic, "clearcoat": pb.Clearcoat,
                      "clearcoat_roughness": pb.ClearcoatRoughness, "sheen": pb.Sheen, "sheen_tint": pb.SheenTint, "opacity": pb.Opacity})
        else:
            c = sm.DiffuseColor
            d.update({"base_color": [c.R/255.0, c.G/255.0, c.B/255.0], "roughness": max(0.0, 1.0 - sm.Shine/255.0),
                      "metallic": 0.0, "opacity": 1.0 - sm.Transparency})
    except Exception as e:
        d["error"] = str(e)
    for slot, key in list(PBR_SLOTS.items()) + list(CUSTOM_SLOTS.items()):
        try:
            ch = rm.FindChild(slot)
            if ch is None or not rm.ChildSlotOn(slot): continue
            fn = ch.GetParameter("filename")
            fn = fn.ToString() if fn is not None else ""
            if not fn: continue
            rep = ch.GetRepeat()
            d["textures"][key] = {"file": fn, "tile": (1.0/rep.X) if rep.X else None, "amount": rm.ChildSlotAmount(slot),
                                  "mapping": str(ch.GetProjectionMode())}
        except Exception:
            pass
    MATS[rm.Name] = d
objects = []; skipped = {}; layers_seen = set()
def add(key, name, layer, mat, color, mesh):
    if mesh is None or mesh.Faces.Count == 0: return
    mesh.Normals.ComputeNormals(); mesh.Compact()
    v0, f0 = len(V)//3, len(F)//4
    for p in mesh.Vertices: V.extend((p.X, p.Y, p.Z))
    for n in mesh.Normals: NRM.extend((n.X, n.Y, n.Z))
    for f in mesh.Faces: F.extend((f.A, f.B, f.C, f.D))
    objects.append({"id": key, "name": name, "layer": layer, "material": mat, "color": color,
                    "v": [v0, mesh.Vertices.Count], "f": [f0, mesh.Faces.Count]})
    layers_seen.add(layer)

def walk(geo, xf, key, name, layer, mat, color, depth=0):
    if isinstance(geo, Rhino.Geometry.InstanceReferenceGeometry):
        idef = doc.InstanceDefinitions.FindId(geo.ParentIdefId)
        if idef is None or depth > 8: return
        sub = xf * geo.Xform
        for n, o in enumerate(idef.GetObjects()):
            walk(o.Geometry, sub, "%s:%d" % (key, n), name or idef.Name, layer, mat, color, depth+1)
        return
    m = to_mesh(geo)
    if m is None:
        k = geo.GetType().Name; skipped[k] = skipped.get(k, 0) + 1; return
    if not xf.IsIdentity: m.Transform(xf)
    add(key, name, layer, mat, color, m)

for o in doc.Objects:
    L = doc.Layers[o.Attributes.LayerIndex]; path = L.FullPath
    if not in_scope(path) or o.IsDeleted: continue
    if not A.get("include_hidden") and (o.IsHidden or not L.IsVisible): continue
    rm = o.GetRenderMaterial(True)
    describe_material(rm)
    c = o.Attributes.DrawColor(doc)
    walk(o.Geometry, Rhino.Geometry.Transform.Identity, str(o.Id), o.Attributes.Name or "", path,
         rm.Name if rm else "", [c.R, c.G, c.B])

view = None
try:
    vp = doc.Views.ActiveView.ActiveViewport
    if vp.IsPerspectiveProjection:
        view = {"name": vp.Name, "location": [vp.CameraLocation.X, vp.CameraLocation.Y, vp.CameraLocation.Z],
                "target": [vp.CameraTarget.X, vp.CameraTarget.Y, vp.CameraTarget.Z], "lens_35mm": vp.Camera35mmLensLength}
except Exception:
    pass
header = {"version": 1, "preset": A.get("preset"), "view": view, "units": units, "to_m": TO_M[units], "layers": sorted(set(roots)), "layers_with_objects": sorted(layers_seen),
          "source": doc.Path, "pushed": time.strftime("%Y-%m-%d %H:%M:%S"), "objects": objects, "materials": MATS,
          "bytes": {"v": len(V)*4, "n": len(NRM)*4, "f": len(F)*4}}
hb = json.dumps(header).encode("utf-8")
out = A["out"]; System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(out))
tmp = out + ".part"
with open(tmp, "wb") as fh:
    fh.write(b"RBX1"); fh.write(struct.pack("<I", len(hb))); fh.write(hb)
    fh.write(V.tobytes()); fh.write(NRM.tobytes()); fh.write(F.tobytes())
if System.IO.File.Exists(out): System.IO.File.Delete(out)
System.IO.File.Move(tmp, out)
print("RESULT " + json.dumps({"out": out, "objects": len(objects), "materials": len(MATS), "vertices": len(V)//3, "faces": len(F)//4,
                              "skipped": skipped, "layers": len(layers_seen), "mb": round(System.IO.FileInfo(out).Length/1e6, 2),
                              "seconds": round(time.time()-t0, 1)}))
