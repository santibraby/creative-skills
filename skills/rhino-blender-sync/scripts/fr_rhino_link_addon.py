"""Blender add-on: a 'Rhino' tab in the 3D viewport sidebar.

  _exports folder   the project's _exports folder (PushBlender writes "RHINO TO BLENDER - <Group>.rbx" there)
  Pull new pushes   pulls every RHINO TO BLENDER - *.rbx newer than this scene's last pull
  Auto-pull         checks the folder every 2 s and pulls as soon as Rhino pushes
  Send to Rhino     exports the selected objects to "BLENDER TO RHINO - <name>.fbx" in the same folder
  Studio sky        sets the World to the studio HDRI (path in the add-on preferences), with strength/rotation

Install: Edit > Preferences > Add-ons > Install from Disk... > this file, then tick it.
Settings stored in the .blend: exports folder, last pull times, so every scene remembers its Rhino model.
"""
bl_info = {
    "name": "Rhino Link (creative-skills)",
    "author": "Forma Rosa Studio",
    "version": (0, 4, 0),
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
                        for k, v in D.get("viewport", {}).items():
                            try: setattr(sp, k, v)
                            except Exception: pass
    return ws.name if ws else None


def _setup_scene(context, rbx=None):
    """Apply the studio scene defaults (references/blender-scene-defaults.json): render settings, studio sky
    (unless the world already has an HDRI), remove Blender's factory cube/light, camera from the Rhino view."""
    p = _prefs(context); lib = (p.library if p else "") or DEFAULT_LIB
    D = json.load(open(os.path.join(lib, "skills", "rhino-blender-sync", "references", "blender-scene-defaults.json"), encoding="utf-8"))
    sc = context.scene; done = []
    for key, val in D.get("scene", {}).items():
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
                for k, v in D.get("viewport", {}).items():
                    try: setattr(sp, k, v)
                    except Exception as e: print("Rhino Link set-up: viewport", k, e)
    if D.get("viewport"): done.append("viewport " + ", ".join("%s=%s" % kv for kv in D["viewport"].items()))
    for name in D.get("remove_factory_objects", []):
        o = bpy.data.objects.get(name)
        if o is not None and not o.get("rhino_id") and o.type in ('MESH', 'LIGHT'):
            bpy.data.objects.remove(o, do_unlink=True); done.append("removed " + name)
    W = D.get("world", {})
    has_hdri = bool(sc.world and sc.world.use_nodes and any(n.bl_idname == "ShaderNodeTexEnvironment" and n.image for n in sc.world.node_tree.nodes))
    if not (has_hdri and W.get("keep_existing_hdri", True)):
        hdri = (p.hdri if p and p.hdri else "") or os.path.join(_studio_root(lib), *W.get("hdri", "").split("/"))
        if os.path.isfile(bpy.path.abspath(hdri)):
            if p: p.hdri = hdri
            sc.fr_rhino_link.sky_strength = W.get("strength", 1.0); sc.fr_rhino_link.sky_rotation = W.get("rotation_deg", 0.0)
            bpy.ops.fr.studio_sky(); done.append("studio sky")
    if D.get("camera_from_rhino_view") and rbx:
        v = _read_header(rbx).get("view")
        if v and not any(o.type == 'CAMERA' and o.name.startswith("RHINO -") for o in bpy.data.objects):
            from mathutils import Vector
            to_m = _read_header(rbx).get("to_m", 0.0254)
            loc = Vector(v["location"]) * to_m; tgt = Vector(v["target"]) * to_m
            co = bpy.data.objects.get("Camera")
            if co is None or co.type != 'CAMERA':
                co = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(co)
            co.name = co.data.name = "RHINO - " + v.get("name", "Perspective")
            co.location = loc; co.rotation_euler = (tgt - loc).to_track_quat('-Z', 'Y').to_euler()
            co.data.sensor_fit = 'HORIZONTAL'; co.data.sensor_width = 36.0; co.data.lens = v.get("lens_35mm", 50.0)
            co.data.clip_start, co.data.clip_end = D.get("camera_clip", [0.01, 1000.0])
            sc.camera = co; done.append("camera " + co.name)
    try:
        w = _apply_workspace(lib, context.window)
        if w: done.append("workspace " + w)
    except Exception as e:
        print("Rhino Link set-up: workspace", e)
    sc["fr_scene_setup"] = True
    return done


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
    if not context.scene.get("fr_scene_setup"):
        msgs0 = _setup_scene(context, files[-1])
        print("Rhino Link scene set-up:", msgs0)
    pull = _pull_fn(context); done = json.loads(s.pulled_json or "{}"); msgs = []
    for f in files:
        r = pull(f, False)
        done[os.path.basename(f)] = os.path.getmtime(f)
        msgs.append("%s: %d updated, %d new, %d parked" % (os.path.basename(f)[len(PREFIX_IN):-4], r["updated"], r["added"], r["removed"]))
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
    bl_idname = "fr.scene_setup"; bl_label = "Set up scene"
    bl_description = "Apply the studio defaults: Cycles GPU + OptiX, viewport samples, studio sky, camera from the Rhino view"
    def execute(self, context):
        s = context.scene.fr_rhino_link; folder = bpy.path.abspath(s.exports_dir)
        files = sorted(glob.glob(os.path.join(folder, PREFIX_IN + "*.rbx")), key=os.path.getmtime) if os.path.isdir(folder) else []
        try: done = _setup_scene(context, files[-1] if files else None)
        except Exception as e:
            self.report({'ERROR'}, "Set-up failed: %s" % e); return {'CANCELLED'}
        self.report({'INFO'}, "Scene set up: " + ", ".join(done)); return {'FINISHED'}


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


class FR_PG_link(bpy.types.PropertyGroup):
    exports_dir: bpy.props.StringProperty(name="_exports", subtype='DIR_PATH')
    auto: bpy.props.BoolProperty(name="Auto-pull", description="Pull automatically after every Rhino push", default=False)
    send_name: bpy.props.StringProperty(name="Name", default="Design Update")
    sky_strength: bpy.props.FloatProperty(name="Sky strength", default=1.0, min=0.0, soft_max=5.0)
    sky_rotation: bpy.props.FloatProperty(name="Sky rotation", default=0.0, soft_min=-180, soft_max=180)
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
        c.operator("fr.scene_setup", icon='SCENE_DATA')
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


classes = (FR_PG_link, FR_OT_pull, FR_OT_setup, FR_OT_send, FR_OT_sky, FR_PT_panel, FR_Prefs)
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
