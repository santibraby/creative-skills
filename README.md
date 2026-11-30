# creative-skills

Skills that let Claude work alongside a spatial / event design studio — Rhino 9 for modeling, Blender for materials, lighting and rendering, FLORA for image work. Each skill is a written procedure plus small, tested scripts for a path the studio walks again and again. They are built and refined while doing real projects: when a step repeats, it becomes a skill; when a skill trips, its Lessons section gets the fix.

Made by Forma Rosa Studio. Claude plugin name: `fr`.

## Skills

| Skill | What it does |
|---|---|
| [rhino-blender-sync](skills/rhino-blender-sync/SKILL.md) | **Rhino ⇄ Blender round-trip.** `PushBlender` in Rhino, one click (or auto) in Blender: every object arrives separately with its Rhino material; re-pushes update in place and keep Blender materials, lights and cameras; welds + flat shading; send pieces back; scene presets (Architecture - Standard, Product - Standard / Vivid / Rays) picked from a dropdown |
| [rhino-blender-align](skills/rhino-blender-align/SKILL.md) | Put a Rhino file and a Blender file on one coordinate system using a model both contain |
| [trace-walls](skills/trace-walls/SKILL.md) | Floor plan image/PDF → scaled underlay, floor layers and views → closed orthogonal wall polylines → markup passes → extruded walls |
| [pbr-materials](skills/pbr-materials/SKILL.md) | Rhino PBR materials from map sets or seamless procedural textures (fabric, pinstripe, velvet, walnut, needles, grid tile) and solid finishes (lacquer, paint, metal) |
| [drafting-linetypes](skills/drafting-linetypes/SKILL.md) | Diagram layers with distinct dash patterns, colours and heavy print weights, checked on the sheet |
| [rhino-setup](skills/rhino-setup/SKILL.md) ¹ | Check Rhino 9's tools, document and units |
| [rhino-model](skills/rhino-model/SKILL.md) ¹ | Model from a written brief, with requirements written first and checked after |
| [rhino-batch-image-export](skills/rhino-batch-image-export/SKILL.md) ¹ | Batches of view images in one display mode, each checked (no blank captures) |
| [rhino-thinline](skills/rhino-thinline/SKILL.md) ¹ | Black-and-white vector sheets with a line hierarchy and a checked PDF |
| [rhino-axon](skills/rhino-axon/SKILL.md) ¹ | Axonometric sheet views: camera, cut-away, occlusion |
| [rhino-bom](skills/rhino-bom/SKILL.md) ¹ | Quantities from a model, reconciled to the object count |
| [rhino-agent-team](skills/rhino-agent-team/SKILL.md) ¹ | Several agents on one model, one file per owner |

¹ From [Arch Studio](https://github.com/AlpacaLabsLLC/skills-for-architects) (MIT, © 2026 Alpaca Labs, LLC — see [third_party/](third_party/)), adapted with a pointer to our [host notes](docs/forma-rosa-host.md). Their files are otherwise unchanged so upstream updates can be merged.

Shared Rhino helpers (capture a view, make layers) are in [lib/](lib/).

## Install

**Claude app (how the studio works day to day):** the library lives on the studio PC at `FORMA ROSA STUDIO\_CREATIVE Rhino\_Agents\creative-skills\` and Claude reads it from there through the desktop app link. Rhino runs the scripts from that folder.

**Claude Code** (on a machine with Rhino):

```bash
claude plugin marketplace add santibraby/creative-skills
claude plugin install fr@creative-skills
```

**Blender:** install `skills/rhino-blender-sync/scripts/fr_rhino_link_addon.py` as an add-on (Edit › Preferences › Add-ons › Install from Disk). **Rhino:** add the alias `PushBlender` (see the sync skill).

## Working on the skills

The git working copy lives on the studio PC at `FORMA ROSA STUDIO\_TECH PushBlender\`. Double-click **push.bat** there to commit any changes and push them to GitHub (Git for Windows signs in through the browser the first time). The copy Rhino and Blender run from is `_CREATIVE Rhino\_Agents\creative-skills\`; Claude keeps the two in step.


- One folder per skill: `SKILL.md` (front matter `name` + `description` — the description decides when Claude uses it), `scripts/`, `references/`.
- Scripts that run inside Rhino take their inputs as `ARGS`, never edit what the user drew without being asked, add before deleting, and print a `RESULT {...}` line. Scripts that run in Blender expose a function and touch only their own collections.
- Test what can be tested headlessly (see `tests/`), and say plainly in Lessons what has only run once.
- Keep client and project names, addresses and drawings **out of this repo** — it is public. Venue numbers go in the project section of `_Agents/AGENTS.md` on the PC.
- [docs/rbx-format.md](docs/rbx-format.md) — the Rhino ⇄ Blender exchange format and how to extend it.
