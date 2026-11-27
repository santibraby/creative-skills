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
    "version": (0, 2, 0),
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
        b = L.box(); b.label(text="Back to Rhino"); b.prop(s, "send_name"); b.operator("fr.rhino_send", icon='EXPORT')
        b = L.box(); b.label(text="Lighting"); b.prop(s, "sky_strength"); b.prop(s, "sky_rotation"); b.operator("fr.studio_sky", icon='WORLD')


class FR_Prefs(bpy.types.AddonPreferences):
    bl_idname = __name__
    library: bpy.props.StringProperty(name="creative-skills library", subtype='DIR_PATH', default=DEFAULT_LIB)
    hdri: bpy.props.StringProperty(name="Studio HDRI", subtype='FILE_PATH', default="")
    def draw(self, context):
        self.layout.prop(self, "library"); self.layout.prop(self, "hdri")


classes = (FR_PG_link, FR_OT_pull, FR_OT_send, FR_OT_sky, FR_PT_panel, FR_Prefs)
def register():
    for c in classes: bpy.utils.register_class(c)
    bpy.types.Scene.fr_rhino_link = bpy.props.PointerProperty(type=FR_PG_link)
    if not bpy.app.timers.is_registered(_timer): bpy.app.timers.register(_timer, first_interval=2.0, persistent=True)
def unregister():
    if bpy.app.timers.is_registered(_timer): bpy.app.timers.unregister(_timer)
    del bpy.types.Scene.fr_rhino_link
    for c in reversed(classes): bpy.utils.unregister_class(c)
if __name__ == "__main__": register()
