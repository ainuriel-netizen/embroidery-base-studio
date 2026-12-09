"""Conservative line-path optimization; approval is separate from planning."""
import math
from collections import defaultdict

def key(p): return ','.join(format(float(v),'.10g') for v in p)
def grid(p): return all(abs(v-round(v))<1e-8 for v in p)
def endpoints(o): return (o['x'],o['y']),(o['x2'],o['y2'])
def signature(o):
    return o['pal'],tuple(sorted((k,v) for k,v in o.get('raw',{}).items() if k not in ('x1','y1','x2','y2')))
def graph(lines):
    g=defaultdict(list)
    for i,o in enumerate(lines):
        a,b=endpoints(o);g[a].append((i,b));g[b].append((i,a))
    return g

def length(a,b,sx,sy):return math.hypot((a[0]-b[0])*sx,(a[1]-b[1])*sy)
def deviation(p,a,b,sx,sy):
    u=((b[0]-a[0])*sx,(b[1]-a[1])*sy);v=((p[0]-a[0])*sx,(p[1]-a[1])*sy)
    d=u[0]**2+u[1]**2
    t=max(0,min(1,(u[0]*v[0]+u[1]*v[1])/d)) if d else 0
    return math.hypot(v[0]-t*u[0],v[1]-t*u[1])
def merged_lines(pattern, edits):
    lines=[dict(o) for o in pattern['objects'] if o['kind']=='line']
    for k in sorted(k for k,v in edits.items() if v is None):
        g=graph(lines);p=next((q for q in g if key(q)==k),None);adj=g.get(p,[])
        if len(adj)!=2:raise ValueError('Cannot merge junction or endpoint')
        (i,a),(j,b)=adj
        if i==j or a==b or signature(lines[i])!=signature(lines[j]) or deviation(p,a,b,1,1)>1e-8:raise ValueError('Cannot merge non-collinear or different stitches')
        o={**lines[i],'x':a[0],'y':a[1],'x2':b[0],'y2':b[1]}
        lines[min(i,j)]=o;del lines[max(i,j)]
    return lines

def plan(pattern, settings, existing=()):
    sx,sy=25.4/settings['count_x'],25.4/settings['count_y'];limit=6.0
    used={tuple(round(v,6) for v in p) for p in existing if grid(p)}
    chosen={};unresolved=[]
    # Remove only redundant fractional vertices, preserving color, straightness and junctions.
    # Each merge is valid independently; nominal pre-move length is limited to 6 mm.
    lines=[o for o in pattern['objects'] if o['kind']=='line'];g=graph(lines)
    for p in sorted(g):
        if grid(p):continue
        lines=merged_lines(pattern,chosen)
        g=graph(lines);adj=g.get(p,[])
        if len(adj)!=2:continue
        (i,a),(j,b)=adj
        if i==j or a==b or signature(lines[i])!=signature(lines[j]) or deviation(p,a,b,sx,sy)>1e-8:continue
        if length(a,b,sx,sy)>limit:continue
        chosen[key(p)]=None
    lines=merged_lines(pattern,chosen);g=graph(lines)
    moves={}
    for p in sorted(g,key=lambda p:(-len(g[p]),p)):
        if grid(p):continue
        neighbors=[n for _,n in g[p]]
        # Include nearby points on a continuation, not only the four rounding options.
        candidates=[(x,y) for x in range(math.floor(p[0])-1,math.ceil(p[0])+2) for y in range(math.floor(p[1])-1,math.ceil(p[1])+2)]
        candidates=[q for q in candidates if length(p,q,sx,sy)<=max(sx,sy)+1e-8 and all(q!=moves.get(n,n) for n in neighbors)]
        def score(q):
            # Prefer preserving the direction of every incident segment, then small moves.
            angle=0
            for n in neighbors:
                n2=moves.get(n,n);u=((p[0]-n[0])*sx,(p[1]-n[1])*sy);v=((q[0]-n2[0])*sx,(q[1]-n2[1])*sy)
                den=math.hypot(*u)*math.hypot(*v)
                angle+=1-max(-1,min(1,(u[0]*v[0]+u[1]*v[1])/den)) if den else 2
            dist=length(p,q,sx,sy)
            return (round(angle+0.20*dist/max(sx,sy)+0.035*(q not in used),8),dist,q)
        if candidates:moves[p]=min(candidates,key=score)
        else:unresolved.append(p)
    # Refine shared endpoints jointly: the first pass sees some neighbors at their old positions.
    for _ in range(3):
        changed=False
        for p in sorted(moves):
            neighbors=[n for _,n in g[p]]
            candidates=[(x,y) for x in range(math.floor(p[0])-1,math.ceil(p[0])+2) for y in range(math.floor(p[1])-1,math.ceil(p[1])+2)]
            candidates=[q for q in candidates if length(p,q,sx,sy)<=max(sx,sy)+1e-8 and all(q!=moves.get(n,n) for n in neighbors)]
            if candidates:
                q=min(candidates,key=score)
                if q!=moves[p]:moves[p]=q;changed=True
        if not changed:break
    chosen.update({key(p):list(q) for p,q in moves.items()})
    return chosen,unresolved

def validate(pattern, policy):
    import core
    if not isinstance(policy,dict):raise ValueError('Invalid backstitch policy')
    edits=policy.get('edits',{})
    if not isinstance(edits,dict):raise ValueError('Invalid backstitch edits')
    if edits and policy.get('source')!=core.half_source(pattern):raise ValueError('Backstitch edits belong to another scheme')
    points={key(p):p for o in pattern['objects'] if o['kind']=='line' for p in endpoints(o)}
    for k,p in edits.items():
        if k not in points or grid(points[k]) or (p is not None and (len(p)!=2 or not all(math.isfinite(v) for v in p) or not grid(p))):raise ValueError('Invalid backstitch endpoint')
    for o in merged_lines(pattern,edits):
        a,b=endpoints(o);aa,bb=tuple(edits.get(key(a),a)),tuple(edits.get(key(b),b))
        if a!=b and aa==bb:raise ValueError('Backstitch adaptation collapses a segment')
    return edits

def adapted_lines(pattern, edits):
    for o in merged_lines(pattern,edits):
        a,b=endpoints(o);a,b=tuple(edits.get(key(a),a)),tuple(edits.get(key(b),b))
        yield {**o,'x':a[0],'y':a[1],'x2':b[0],'y2':b[1]}


def classify(pattern, edits):
    """Categories for full proposed plan; partial selection may change angles."""
    g=graph(merged_lines(pattern,edits));out={}
    for k,q in edits.items():
        if q is None:out[k]='merge';continue
        p=next((v for v in g if key(v)==k),None)
        aligned=True
        for _,n in g.get(p,[]):
            n2=edits.get(key(n),n);a=(p[0]-n[0],p[1]-n[1]);v=(q[0]-n2[0],q[1]-n2[1])
            if abs(a[0]*v[1]-a[1]*v[0])>1e-8 or a[0]*v[0]+a[1]*v[1]<=0:aligned=False
        out[k]='straight' if aligned else 'adjust'
    return out
