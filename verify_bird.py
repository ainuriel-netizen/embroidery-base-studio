"""Private OXS regression: supply original Bird of Happiness source as argument."""
import sys, time, hashlib, json
from pathlib import Path
import core, visualization, knot_adaptation as k, backstitch_adaptation as b
p=core.parse(Path(sys.argv[1]));source=core.half_source(p);r=core.build(p);c=r['settings'];sx,sy=25.4/c['count_x'],25.4/c['count_y']
assert r['metrics']['holes']==13613 and len(r['knots'])==40 and r['fractional_lines']==117
ed,u=b.plan(p,c,[(x/sx,y/sy) for x,y in r['xy']]);assert len(ed)==97 and not u
bp={'source':source,'edits':ed};a=core.build(p,{'back_policy':bp});assert a['fractional_lines']==0 and a['metrics']['nearest_web_mm']>=.7
assert len([o for o in a['adapted'] if o['kind']=='line'])==2373
assert a['metrics']['holes']==13517
q=k.proposals(a);ke=k.allocate(q);assert len(ke)==len({k.target_key(v['at']) for v in ke.values()})==17
z=core.build(p,{**a['settings'],'knot_policy':{'source':source,'edits':ke}});assert source==core.half_source(p) and z['drilled'].wkb==a['drilled'].wkb
shared=[k.target_key((o['x'],o['y'])) for o in z['knots'] if o['status']=='shared'];assert len(shared)==len(set(shared))==28
print('Original:',r['metrics']);print('Adapted:',a['metrics']);print('Backstitch segments: 2379 -> 2373; fractional 117 -> 0; categories:', {t:list(b.classify(p,ed).values()).count(t) for t in ('merge','straight','adjust')});print('Knots assigned:',len(ke),'unique shared:',len(shared),'unresolved:',len(z['knots'])-len(shared));print('Original source unchanged:',source==core.half_source(p));print('RESULT: PASS')
if len(sys.argv)>2:
    from PIL import Image, ImageDraw
    images=[visualization.render(v) for v in [r,z]]
    thumbs=[]
    for im in images:
        im=im.convert('RGB');im.thumbnail((1500,1500));thumbs.append(im)
    w=sum(im.width for im in thumbs);h=max(im.height for im in thumbs)+45;out=Image.new('RGB',(w,h),'#eeeeee');d=ImageDraw.Draw(out);x=0
    for im,label in zip(thumbs,['Original OXS','Adapted backstitch + knots']):
        d.text((x+12,15),label,fill='#333333');out.paste(im,(x,45));x+=im.width
    out.save(sys.argv[2],quality=94)
