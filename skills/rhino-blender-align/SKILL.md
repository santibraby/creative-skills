---
name: rhino-blender-align
description: "Put a Rhino file and a Blender file on one shared coordinate system using a model both contain: export a few named reference objects from Rhino as FBX, import them into Blender, solve the scale and move by matching names, and apply it to the whole Blender file, so geometry can go back and forth in place from then on. Use when the user wants Rhino and Blender aligned, registered or 'sharing placement', or geometry from one to land in the right place in the other."
---

# rhino-blender-align

> Read [Forma Rosa host notes](../../docs/forma-rosa-host.md) first. Both Rhino and Blender must be open on the PC.

Scripts: `scripts/rhino_export_refs.py` (inside Rhino via `exec` with `ARGS`) and `scripts/blender_align.py` (inside Blender: set the three values at the top and send the file as the code to `execute_blender_code`).

## Why

The studio moves geometry between Rhino (modeling, inches) and Blender (materials, lighting, render, metres). Once both files share placement, any FBX exported from one lands exactly in place in the other with default import settings: Rhino inches ↔ Blender metres, no offset.

## Procedure

1. **Find the shared model.** Usually an FBX that was imported into both files (in Rhino it sits on a layer such as `...::FBX IMPORT`). List the objects in both and confirm the names match (Blender may add `.001` suffixes). Look at both files before changing anything.
2. **Export references** with `rhino_export_refs.py` to `_Outputs/O_<project>/To Blender/`. Choose 3–5 large, uniquely named objects that together span x, y and z (floor slab, both end walls, roof). It prints their exact bounding boxes.
3. **Measure first** — `blender_align.py` with `APPLY = False`. Expect scale 1.0 (or exactly 0.0254 / 39.37 when one side was imported in the wrong units) and a residual under 1 cm. A larger residual or uneven scales mean rotation or a different model version: stop and tell the user.
4. **Apply** with `APPLY = True`. It moves and scales every top-level object except the references, then re-measures; report the before/after mismatch per pair (we got 0.03 mm).
5. **Ask** whether to keep the `FROM RHINO` reference meshes and whether to save the Blender file (suggest `_Outputs/O_<project>/To Blender/<project> - <venue>.blend`). Saving is the user's call.

## After alignment

- Rhino → Blender: select, `Export` FBX (default settings) to `To Blender/`, import in Blender with defaults.
- Blender → Rhino: export FBX from Blender and import it in Rhino, then check one object's bounding box against the same object in Rhino. This direction has not been tested yet: if it is off by ×39.37 or rotated 90°, fix the export's unit or axis settings and record what worked in this skill's Lessons.
- If a file is ever re-imported or recentred, re-run step 3 — it is cheap and catches drift.
