"""Blender add-on: a 'Rhino' tab in the 3D viewport sidebar.

  _exports folder   the project's _exports folder (PushBlender writes "RHINO TO BLENDER - <Group>.rbx" there)
  Pull new pushes   pulls every RHINO TO BLENDER - *.rbx newer than this scene's last pull
  Auto-pull         checks the folder every 2 s and pulls as soon as Rhino pushes
  Send to Rhino     exports the selected objects to "BLENDER TO RHINO - <name>.fbx" in the same folder
  Preset            Architecture - Standard (studio sky) or a Product preset (PRESET scene lights, camera, backdrop
                    fitted to the model); PushBlender picks it, 'Apply preset' switches it here
  Studio sky        sets the World to the studio HDRI (path in the add-on preferences), with strength/rotation

Install: Edit > Preferences > Add-ons > Install from Disk... > this file, then tick it.
Settings stored in the .blend: exports folder, last pull times, so every scene remembers its Rhino model.
"""
bl_info = {
    "name": "Rhino Link (creative-skills)",
    "author": "Forma Rosa Studio",
    "version": (0, 5, 0),
    "blender": (3, 6, 0),
    "location": "3D Viewport > Sidebar (N) > Rhino",
    "description": "Round-trip with Rhino: pull PushBlender exports (materials kept), send selections back, set the studio sky",
    "category": "Import-Export",
}

import bpy, os, glob, json, math, time

DEFAULT_LIB = r"C:\Users\Forma Rosa Studio\Documents\FORMA ROSA STUDIO\_CREATIVE Rhino\_Agents\creative-skills"
DEFAULT_HDRI_DIR = r"C:\Users\Forma Rosa Studio\Documents\FORMA ROSA STUDIO\_CREATIVE Rhino\_Assets\_shared\HDRI"
PREFIX_IN, PREFIX_OUT = "RHINO TO BLENDER - ", "BLENDER TO RHINO - "


def _prefs(context):
    a = context.preferences.addons.get(__name__)
    return a.preferences if a else None


def _pull_fn(context):
    p = _prefs(context); lib = (p.library if p else "") or DEFAULT_LIB
    path = os.path.join(lib, "skills", "rhino-blender-sync", "scripts", "blender_pull.py")
    src = open(path, encoding="utf-8").read()
    g = {"__name__": "fr_blender_pull"}
    exec(compile(src.replace('RBX = r"C:\\path\\to\\RHINO TO BLENDER - Group.rbx"', 'RBX = ""'), path, "exec"), g)
    return g["pull"]


def _studio_root(lib):
    # library sits in <studio>/_CREATIVE Rhino/_Agents/creative-skills
    return os.path.dirname(os.path.dirname(os.path.normpath(lib)))


def _read_header(rbx):
    import struct
    with open(rbx, "rb") as fh:
        if fh.read(4) != b"RBX1": return {}
        n = struct.unpack("<I", fh.read(4))[0]
        return json.loads(fh.read(n).decode("utf-8"))


def _defaults(lib):
    return json.load(open(os.path.join(lib, "skills", "rhino-blender-sync", "references", "blender-scene-defaults.json"), encoding="utf-8"))


def _viewport(sp, D):
    """Studio viewport defaults on one 3D view: 'viewport' keys on the view (show_gizmo), 'overlay' keys on its
    overlays (floor, axes, 3D cursor)."""
    for k, v in D.get("viewport", {}).items():
        try: setattr(sp, k, v)
        except Exception as e: print("Rhino Link viewport", k, e)
    for k, v in D.get("overlay", {}).items():
        try: setattr(sp.overlay, k, v)
        except Exception as e: print("Rhino Link overlay", k, e)


def _apply_workspace(lib, window=None):
    """Bring in the studio workspace (STUDIO) from references/blender-studio-workspace.blend and switch to it;
    Show Gizmo off in every 3D view. Safe to call repeatedly."""
    D = _defaults(lib); W = D.get("workspace") or {}
    name = W.get("name", "STUDIO")
    tpl = os.path.join(lib, "skills", "rhino-blender-sync", "references", W.get("file", "blender-studio-workspace.blend"))
    win = window or bpy.context.window or (bpy.context.window_manager.windows[0] if bpy.context.window_manager.windows else None)
    if name not in bpy.data.workspaces and os.path.isfile(tpl):
        with bpy.data.libraries.load(tpl, link=False) as (src, dst):
            dst.workspaces = [w for w in src.workspaces if w == name]
    ws = bpy.data.workspaces.get(name)
    if ws is not None and win is not None and win.workspace != ws:
        win.workspace = ws
    for scr in bpy.data.screens:
        for area in scr.areas:
            if area.type == 'VIEW_3D':
                for sp in area.spaces:
                    if sp.type == 'VIEW_3D':
                        _viewport(sp, D)
    return ws.name if ws else None


def _machine(lib):
    """This PC's settings (not in the repo): _Agents/studio-machine.json next to the library."""
    try: return json.load(open(os.path.join(os.path.dirname(os.path.normpath(lib)), "studio-machine.json"), encoding="utf-8"))
    except Exception: return {}


def _preset(lib, name=None):
    """Effective settings for one preset: the top-level defaults (= Architecture - Standard) overridden by the preset."""
    D = _defaults(lib); presets = D.get("presets", {})
    key = name if name in presets else D.get("preset_default", "architecture-standard")
    E = {k: v for k, v in D.items() if k != "presets"}
    E.update(presets.get(key, {})); E["preset"] = key; E.setdefault("label", key)
    return E


def _base_name(n):
    return n[:-4] if len(n) > 4 and n[-4] == "." and n[-3:].isdigit() else n


def _remove_preset_parts(sc):
    """Take out what an earlier template preset brought in (its lights, camera, backdrop and rig)."""
    gone = 0
    for c in [c for c in bpy.data.collections if c.get("fr_preset_part")]:
        for o in list(c.all_objects):
            if sc.camera == o: sc.camera = None
            bpy.data.objects.remove(o, do_unlink=True); gone += 1
        for ch in list(c.children_recursive): bpy.data.collections.remove(ch)
        bpy.data.collections.remove(c)
    return gone


def _append_template(sc, E, lib, done):
    """Bring a template scene's light/camera/backdrop collections into this scene, copy its look (colour management,
    world, Cycles settings, resolution) and parent the rig to an empty so it can be fitted to the model."""
    T = E["template"]; root = _machine(lib).get(T.get("root", "preset_scenes"), "")
    path = os.path.join(root, *T["file"].split("/"))
    if not os.path.isfile(path):
        done.append("PRESET FILE NOT FOUND: %s (set '%s' in _Agents/studio-machine.json)" % (path, T.get("root", "preset_scenes")))
        return False
    with bpy.data.libraries.load(path, link=False) as (src, dst):
        dst.scenes = src.scenes[:1]
    tsc = dst.scenes[0]
    rig = bpy.data.objects.new("PRESET RIG", None); rig["fr_preset_rig"] = E["preset"]; rig.empty_display_size = 0.2
    first = None
    for c in list(tsc.collection.children):
        b = _base_name(c.name)
        if b in T.get("collections", []):
            sc.collection.children.link(c); c.name = "%s | %s" % (E["label"], b); c["fr_preset_part"] = E["preset"]
            first = first or c
        elif b in T.get("skip_collections", []):
            for o in list(c.all_objects): bpy.data.objects.remove(o, do_unlink=True)
    if first is None:
        bpy.data.objects.remove(rig); bpy.data.scenes.remove(tsc)
        done.append("preset file has none of the collections %s" % T.get("collections")); return False
    first.objects.link(rig)
    for c in [c for c in sc.collection.children if c.get("fr_preset_part") == E["preset"]]:
        for o in c.all_objects:
            o["fr_preset_part"] = E["preset"]
            if o.parent is None and o is not rig: o.parent = rig          # rig sits at the origin, scale 1: nothing moves
    for k in T.get("copy", []):
        try:
            if k == "cycles":
                for pr in tsc.cycles.bl_rna.properties:
                    if pr.identifier != "rna_type" and not pr.is_readonly:
                        try: setattr(sc.cycles, pr.identifier, getattr(tsc.cycles, pr.identifier))
                        except Exception: pass
            elif k == "view_settings":
                sc.display_settings.display_device = tsc.display_settings.display_device
                for at in ("view_transform", "look", "exposure", "gamma"):
                    setattr(sc.view_settings, at, getattr(tsc.view_settings, at))
            elif k == "world":
                sc.world = tsc.world
            elif k.startswith("render."):
                setattr(sc.render, k[7:], getattr(tsc.render, k[7:]))
        except Exception as e:
            print("Rhino Link preset: could not copy", k, e)
    cam = next((o for o in rig.children_recursive if o.type == 'CAMERA' and _base_name(o.name) == T.get("camera")), None) \
        or next((o for o in rig.children_recursive if o.type == 'CAMERA'), None)
    if cam: sc.camera = cam
    nt = getattr(tsc, "compositing_node_group", None)      # Blender 5: the template's compositor is its own node group
    try:
        if nt is not None: tsc.compositing_node_group = None; bpy.data.node_groups.remove(nt)
    except Exception:
        pass
    bpy.data.scenes.remove(tsc)
    done.append("preset scene %s (%d objects)" % (os.path.basename(path), len(rig.children_recursive)))
    return True


def _fit_preset(sc, ref_size=0.4):
    """Scale and move the preset rig (lights, camera, backdrop) to the Rhino model: the scene is made for an object
    about ref_size metres across. Light power scales with distance squared, volume density inversely, so the look holds."""
    rig = next((o for o in sc.objects if o.get("fr_preset_rig")), None)
    if rig is None: return None
    from mathutils import Vector
    meshes = [o for o in sc.objects if o.get("rhino_id") and o.type == 'MESH'
              and not any(c.name.startswith("RHINO REMOVED") for c in o.users_collection)]
    pts = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    if not pts: return None
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    s_new = max(max(hi - lo) / ref_size, 1e-3); ratio = s_new / (rig.scale.x or 1.0)
    rig.location = ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z); rig.scale = (s_new, s_new, s_new)
    seen = set()
    for o in rig.children_recursive:
        d = o.data
        if d is None or d.as_pointer() in seen: continue
        seen.add(d.as_pointer())
        if o.type == 'LIGHT':
            if d.type != 'SUN': d.energy *= ratio * ratio
            if d.type in ('POINT', 'SPOT'): d.shadow_soft_size *= ratio
        elif o.type == 'CAMERA':
            d.clip_start *= ratio; d.clip_end *= ratio
            if d.dof.use_dof and d.dof.focus_object is None: d.dof.focus_distance *= ratio
        for slot in getattr(o, "material_slots", []):
            m = slot.material
            if m is None or m.node_tree is None or m.as_pointer() in seen: continue
            seen.add(m.as_pointer())
            for n in m.node_tree.nodes:
                if n.bl_idname in ("ShaderNodeVolumePrincipled", "ShaderNodeVolumeScatter", "ShaderNodeVolumeAbsorption"):
                    n.inputs["Density"].default_value /= ratio
    return s_new


def _setup_scene(context, rbx=None, preset=None):
    """Apply a studio preset (references/blender-scene-defaults.json): render settings, viewport, sky or template scene
    (lights, camera, backdrop), factory cube/light removed, camera from the Rhino view, STUDIO workspace.
    Preset: the one asked for, else the one in the push, else the scene's, else the studio default."""
    p = _prefs(context); lib = (p.library if p else "") or DEFAULT_LIB
    hdr = _read_header(rbx) if rbx else {}
    sc = context.scene
    E = _preset(lib, preset or hdr.get("preset") or sc.get("fr_preset"))
    done = ["preset " + E["label"]]
    n = _remove_preset_parts(sc)
    if n: done.append("removed %d objects of the previous preset" % n)
    if E.get("template"): _append_template(sc, E, lib, done)
    skip = set(E.get("scene_skip", []))
    for key, val in E.get("scene", {}).items():
        if key in skip: continue
        owner_name, attr = key.split(".", 1)
        owner = sc.render if owner_name == "render" else getattr(sc, owner_name, None)
        try:
            if owner is not None: setattr(owner, attr, val); done.append(key)
        except Exception as e:
            print("Rhino Link set-up: could not set", key, e)
    for scr in bpy.data.screens:                      # viewport defaults, e.g. show_gizmo off
        for area in scr.areas:
            if area.type != 'VIEW_3D': continue
            for sp in area.spaces:
                if sp.type != 'VIEW_3D': continue
                _viewport(sp, E)
    for name in E.get("remove_factory_objects", []):
        o = bpy.data.objects.get(name)
        if o is not None and not o.get("rhino_id") and not o.get("fr_preset_part") and o.type in ('MESH', 'LIGHT', 'CAMERA'):
            bpy.data.objects.remove(o, do_unlink=True); done.append("removed " + name)
    W = E.get("world") or {}
    if W:
        has_hdri = bool(sc.world and sc.world.use_nodes and any(n.bl_idname == "ShaderNodeTexEnvironment" and n.image for n in sc.world.node_tree.nodes))
        if not (has_hdri and W.get("keep_existing_hdri", True)):
            hdri = (p.hdri if p and p.hdri else "") or os.path.join(_studio_root(lib), *W.get("hdri", "").split("/"))
            if os.path.isfile(bpy.path.abspath(hdri)):
                if p: p.hdri = hdri
                sc.fr_rhino_link.sky_strength = W.get("strength", 1.0); sc.fr_rhino_link.sky_rotation = W.get("rotation_deg", 0.0)
                bpy.ops.fr.studio_sky(); done.append("studio sky")
        if sc.world is not None and sc.world.use_nodes and "strength" in W:   # studio sky strength, also on a sky the user added
            for n in sc.world.node_tree.nodes:
                if n.bl_idname == "ShaderNodeBackground": n.inputs["Strength"].default_value = W["strength"]
            sc.fr_rhino_link.sky_strength = W["strength"]; done.append("sky strength %s" % W["strength"])
        if sc.world is not None and "camera_visible" in W:      # HDRI lights the scene but isn't seen as the background
            try:
                sc.world.cycles_visibility.camera = bool(W["camera_visible"]); done.append("sky seen by camera: %s" % W["camera_visible"])
            except Exception as e:
                print("Rhino Link set-up: sky visibility", e)
    if E.get("camera_from_rhino_view") and rbx:
        v = hdr.get("view")
        existing = next((o for o in bpy.data.objects if o.type == 'CAMERA' and o.name.startswith("RHINO -")), None)
        if existing is not None:
            sc.camera = existing
        elif v:
            from mathutils import Vector
            to_m = hdr.get("to_m", 0.0254)
            loc = Vector(v["location"]) * to_m; tgt = Vector(v["target"]) * to_m
            co = bpy.data.objects.get("Camera")
            if co is None or co.type != 'CAMERA':
                co = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(co)
            co.name = co.data.name = "RHINO - " + v.get("name", "Perspective")
            co.location = loc; co.rotation_euler = (tgt - loc).to_track_quat('-Z', 'Y').to_euler()
            co.data.sensor_fit = 'HORIZONTAL'; co.data.sensor_width = 36.0; co.data.lens = v.get("lens_35mm", 50.0)
            co.data.clip_start, co.data.clip_end = E.get("camera_clip", [0.01, 1000.0])
            sc.camera = co; done.append("camera " + co.name)
    try:
        w = _apply_workspace(lib, context.window)
        if w: done.append("workspace " + w)
    except Exception as e:
        print("Rhino Link set-up: workspace", e)
    sc["fr_scene_setup"] = True; sc["fr_preset"] = E["preset"]
    try: sc.fr_rhino_link.preset = E["preset"]
    except Exception: pass
    if (E.get("template") or {}).get("fit_to_model"): sc["fr_needs_fit"] = float(E["template"].get("reference_size_m", 0.4))
    elif "fr_needs_fit" in sc: del sc["fr_needs_fit"]
    return done


def _fit_if_needed(sc):
    if "fr_needs_fit" not in sc: return None
    s = _fit_preset(sc, sc["fr_needs_fit"])
    if s is not None: del sc["fr_needs_fit"]
    return s


def _pending(scene):
    s = scene.fr_rhino_link; folder = bpy.path.abspath(s.exports_dir)
    if not os.path.isdir(folder): return []
    done = json.loads(s.pulled_json or "{}")
    out = []
    for f in sorted(glob.glob(os.path.join(folder, PREFIX_IN + "*.rbx")), key=os.path.getmtime):
        m = os.path.getmtime(f)
        if m > done.get(os.path.basename(f), 0) and time.time() - m > 1.0:     # let Rhino finish writing
            out.append(f)
    return out


def _pull_pending(context, report=None):
    s = context.scene.fr_rhino_link
    files = _pending(context.scene)
    if not files:
        s.last_result = "Rhino Link: nothing new in _exports"
        if report: report({'INFO'}, s.last_result)
        return
    sc = context.scene
    want = _read_header(files[-1]).get("preset")
    have = sc.get("fr_preset") or ("architecture-standard" if sc.get("fr_scene_setup") else None)
    if not sc.get("fr_scene_setup") or (want and want != have):      # first pull, or PushBlender sent another preset
        msgs0 = _setup_scene(context, files[-1], want)
        print("Rhino Link scene set-up:", msgs0)
    pull = _pull_fn(context); done = json.loads(s.pulled_json or "{}"); msgs = []
    for f in files:
        r = pull(f, False)
        done[os.path.basename(f)] = os.path.getmtime(f)
        msgs.append("%s: %d updated, %d new, %d parked" % (os.path.basename(f)[len(PREFIX_IN):-4], r["updated"], r["added"], r["removed"]))
    f = _fit_if_needed(sc)
    if f is not None: msgs.append("preset fitted x%.2f" % f)
    s.pulled_json = json.dumps(done); s.last_result = " | ".join(msgs)
    if report: report({'INFO'}, "Rhino Link: " + s.last_result)


class FR_OT_pull(bpy.types.Operator):
    bl_idname = "fr.rhino_pull"; bl_label = "Pull new pushes"
    bl_description = "Update the scene from every new RHINO TO BLENDER push in _exports (materials are kept)"
    def execute(self, context):
        try: _pull_pending(context, self.report)
        except Exception as e:
            self.report({'ERROR'}, "Rhino Link failed: %s" % e); return {'CANCELLED'}
        return {'FINISHED'}


class FR_OT_setup(bpy.types.Operator):
    bl_idname = "fr.scene_setup"; bl_label = "Apply preset"
    bl_description = "Set the scene up with the chosen studio preset (replaces the lights/camera/backdrop of an earlier product preset)"
    def execute(self, context):
        s = context.scene.fr_rhino_link; folder = bpy.path.abspath(s.exports_dir)
        files = sorted(glob.glob(os.path.join(folder, PREFIX_IN + "*.rbx")), key=os.path.getmtime) if os.path.isdir(folder) else []
        try:
            done = _setup_scene(context, files[-1] if files else None, s.preset)
            f = _fit_if_needed(context.scene)
            if f is not None: done.append("fitted x%.2f" % f)
        except Exception as e:
            self.report({'ERROR'}, "Set-up failed: %s" % e); return {'CANCELLED'}
        self.report({'INFO'}, "Scene set up: " + ", ".join(done)); return {'FINISHED'}


class FR_OT_fit(bpy.types.Operator):
    bl_idname = "fr.fit_preset"; bl_label = "Fit preset to model"
    bl_description = "Scale and move the preset's lights, camera and backdrop to the size of the Rhino model (light power adjusted)"
    def execute(self, context):
        f = _fit_preset(context.scene, _preset(((_prefs(context).library if _prefs(context) else "") or DEFAULT_LIB),
                                                context.scene.get("fr_preset")).get("template", {}).get("reference_size_m", 0.4))
        if f is None:
            self.report({'WARNING'}, "Nothing to fit: no product preset rig or no Rhino objects"); return {'CANCELLED'}
        self.report({'INFO'}, "Preset fitted x%.2f" % f); return {'FINISHED'}


class FR_OT_send(bpy.types.Operator):
    bl_idname = "fr.rhino_send"; bl_label = "Send selection to Rhino"
    bl_description = "Export the selected objects to _exports as 'BLENDER TO RHINO - <name>.fbx'"
    def execute(self, context):
        s = context.scene.fr_rhino_link; folder = bpy.path.abspath(s.exports_dir)
        if not os.path.isdir(folder):
            self.report({'ERROR'}, "Set the _exports folder first"); return {'CANCELLED'}
        if not context.selected_objects:
            self.report({'ERROR'}, "Select the objects to send"); return {'CANCELLED'}
        path = os.path.join(folder, PREFIX_OUT + (s.send_name or "Design Update") + ".fbx")
        bpy.ops.export_scene.fbx(filepath=path, use_selection=True, apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL',
                                 object_types={'MESH', 'EMPTY'}, use_mesh_modifiers=True, mesh_smooth_type='OFF')
        self.report({'INFO'}, "Sent %d objects -> %s" % (len(context.selected_objects), path))
        return {'FINISHED'}


class FR_OT_sky(bpy.types.Operator):
    bl_idname = "fr.studio_sky"; bl_label = "Studio sky"
    bl_description = "Set the World to the studio HDRI"
    def execute(self, context):
        p = _prefs(context); hdri = bpy.path.abspath(p.hdri if p else "")
        if not hdri or not os.path.isfile(hdri):
            cands = sorted(glob.glob(os.path.join(DEFAULT_HDRI_DIR, "*.hdr")) + glob.glob(os.path.join(DEFAULT_HDRI_DIR, "*.exr")))
            hdri = cands[0] if cands else ""
        if not hdri:
            self.report({'ERROR'}, "No HDRI set: add-on preferences > Studio HDRI, or put one in _Assets/_shared/HDRI"); return {'CANCELLED'}
        s = context.scene.fr_rhino_link
        w = context.scene.world or bpy.data.worlds.new("Studio Sky"); context.scene.world = w
        w.use_nodes = True; nt = w.node_tree; nt.nodes.clear()
        tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping")
        env = nt.nodes.new("ShaderNodeTexEnvironment"); bg = nt.nodes.new("ShaderNodeBackground")
        out = nt.nodes.new("ShaderNodeOutputWorld")
        env.image = bpy.data.images.load(hdri, check_existing=True)
        mp.inputs["Rotation"].default_value[2] = math.radians(s.sky_rotation)
        bg.inputs["Strength"].default_value = s.sky_strength
        nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"]); nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
        for i, n in enumerate((tc, mp, env, bg, out)): n.location = (i*250 - 500, 0)
        try:
            w.cycles_visibility.camera = bool(_defaults((p.library if p else "") or DEFAULT_LIB).get("world", {}).get("camera_visible", True))
        except Exception:
            pass
        self.report({'INFO'}, "Studio sky: %s" % os.path.basename(hdri))
        return {'FINISHED'}


def _timer():
    try:
        sc = bpy.context.scene
        if sc and sc.fr_rhino_link.auto and _pending(sc):
            _pull_pending(bpy.context)
    except Exception as e:
        print("Rhino Link auto-pull:", e)
    return 2.0


_PRESET_ITEMS = []
def _preset_items(context):
    global _PRESET_ITEMS                                       # Blender needs the list kept alive
    try:
        p = _prefs(context); D = _defaults((p.library if p else "") or DEFAULT_LIB)
        _PRESET_ITEMS = [(k, v.get("label", k), "") for k, v in D.get("presets", {}).items()]
    except Exception:
        pass
    return _PRESET_ITEMS or [("architecture-standard", "Architecture - Standard", "")]


class FR_PG_link(bpy.types.PropertyGroup):
    exports_dir: bpy.props.StringProperty(name="_exports", subtype='DIR_PATH')
    auto: bpy.props.BoolProperty(name="Auto-pull", description="Pull automatically after every Rhino push", default=False)
    send_name: bpy.props.StringProperty(name="Name", default="Design Update")
    sky_strength: bpy.props.FloatProperty(name="Sky strength", default=1.0, min=0.0, soft_max=5.0)
    sky_rotation: bpy.props.FloatProperty(name="Sky rotation", default=0.0, soft_min=-180, soft_max=180)
    preset: bpy.props.EnumProperty(name="Preset", items=lambda self, context: _preset_items(context),
                                   description="Studio scene preset (PushBlender sets it; Apply preset to switch here)")
    pulled_json: bpy.props.StringProperty(default="{}")
    last_result: bpy.props.StringProperty(default="")


class FR_PT_panel(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'; bl_region_type = 'UI'; bl_category = "Rhino"; bl_label = "Rhino Link"
    def draw(self, context):
        s = context.scene.fr_rhino_link; L = self.layout
        c = L.column(); c.prop(s, "exports_dir")
        r = c.row(); r.operator("fr.rhino_pull", icon='IMPORT'); r.prop(s, "auto", toggle=True)
        n = len(_pending(context.scene)) if s.exports_dir else 0
        if n: c.label(text="%d new push%s waiting" % (n, "" if n == 1 else "es"), icon='INFO')
        if s.last_result: c.label(text=s.last_result)
        r = c.row(align=True); r.prop(s, "preset", text=""); r.operator("fr.scene_setup", icon='SCENE_DATA')
        if any(o.get("fr_preset_rig") for o in context.scene.objects): c.operator("fr.fit_preset", icon='FULLSCREEN_ENTER')
        b = L.box(); b.label(text="Back to Rhino"); b.prop(s, "send_name"); b.operator("fr.rhino_send", icon='EXPORT')
        b = L.box(); b.label(text="Lighting"); b.prop(s, "sky_strength"); b.prop(s, "sky_rotation"); b.operator("fr.studio_sky", icon='WORLD')


class FR_Prefs(bpy.types.AddonPreferences):
    bl_idname = __name__
    library: bpy.props.StringProperty(name="creative-skills library", subtype='DIR_PATH', default=DEFAULT_LIB)
    hdri: bpy.props.StringProperty(name="Studio HDRI", subtype='FILE_PATH', default="")
    studio_layout_on_new: bpy.props.BoolProperty(name="Open new files in the STUDIO layout", default=True)
    def draw(self, context):
        self.layout.prop(self, "library"); self.layout.prop(self, "hdri"); self.layout.prop(self, "studio_layout_on_new")


from bpy.app.handlers import persistent


def _new_file_layout():
    try:
        if bpy.data.filepath: return None                       # only brand-new files (startup / File > New)
        a = bpy.context.preferences.addons.get(__name__)
        if a and not a.preferences.studio_layout_on_new: return None
        lib = (a.preferences.library if a else "") or DEFAULT_LIB
        _apply_workspace(lib)
    except Exception as e:
        print("Rhino Link studio layout:", e)
    return None


@persistent
def _on_load(_):
    bpy.app.timers.register(_new_file_layout, first_interval=0.3)


classes = (FR_PG_link, FR_OT_pull, FR_OT_setup, FR_OT_fit, FR_OT_send, FR_OT_sky, FR_PT_panel, FR_Prefs)
def register():
    for c in classes: bpy.utils.register_class(c)
    bpy.types.Scene.fr_rhino_link = bpy.props.PointerProperty(type=FR_PG_link)
    if not bpy.app.timers.is_registered(_timer): bpy.app.timers.register(_timer, first_interval=2.0, persistent=True)
    if _on_load not in bpy.app.handlers.load_post: bpy.app.handlers.load_post.append(_on_load)
    bpy.app.timers.register(_new_file_layout, first_interval=0.5)      # Blender's first launch: startup already loaded
def unregister():
    if _on_load in bpy.app.handlers.load_post: bpy.app.handlers.load_post.remove(_on_load)
    if bpy.app.timers.is_registered(_timer): bpy.app.timers.unregister(_timer)
    del bpy.types.Scene.fr_rhino_link
    for c in reversed(classes): bpy.utils.unregister_class(c)
if __name__ == "__main__": register()
