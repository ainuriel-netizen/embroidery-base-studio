"""Explicit knot proposals; all distances are physical millimetres."""
import math
import numpy as np
from shapely.geometry import Point
from scipy.spatial import cKDTree

def safe_point(base, xy, radii, at, radius, gap=.7, reuse=False):
    at=np.asarray(at,float)
    if not base.covers(Point(*at)) or base.boundary.distance(Point(*at)) < radius+gap-1e-7:return False
    if len(xy):
        ds=np.linalg.norm(xy-at,axis=1); mask=ds>1e-7 if reuse else np.ones(len(ds),dtype=bool)
        if np.any(ds[mask]-radii[mask]-radius<gap-1e-7):return False
    return True

def proposals(result, max_mm=None):
    c=result['settings']; sx,sy=25.4/c['count_x'],25.4/c['count_y']; limit=min(sx,sy)/2 if max_mm is None else float(max_mm)
    if not math.isfinite(limit) or limit<0:raise ValueError('Некорректное расстояние')
    xy=result['xy']; radii=result['radii']; base=result['base']; tree=cKDTree(xy) if len(xy) else None
    occupied={target_key((o['x'],o['y'])) for o in result['knots'] if o['status']=='shared'}
    attachments={tuple(a) for a,_ in result['attachment_holes']}; out=[]
    for o in result['knots']:
        if o['status']=='shared':continue
        at=np.array([o['x']*sx,o['y']*sy]); candidates=[]
        for i in ([] if tree is None else tree.query_ball_point(at,limit+1e-8)):
            p=tuple(xy[i]); d=float(np.linalg.norm(xy[i]-at))
            if target_key((p[0]/sx,p[1]/sy)) in occupied or p in attachments or radii[i]<c['diameter']/2-1e-7 or not safe_point(base,xy,radii,p,radii[i],reuse=True):continue
            candidates.append(dict(at=[round(p[0]/sx,8),round(p[1]/sy,8)],action='reuse',distance_mm=d))
        candidates.sort(key=lambda v:(v['distance_mm'],v['at']))
        if safe_point(base,xy,radii,at,c['diameter']/2):candidates.insert(0,dict(at=[o['x'],o['y']],action='add',distance_mm=0.))
        out.append(dict(index=o['source_index'],original=[o['x'],o['y']],candidates=candidates))
    return out

def target_key(p):return tuple(round(float(v),6) for v in p)

def allocate(rows, edits=None):
    """Maximum-cardinality, minimum-distance matching of existing holes.
    Explicitly staged choices are reserved; no greedy order dependency."""
    from scipy.optimize import linear_sum_assignment
    edits=dict(edits or {}); reserved={target_key(v['at']) for v in edits.values()}
    pending=[q for q in rows if str(q['index']) not in edits]
    opts=[{target_key(v['at']):v for v in q['candidates'] if v['action']=='reuse' and target_key(v['at']) not in reserved} for q in pending]
    targets=sorted(set().union(*(set(o) for o in opts))) if opts else []
    if not targets:return edits
    n=len(pending);m=len(targets);pos={p:i for i,p in enumerate(targets)}
    penalty=(n+1)*(1+max(v['distance_mm'] for o in opts for v in o.values()))
    costs=np.full((n,m+n),penalty*3);costs[:,m:]=penalty
    for i,o in enumerate(opts):
        for p,v in o.items():costs[i,pos[p]]=v['distance_mm']
    for i,j in zip(*linear_sum_assignment(costs)):
        if j<m and targets[j] in opts[i]:edits[str(pending[i]['index'])]=opts[i][targets[j]]
    return edits
