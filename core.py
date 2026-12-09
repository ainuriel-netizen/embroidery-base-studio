"""Local OXS geometry prototype. Coordinates in mm, Y down, shared export origin."""
import argparse, json, math, xml.etree.ElementTree as ET, hashlib
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import Polygon, Point, LineString, box
from shapely.ops import unary_union, polylabel
from scipy.spatial import cKDTree

VERSION='0.5.5'
DEFAULT=dict(count_x=14.,count_y=14.,diameter=1.,thickness=1.,outer=2.5,inner=1.5,outer_smooth=.55,inner_smooth=.55,min_area=5.,min_radius=.55,cutouts=True,exclude=[],techniques={},bead_diagonal='/',manual_points=[],large_bead_palette=[],density=1.24,hole_edits={},include=[],kerf=0.,profile="FDM",attachments=[],half_policy={},knot_policy={},back_policy={},fabric_mode=False)
def polys(g):
    if g.is_empty:return []
    if g.geom_type=='Polygon':return [g]
    return [p for q in getattr(g,'geoms',[]) for p in polys(q)]
def close(g,r):return g.buffer(r,quad_segs=8).buffer(-r,quad_segs=8) if r else g
def smooth(g,r):return close(g,r).buffer(-min(r,.35),quad_segs=8).buffer(min(r,.35),quad_segs=8) if r else g

def repair_metadata(value):
    # Conservative repair of Latin-1-decoded CP1251 Russian metadata.
    if not isinstance(value,str) or not any('À'<=ch<='ÿ' for ch in value):return value
    try: candidate=value.encode('latin1').decode('cp1251')
    except UnicodeError:return value
    letters=[ch for ch in candidate if ch.isalpha()]
    if len(letters)>=4 and sum('А'<=ch<='я' or ch in 'Ёё' for ch in letters)/len(letters)>=.8 and sum('À'<=ch<='ÿ' for ch in value)>=4:return candidate
    return value

def parse(path):
    r=ET.parse(path).getroot(); props=dict(r.find('properties').attrib); original_props=props.copy()
    for k in ('charttitle','author','copyright','instructions'):
        if k in props:props[k]=repair_metadata(props[k])
    palette={int(e.get('index')):dict(e.attrib) for e in r.findall('./palette/palette_item')}
    objects=[]; warnings=[]
    for e in r.findall('./fullstitches/stitch'):
        objects.append(dict(kind='cross',x=float(e.get('x')),y=float(e.get('y')),pal=int(e.get('palindex'))))
    for e in r.findall('./backstitches/*'):
        objects.append(dict(kind='line',x=float(e.get('x1')),y=float(e.get('y1')),x2=float(e.get('x2')),y2=float(e.get('y2')),pal=int(e.get('palindex')),raw=dict(e.attrib)))
    for e in r.findall('./ornaments_inc_knots_and_beads/*'):
        if e.get('objecttype')=='knot':
            objects.append(dict(kind='knot',x=float(e.get('x1')),y=float(e.get('y1')),pal=int(e.get('palindex')),raw=dict(e.attrib)));continue
        if e.get('objecttype')=='tent':
            direction={'1':chr(92),'2':'/'}.get(e.get('direction'))
            if direction is None:
                warnings.append('Unsupported tent direction: '+str(e.attrib));continue
            objects.append(dict(kind='half',x=float(e.get('x1')),y=float(e.get('y1')),pal=int(e.get('palindex')),direction=direction,raw=dict(e.attrib)));continue
        if e.get('objecttype')!='bead':warnings.append('Unsupported ornament: '+str(e.attrib));continue
        objects.append(dict(kind='bead',x=float(e.get('x1'))-.5,y=float(e.get('y1'))-.5,pal=int(e.get('palindex')),raw=dict(e.attrib)))
    for e in r:
        if e.tag not in ('format','properties','palette','fullstitches','backstitches','ornaments_inc_knots_and_beads') and len(e):warnings.append('Unsupported section: '+e.tag)
    return dict(properties=dict(props),original_properties=original_props,palette=palette,objects=objects,warnings=warnings)

def half_source(pattern):
    return hashlib.sha256(json.dumps(pattern['objects'],sort_keys=True,ensure_ascii=False,separators=(',',':')).encode('utf8')).hexdigest()

def validate_half_policy(pattern, policy):
    if not isinstance(policy,dict):raise ValueError('Invalid half stitch policy')
    if set(policy)-{'global','palette','region','source','universal'}:raise ValueError('Unknown half stitch policy field')
    allowed=('original','/',chr(92))
    if policy.get('global','original') not in allowed or not isinstance(policy.get('universal',False),bool):raise ValueError('Invalid half stitch policy')
    for field in ('palette','region'):
        values=policy.get(field,{})
        if not isinstance(values,dict) or any(not isinstance(k,str) or not k.isdigit() or v not in allowed for k,v in values.items()):raise ValueError('Invalid half stitch override')
    region=policy.get('region',{})
    if region and (policy.get('source')!=half_source(pattern) or any(int(k)>=len(pattern['objects']) for k in region)):raise ValueError('Half stitch region belongs to a different source scheme')
    return policy

def half_direction(policy, o, index, fallback):
    # Explicit original at any level restores the effective pre-policy direction.
    value=policy.get('region',{}).get(str(index),policy.get('palette',{}).get(str(o['pal']),policy.get('global','original')))
    return fallback if value=='original' else value

def build(pattern, settings=None):
    c={**DEFAULT,**(settings or {})}
    positive=('count_x','count_y','diameter','thickness','density'); nonnegative=('outer','inner','outer_smooth','inner_smooth','min_area','min_radius')
    if any(not math.isfinite(c[k]) or c[k]<=0 for k in positive) or any(not math.isfinite(c[k]) or c[k]<0 for k in nonnegative):raise ValueError('Invalid dimensions')
    sx=25.4/c['count_x'];sy=25.4/c['count_y'];r=c['diameter']/2
    if min(sx,sy,r,c['thickness'])<=0 or min(c['outer'],c['inner'],c['outer_smooth'],c['inner_smooth'])<0:raise ValueError('Invalid dimensions')
    holes=set(); footprints=[]; warnings=list(pattern['warnings']); adapted=[]; pending=[]
    hp=validate_half_policy(pattern,c['half_policy'])
    from backstitch_adaptation import validate, key, grid, endpoints, adapted_lines
    bp=validate(pattern,c['back_policy']); fractional_lines=0
    def pt(x,y):return (round(x*sx,8),round(y*sy,8))
    line_iter=iter(adapted_lines(pattern,bp)); merged=any(v is None for v in bp.values())
    if merged:
        for o in line_iter:
            u,v=endpoints(o);fractional_lines+=int(not grid(u) or not grid(v));a,b=pt(*u),pt(*v);holes.update([a,b]);footprints.append(LineString([a,b]).buffer(min(sx,sy)/2));adapted.append(o)
    for index,o in enumerate(pattern['objects']):
        x,y,p=o['x'],o['y'],o['pal']; kind=o['kind']; mode=c['techniques'].get(str(p),'original')
        if kind=='knot':continue
        if kind=='line':
            if merged:continue
            u,v=endpoints(o);u,v=tuple(bp.get(key(u),u)),tuple(bp.get(key(v),v));fractional_lines+=int(not grid(u) or not grid(v))
            a,b=pt(*u),pt(*v);holes.update([a,b]);footprints.append(LineString([a,b]).buffer(min(sx,sy)/2)); adapted.append({**o,'x':u[0],'y':u[1],'x2':v[0],'y2':v[1]});continue
        if kind=='bead' and p in c['large_bead_palette']:
            pending.append(o);footprints.append(Point(pt(x+.5,y+.5)).buffer(3 if '6mm' in pattern['palette'][p].get('number','') else 2));continue
        if mode=='original':mode='cross' if kind=='cross' else ('half'+o['direction'] if kind=='half' else 'bead'+c['bead_diagonal'])
        if mode.startswith('half'):mode='half'+half_direction(hp,o,index,mode[-1])
        if mode=='cross': offsets=[(0,0),(1,0),(0,1),(1,1)]
        elif mode in ('bead/','half/'):offsets=[(0,1),(1,0)]
        elif mode in ('bead\\','half\\'):offsets=[(0,0),(1,1)]
        else:raise ValueError('Unknown technique '+mode)
        if mode.startswith('half') and hp.get('universal',False):offsets=[(0,0),(1,0),(0,1),(1,1)]
        holes.update(pt(x+dx,y+dy) for dx,dy in offsets); footprints.append(box(*pt(x,y),*pt(x+1,y+1))); adapted.append({**o,'mode':mode,**({'source_index':index} if mode.startswith('half') else {})})
    if fractional_lines:warnings.append(f'{fractional_lines} backstitch segments have off-grid endpoints; adapt before plastic production.')
    for x,y in c['manual_points']:holes.add(pt(x,y));footprints.append(Point(pt(x,y)).buffer(r))
    knots=[{**o,'source_index':i} for i,o in enumerate(pattern['objects']) if o['kind']=='knot']
    if not footprints and knots:
        footprints=[Point(pt(o['x'],o['y'])).buffer(r) for o in knots]
        warnings.append('Knot-only pattern: provisional outline; add and verify punctures manually.')
    if not footprints:raise ValueError('Empty pattern')
    if any(o['kind']=='bead' for o in pattern['objects']):warnings.append('Original bead direction is assumed; verify author instructions.')
    if pending:warnings.append(f'{len(pending)} large ornaments: footprint only, punctures require manual verification.')
    ink=unary_union(footprints); outer=unary_union([Polygon(p.exterior) for p in polys(smooth(ink.buffer(c['outer'],quad_segs=8),c['outer_smooth']))]); protected=smooth(ink.buffer(c['inner'],quad_segs=8),c['inner_smooth'])
    free=outer.difference(protected); candidates=[]
    for p in polys(free):
        if p.area<1 or p.distance(outer.boundary)<.05:continue
        q=polylabel(p,tolerance=.12)
        if q.distance(p.boundary)<c['min_radius']:continue
        candidates.append((p,q))
    candidates.sort(key=lambda a:(round(a[1].y,5),round(a[1].x,5)))
    selected=[p for i,(p,q) in enumerate(candidates,1) if c['cutouts'] and (p.area>=c['min_area'] or i in c['include']) and i not in c['exclude']]
    geom=outer.difference(unary_union(selected)); xy=np.array(sorted(holes)).reshape(-1,2)
    if c['profile'] not in ('FDM','LASER'):raise ValueError('Unknown production profile')
    if not math.isfinite(c['kerf']) or c['kerf']<0:raise ValueError('Invalid kerf')
    attachment_holes=[]
    for a in c['attachments']:
        x,y=pt(*a['at']); rr=float(a['outer_diameter'])/2; hr=float(a['hole_diameter'])/2
        if not all(math.isfinite(v) for v in (x,y,rr,hr)) or not 0<hr<rr:raise ValueError('Invalid attachment diameters')
        disk=Point(x,y).buffer(rr,quad_segs=16)
        if geom.intersection(disk).area<.1:raise ValueError('Attachment must overlap the base')
        geom=geom.union(disk);attachment_holes.append(((x,y),hr))
    # Manual edits use grid coordinates, preserving their positions when count changes.
    def gridkey(a):return tuple(round(float(v)/step,6) for v,step in zip(a,(sx,sy)))
    hm={gridkey(a):(tuple(a),r) for a in xy}
    for key in c['hole_edits']:hm.pop(tuple(round(float(v),6) for v in key.split(',')),None)
    for key,edit in c['hole_edits'].items():
        if edit is None:continue
        k=tuple(round(float(v),6) for v in edit['at']); rr=float(edit['diameter'])/2
        if not all(math.isfinite(v) for v in (*k,rr)) or rr<=0:raise ValueError('Invalid manual hole')
        if k in hm:raise ValueError('Manual hole coincides with another hole')
        hm[k]=(pt(*k),rr)
    pairs=sorted([*hm.values(),*attachment_holes]);
    if len({a for a,rr in pairs})!=len(pairs):raise ValueError("Attachment hole coincides with another hole")
    xy=np.array([a for a,rr in pairs]).reshape(-1,2);radii=np.array([rr for a,rr in pairs]);
    from knot_adaptation import safe_point
    kp=c['knot_policy']; edits=kp.get('edits',{})
    if edits and kp.get('source')!=half_source(pattern):raise ValueError('Knot edits belong to a different source scheme')
    if set(edits)-{str(o['source_index']) for o in knots}:raise ValueError('Invalid knot index')
    occupied={pt(o['x'],o['y']) for o in knots if str(o['source_index']) not in edits}; used=set(); attachment_set={tuple(a) for a,_ in attachment_holes}
    for o in knots:
        edit=edits.get(str(o['source_index']))
        if edit is None:continue
        at=edit['at']; dest=pt(*at); action=edit['action']; existing=next((i for i,a in enumerate(xy) if np.linalg.norm(a-dest)<1e-6),None)
        if existing is not None:dest=tuple(xy[existing])
        if dest in occupied or dest in used or dest in attachment_set:raise ValueError('Knot target already occupied')
        if action=='reuse':
            if existing is None or radii[existing]<r-1e-7 or not safe_point(geom,xy,radii,xy[existing],radii[existing],reuse=True):raise ValueError('Knot target no longer suitable')
            dest=tuple(xy[existing])
        elif action=='add':
            if existing is not None or not safe_point(geom,xy,radii,dest,r):raise ValueError('New knot hole is unsafe or already exists')
            xy=np.vstack((xy,dest));radii=np.append(radii,r)
        else:raise ValueError('Unknown knot action')
        used.add(dest);o['original_at']=[o['x'],o['y']];o['x'],o['y']=dest[0]/sx,dest[1]/sy;o['knot_action']=action
    if edits:
        order=np.lexsort((xy[:,1],xy[:,0]));xy=xy[order];radii=radii[order]
    final_holes={tuple(a) for a in xy}; knot_status=[]; seen_knots=set()
    for o in knots:
        a=pt(o['x'],o['y']); status='shared' if a in final_holes else ('manual_grid' if all(abs(o[k]-round(o[k]))<1e-8 for k in ('x','y')) else 'manual_off_grid')
        if status=='shared' and a in seen_knots:status='conflict';warnings.append(f'Knot collision at ({o["x"]:g}, {o["y"]:g})')
        if status=='shared':seen_knots.add(a)
        knot_status.append({**o,'status':status});adapted.append({**o,'status':status})
        if status!='shared':warnings.append(f"Knot at ({o['x']:g}, {o['y']:g}): {'free grid point' if status=='manual_grid' else 'off grid'}; verify and add puncture manually if needed.")
    pts=sh.points(xy); circles=sh.buffer(pts,radii,quad_segs=12); hole_union=unary_union(circles); drilled=geom.difference(hole_union)
    inside=sh.covers(geom,circles); edge_gaps=sh.distance(pts,geom.boundary)-radii; clearance=float(np.min(edge_gaps)) if len(xy) else None
    nearest=None; web_risks=[]; risk_threshold=.7
    if len(xy)>1:
        tree=cKDTree(xy); ds,ids=tree.query(xy,k=2); nearest=float(np.min(ds[:,1]-radii-radii[ids[:,1]]))
        for i,j in tree.query_pairs(max(risk_threshold,nearest)+2*float(max(radii)),output_type='ndarray'):
            gap=float(np.linalg.norm(xy[i]-xy[j])-radii[i]-radii[j]);nearest=min(nearest,gap)
            if gap<risk_threshold:web_risks.append([int(i),int(j),gap])
        web_risks.sort(key=lambda v:(v[0],v[1]))
    if c['hole_edits']:warnings.append('Manual puncture edits: verify the stitch paths and embroidery instructions.')
    if clearance is not None and clearance<.7:warnings.append('Thin edge clearance; physical testing required.')
    if not np.all(inside):warnings.append(f'{int((~inside).sum())} holes not fully contained.')
    if nearest is not None and nearest<.7:warnings.append('Thin/overlapping hole ligaments; physical testing required.')
    if len(polys(drilled))!=1:warnings.append('Base not connected after drilling.')
    bounds=geom.bounds; metrics=dict(holes=len(xy),cutouts=sum(len(p.interiors) for p in polys(geom)),components=len(polys(drilled)),area_mm2=drilled.area,pla_g=drilled.area*c['thickness']*c['density']/1000,cut_mm=geom.length+float(sum(radii))*2*math.pi,clearance_mm=clearance,nearest_web_mm=nearest,holes_outside=int((~inside).sum()),width_mm=bounds[2]-bounds[0],height_mm=bounds[3]-bounds[1],pending_ornaments=len(pending))
    risks=dict(threshold_mm=risk_threshold,edge=[dict(index=int(i),gap_mm=float(edge_gaps[i]),outside=not bool(inside[i])) for i in np.flatnonzero((edge_gaps<risk_threshold)|(~inside))],web=[dict(i=i,j=j,gap_mm=gap) for i,j,gap in web_risks]);return dict(fractional_lines=fractional_lines,risks=risks,knots=knot_status,attachment_holes=attachment_holes,settings=c,pattern=pattern,adapted=adapted,pending=pending,ink=ink,base=geom,drilled=drilled,xy=xy,radii=radii,hole_inside=inside,candidates=candidates,metrics=metrics,warnings=warnings)

def export(result,out,stl=False):
    import ezdxf
    out=Path(out);out.mkdir(parents=True,exist_ok=True);g=result['base'];x0,y0,x1,y1=g.bounds;c=result['settings'];r=c['diameter']/2
    def rings(g):return [ring for p in polys(g) for ring in [p.exterior,*p.interiors]]
    backholes=result.get('attachment_holes',[]); backxy=[a for a,r in backholes]; backrs=[r for a,r in backholes]
    for name,xy,rs in [('front',result['xy'],result['radii']),('back',backxy,backrs)]:
        paths=['<path d="M '+' L '.join(f'{x-x0:.6f},{y-y0:.6f}' for x,y in ring.coords[:-1])+' Z"/>' for ring in rings(g)]
        paths += [f'<circle cx="{x-x0:.6f}" cy="{y-y0:.6f}" r="{rr}"/>' for (x,y),rr in zip(xy,rs)]
        (out/f'{name}.svg').write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{x1-x0}mm" height="{y1-y0}mm" viewBox="0 0 {x1-x0} {y1-y0}"><g fill="none" stroke="black" stroke-width="0.1">'+''.join(paths)+'</g></svg>',encoding='utf8')
        doc=ezdxf.new('R2010');doc.units=ezdxf.units.MM;m=doc.modelspace()
        for ring in rings(g):m.add_lwpolyline([(x-x0,y1-y) for x,y in ring.coords[:-1]],close=True)
        for (x,y),rr in zip(xy,rs):m.add_circle((x-x0,y1-y),float(rr))
        doc.saveas(out/f'{name}.dxf')
        if stl:
            mesh=extrude(result['drilled'] if name=='front' else g.difference(unary_union([Point(*a).buffer(rr,quad_segs=12) for a,rr in backholes])),c['thickness'],x0,y1)
            if not mesh.is_watertight or not mesh.is_winding_consistent:raise ValueError('STL validation failed')
            mesh.export(out/f'{name}.stl')
    if c['profile']=='LASER' and c['kerf']>0:
        from production import laser_export
        laser_export(result,out)
    report=dict(version=VERSION,fractional_lines=result['fractional_lines'],settings=c,metrics=result['metrics'],warnings=result['warnings'],risks=result['risks'],pending=result['pending'],knots=result['knots'],candidates=[dict(id=i,area_mm2=p.area,center_mm=[q.x,q.y]) for i,(p,q) in enumerate(result['candidates'],1)])
    (out/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    render(result,out/'preview.png')
    return report

def extrude(g,h,x0,y1):
    import trimesh
    # Vectorized indexing avoids Python loops over hundreds of thousands of triangles.
    parts=[]; walls=[]
    for p in polys(g):
        p=sh.geometry.polygon.orient(p,sign=1)
        tri=sh.get_coordinates(sh.constrained_delaunay_triangles(p)).reshape(-1,4,2)[:,:3,:].copy()
        u=tri[:,1]-tri[:,0];v=tri[:,2]-tri[:,0]
        flip=u[:,0]*v[:,1]-u[:,1]*v[:,0]<0
        tri[flip]=tri[flip][:,[0,2,1]];parts.append(tri)
        for ring in [p.exterior,*p.interiors]:
            a=np.asarray(ring.coords);walls.append(np.stack([a[:-1],a[1:]],axis=1))
    if not parts:raise ValueError('Empty mesh')
    t=np.concatenate(parts); w=np.concatenate(walls)
    allxy=np.concatenate([t.reshape(-1,2),w.reshape(-1,2)])
    allxy[:,0]-=x0;allxy[:,1]=y1-allxy[:,1]
    xy,idx=np.unique(np.round(allxy,9),axis=0,return_inverse=True);n=len(xy)
    t=idx[:len(t)*3].reshape(-1,3);w=idx[len(t)*3:].reshape(-1,2)
    verts=np.concatenate([np.column_stack([xy,np.zeros(n)]),np.column_stack([xy,np.full(n,h)])]);a,b=w.T
    faces=np.concatenate([t,t[:,::-1]+n,np.column_stack([a,a+n,b+n]),np.column_stack([a,b+n,b])])
    mesh=trimesh.Trimesh(vertices=verts,faces=faces,process=False)
    if mesh.volume<0:mesh.invert()
    return mesh

def render(result,path):
    import matplotlib;matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.collections import EllipseCollection
    from matplotlib.path import Path as MP
    from matplotlib.patches import PathPatch, Rectangle, Ellipse
    from shapely.geometry.polygon import orient
    fig,axs=plt.subplots(1,3,figsize=(13,5));g=result['base'];x0,y0,x1,y1=g.bounds;c=result['settings'];sx=25.4/c['count_x'];sy=25.4/c['count_y']
    for ax in axs:
        for p in polys(g):
            p=orient(p);vs=[];cs=[]
            for ring in [p.exterior,*p.interiors]:
                a=list(ring.coords);vs+=a;cs += [MP.MOVETO]+[MP.LINETO]*(len(a)-2)+[MP.CLOSEPOLY]
            ax.add_patch(PathPatch(MP(vs,cs),facecolor='#b4c9ba',edgecolor='#496758',lw=.4))
        ax.set(xlim=(x0-2,x1+2),ylim=(y1+2,y0-2),aspect='equal');ax.axis('off')
    xy=result['xy'];d=c['diameter'];axs[0].add_collection(EllipseCollection(result['radii']*2,result['radii']*2,np.zeros(len(xy)),units='xy',offsets=xy,transOffset=axs[0].transData,facecolors='white',edgecolors='none'))
    for o in result['adapted']:
        x,y=o['x']*sx,o['y']*sy;col='#'+result['pattern']['palette'][o['pal']].get('color','888888')
        if o['kind']=='knot':axs[1].add_patch(Ellipse((x,y),min(sx,sy)*.42,min(sx,sy)*.42,facecolor=col,edgecolor='#785028' if o['status']!='shared' else '#555555',lw=.7,zorder=10))
        elif o['kind']=='line':axs[1].plot([x,o['x2']*sx],[y,o['y2']*sy],color=col,lw=1.5)
        elif o['mode'].startswith('bead'):axs[1].add_patch(Ellipse((x+sx/2,y+sy/2),sx*.9,sy*.65,angle=-45 if o['mode'].endswith('/') else 45,facecolor=col,edgecolor='#666666',lw=.15))
        elif o['mode'].startswith('half'):
            yy=[y+sy,y] if o['mode'].endswith('/') else [y,y+sy];axs[1].plot([x,x+sx],yy,color=col,lw=2)
        else:axs[1].add_patch(Rectangle((x,y),sx,sy,facecolor=col,edgecolor='none'))
    for i,(p,q) in enumerate(result['candidates'],1):axs[2].text(q.x,q.y,str(i),fontsize=6,ha='center',va='center',color='#942727')
    for ax,t in zip(axs,['Perforation','Material preview (schematic)','Candidate cutout IDs']):ax.set_title(t)
    fig.tight_layout();fig.savefig(path,dpi=170);plt.close(fig)

def main():
    p=argparse.ArgumentParser();p.add_argument('source');p.add_argument('--out',default='output');p.add_argument('--config');p.add_argument('--stl',action='store_true');a=p.parse_args();settings=json.loads(Path(a.config).read_text(encoding='utf8')) if a.config else {};pattern=parse(a.source);report=export(build(pattern,settings),a.out,a.stl);print(json.dumps(report['metrics'],indent=2));print('\n'.join(report['warnings']))
if __name__=='__main__':main()
