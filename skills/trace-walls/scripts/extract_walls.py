"""Extract closed, orthogonal wall polygons from a raster floor plan.

usage:  python3 extract_walls.py CONFIG.json

Runs in the cloud workspace (needs numpy + opencv-python), not inside Rhino.
Output: OUT.json = [[is_hole, [[x, y], ...]], ...] in MODEL units, ready for rhino_add_polylines.py,
plus PREVIEW.png (red = walls, green = holes, blue = protected user geometry) and PREVIEW_mask.png.

CONFIG keys (pixel coordinates are in the plan image; model = Rhino units):
  img            path to the plan image (the same file the Rhino picture frame shows)
  X0, Y0         model coords of the image's top-left pixel (frame min x, frame max y)
  sx, sy         model units per pixel (frame width / image width, frame height / image height)
  mode           "gray"  - walls are one flat grey fill (e.g. 169):   gray_level, gray_tol, grow_px
                 "fill"  - walls are dark fills / poché:              thr (pixels darker than thr)
                 "lines" - walls are heavy outlines, rooms unfilled:  thr, enclose_thr, text_max_dim,
                                                                      symbol_filter, shaft_by_shade
  roi            [x0, y0, x1, y1] main region; "rois": several regions (replaces roi for the mask)
  exclude        [[x0, y0, x1, y1], ...] regions to ignore (stairs, furniture, title block)
  keep           JSON of polygons to protect (user-drawn walls) - same format as OUT.json
  grid_x         x pixel positions of structural grid lines to erase (fill mode), grid_w, grid_min_run
  shaft_max_px, shaft_min_px, shaft_min_dim, shaft_max_aspect, shade
                 fill enclosed shaft-like holes solid (elevators, ducts) - the studio draws shafts solid
  min_edge       drop edges shorter than this (model units; 2.0 = 2", later passes use 1.0)
  snap_tol       snap near-collinear faces across polygons to one line (model units)
  min_dim        drop polygons thinner than this in both directions (model units)
  angled         [{"x_near": X, "m": M, "b": B}]  vertical faces within 20 units of the easternmost
                 face near X follow x = m*y + b (a genuinely angled wall); everything else stays orthogonal
  out, preview   output paths;  pv_scale  preview zoom
"""
import cv2, numpy as np, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortho_clean import to_edges, merge_adj, rebuild, clean

cfg = json.load(open(sys.argv[1]))
im = cv2.imread(cfg['img'], 0)
if im is None: sys.exit("cannot read image: %s" % cfg['img'])
H, W = im.shape
X0, Y0, sx, sy = cfg['X0'], cfg['Y0'], cfg['sx'], cfg.get('sy', cfg['sx'])
def px2m(x, y): return (X0 + x*sx, Y0 - y*sy)
def m2px(x, y): return ((x-X0)/sx, (Y0-y)/sy)
k3 = np.ones((3, 3), np.uint8)

roi = np.zeros_like(im)
for x0, y0, x1, y1 in cfg.get('rois', [cfg.get('roi', [0, 0, W, H])]): roi[y0:y1, x0:x1] = 255
for x0, y0, x1, y1 in cfg.get('exclude', []): roi[y0:y1, x0:x1] = 0
mode = cfg.get('mode', 'fill')

# ---------------------------------------------------------------- base mask
if mode == 'gray':
    lvl, tol = cfg.get('gray_level', 169), cfg.get('gray_tol', 6)
    mask = (np.abs(im.astype(int) - lvl) <= tol).astype(np.uint8)*255
else:
    mask = (im < cfg.get('thr', 150 if mode == 'fill' else 110)).astype(np.uint8)*255
mask = cv2.bitwise_and(mask, roi)

for gx in cfg.get('grid_x', []):                     # erase long vertical structural grid lines
    gw = cfg.get('grid_w', 7)
    for cx in range(max(0, gx-gw), min(W, gx+gw+1)):
        col = mask[:, cx]; on = False; start = 0
        for yy in range(H+1):
            v = col[yy] if yy < H else 0
            if v and not on: on = True; start = yy
            elif not v and on:
                on = False
                if yy-start > cfg.get('grid_min_run', 90): mask[start:yy, cx] = 0

mask0 = cv2.bitwise_and((im < cfg.get('enclose_thr', cfg.get('thr', 150))).astype(np.uint8)*255, roi)
mask0 = cv2.morphologyEx(mask0, cv2.MORPH_CLOSE, k3)     # looser, un-opened: thin lines still enclose shafts

def blob_filter(m):
    n, lab, st, _ = cv2.connectedComponentsWithStats(m, 8)
    for i in range(1, n):
        w, h, a = st[i, cv2.CC_STAT_WIDTH], st[i, cv2.CC_STAT_HEIGHT], st[i, cv2.CC_STAT_AREA]; fr = a/float(w*h)
        if a < cfg.get('min_blob_px', 40) or max(w, h) < cfg.get('min_blob_dim', 6): m[lab == i] = 0
        elif max(w, h) <= cfg.get('text_max_dim', 0): m[lab == i] = 0                          # letters, dots
        elif cfg.get('symbol_filter') and max(w, h) <= 40 and fr < 0.5: m[lab == i] = 0       # fixtures, symbols
        elif cfg.get('symbol_filter') and h <= 16 and w <= 200 and fr < 0.6: m[lab == i] = 0  # words
    return m

if mode == 'gray':
    # anti-aliased halos: close, open 5x5, then grow so the polygon reaches the black outline's centreline
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k3)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    g = cfg.get('grow_px', 7)
    if g: mask = cv2.dilate(mask, np.ones((g, g), np.uint8))
elif mode == 'fill':
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, k3)
else:
    mask = blob_filter(mask)            # before closing, while letters are still separate
mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k3)

# ---------------------------------------------------------------- shafts drawn solid
if cfg.get('shaft_max_px'):
    inv = cv2.bitwise_and(cv2.bitwise_not(mask0), roi)
    n, lab, st, _ = cv2.connectedComponentsWithStats(inv, 4)
    rx0, ry0, rx1, ry1 = cfg.get('roi', [0, 0, W, H]); filled = 0
    for i in range(1, n):
        x, y, w, h, a = st[i]
        if a < cfg.get('shaft_min_px', 400) or a > cfg['shaft_max_px']: continue
        if x <= rx0+1 or y <= ry0+1 or x+w >= rx1-1 or y+h >= ry1-1: continue
        if min(w, h) < cfg.get('shaft_min_dim', 18) or max(w, h) > cfg.get('shaft_max_aspect', 2.0)*min(w, h): continue
        lo, hi = cfg.get('shade', [150, 256])
        if lo <= im[lab == i].mean() <= hi: mask[lab == i] = 255; filled += 1
    print('shaft-like holes filled:', filled)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, k3)
mask = blob_filter(mask)

def fill_shaft(x, y, w, h, seed, grow=12):
    X0_, Y0_ = max(0, x-grow), max(0, y-grow); X1_, Y1_ = min(W, x+w+grow), min(H, y+h+grow)
    win = cv2.bitwise_not(mask0)[Y0_:Y1_, X0_:X1_].copy()
    ff = np.zeros((win.shape[0]+2, win.shape[1]+2), np.uint8)
    if win[seed[1]-Y0_, seed[0]-X0_] == 0: return
    cv2.floodFill(win, ff, (seed[0]-X0_, seed[1]-Y0_), 128, flags=4)
    reg = cv2.dilate((win == 128).astype(np.uint8)*255, np.ones((5, 5), np.uint8))
    mask[Y0_:Y1_, X0_:X1_] = cv2.bitwise_or(mask[Y0_:Y1_, X0_:X1_], reg)

if cfg.get('shaft_by_shade'):        # shaded shafts (line plans): flood each to its walls
    lo, hi = cfg['shaft_by_shade']['shade']; dmin, dmax = cfg['shaft_by_shade']['dims']
    sh = cv2.bitwise_and(((im >= lo) & (im <= hi)).astype(np.uint8)*255, roi)
    n2, lab2, st2, _ = cv2.connectedComponentsWithStats(sh, 4); filled = 0
    for i in range(1, n2):
        x, y, w, h, a = st2[i]
        if dmin <= w <= dmax and dmin <= h <= dmax and max(w, h) <= 2*min(w, h) and a >= 0.35*w*h:
            py, px_ = np.argwhere(lab2 == i)[0]; fill_shaft(x, y, w, h, (int(px_), int(py))); filled += 1
    inv = cv2.bitwise_and(cv2.bitwise_not(mask0), roi)
    n3, lab3, st3, _ = cv2.connectedComponentsWithStats(inv, 4)
    for i in range(1, n3):
        x, y, w, h, a = st3[i]
        if dmin <= w <= dmax and dmin <= h <= dmax and max(w, h) <= 2*min(w, h) and a >= 0.35*w*h:
            if mask[y:y+h, x:x+w].mean() > 200: continue
            if lo-10 <= im[lab3 == i].mean() <= hi+16:
                py, px_ = np.argwhere(lab3 == i)[0]; fill_shaft(x, y, w, h, (int(px_), int(py))); filled += 1
    print('shafts filled:', filled)

# ---------------------------------------------------------------- protect the user's own walls
if cfg.get('keep'):
    drawn = np.zeros_like(mask)
    for hole, pts in json.load(open(cfg['keep'])):
        cv2.fillPoly(drawn, [np.array([m2px(x, y) for x, y in pts], np.int32).reshape(-1, 1, 2)], 255)
    drawn = cv2.dilate(drawn, np.ones((cfg.get('keep_grow_px', 5),)*2, np.uint8))
    mask = cv2.morphologyEx(cv2.bitwise_and(mask, cv2.bitwise_not(drawn)), cv2.MORPH_OPEN, k3)

inv = cv2.bitwise_not(mask); n, lab, st, _ = cv2.connectedComponentsWithStats(inv, 4)
for i in range(1, n):                                    # text remnants inside solid masses
    if st[i, cv2.CC_STAT_AREA] < cfg.get('tiny_hole_px', 350): mask[lab == i] = 255
cv2.imwrite(cfg['preview'].replace('.png', '_mask.png'), mask)

# ---------------------------------------------------------------- contours -> orthogonal polygons
cnts, hier = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
def ortho(poly):
    ed = []
    for i in range(len(poly)):
        a, b = poly[i], poly[(i+1) % len(poly)]; L = math.hypot(b[0]-a[0], b[1]-a[1])
        if L < 1e-6: continue
        ang = abs(math.degrees(math.atan2(b[1]-a[1], b[0]-a[0]))) % 180
        ed.append(['h', (a[1]+b[1])/2, L] if (ang < 45 or ang > 135) else ['v', (a[0]+b[0])/2, L])
    ed = merge_adj(ed)
    return rebuild(ed) if len(ed) >= 4 else None
MIN_EDGE, MIN_DIM = cfg.get('min_edge', 2.0), cfg.get('min_dim', 3.0)
def thin(pts):
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return min(max(xs)-min(xs), max(ys)-min(ys)) < MIN_DIM
polys = []
for i, c in enumerate(cnts):
    if cv2.contourArea(c) < cfg.get('min_area_px', 20): continue
    o = ortho(cv2.approxPolyDP(c, cfg.get('eps', 1.5), True).reshape(-1, 2).astype(float))
    if o is None: continue
    pts = clean([tuple(round(v, 2) for v in px2m(x, y)) for x, y in o], MIN_EDGE)
    if not thin(pts): polys.append({'hole': bool(hier[0][i][3] != -1), 'pts': pts})

# ---------------------------------------------------------------- snap near-collinear faces (door cuts line up)
TOL = cfg.get('snap_tol', 2.0); vals = {'h': [], 'v': []}; E = []
for p in polys:
    ed = to_edges(p['pts']); E.append(ed)
    for e in (ed or []): vals[e[0]].append((e[1], e[2]))
def clusters(items):
    if not items: return {}
    items = sorted(items); groups = [[items[0]]]
    for v in items[1:]:
        if v[0]-groups[-1][-1][0] <= TOL: groups[-1].append(v)
        else: groups.append([v])
    m = {}
    for g in groups:
        mean = sum(v*w for v, w in g)/sum(w for _, w in g)
        for v, _ in g: m[v] = round(mean, 2)
    return m
mh, mv = clusters(vals['h']), clusters(vals['v'])
res = []
for p, ed in zip(polys, E):
    if ed is None: res.append([p['hole'], p['pts']]); continue
    for e in ed: e[1] = (mh if e[0] == 'h' else mv)[e[1]]
    ed = merge_adj(ed)
    if len(ed) < 4: continue
    pts = clean([(round(x, 2), round(y, 2)) for x, y in rebuild(ed)], MIN_EDGE)
    if thin(pts): continue
    for A in cfg.get('angled', []):                       # one genuinely angled wall
        q = [list(v) for v in pts]; xs = [v[0] for v in q]
        if abs(max(xs) - A['x_near']) < 40:
            eastx = max(xs)
            for k in range(len(q)):
                a, c2 = q[k], q[(k+1) % len(q)]
                if abs(a[0]-c2[0]) < 1e-6 and a[0] > eastx-20:
                    ym = (a[1]+c2[1])/2
                    for v in (a, c2):
                        base = (A['m']*ym + A['b']) if abs(v[0]-eastx) < 1e-6 else v[0]
                        v[0] = round(base + A['m']*(v[1]-ym), 2)
            pts = [tuple(v) for v in q]
    res.append([p['hole'], [list(v) for v in pts]])

# ---------------------------------------------------------------- validate + write
bad = [i for i, (h, pts) in enumerate(res) if len({tuple(v) for v in pts}) < len(pts)]   # a vertex used twice = pinch point
json.dump(res, open(cfg['out'], 'w'))
rgb = cv2.cvtColor(im, cv2.COLOR_GRAY2BGR)
for hole, pts in res:
    cv2.polylines(rgb, [np.array([m2px(x, y) for x, y in pts], np.int32).reshape(-1, 1, 2)], True, (0, 200, 0) if hole else (0, 0, 255), 1)
if cfg.get('keep'):
    for hole, pts in json.load(open(cfg['keep'])):
        cv2.polylines(rgb, [np.array([m2px(x, y) for x, y in pts], np.int32).reshape(-1, 1, 2)], True, (255, 0, 0), 1)
x0, y0, x1, y1 = cfg.get('roi', [0, 0, W, H]); s = cfg.get('pv_scale', 2)
cv2.imwrite(cfg['preview'], cv2.resize(rgb[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST))
print('polys', len(res), '| holes', sum(r[0] for r in res), '| vertices', sum(len(r[1]) for r in res), '| self-touching (check in preview):', bad)
