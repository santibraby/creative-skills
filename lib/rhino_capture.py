"""Capture a Rhino view to PNG and put the user's view back exactly as it was.

ARGS:
  out        absolute Windows path of the PNG to write (folder is created)
  view       named view to restore first (optional; default: the active view as it is)
  page       layout name to capture instead of a model view (optional)
  mode       display mode for the capture, e.g. "Rendered", "Shaded", "Technical" (optional; default: keep)
  scale      pixel multiplier of the viewport size (default 2; use 5 to inspect linework)
  frame      [xmin, ymin, xmax, ymax] model rectangle to zoom to in a top view (optional)
  settle     redraw passes before capturing, so new bitmaps load (default 8; textures show white otherwise)
  hide_layers / only_objects  not supported on purpose - capture what the user sees

Lessons: a capture fired right after a material's bitmap changed comes out white or black - settle first.
A named view saved in "Monochrome" or a wireframe mode shows no textures; pass mode="Rendered" to check materials.
"""
import Rhino, System, time, json
doc = __rhino_doc__
A = ARGS
out = A["out"]
System.IO.Directory.CreateDirectory(System.IO.Path.GetDirectoryName(out))

if A.get("page"):
    pages = [p for p in doc.Views.GetPageViews() if p.PageName == A["page"]]
    if not pages: raise Exception("no layout named %r" % A["page"])
    v = pages[0]
else:
    v = doc.Views.ActiveView
vp = v.ActiveViewport
saved_info = Rhino.DocObjects.ViewportInfo(vp)
saved_mode = vp.DisplayMode
saved_sel = [o.Id for o in doc.Objects.GetSelectedObjects(False, False)]
doc.Objects.UnselectAll()
try:
    if A.get("view"):
        k = doc.NamedViews.FindByName(A["view"])
        if k < 0: raise Exception("no named view %r; have %s" % (A["view"], [n.Name for n in doc.NamedViews]))
        doc.NamedViews.Restore(k, v, False)
    if A.get("frame"):
        x0, y0, x1, y1 = A["frame"]
        vp.SetProjection(Rhino.Display.DefinedViewportProjection.Top, None, True)
        vp.ZoomBoundingBox(Rhino.Geometry.BoundingBox(x0, y0, 0, x1, y1, 0))
    if A.get("mode"):
        dm = Rhino.Display.DisplayModeDescription.FindByName(A["mode"])
        if dm is None: raise Exception("no display mode %r" % A["mode"])
        vp.DisplayMode = dm
    for i in range(int(A.get("settle", 8))):
        v.Redraw(); Rhino.RhinoApp.Wait(); time.sleep(0.25)
    sz = v.ClientRectangle; S = float(A.get("scale", 2))
    vc = Rhino.Display.ViewCapture()
    vc.Width = int(sz.Width*S); vc.Height = int(sz.Height*S)
    vc.ScaleScreenItems = False; vc.DrawAxes = False; vc.DrawGrid = False; vc.DrawGridAxes = False
    bmp = vc.CaptureToBitmap(v)
    if bmp is None: raise Exception("capture returned nothing")
    bmp.Save(out, System.Drawing.Imaging.ImageFormat.Png)
    w, h = bmp.Width, bmp.Height
    # blank check: sample a grid of pixels; one flat colour means the capture failed
    cols = set()
    for gx in range(1, 10):
        for gy in range(1, 10):
            c = bmp.GetPixel(int(w*gx/10.0), int(h*gy/10.0)); cols.add((c.R//8, c.G//8, c.B//8))
    blank = len(cols) <= 1
finally:
    if not A.get("page"):
        vp.SetViewProjection(saved_info, True)
    vp.DisplayMode = saved_mode
    for g in saved_sel: doc.Objects.Select(g)
    v.Redraw()
print("RESULT " + json.dumps({"out": out, "width": w, "height": h, "blank": blank}))
