"""Production exports and reproducible diagnostic bundles."""
import json, hashlib, platform, sys, zipfile, tempfile, time
from pathlib import Path
import numpy as np
import shapely as sh
from shapely.geometry import Point
import core

def laser_export(r,out):
    import ezdxf
    out=Path(out); k=r['settings']['kerf']/2; g=r['base']; x0,y0,x1,y1=g.bounds
    cut=g.buffer(k,quad_segs=16)
    if len(core.polys(cut))!=len(core.polys(g)) or sum(len(p.interiors) for p in core.polys(cut))!=sum(len(p.interiors) for p in core.polys(g)):raise ValueError('Kerf changes contour topology; reduce kerf')
    for name,holes in [('front',list(zip(r['xy'],r['radii']))),('back',r['attachment_holes'])]:
        if any(rr<=k for _,rr in holes):raise ValueError('Kerf exceeds a hole diameter')
        rings=[ring for p in core.polys(cut) for ring in [p.exterior,*p.interiors]]
        paths=['<path d="M '+' L '.join(f'{x-x0:.6f},{y-y0:.6f}' for x,y in ring.coords[:-1])+' Z"/>' for ring in rings]
        paths += [f'<circle cx="{x-x0:.6f}" cy="{y-y0:.6f}" r="{rr-k:.6f}"/>' for (x,y),rr in holes]
        (out/f'{name}_laser.svg').write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="{x1-x0+2*k}mm" height="{y1-y0+2*k}mm" viewBox="{-k} {-k} {x1-x0+2*k} {y1-y0+2*k}"><g fill="none" stroke="black" stroke-width="0.1">'+''.join(paths)+'</g></svg>',encoding='utf8')
        d=ezdxf.new('R2010');d.units=4;m=d.modelspace()
        for ring in rings:m.add_lwpolyline([(x-x0,y1-y) for x,y in ring.coords[:-1]],close=True)
        for (x,y),rr in holes:m.add_circle((x-x0,y1-y),float(rr-k))
        d.saveas(out/f'{name}_laser.dxf')

def fingerprint(r):
    coords=np.column_stack([r['xy'],r['radii']]); a=np.round(coords,6);a[a==0]=0
    return dict(hole_sha256=hashlib.sha256(a.astype('<f8').tobytes()).hexdigest(),metrics=r['metrics'],warnings=r['warnings'],environment=dict(platform=platform.platform(),python=sys.version,shapely=sh.__version__,geos=sh.geos_version_string,numpy=np.__version__),version=core.VERSION)

def bundle(r,source_xml,source_name,dest,stl=False):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td);core.export(r,p,stl)
        (p/'project.ebs').write_text(json.dumps(dict(format='EBS-project',version=core.VERSION,source_name=source_name,oxs=source_xml,settings=r['settings']),ensure_ascii=False),encoding='utf8')
        (p/'geometry.wkb').write_bytes(sh.to_wkb(r['drilled']))
        report=fingerprint(r);report['source_sha256']=hashlib.sha256(source_xml.encode('utf8')).hexdigest();report['stl_requested']=stl
        (p/'diagnostics.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
            for f in sorted(p.iterdir()):z.write(f,f.name)

def compare(path):
    with zipfile.ZipFile(path) as z:
        project=json.loads(z.read('project.ebs')); expected=json.loads(z.read('diagnostics.json')); reference=sh.from_wkb(z.read('geometry.wkb'))
    if hashlib.sha256(project['oxs'].encode('utf8')).hexdigest()!=expected['source_sha256']:raise ValueError('Source mismatch')
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)/'source.oxs';p.write_text(project['oxs'],encoding='utf8');r=core.build(core.parse(p),project['settings'])
    actual=fingerprint(r); checks={'hole_hash':actual['hole_sha256']==expected['hole_sha256']}
    for k,v in expected['metrics'].items():
        a=actual['metrics'][k];checks[k]=bool(np.isclose(a,v,rtol=1e-6,atol=1e-5)) if isinstance(v,(int,float)) and a is not None else a==v
    delta=r['drilled'].symmetric_difference(reference).area; checks['geometry_area_difference']=delta<=max(1e-4,reference.area*1e-6)
    return dict(pass_all=all(checks.values()),checks=checks,symmetric_difference_mm2=delta,expected=expected,actual=actual)

if __name__=='__main__':
    print(json.dumps(compare(sys.argv[1]),ensure_ascii=False,indent=2))

# Production profiles deliberately exclude design-specific contours and attachments.
PROFILE_FIELDS=('profile','kerf','diameter','thickness','density')
def validate_profile(data):
    import math
    if data.get('format')!='EBS-production-profile':raise ValueError('Not an EBS production profile')
    p={k:data['settings'][k] for k in PROFILE_FIELDS}
    if p['profile'] not in ('FDM','LASER'):raise ValueError('Unknown production profile')
    for k in PROFILE_FIELDS[1:]:
        v=p[k]
        if isinstance(v,bool) or not isinstance(v,(float,int)) or not math.isfinite(v) or (v<0 if k=='kerf' else v<=0):raise ValueError('Invalid production profile: '+k)
    return p

def save_profile(path,settings):
    d=dict(format='EBS-production-profile',version=core.VERSION,settings={k:settings.get(k,core.DEFAULT[k]) for k in PROFILE_FIELDS});validate_profile(d);Path(path).write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
def load_profile(path):return validate_profile(json.loads(Path(path).read_text(encoding='utf8')))
