# .rbx — Rhino ↔ Blender exchange format

A small binary file written by `skills/rhino-blender-sync/scripts/rhino_push.py` and read by `blender_pull.py`. It exists for one reason FBX can't serve: every object carries its **permanent Rhino object id**, so a re-push updates the same Blender object (and its materials) instead of importing copies.

## Layout (version 1)

| Bytes | Content |
|---|---|
| 4 | magic `RBX1` |
| 4 | uint32 little-endian: header length *h* |
| *h* | UTF-8 JSON header |
| `bytes.v` | float32 LE vertices, xyz, model units |
| `bytes.n` | float32 LE vertex normals, xyz |
| `bytes.f` | int32 LE faces, a b c d (a triangle has d == c) |

Header:

```json
{
  "version": 1, "units": "Inches", "to_m": 0.0254,
  "layers": ["DESIGN"],                    // push scope: these layers and their sublayers
  "layers_with_objects": ["DESIGN::TREES"],
  "source": "C:\\...\\model.3dm", "pushed": "2026-11-27 13:05:00",
  "bytes": {"v": 0, "n": 0, "f": 0},
  "materials": {
    "RED VELVET": {"type": "Physically Based", "base_color": [0.44, 0.035, 0.086], "roughness": 0.82, "metallic": 0,
                   "clearcoat": 0, "clearcoat_roughness": 0, "sheen": 1, "opacity": 1,
                   "textures": {"base": {"file": "C:\\...\\RedVelvet_BaseColor.png", "tile": 24.0, "amount": 100, "mapping": "WcsBox"}}}
  },
  "objects": [
    {"id": "9f0c...-...", "name": "", "layer": "DESIGN::TREES", "material": "CHRISTMAS TREE",
     "color": [22, 56, 52], "v": [first_vertex, count], "f": [first_face, count]}
  ]
}
```

- `id`: Rhino object id; block children are `<instance id>:<n>` (recursively).
- `preset`: the Blender scene preset picked in PushBlender (a key of `presets` in `skills/rhino-blender-sync/references/blender-scene-defaults.json`, e.g. `product-vivid`). Blender sets the scene up with it on the first pull and again when it changes. `view`: the active perspective viewport (camera location, target, 35 mm lens) at push time.
- `materials`: every Rhino render material used by the pushed objects (object material, else layer material). PBR values in 0–1; custom (legacy) materials are approximated (roughness = 1 − shine/255). Texture keys: base, roughness, metallic, bump (a file named *normal* is treated as a normal map), ao, alpha; `tile` is the box-mapping size in model units. Blender builds a material only if none with that name exists.
- Scope matters: on pull, objects in scope that are missing from the file are parked in `RHINO REMOVED`. Objects outside the scope are never touched — that is what lets Existing and Design be pushed separately.

## Extending it

The studio expects to grow this format. Rules that keep old files and old add-ons working:

1. **Add, don't change.** New per-object data goes in new keys (`"uv": [...]`, `"user_text": {...}`, `"block": "name"`); new arrays go after `f` with their sizes in `bytes`. Readers ignore keys they don't know.
2. **Bump `version`** only when an existing meaning changes; readers refuse versions they don't know.
3. Update both scripts in the same commit, test with the headless check in `skills/rhino-blender-sync/SKILL.md` (Lessons), and note the change here.

Ideas queued: texture coordinates for surface-mapped (non-box) materials; lights and named views → Blender lights and cameras; per-object user text (e.g. `fr_shading`) set in Rhino.
