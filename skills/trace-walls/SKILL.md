---
name: trace-walls
description: "Turn a floor-plan image or PDF into a clean Rhino model: scale and register the underlay, set up floor layers and named views, extract walls as closed orthogonal polylines, apply the user's rough markups, and extrude the walls. Use when the user asks to trace, draw or model walls from a plan, to set up a new venue or floor, or says 'markups ready'. Not for tracing furniture or for vector DXF/DWG linework that can be used directly."
---

# trace-walls

> Read [Forma Rosa host notes](../../docs/forma-rosa-host.md) first: connection, paths, and the studio rules that override this file.

Scripts: `scripts/` (cloud workspace: `extract_walls.py`, `apply_markups.py`, `ortho_clean.py`; inside Rhino: `rhino_*.py`) and `../../lib/` (`rhino_layers.py`, `rhino_capture.py`). Rhino scripts run from the PC copy of this library with `exec(compile(open(P).read(), P, "exec"), {"__rhino_doc__": __rhino_doc__, "ARGS": {...}})` and end with a `RESULT {...}` line.

## The drawing standard (what "done" means)

- **One closed polyline per continuous wall mass.** Rooms are the gaps between masses; no open curves, no tiny segments.
- **Wall face = the centreline of the plan's black outline.** The grey/poché fill sits ~1 px inside it; grow the mask so faces land on the line, not inside it.
- **Orthogonal by default.** Fake slightly-off lines to 0°/90°. Only a genuinely angled wall (e.g. a façade drifting ~1 ft over the building length) keeps its angle (`angled` in the config).
- **Door openings are cuts in one wall:** the faces on both sides of a door must be exactly collinear (`snap_tol`).
- **Simplify:** first pass drops edges under 2"; the clean-up pass drops anything under 1". Every curve closed.
- **Shafts drawn solid** (elevators, ducts); **exterior glass skipped** unless asked; stairs, furniture and fixtures are not walls.
- Curves the user drew are unnamed and are never edited unless a markup asks; our curves are named `wall` / `hole`.

## Procedure

1. **File the underlay.** Plans go to `_Assets/A_<project>/Underlays/` with a clear name (`<Venue> - <Floor>.jpg`). A PDF placed in Rhino becomes a temp JPG in `%AppData%\McNeel\Rhinoceros\9.0\UI\Temp\` — copy it into Underlays and relink the picture's material texture, or the model breaks when Rhino clears its temp folder.
2. **Layers and views** (`lib/rhino_layers.py`): per floor `<FLOOR>::UNDERLAYS::JPG` (grey), `<FLOOR>::WALLS` (blue), `<FLOOR>::WALLS::MARKUP` (magenta, a sublayer of WALLS), and later `<FLOOR>::WALLS 3D`. Pictures at 50 % transparency, locked. A named view `<FLOOR> PLAN` per floor: top view zoomed to that floor's picture frame. Several floors of one building sit side by side at z = 0, aligned on a wall common to all floors.
3. **Scale.** Find the scale before drawing: printed dimension strings, a known element (a 3'-0" door leaf, a 20'-0" structural bay), or a scale bar. Measure in pixels, compare to the picture's model size, and scale the picture (and anything already drawn on it) about the origin. State the evidence and the residual. A plan with no evidence: say so and ask.
   - CAD sheet at 1/8" = 1'-0" in an inches model → scale 96; 3/16" = 1'-0" → 64 (assuming it came in at paper size; check one known dimension).
   - Heavy DXFs (100k+ curves): never transform object-by-object through `run_python` — it froze Rhino. Ask the user to re-import with the right units, or use one `Transform` command.
4. **Register.** From the picture frame: `X0 = frame.min.x`, `Y0 = frame.max.y`, `sx = frame width / image px width`, `sy = frame height / image px height`. Pull the image itself into the cloud workspace (`device_stage_files`) — the same file the frame shows.
5. **Study the plan before extracting.** Look at crops of each region; sample the grey levels of wall fill, floor fill and shaded shafts; note what is a wall, what is glass, furniture, text, grid lines. Choose `mode`: `gray` (one flat fill level, e.g. 169), `fill` (dark poché), `lines` (heavy outlines, rooms unfilled). Set `roi`/`rois` and `exclude` (stairs, title block, furniture zones).
6. **Extract** (`python3 scripts/extract_walls.py cfg.json`). Look at the preview at 2× and iterate the config until walls, shafts and door cuts read right. Typical fixes: grid lines (`grid_x`), letters and fixtures surviving (`text_max_dim`, `symbol_filter` — filter before closing, or letters fuse into blocks), shafts left as rings (`shaft_by_shade`, `shaft_max_px`), protected user walls (`keep`).
7. **Add to Rhino** (`scripts/rhino_add_polylines.py`, `replace: "generated"` on a re-run). It validates, adds, reads back, and only then deletes our previous pass; the user's unnamed curves always stay.
8. **Check** (`lib/rhino_capture.py` with the floor's named view, `scale` 5). Crop the capture around cores and door openings and look at it before reporting.
9. **Markups.** The user draws roughly on `<FLOOR>::WALLS::MARKUP` and says "markups ready". Read both layers (`scripts/rhino_read_polylines.py`), run `scripts/apply_markups.py`, then `rhino_add_polylines.py` with `polys = add`, `replace = replace_ids`. Report every `NO MATCH` and rejected edit. Then do a validation pass: every curve closed, nothing under 1", no duplicate vertices.
10. **Extrude** (`scripts/rhino_extrude_walls.py`) to `<FLOOR>::WALLS 3D` once walls are approved; ask for the floor-to-ceiling height and say what you assumed.

## Report

Per floor: scale evidence and residual, polylines added/removed/kept (user-drawn), what was deliberately skipped (glass, stairs), the check image path, and a numbered list of places that need the user's markups (thin partitions, ambiguous lines). Record the venue's numbers (scale, frame registration, heights) in the project section of `_Agents/AGENTS.md` on the PC — never in this public library.

## Lessons

- An auto outline sat inside the wall face until the mask was grown 3 px; anti-alias halos needed a 5×5 open before growing.
- A face-snap moved both faces of a thin wall onto one markup line and collapsed it → one face per line per polygon, nearest only.
- Walls vanished when old curves were deleted before new ones existed and attributes were reused → `rhino_add_polylines.py` (add first, verify, fresh attributes, counts).
- Curve boolean union fails on coincident edges; build merged outlines from the mask instead.
- A rough loop the user draws is a fill request; an X or a deleted wall is a deletion — never restore it.
