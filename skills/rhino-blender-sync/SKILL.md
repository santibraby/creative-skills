---
name: rhino-blender-sync
description: "Round-trip between Rhino (modeling) and Blender (materials, lighting, rendering - the studio's 'Enscape'): push chosen Rhino layers to Blender with one command, update the Blender scene in place so materials, lights and cameras survive every re-push, send Blender pieces back to Rhino, and set the studio sky. Use when the user wants to push/send/update geometry from Rhino to Blender or back, set up the Rhino Link, or when re-imported geometry lost its materials or needs welding and flat shading."
---

# rhino-blender-sync

> Read [Forma Rosa host notes](../../docs/forma-rosa-host.md) first. Prerequisite: the two files share placement (Rhino inches × 0.0254 = Blender metres, no offset) — check with [rhino-blender-align](../rhino-blender-align/SKILL.md) when in doubt.

## How the studio works

Model existing conditions in Rhino → push → light and material them in Blender → model a few design pieces → push → keep developing the design and keep pushing. Exchange files live in the project's `_exports` folder:

- `RHINO TO BLENDER - <Group>.fbx` — what the studio has always exported (still written)
- `RHINO TO BLENDER - <Group>.rbx` — the sync file: same meshes plus each object's permanent Rhino id, layer and material ([format](../../docs/rbx-format.md))
- `BLENDER TO RHINO - <Name>.fbx` — pieces modelled in Blender, imported into Rhino by the user

## Parts

| Part | Runs | Does |
|---|---|---|
| `scripts/fr_push_go.py` | Rhino, by the user, via the alias `PushBlender` | asks which push group (Enter = last), writes the .rbx (+ .fbx) to `_exports`. Groups live in `<model>.blender.json` next to the .3dm |
| `scripts/rhino_push.py` | Rhino, via `exec` with `ARGS` | the push itself (read-only on the model) |
| `scripts/blender_pull.py` | Blender | `pull(rbx)`: updates the `RHINO` collections; keeps material slots; new objects get the layer's material; deleted ones parked in `RHINO REMOVED`; welds + shades flat |
| `scripts/fr_rhino_link_addon.py` | Blender add-on, sidebar tab "Rhino" | Pull new pushes / Auto-pull, Send selection to Rhino, Studio sky |

## Set-up (once per machine, with the user's OK for each step)

1. **Rhino alias:** `Options > Aliases > New`: `PushBlender` = `_-RunPythonScript "<library>\skills\rhino-blender-sync\scripts\fr_push_go.py"` (library path in the host notes). Or add it from `run_python` with `Rhino.ApplicationSettings.CommandAliasList.Add("PushBlender", '_-RunPythonScript "..."')` — ask first.
2. **Blender add-on:** `Edit > Preferences > Add-ons > Install from Disk…` → `fr_rhino_link_addon.py`, tick it. Preferences: library folder, Studio HDRI file.
3. **Studio HDRI:** the user's BlenderKit HDRI (free "sunny day" mountains). Find the downloaded file (BlenderKit keeps assets in its data folder, typically `~/blenderkit_data/`), copy it to `_Assets/_shared/HDRI/`, and point the add-on preference at that copy so every machine and scene uses the same sky.

## Set-up (once per project)

1. Save the .3dm, run `PushBlender` once: it creates `<model>.blender.json` with guessed groups (Existing / Design / All). Edit groups with the user, e.g. `"Walls": ["14TH FLOOR::WALLS 3D"], "Ceilings": ["CEILINGS"]`. One group per thing they push separately.
2. In Blender, Rhino tab → `_exports` = the project's `_exports` folder → **Pull new pushes** (or turn on **Auto-pull**).

## Scene presets

The first pull into a Blender file sets the scene up with the **preset** picked in PushBlender (command-line **Preset** dropdown, kept per project in the `.blender.json` as `"preset"`). Presets live in [references/blender-scene-defaults.json](references/blender-scene-defaults.json): the top-level keys are the base, each entry under `presets` overrides them.

| Preset | Scene |
|---|---|
| **Architecture - Standard** (default) | Cycles on GPU, OptiX denoising (render and viewport, albedo + normal), viewport samples 25, render time limit 60 s, noise threshold 0.1 / viewport 0.5, 1920×1080; the studio HDRI sky at strength 2, lighting the scene but hidden from the camera (World › Ray Visibility › Camera off, so the background renders plain); a camera `RHINO - <view>` from the Rhino perspective view at push time |
| **Product - Standard / Vivid / Rays** | The PRÉSET studio scene of that name (01 STANDARD, 10 VIVID, 11 RAYS): its LIGHTS, CAMERAS and SCENE (backdrop, plus the volume in Rays) collections, colour management, world and 2000×2500 frame; its placeholder is left out. The same studio sampling/denoising settings as Architecture go on top. The rig hangs off an empty `PRESET RIG` and is **fitted to the model**: the scenes are built for an object about 40–50 cm across, so the rig is scaled to the pushed objects' largest dimension ÷ 0.4 m and centred under them, with light power × scale², camera clipping × scale and volume density ÷ scale so the look holds. **Fit preset to model** (Rhino tab) refits after the model changes size |

Every preset: Show Gizmo off and overlays without floor grid, X/Y axis lines or 3D cursor (also re-applied every time PushBlender opens Blender); Blender's factory cube and light removed (and its camera for products); the STUDIO workspace.

- It runs once per file (`fr_scene_setup`, `fr_preset` on the scene). When a push carries a **different** preset, the next pull rebuilds the scene with it: the previous product rig is removed, render settings are reset to the new preset. Materials and the model are never touched. In Blender the same switch is the Rhino tab's preset dropdown + **Apply preset**.
- The PRÉSET scene files are licensed (no redistribution), so they are **never copied into this repo**: the add-on reads them from the folder in `_Agents/studio-machine.json` → `"preset_scenes"` (the `SCENES` folder of the studio's copy). `PRÉSET 11 - RAYS 2.blend` in that folder is the studio's own edit with cones; the preset uses the original.
- To add a preset: an entry under `presets` with a `label` (shown in the dropdown; option names drop spaces and dashes) and either plain overrides or a `template` block like the product ones. To change the studio standard, read the user's render panel and diff it against factory defaults rather than guessing.

## Everyday

- Rhino: `PushBlender` → pick the group. If Blender is closed, PushBlender opens it on the project's .blend (or a new STUDIO-layout file it saves to `_Outputs/O_<project>/To Blender/`) and pulls; the first pull applies all studio defaults. If Blender is open: Pull (or Auto-pull). This PC's Blender path is in `_Agents/studio-machine.json`.
- **Every Rhino object arrives as its own Blender object** (block pieces too), in a collection named after its Rhino layer.
- **Materials arrive intact.** Each object's Rhino material is rebuilt in Blender under the same name — colour, roughness, metal, clear coat, sheen, opacity and its texture maps (base, roughness, metallic, normal or bump, alpha) with the same box-mapping size. Objects sharing a Rhino material share one Blender material.
- **Blender wins after that.** Once a material with that name exists in Blender it is never overwritten, so lighting/material work done in Blender survives every re-push. To re-import a material from Rhino, delete or rename it in Blender and pull again.
- Objects with no Rhino material get a shared placeholder `RH | <layer>` in Rhino's display colour; assign a material to it once (or set the layer collection's custom property `blender_material`) and every future object on that layer follows.
- Units: Rhino inches (the studio default) → Blender metres, from the units recorded in each push.
- Curved pieces (vaults, columns, upholstery) look faceted with flat shading: set the layer collection's custom property `fr_shading` = `smooth` and pull again.
- Something deleted in Rhino disappears from the scene into `RHINO REMOVED` (excluded); empty it when sure.
- Back to Rhino: select in Blender → name → **Send selection to Rhino** → the user imports `BLENDER TO RHINO - <Name>.fbx` in Rhino. Check its bounding box against the Rhino model the first time on each machine (axis/units of this direction are untested — record what worked in Lessons).

## Agent-run push/pull

Run `rhino_push.py` with `{"layers": [...], "out": "<_exports>\\RHINO TO BLENDER - <Group>.rbx"}` (read-only — fine without asking), then in Blender exec `blender_pull.py` and call `pull(path, DRY_RUN=True)` first; report the counts, then pull for real with the user's OK. Never save either file unless asked.

## Lessons

- **Don't render unless asked.** A render takes over the user's Blender while they work. Report what the pull returned (counts, materials, missing textures) instead, and offer a render.
- First live run (Blender 5.3, studio PC): the add-on installed and pulled 3 objects with FABRIC/WOOD rebuilt and every texture found. Two fixes came out of it: Blender's default white sheen greyed velvet out, so the pull now tints sheen toward the base colour like Rhino; unnamed objects arrived as "Default", so they are now named after their material, else their layer.
- **First full loop by the user (2026-11-30):** edited in Rhino, `PushBlender` (created the .blender.json, wrote .rbx + .fbx), Pull new pushes in Blender: 3 updated in place, the edit came through, materials, sky and camera untouched. The .fbx of 3 small objects was 5.5 MB (Rhino embeds textures); turn `also_fbx` off in the .blender.json if the FBX isn't needed.
- **PushBlender opening Blender (2026-11-30):** with Blender closed, PushBlender launched it on the project's .blend and pulled: 3 updated, 2 new; the new objects reused the existing FABRIC/WOOD materials (no duplicates). BlenderKit prints start-up lines in the console - harmless.
- **Layout on existing files:** a file set up before the STUDIO layout existed kept Blender's plain Layout (the set-up runs once per file). PushBlender now switches to STUDIO and turns the gizmo off every time it launches Blender. A workspace switch made from a script shows up a moment later, on Blender's next redraw.
- Presets tested headlessly (Blender 5.3, `tests/test_presets.py` with the studio's PRÉSET files): Vivid → Rays → Architecture on one file, rig fitted ×1.91 to a 30" object, key light 80 → 290 W, Rays volume density 0.75 → 0.39, old files not set up again. Opening a PRÉSET file (Blender 4.2) in 5.3 prints a harmless `ID user decrement error: NTCompositing Nodetree`. Not yet run in the studio's Blender - note how the fitted scale looks the first time.
- Blender MCP: the official Blender Lab add-on (Blender 5.1+), port 9876; it must be reinstalled after a Blender update.

- FBX re-imports create new objects every time (unnamed Rhino objects arrive as "Mesh.014"), so materials had to be redone — the reason for the id-keyed .rbx.
- Rhino meshes each surface face separately; imports arrive unwelded and render with smoothing artefacts. The pull welds (0.1 mm) and shades flat by default.
- Tested headlessly in Blender 5.3 (bpy): first pull, material kept across a re-push, moved object updated in place, deleted object parked, other groups and lights untouched, 24 → 8 vertices per box after welding; Rhino PBR material rebuilt with base/normal/roughness maps at a 0.6096 m (24") box tile, custom material with a bump node, a user's roughness edit kept across a re-push, no duplicate materials; the add-on's pull, send and sky buttons. Not yet run inside the studio's Blender UI or on a large model — note the timings the first time.
