"""Blender side of the round-trip: update the scene from a Rhino push, keeping materials, lights and cameras.

Run inside Blender (execute_blender_code): set RBX below and send the whole file as the code, or let the
"Rhino Link" add-on call pull() for you.
  RBX       a "RHINO TO BLENDER - <group>.rbx" file written by PushBlender / rhino_push.py
  DRY_RUN   True = report what would change, touch nothing

Scene layout it maintains:
  RHINO (collection)
    <rhino layer path> (one collection per Rhino layer, e.g. "DESIGN::TREES")
       objects carry custom props rhino_id / rhino_layer / rhino_name
  RHINO REMOVED (collection, excluded from the view layer): objects deleted in Rhino are parked here, never deleted

Rules:
  existing object (same rhino_id)  -> mesh data swapped; its material slots, modifiers, parenting and visibility
                                       are kept. Vertices are in world coordinates, so the transform is reset.
  new object                       -> material, in order: the layer collection's "blender_material" property;
                                       a Blender material named exactly like the Rhino material; otherwise a shared
                                       placeholder "RH | <rhino layer>" in Rhino's display colour. Assign the real
                                       material to the placeholder once and every future object on that layer follows.
  object gone from Rhino           -> moved to RHINO REMOVED (only layers inside this push's scope)
  shading (per layer collection custom prop "fr_shading"):
       "flat" (default)  weld duplicate vertices (merge by distance, WELD_M) + shade flat. Rhino meshes each
                         surface face separately, so FBX imports arrive unwelded - this is the manual fix, automated.
       "smooth"          keep Rhino's own vertex normals (curved pieces: vaults, columns, upholstery)
  everything outside RHINO (lights, cameras, Blender-only props, reference meshes) is never touched.
"""
RBX = r"C:\path\to\RHINO TO BLENDER - Group.rbx"
DRY_RUN = False

import bpy, bmesh, json, os, struct, time
import numpy as np


def pull(RBX, DRY_RUN=False, WELD_M=0.0001):
    t0 = time.time()
    with open(RBX, "rb") as fh:
        if fh.read(4) != b"RBX1":
            raise Exception("not an .rbx file: %s" % RBX)
        hl = struct.unpack("<I", fh.read(4))[0]
        H = json.loads(fh.read(hl).decode("utf-8"))
        V = np.frombuffer(fh.read(H["bytes"]["v"]), dtype="<f4").reshape(-1, 3).astype(np.float64) * H["to_m"]
        N = np.frombuffer(fh.read(H["bytes"]["n"]), dtype="<f4").reshape(-1, 3)
        F = np.frombuffer(fh.read(H["bytes"]["f"]), dtype="<i4").reshape(-1, 4)

    scene = bpy.context.scene

    def get_col(name, parent):
        c = bpy.data.collections.get(name) or bpy.data.collections.new(name)
        if c.name not in [x.name for x in parent.children]:
            parent.children.link(c)
        return c

    existing = {o.get("rhino_id"): o for o in bpy.data.objects if o.get("rhino_id")}
    scope = H["layers"]

    def in_scope(path):
        return any(path == r or path.startswith(r + "::") for r in scope)

    def display_name(rec):
        if rec["name"]: return rec["name"]
        if rec["material"] and rec["material"] != "Default Material": return rec["material"]
        return rec["layer"].split("::")[-1]

    def build_mesh(rec):
        v0, vn = rec["v"]; f0, fn = rec["f"]
        faces = F[f0:f0 + fn]
        loops = np.where(faces[:, 2] == faces[:, 3], 3, 4).astype(np.int32)    # d == c marks a triangle
        flat = faces[np.arange(4)[None, :] < loops[:, None]].astype(np.int32)  # face by face
        me = bpy.data.meshes.new(display_name(rec))
        me.vertices.add(vn); me.vertices.foreach_set("co", V[v0:v0 + vn].ravel())
        me.loops.add(len(flat)); me.loops.foreach_set("vertex_index", flat)
        me.polygons.add(fn)
        starts = np.zeros(fn, dtype=np.int32); starts[1:] = np.cumsum(loops)[:-1]
        me.polygons.foreach_set("loop_start", starts)
        if bpy.app.version < (4, 0, 0):
            me.polygons.foreach_set("loop_total", loops)
        me.update(calc_edges=True); me.validate(clean_customdata=False)
        return me

    def finish_shading(me, mode, nrm):
        if mode == "smooth":
            me.polygons.foreach_set("use_smooth", np.ones(len(me.polygons), dtype=bool))
            try:
                if hasattr(me, "use_auto_smooth"):
                    me.use_auto_smooth = True               # Blender < 4.1 needs it for custom normals
                me.normals_split_custom_set_from_vertices([tuple(n) for n in nrm])
            except Exception:
                pass
            return 0
        bm = bmesh.new(); bm.from_mesh(me); n0 = len(bm.verts)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=WELD_M)
        n1 = len(bm.verts); bm.to_mesh(me); bm.free()
        me.polygons.foreach_set("use_smooth", np.zeros(len(me.polygons), dtype=bool))
        me.update()
        return n0 - n1

    def _input(node, *names):
        for n in names:
            if n in node.inputs: return node.inputs[n]
        return None

    def build_material(name, d, to_m):
        """Recreate a Rhino material: Principled BSDF values + image textures with WCS box mapping
        (object coordinates = world, because pulled objects have identity transforms)."""
        m = bpy.data.materials.new(name); m.use_nodes = True; nt = m.node_tree
        bsdf = nt.nodes.get("Principled BSDF")
        if "base_color" in d:
            r, g, b = d["base_color"]; _input(bsdf, "Base Color").default_value = (r, g, b, 1); m.diffuse_color = (r, g, b, 1)
        for key, names in (("roughness", ("Roughness",)), ("metallic", ("Metallic",)), ("clearcoat", ("Coat Weight", "Clearcoat")),
                           ("clearcoat_roughness", ("Coat Roughness", "Clearcoat Roughness")), ("sheen", ("Sheen Weight", "Sheen")),
                           ("opacity", ("Alpha",))):
            i = _input(bsdf, *names)
            if i is not None and key in d: i.default_value = float(d[key])
        if d.get("sheen", 0) > 0 and "base_color" in d:
            # Rhino tints sheen toward the base colour (sheen_tint 0..1); Blender's default white sheen greys velvet out
            t = float(d.get("sheen_tint", 0.5)); r, g, b = d["base_color"]
            st = _input(bsdf, "Sheen Tint")
            if st is not None and hasattr(st.default_value, "__len__"):
                st.default_value = (1 - t + t*r, 1 - t + t*g, 1 - t + t*b, 1)
            sr = _input(bsdf, "Sheen Roughness")
            if sr is not None: sr.default_value = 0.5
        tex = d.get("textures", {})
        if tex:
            tc = nt.nodes.new("ShaderNodeTexCoord"); tc.location = (-1100, 0)
        y = 300
        for key, t in tex.items():
            if not os.path.isfile(t["file"]): continue
            tile_m = (t.get("tile") or 39.37) * to_m
            mp = nt.nodes.new("ShaderNodeMapping"); mp.location = (-900, y)
            mp.inputs["Scale"].default_value = (1/tile_m, 1/tile_m, 1/tile_m)
            im = nt.nodes.new("ShaderNodeTexImage"); im.location = (-650, y); y -= 300
            im.image = bpy.data.images.load(t["file"], check_existing=True)
            im.projection = 'BOX'; im.projection_blend = 0.15
            nt.links.new(tc.outputs["Object"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], im.inputs["Vector"])
            if key != "base": im.image.colorspace_settings.name = "Non-Color"
            if key == "base": nt.links.new(im.outputs["Color"], _input(bsdf, "Base Color"))
            elif key == "roughness": nt.links.new(im.outputs["Color"], _input(bsdf, "Roughness"))
            elif key == "metallic": nt.links.new(im.outputs["Color"], _input(bsdf, "Metallic"))
            elif key == "alpha": nt.links.new(im.outputs["Color"], _input(bsdf, "Alpha"))
            elif key == "bump":
                if "normal" in os.path.basename(t["file"]).lower():
                    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.location = (-350, y + 300)
                    nt.links.new(im.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], _input(bsdf, "Normal"))
                else:
                    bp = nt.nodes.new("ShaderNodeBump"); bp.location = (-350, y + 300)
                    bp.inputs["Strength"].default_value = min(1.0, (t.get("amount") or 30) / 100.0)
                    nt.links.new(im.outputs["Color"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], _input(bsdf, "Normal"))
            # ao (and anything else) is loaded but left unconnected: Cycles/Eevee compute occlusion themselves
        m["from_rhino"] = True
        return m

    def material_for(rec, lc):
        want = lc.get("blender_material")
        if want and bpy.data.materials.get(want):
            return bpy.data.materials[want]
        if rec["material"]:
            if bpy.data.materials.get(rec["material"]):          # already in Blender: the user's version wins
                return bpy.data.materials[rec["material"]]
            d = H.get("materials", {}).get(rec["material"])
            if d is not None:
                stats["materials_created"] += 1
                return build_material(rec["material"], d, H["to_m"])
        ph = "RH | " + rec["layer"]
        m = bpy.data.materials.get(ph)
        if m is None:
            m = bpy.data.materials.new(ph); m.use_nodes = True
            r, g, b = [c / 255.0 for c in rec["color"]]
            m.diffuse_color = (r, g, b, 1)
            bsdf = m.node_tree.nodes.get("Principled BSDF")
            if bsdf:
                bsdf.inputs["Base Color"].default_value = (r, g, b, 1)
        return m

    stats = {"updated": 0, "added": 0, "removed": 0, "welded_vertices": 0, "materials_created": 0}
    seen = set()
    root = None if DRY_RUN else get_col("RHINO", scene.collection)
    for rec in H["objects"]:
        seen.add(rec["id"])
        ob = existing.get(rec["id"])
        if DRY_RUN:
            stats["updated" if ob else "added"] += 1
            continue
        lc = get_col(rec["layer"], root); lc["rhino_layer_collection"] = True
        me = build_mesh(rec)
        v0, vn = rec["v"]
        stats["welded_vertices"] += finish_shading(me, lc.get("fr_shading", "flat"), N[v0:v0 + vn])
        if ob is not None and ob.type == 'MESH':
            old = ob.data
            for m in old.materials:
                me.materials.append(m)
            ob.data = me
            ob.matrix_world.identity()
            if old.users == 0:
                bpy.data.meshes.remove(old)
            if ob.name not in lc.objects:                   # layer changed in Rhino: follow it
                for c in list(ob.users_collection):
                    if c.get("rhino_layer_collection") or c.name == "RHINO REMOVED":
                        c.objects.unlink(ob)
                lc.objects.link(ob)
            stats["updated"] += 1
        else:
            ob = bpy.data.objects.new(display_name(rec), me)
            lc.objects.link(ob)
            me.materials.append(material_for(rec, lc))
            stats["added"] += 1
        ob["rhino_id"] = rec["id"]; ob["rhino_layer"] = rec["layer"]; ob["rhino_name"] = rec["name"]

    removed_col = None
    for key, ob in existing.items():
        if key in seen or not in_scope(ob.get("rhino_layer", "")):
            continue
        if DRY_RUN:
            stats["removed"] += 1
            continue
        if removed_col is None:
            removed_col = get_col("RHINO REMOVED", scene.collection)
            lcol = bpy.context.view_layer.layer_collection.children.get("RHINO REMOVED")
            if lcol:
                lcol.exclude = True
        if ob.name in removed_col.objects:
            continue
        for c in list(ob.users_collection):
            c.objects.unlink(ob)
        removed_col.objects.link(ob)
        stats["removed"] += 1

    return dict(stats, objects_in_push=len(H["objects"]), pushed=H["pushed"], scope=scope, dry_run=DRY_RUN,
                placeholders=sorted(m.name for m in bpy.data.materials if m.name.startswith("RH | ")),
                seconds=round(time.time() - t0, 1))


if RBX and not RBX.startswith(r"C:\path\to"):
    result = pull(RBX, DRY_RUN)
