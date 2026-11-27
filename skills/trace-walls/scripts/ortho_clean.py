"""Orthogonal polygon clean-up shared by the trace-walls scripts.

Edges are ('h', y, length) or ('v', x, length). A polygon goes points -> edges -> merged edges -> points.
  to_edges(pts)       rectilinear points -> edges (None if any edge is diagonal)
  merge_adj(edges)    merge consecutive edges of the same direction (length-weighted position)
  rebuild(edges)      edges -> corner points (and refreshes edge lengths)
  rectify(pts)        force a rough polygon to horizontal/vertical edges
  clean(pts, thr)     rectify, then remove edges shorter than thr (model units), merging neighbours
"""
import json, math

def to_edges(pts):
    n=len(pts); ed=[]
    for i in range(n):
        a,b=pts[i],pts[(i+1)%n]
        if abs(a[0]-b[0])<1e-6: ed.append(['v',a[0],abs(b[1]-a[1])])
        elif abs(a[1]-b[1])<1e-6: ed.append(['h',a[1],abs(b[0]-a[0])])
        else: return None
    return ed
def merge_adj(ed):
    out=[]
    for e in ed:
        if out and out[-1][0]==e[0]:
            w1,w2=out[-1][2],e[2]; out[-1]=[e[0],((out[-1][1]*w1+e[1]*w2)/(w1+w2)) if (w1+w2)>1e-9 else (out[-1][1]+e[1])/2,w1+w2]
        else: out.append(list(e))
    while len(out)>1 and out[0][0]==out[-1][0]:
        w1,w2=out[0][2],out[-1][2]; out[0]=[out[0][0],((out[0][1]*w1+out[-1][1]*w2)/(w1+w2)) if (w1+w2)>1e-9 else (out[0][1]+out[-1][1])/2,w1+w2]; out.pop()
    return out
def rebuild(ed):
    pts=[]
    for i in range(len(ed)):
        e1,e2=ed[i-1],ed[i]
        x=e1[1] if e1[0]=='v' else e2[1]; y=e1[1] if e1[0]=='h' else e2[1]
        pts.append((x,y))
    # recompute lengths
    n=len(pts)
    for i in range(n):
        a,b=pts[i],pts[(i+1)%n]; ed[i][2]=abs(a[0]-b[0])+abs(a[1]-b[1])
    return pts
def rectify(pts):
    p=[list(q) for q in pts]; n=len(p)
    for i in range(n-1):
        a,b=p[i],p[i+1]
        if abs(b[0]-a[0])<abs(b[1]-a[1]): b[0]=a[0]
        else: b[1]=a[1]
    a,b=p[-1],p[0]
    if abs(b[0]-a[0])>1e-6 and abs(b[1]-a[1])>1e-6:
        p.append([a[0],b[1]] if abs(b[0]-a[0])>=abs(b[1]-a[1]) else [b[0],a[1]])
    return [tuple(q) for q in p]
def clean(pts,thr=1.6):
    pts=rectify(pts)
    ed=to_edges(pts)
    if ed is None: return pts
    ed=merge_adj(ed); rebuild(ed)
    while len(ed)>4:
        i=min(range(len(ed)),key=lambda k:ed[k][2])
        if ed[i][2]>=thr: break
        del ed[i]; ed=merge_adj(ed); rebuild(ed)
    return [(round(x,2),round(y,2)) for x,y in rebuild(ed)]
