---
name: pbr-materials
description: "Make Rhino render materials: build a PBR material from a set of texture maps the user sends (albedo, metallic, roughness, normal, AO, height), or generate seamless procedural textures (pinstripe or plain fabric, velvet, walnut, conifer needles, grid tile) and solid finishes (lacquer, paint, metal), then apply box mapping at a real-world tile size and assign to layers. Use when the user asks for a material, texture or finish in Rhino, or to change a material's colour, scale or gloss."
---

# pbr-materials

> Read [Forma Rosa host notes](../../docs/forma-rosa-host.md) first.

Scripts: `scripts/textures.py` (cloud workspace) and `scripts/rhino_pbr_material.py` (inside Rhino, via `exec` with `ARGS`; prints `RESULT {...}`).

## Where things go

- Textures: `_Assets/_shared/Textures/<Material Name>/<Prefix>_<Map>.png`, e.g. `Red Velvet/RedVelvet_BaseColor.png`. Map names: `BaseColor, Metallic, Roughness, Normal, AO, Height, Bump`.
- Material names: exactly what the user said (keep their capitalisation), spelled correctly; mention a correction ("RED LACQUER" for "RED LAQUER").
- Copy from the cloud workspace to the PC with `device_commit_files` (`stagedPath` under `/mnt/user-data/outputs/`). A large file can be rejected with HTTP 400: send it with `SendUserFile` and commit by its `fileUuid`.

## A. Map set from the user

1. **Identify each map by its content, not its file name** (uploads arrive renamed): base colour = the photographic one; AO = near-white with dark crevices; roughness = mid-grey with surface detail; metallic = pure black (non-metal) or white areas; normal = purple-blue; height = flat grey with light raised areas. A second, smoother height image is a 16-bit height — keep the 8-bit one for Rhino. Say which you assigned if anything is ambiguous.
2. Rename and save them to the textures folder, then run `rhino_pbr_material.py` with all the maps, `tile_in` (default 48" for walls and floors unless the user says otherwise; brick ~24", wood floor 48"), and `amounts` default (100, height 0.001).
3. Report the slots, amounts and tile size it read back.

## B. Procedural texture

1. `python3 textures.py <preset> <out_dir> <Prefix> --color R,G,B ...` and **look at `<Prefix>_preview.png`** (2×2 tiling) before using it. Typical fixes we needed: stripes too faint → more contrast; closed loops in wood grain look cartoonish → gentler warps; strong mottling in velvet reads as camouflage → keep it soft.
2. Build with `rhino_pbr_material.py`: base colour + bump (+ roughness where the preset makes one).
   - Fabrics / drape: tile 12", bump amount ~15–30, roughness ~0.6–0.8.
   - Velvet: roughness 0.82, `sheen` 1.0, `sheen_tint` 0.6 — the sheen is what makes it read as velvet.
   - Walnut: tile 24", bump 30, metallic 0.
   - Needles (trees): tile 36", bump 40, sheen 0.3.
   - Grid tile floor: `tile_in` = the tile size (24 for 2'×2'), `--line-in 0.25`; grid lines start at the world origin — offer to shift them to the real joints.
3. Colour families used together on a project should share base colours (drape, velvet, lacquer in the same green/red).

## C. Solid finish (no textures)

`rhino_pbr_material.py` with `maps: {}` and `pbr` only:

| Finish | pbr |
|---|---|
| High-gloss lacquer | `roughness 0.08, metallic 0, specular 0.5, clearcoat 1.0, clearcoat_roughness 0.02` |
| Satin paint | `roughness 0.45, metallic 0, clearcoat 0` |
| Matte paint / plaster | `roughness 0.85` |
| Polished metal | `metallic 1.0, roughness 0.15` |

## Changing a material

Scale: change `tile_in` and rebuild (all maps keep the same size — check every slot reads back the same tile). Colour of a procedural texture: regenerate under a **new file name** (`_v2`) and rebuild, or Rhino keeps showing the cached image. "Go back" means the previous value — keep a note of each change in the reply.

## Check

To see it rendered, use `lib/rhino_capture.py` with a named view and `mode: "Rendered"` (a view saved in a monochrome mode shows no textures). A white or black capture right after a texture change means the bitmap had not loaded — the script's `settle` redraws handle it; if `blank` is true, run it again before concluding anything. Say plainly when you have not seen the material rendered.
