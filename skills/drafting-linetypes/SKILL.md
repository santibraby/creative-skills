---
name: drafting-linetypes
description: "Set up diagram layers in Rhino with distinct dash patterns, colours and heavy print weights that read clearly on the printed sheet - wall types, drape or partition types, zones, routes - and check them on the layout. Use when the user asks for linetypes, dash patterns, wall-type or diagram layers, or line colours/weights for a plan."
---

# drafting-linetypes

> Read [Forma Rosa host notes](../../docs/forma-rosa-host.md) first.

Script: `scripts/rhino_linetypes.py` (inside Rhino via `exec` with `ARGS`; prints `RESULT [...]`).

## Procedure

1. **Read the sheet first.** Find the layouts (`doc.Views.GetPageViews()`), page size and detail scale (`PageToModelRatio`; 0.0104 = 1/8" = 1'-0"), and the target layers' current linetype and print weight. Patterns are designed for the paper, not the model.
2. **Choose patterns that stay distinct at the weight.** At 1.4 mm (≈0.055"), a gap shorter than ~0.05" closes up and a dot shorter than the line is wide prints as a square. Default family (paper inches, the user's preferred scale):

   | Type | Pattern (dash +, gap −) | Reads as |
   |---|---|---|
   | A | 0.1875, −0.0625 | long dash |
   | B | 0.1875, −0.05, 0.03, −0.05 | dash–dot |
   | C | 0.05, −0.05 | short dash |
   | D | 0.1875, −0.05, 0.03, −0.05, 0.03, −0.05 | dash–dot–dot |
   | E | 0.1875, −0.05, 0.075, −0.05 | long–short dash |
   | F | 0.03, −0.05 | square dots |

   Colours (display = print): red 220,30,40 · blue 25,90,220 · green 20,150,70 · orange 240,130,0 · purple 140,50,190 · teal 0,165,175. Flat caps.
3. **Run** `rhino_linetypes.py` with `parent`, `weight`, `types` (and `scale` for "make them 0.5×" — scale the current patterns, don't re-invent them).
4. **Check on the sheet.** Add one temporary page-space line per type on the layout (`attr.Space = PageSpace`, `attr.ViewportId = page.MainViewport.Id`) next to existing lines, capture the layout (`lib/rhino_capture.py` with `page`), **delete the temporary lines**, and look at the capture before reporting.

## Lessons

- Paper-space linetype lengths are millimetres. 0.375 entered as inches printed as 0.375 mm — the walls looked solid. The script converts.
- When the user asks for "5×" after seeing a broken version, say what the corrected version already changed before multiplying again — a 5× on top of the 25.4× fix would have made 2" dashes.
- Round caps eat short gaps at heavy weights; use flat caps.
