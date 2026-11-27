"""Apply the user's rough markups to the wall polygons (cloud workspace; pure Python, no Rhino).

usage:  python3 apply_markups.py LAYERS.json WALLS_LAYER MARKUP_LAYER OUT.json [--min-edge 1.0]

LAYERS.json is rhino_read_polylines.py output containing both layers.

Markup convention (the user draws roughly on <FLOOR>::WALLS::MARKUP):
  open line    "the face goes here": the nearest parallel wall face (within NEAR) moves onto it.
               One line moves ONE face per polygon (the nearest), so a thin wall never collapses.
               A line whose two ends land on the same edge, with a detour between, is a notch/bump:
               the detour is inserted into that edge.
  closed loop  "fill this": becomes a new wall polygon (rectified).
  X / deleted  the user deletes walls themselves; a deletion is intentional, never restore it.

Every polygon is then simplified (edges < min-edge merged away, collinear points and spikes removed)
and validated; an edit that degenerates a polygon is rejected and the original kept.

OUT.json: {"add": [[is_hole, pts], ...], "replace_ids": [...], "report": [...]}
-> rhino_add_polylines.py with polys=add, replace=replace_ids (adds first, verifies, then deletes).
"""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ortho_clean import clean as ortho_clean
NEAR, COVER = 10.0, 0.5            # model units: max face move; min overlap fraction
args = sys.argv[1:]
MIN_EDGE = float(args[args.index('--min-edge')+1]) if '--min-edge' in args else 1.0
data = json.load(open(args[0])); WL, ML, OUT = args[1], args[2], args[3]
walls, marks = data[WL] or [], data[ML] or []

def kind(a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    if abs(dx) < 1e-9 and abs(dy) < 1e-9: return None
    ang = abs(math.degrees(math.atan2(dy, dx))) % 180
    return 'h' if (ang < 12 or ang > 168) else ('v' if abs(ang-90) < 12 else 'd')
def overlap(a0, a1, b0, b1): return max(0.0, min(max(a0, a1), max(b0, b1)) - max(min(a0, a1), min(b0, b1)))
def proj(a, b, k, t):
    if k == 'v': return a[0]+(b[0]-a[0])*((t-a[1])/(b[1]-a[1]) if abs(b[1]-a[1]) > 1e-9 else 0)
    return a[1]+(b[1]-a[1])*((t-a[0])/(b[0]-a[0]) if abs(b[0]-a[0]) > 1e-9 else 0)
def core(pts):
    p = [list(q) for q in pts]
    return p[:-1] if len(p) > 1 and abs(p[0][0]-p[-1][0]) < 1e-6 and abs(p[0][1]-p[-1][1]) < 1e-6 else p
def area(c): return abs(sum(c[i][0]*c[(i+1) % len(c)][1]-c[(i+1) % len(c)][0]*c[i][1] for i in range(len(c))))/2

def simplify(c, thr):
    c = [list(p) for p in c]
    def dedupe(c):
        out = []
        for p in c:
            if not out or math.hypot(p[0]-out[-1][0], p[1]-out[-1][1]) > 1e-6: out.append(p)
        while len(out) > 1 and math.hypot(out[0][0]-out[-1][0], out[0][1]-out[-1][1]) <= 1e-6: out.pop()
        return out
    changed = True
    while changed and len(c) > 3:
        c = dedupe(c); changed = False; n = len(c)
        for i in range(n):
            a, b, d = c[i-1], c[i], c[(i+1) % n]
            if abs((b[0]-a[0])*(d[1]-a[1])-(b[1]-a[1])*(d[0]-a[0])) < 1e-6: del c[i]; changed = True; break
        if changed: continue
        L = [math.hypot(c[(i+1) % n][0]-c[i][0], c[(i+1) % n][1]-c[i][1]) for i in range(n)]
        i = min(range(n), key=lambda k: L[k])
        if L[i] < thr and n > 4:
            p, q = c[i], c[(i+1) % n]; pp, qq = c[i-1], c[(i+2) % n]; k = kind(p, q)
            w1 = math.hypot(p[0]-pp[0], p[1]-pp[1]); w2 = math.hypot(q[0]-qq[0], q[1]-qq[1])
            if k == 'v':
                y = (p[1]*w1+q[1]*w2)/(w1+w2) if w1+w2 > 0 else p[1]; pp[1] = y; qq[1] = y
            elif k == 'h':
                x = (p[0]*w1+q[0]*w2)/(w1+w2) if w1+w2 > 0 else p[0]; pp[0] = x; qq[0] = x
            else:
                c[i] = [(p[0]+q[0])/2, (p[1]+q[1])/2]; del c[(i+1) % n]; changed = True; continue
            del c[max(i, (i+1) % n)]; del c[min(i, (i+1) % n)]; changed = True
    return [[round(p[0], 2), round(p[1], 2)] for p in c]

report = []
polys = []
for w in walls:
    if w['pts'] is None: report.append(('not a polyline - left alone', w['id'][:8], w['type'])); continue
    polys.append({'w': w, 'core': core(w['pts']), 'touched': not w['closed']})
def on_edge(pt, p, q, tol=1.0):
    dx, dy = q[0]-p[0], q[1]-p[1]; L2 = dx*dx+dy*dy
    if L2 < 1e-9: return False
    t = ((pt[0]-p[0])*dx+(pt[1]-p[1])*dy)/L2
    return -0.02 <= t <= 1.02 and math.hypot(pt[0]-(p[0]+t*dx), pt[1]-(p[1]+t*dy)) <= tol
def straighten(pts):
    # rough hand-drawn polyline -> exact horizontal/vertical runs (ends stay where they were drawn)
    q = [list(p) for p in pts]
    for i in range(len(q)-1):
        a, b = q[i], q[i+1]; k = kind(a, b)
        if k == 'h':
            y = (a[1]+b[1])/2; a[1] = y; b[1] = y
        elif k == 'v':
            x = (a[0]+b[0])/2; a[0] = x; b[0] = x
    return q
segs, loops, notches = [], [], []
for m in marks:
    if m['pts'] is None: continue
    if m['closed']: loops.append(m['pts']); continue
    pts = m['pts']
    hit = None
    if len(pts) >= 3:
        for P in polys:
            c = P['core']
            for i in range(len(c)):
                if on_edge(pts[0], c[i], c[(i+1) % len(c)]) and on_edge(pts[-1], c[i], c[(i+1) % len(c)]): hit = P; break
            if hit: break
    if hit: notches.append(pts); continue          # handled below, never used to move faces
    pts = straighten(pts)
    for i in range(len(pts)-1):
        a, b = pts[i], pts[i+1]; k = kind(a, b); L = math.hypot(b[0]-a[0], b[1]-a[1])
        if k in ('h', 'v') and L >= 2.5: segs.append([a, b, k, L, 0])

def dist(s, p, q, k):
    a, b = s[0], s[1]
    if k == 'v': return max(abs(p[0]-proj(a, b, k, p[1])), abs(q[0]-proj(a, b, k, q[1])))
    return max(abs(p[1]-proj(a, b, k, p[0])), abs(q[1]-proj(a, b, k, q[0])))
plan = []
for pi, P in enumerate(polys):
    c = P['core']; n = len(c)
    for i in range(n):
        p, q = c[i], c[(i+1) % n]; ek = kind(p, q); best = None
        for s in segs:
            if s[2] != ek: continue
            d = dist(s, p, q, ek)
            ov = overlap(s[0][1], s[1][1], p[1], q[1]) if ek == 'v' else overlap(s[0][0], s[1][0], p[0], q[0])
            el = abs(q[1]-p[1]) if ek == 'v' else abs(q[0]-p[0])
            if d <= NEAR and el > 0 and ov > 0 and (ov >= COVER*el or ov >= COVER*s[3]) and (best is None or d < best[0]): best = (d, s)
        if best: plan.append((pi, i, ek, best[1], best[0]))
nearest = {}
for pi, i, k, s, d in plan: nearest[(id(s), pi)] = min(nearest.get((id(s), pi), 1e9), d)
for pi, i, k, s, d in plan:                         # one face per line per polygon
    if d > nearest[(id(s), pi)] + 0.5: continue
    c = polys[pi]['core']; p, q = c[i], c[(i+1) % len(c)]; a, b = s[0], s[1]
    if k == 'v': p[0] = round(proj(a, b, k, p[1]), 2); q[0] = round(proj(a, b, k, q[1]), 2)
    else:        p[1] = round(proj(a, b, k, p[0]), 2); q[1] = round(proj(a, b, k, q[0]), 2)
    s[4] += 1; polys[pi]['touched'] = True

for pts in notches:                                 # notches and bumps
    A_, B_ = pts[0], pts[-1]; done = False
    for P in polys:
        c = P['core']
        for i in range(len(c)):
            p, q = c[i], c[(i+1) % len(c)]
            if on_edge(A_, p, q) and on_edge(B_, p, q):
                k = kind(p, q); det = straighten(pts if math.hypot(A_[0]-p[0], A_[1]-p[1]) <= math.hypot(B_[0]-p[0], B_[1]-p[1]) else pts[::-1])
                if k == 'h': det[0][1] = p[1]; det[-1][1] = p[1]     # ends sit exactly on the edge
                elif k == 'v': det[0][0] = p[0]; det[-1][0] = p[0]
                P['core'] = c[:i+1] + det + c[i+1:]; P['touched'] = True; done = True
                report.append(('notch/bump inserted', P['w']['id'][:8], len(det))); break
        if done: break
for s in segs:
    if not s[4]: report.append(('NO MATCH for marked face', s[0], s[1]))

add, replace = [], []
for lp in loops:
    c = simplify([list(p) for p in ortho_clean(core(lp), MIN_EDGE)], MIN_EDGE)
    if len(c) >= 3 and area(c) >= 4: add.append([False, c]); report.append(('loop filled as new wall', len(c)))
for P in polys:
    orig = core(P['w']['pts']); c = simplify(P['core'], MIN_EDGE)
    if len(c) < 3 or area(c) < 4 or len({tuple(p) for p in c}) < 3:
        report.append(('REJECTED edit, original kept', P['w']['id'][:8])); continue
    changed = P['touched'] or len(c) != len(orig) or any(abs(x[0]-y[0]) > 0.005 or abs(x[1]-y[1]) > 0.005 for x, y in zip(c, orig))
    if changed:
        add.append([P['w']['name'] == 'hole', c]); replace.append(P['w']['id'])
json.dump({'add': add, 'replace_ids': replace, 'report': report}, open(OUT, 'w'))
print('walls', len(polys), '| markups', len(marks), '| rewritten', len(replace), '| new from loops', len(add)-len(replace))
for r in report: print(' ', r)
