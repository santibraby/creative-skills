"""Create or update linetypes and the layers that use them (drafting diagrams: wall types, zones, routes).

ARGS:
  parent   layer path the type layers live under, e.g. "DRAFTING::DRAPE DIAGRAM"
  weight   print weight in mm for every layer (default 1.4 - thick diagram lines)
  cap      "Flat" (default; crisp dashes at heavy weights), "Round" or "Square"
  types    [{"name": "WALL TYPE A", "pattern_in": [0.1875, -0.0625], "color": [220, 30, 40]}, ...]
           pattern_in is in PAPER INCHES: positive = dash, negative = gap, alternating, starting with a dash.
           color is used for both display and print colour. Optional "print_color", "weight".
  scale    optional multiplier applied to every pattern ("make them 0.5x") - default 1

Lesson: Rhino stores paper-space (non-model-distance) linetype segments in MILLIMETRES. Typing inches made
dashes 25.4x too small (they looked solid on the sheet). This script converts paper inches -> mm.
"""
import Rhino, System, json
from System.Drawing import Color
doc = __rhino_doc__
A = ARGS; MM = 25.4; k = float(A.get("scale", 1.0))
cap = System.Enum.Parse(Rhino.DocObjects.LineCapStyle, A.get("cap", "Flat"))
pi = doc.Layers.FindByFullPath(A["parent"], -1)
if pi < 0: raise Exception("parent layer %r not found - create it first (lib/rhino_layers.py)" % A["parent"])
pid = doc.Layers[pi].Id
out = []
for T in A["types"]:
    segs = T["pattern_in"]
    if not segs or segs[0] <= 0 or any(v == 0 for v in segs): raise Exception("%s: pattern must start with a dash, no zero lengths" % T["name"])
    lt = Rhino.DocObjects.Linetype(); lt.Name = T["name"]
    for v in segs: lt.AppendSegment(abs(v)*MM*k, v > 0)
    lt.LineCapStyle = cap
    i = doc.Linetypes.Find(T["name"])
    if i >= 0: doc.Linetypes.Modify(lt, i, True)
    else: i = doc.Linetypes.Add(lt)
    path = A["parent"] + "::" + T["name"]; li = doc.Layers.FindByFullPath(path, -1)
    if li < 0:
        L = Rhino.DocObjects.Layer(); L.Name = T["name"]; L.ParentLayerId = pid; li = doc.Layers.Add(L)
    L = doc.Layers[li]
    if "color" in T: L.Color = Color.FromArgb(*T["color"]); L.PlotColor = Color.FromArgb(*T.get("print_color", T["color"]))
    L.PlotWeight = float(T.get("weight", A.get("weight", 1.4))); L.LinetypeIndex = i
    l2 = doc.Linetypes[i]
    out.append({"layer": path, "linetype": l2.Name, "cap": str(l2.LineCapStyle), "weight_mm": doc.Layers[li].PlotWeight,
                "pattern_mm": [round(l2.GetSegment(s)[0] * (1 if l2.GetSegment(s)[1] else -1), 2) for s in range(l2.SegmentCount)]})
doc.Views.Redraw()
print("RESULT " + json.dumps(out))
