"""Nominal calibration models, millimetres. Requires Shapely >=2.1, numpy, trimesh, ezdxf, matplotlib."""
from pathlib import Path
import json, csv, math, argparse
import numpy as np
import shapely as sh
from shapely.geometry import box, Point, Polygon
from shapely.ops import unary_union
import trimesh, ezdxf
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, Polygon as PatchPolygon

def grid(cx,cy,ct,d,nx=7,ny=5):
    s=25.4/ct
    return [(cx+(i-(nx-1)/2)*s,cy+(j-(ny-1)/2)*s,d/2) for i in range(nx) for j in range(ny)]
def specs():
    a=[];zones=[]
    for i,d in enumerate((.6,.8,.9,1,1.1,1.2)):
        x=8+16*i;a+=grid(x,8,14,d);zones.append((x,15.4,f'Ø {d:g}'))
    yield 'A_diameter',96,16,1,a,zones
    a=[];zones=[]
    for i,ct in enumerate((12,12.5,14,16,18)):
        x=9+18*i;a+=grid(x,9,ct,1,7,7);zones.append((x,17.4,f'{ct:g} ct'))
    yield 'B_count',90,18,1,a,zones
    for t in (.6,.8,1,1.2,1.5):
        yield f'C_thickness_{t:g}mm',16,16,t,grid(8,8,14,1,7,7),[(8,15.4,f'{t:g} mm')]
    a=[];zones=[]
    for i,e in enumerate((.3,.5,.8,1,1.5,2)):
        x=8+12*i
        a += [(x+dx,e+.5,.5) for dx in (-2,0,2)]
        zones.append((x,5,f'edge {e:g}'))
    for i,w in enumerate((.3,.5,.8,1)):
        x=8+12*i
        for y in (10,14):a += [(x-(1+w)/2,y,.5),(x+(1+w)/2,y,.5)]
        zones.append((x,18,f'web {w:g}'))
    # Mid-cell and edge-midpoint cases in separate grids, reduced hole diameter.
    s=25.4/14
    for cx,mode in ((57,'centre'),(72,'edge')):
        cy=12
        a += grid(cx,cy,14,1,3,3)
        a.append((cx+s/2,cy+s/2 if mode=='centre' else cy,.3))
        zones.append((cx,18,mode+' Ø0.6'))
    yield 'D_strength',80,19,1,a,zones

def extrude(p,h):
    # Shapely constrained triangles preserve all circular boundary vertices.
    p=sh.geometry.polygon.orient(p,sign=1)
    tri=sh.get_coordinates(sh.constrained_delaunay_triangles(p)).reshape(-1,4,2)[:,:3,:].copy()
    u=tri[:,1]-tri[:,0];v=tri[:,2]-tri[:,0];flip=u[:,0]*v[:,1]-u[:,1]*v[:,0]<0;tri[flip]=tri[flip][:,[0,2,1]]
    walls=[]
    for ring in [p.exterior,*p.interiors]:
        a=np.asarray(ring.coords);walls.append(np.stack([a[:-1],a[1:]],axis=1))
    w=np.concatenate(walls);xy,idx=np.unique(np.round(np.concatenate([tri.reshape(-1,2),w.reshape(-1,2)]),9),axis=0,return_inverse=True);n=len(xy)
    t=idx[:len(tri)*3].reshape(-1,3);a,b=idx[len(tri)*3:].reshape(-1,2).T
    verts=np.concatenate([np.column_stack([xy,np.zeros(n)]),np.column_stack([xy,np.full(n,h)])]);faces=np.concatenate([t[:,::-1],t+n,np.column_stack([a,b,b+n]),np.column_stack([a,b+n,a+n])]);m=trimesh.Trimesh(vertices=verts,faces=faces,process=False)
    if m.volume<0:m.invert()
    return m

def generate(out):
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    for sub in ('STL','SVG','DXF','maps'): (out/sub).mkdir(exist_ok=True)
    rows=[];allholes=[]
    for name,w,h,t,holes,zones in specs():
        outline=[(0,0),(w,0),(w,h),(2,h),(0,h-2)] if name[0] in 'ABD' else [(0,0),(w,0),(w,h),(0,h)]
        p=Polygon(outline);discs=[Point(x,y).buffer(r,quad_segs=24) for x,y,r in holes];drilled=p.difference(unary_union(discs))
        assert drilled.geom_type=='Polygon' and drilled.is_valid and len(drilled.interiors)==len(holes),name
        edge=min(p.boundary.distance(Point(x,y))-r for x,y,r in holes)
        web=min(math.hypot(x-X,y-Y)-r-R for i,(x,y,r) in enumerate(holes) for X,Y,R in holes[i+1:]);assert edge>0 and web>0
        mesh=extrude(drilled,t);assert mesh.is_watertight and mesh.is_winding_consistent and abs(mesh.volume-drilled.area*t)<1e-4
        # STL and DXF use Cartesian y; SVG/map use same physical orientation (flipped vertically).
        mesh.export(out/'STL'/f'{name}.stl');re=trimesh.load(out/'STL'/f'{name}.stl',force='mesh');assert re.is_watertight and re.is_winding_consistent and np.allclose(re.extents,[w,h,t],atol=1e-5) and abs(re.volume-mesh.volume)<.001
        outline_svg=" ".join(f"{x:g},{h-y:g}" for x,y in outline)
        svg=f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}mm" height="{h}mm" viewBox="0 0 {w} {h}"><g fill="none" stroke="black" stroke-width="0.05"><polygon points="{outline_svg}"/>'+''.join(f'<circle cx="{x:.9f}" cy="{h-y:.9f}" r="{r:.9f}"/>' for x,y,r in holes)+'</g></svg>'
        (out/'SVG'/f'{name}.svg').write_text(svg)
        doc=ezdxf.new('R2010');doc.units=4;m=doc.modelspace();m.add_lwpolyline(outline,close=True)
        for x,y,r in holes:m.add_circle((x,y),r)
        path=out/'DXF'/f'{name}.dxf';doc.saveas(path);check=ezdxf.readfile(path);assert check.units==4 and len(check.modelspace().query('CIRCLE'))==len(holes) and check.modelspace().query('LWPOLYLINE')[0].closed
        fig,ax=plt.subplots(figsize=(max(5,w/8),3));ax.add_patch(PatchPolygon(outline,closed=True,facecolor='#d7e3df',edgecolor='#344c45'))
        for x,y,r in holes:ax.add_patch(Circle((x,y),r,facecolor='white',edgecolor='#344c45',linewidth=.4))
        for x,y,label in zones:ax.text(x,y,label,ha='center',va='top',fontsize=8,color='#152a23')
        ax.set(xlim=(-1,w+1),ylim=(-1,h+1),aspect='equal',title=f'{name} | {w} × {h} × {t:g} mm');ax.set_xlabel('mm');ax.set_ylabel('mm');fig.tight_layout();fig.savefig(out/'maps'/f'{name}.png',dpi=180);plt.close(fig)
        rows.append(dict(model=name,width_mm=w,height_mm=h,thickness_mm=t,holes=len(holes),min_edge_mm=round(edge,6),min_web_mm=round(web,6),volume_mm3=round(re.volume,4),pla_g=round(re.volume*.00124,4),triangles=len(re.faces),watertight=True))
        allholes.extend(dict(model=name,x_mm=round(x,9),y_mm=round(y,9),diameter_mm=2*r) for x,y,r in holes)
    for fn,data in [('models.csv',rows),('holes.csv',allholes)]:
        with (out/fn).open('w',newline='',encoding='utf-8-sig') as f:writer=csv.DictWriter(f,fieldnames=data[0]);writer.writeheader();writer.writerows(data)
    (out/'validation.json').write_text(json.dumps(rows,indent=2));return rows
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',nargs='?',default=str(Path(__file__).parent));a=p.parse_args();print(json.dumps(generate(a.output),indent=2))
