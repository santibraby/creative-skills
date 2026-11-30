"""Run by Blender when PushBlender launches it:  blender.exe [file.blend] --python fr_blender_open.py -- <exports_dir> <save_as>

Once Blender's window is up: points Rhino Link at the project's _exports folder, pulls every new push (the first
pull applies the studio set-up: STUDIO workspace, Cycles defaults, sky, camera from the Rhino view, gizmo off),
always switches to the STUDIO workspace (gizmo off), and - for a brand-new file - saves it as <save_as> so the next PushBlender opens the same file.
"""
import bpy, os, sys

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
EXPORTS = argv[0] if len(argv) > 0 else ""
SAVE_AS = argv[1] if len(argv) > 1 else ""
_tries = [0]


def _go():
    m = sys.modules.get("fr_rhino_link_addon")
    if m is None or not bpy.context.window_manager.windows:
        _tries[0] += 1
        return 0.5 if _tries[0] < 40 else None              # wait for the add-on and the window (max ~20 s)
    sc = bpy.context.scene
    try:                                                    # studio panels + gizmo off on EVERY PushBlender launch,
        p = m._prefs(bpy.context)                           # also for files set up before the layout existed
        lib = (p.library if p else "") or m.DEFAULT_LIB
        print("PushBlender layout:", m._apply_workspace(lib, bpy.context.window_manager.windows[0]))
    except Exception as e:
        print("PushBlender layout failed:", e)
    if EXPORTS and not sc.fr_rhino_link.exports_dir:
        sc.fr_rhino_link.exports_dir = EXPORTS.rstrip("\\/") + os.sep
    try:
        m._pull_pending(bpy.context)
        print("PushBlender:", sc.fr_rhino_link.last_result)
    except Exception as e:
        print("PushBlender pull failed:", e)
    if SAVE_AS and not bpy.data.filepath:
        os.makedirs(os.path.dirname(SAVE_AS), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=SAVE_AS)
    return None


bpy.app.timers.register(_go, first_interval=1.0)
