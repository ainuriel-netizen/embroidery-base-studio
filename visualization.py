"""Read-only, deterministic orthographic embroidery preview, in physical mm.
No geometry/production changes. Nominal 10/0 rocaille: 2.3 x 1.5 mm.
"""
from functools import lru_cache
import math
import numpy as np
from PIL import Image, ImageDraw, ImageColor
import core

DEFAULTS=dict(base_color='#f4eee1',bead_diameter=2.3,bead_length=1.5,thread_width=.48,top_diagonal='/',background='transparent',pixels_per_mm=14)

def rgb(value):
    return ImageColor.getrgb(value)[:3]

def shade(color,light):
    color=np.asarray(color,dtype=np.float32)
    l=light[...,None]
    # Bright diffuse light and white specular highlight without changing hue too much.
    return np.clip(color*np.minimum(l,1)+(255-color)*np.maximum(l-1,0),0,255).astype('uint8')

def rgba(color,light,mask):
    a=np.empty((*mask.shape,4),dtype='uint8');a[:,:,:3]=shade(color,light);a[:,:,3]=mask.astype('uint8')*255
    return Image.fromarray(a,'RGBA')

@lru_cache(maxsize=64)
def thread_shape(dx,dy,width,scale):
    length=math.hypot(dx,dy);ux,uy=dx/length,dy/length;radius=width/2
    w=2*math.ceil((abs(dx)/2+radius+.08)*scale)+1;h=2*math.ceil((abs(dy)/2+radius+.08)*scale)+1
    x,y=np.meshgrid((np.arange(w)-w//2)/scale,(np.arange(h)-h//2)/scale)
    u=x*ux+y*uy;v=-x*uy+y*ux
    # Capsule, with a slightly rounded end and fibre highlights.
    q=np.maximum(np.abs(u)-length/2,0);r2=(q*q+v*v)/(radius*radius);mask=r2<=1
    z=np.sqrt(np.maximum(0,1-r2));normal=v/radius
    light=.61+.42*z-.13*normal*(ux-uy)+.09*np.cos(2*np.pi*(v/width*4.8+u/width*.18))+.022*np.sin(u*scale*.9+v*scale*.3)
    return light.astype('float32'),mask

@lru_cache(maxsize=256)
def thread_sprite(color,dx,dy,width,scale):
    light,mask=thread_shape(dx,dy,width,scale);return rgba(color,light,mask)

@lru_cache(maxsize=256)
def backstitch_sprite(color,dx,dy,width,scale):
    # Thin rounded thread, with a separate twisted-strand texture.
    light,mask=thread_shape(dx,dy,width,scale)
    h,w=mask.shape;x,y=np.meshgrid((np.arange(w)-w//2)/scale,(np.arange(h)-h//2)/scale)
    length=math.hypot(dx,dy);ux,uy=dx/length,dy/length
    u=x*ux+y*uy;v=-x*uy+y*ux
    twist=.10*np.cos(2*np.pi*(u/(width*1.8)+v/(width*.55)))
    return rgba(color,light+twist,mask)

@lru_cache(maxsize=128)
def knot_sprite(color,diameter,scale):
    # A rounded, wound thread bundle; shading rather than physical winding.
    radius=diameter/2;size=2*math.ceil((radius+.06)*scale)+1
    x,y=np.meshgrid((np.arange(size)-size//2)/(radius*scale),(np.arange(size)-size//2)/(radius*scale))
    xx=x*math.cos(.35)+y*math.sin(.35);yy=(-x*math.sin(.35)+y*math.cos(.35))/.87
    r=np.sqrt(xx*xx+yy*yy);theta=np.arctan2(yy,xx);mask=r<=1
    z=np.sqrt(np.maximum(0,1-r*r));phase=2*np.pi*(2.15*r-theta/(2*np.pi))
    ridges=(.10*np.cos(phase)+.045*np.sin(2*phase))*np.minimum(1,r*7)
    light=.55+.54*z-.16*(x+y)+ridges+.025*np.cos(phase*5)
    return rgba(color,light,mask)

@lru_cache(maxsize=16)
def bead_shape(diameter,length,angle,scale):
    # An elliptical torus with its bore along the stitch direction, slightly
    # tipped (12 degrees) for visible rounded ends. Orthographic z-buffer.
    R=diameter*.33;r=diameter/2-R;stretch=length/(2*r)
    size=2*math.ceil((max(diameter,length)/2+.15)*scale)+1
    x,y=np.meshgrid((np.arange(size)-size//2)/scale,(np.arange(size)-size//2)/scale)
    a=math.radians(angle);tilt=math.radians(12);ca,sa=math.cos(a),math.sin(a);ct,st=math.cos(tilt),math.sin(tilt)
    u=x*ca+y*sa;v=-x*sa+y*ca
    depth=np.full(x.shape,np.nan)
    bound=max(diameter,length)/2+.15
    for z in np.linspace(bound,-bound,max(80,math.ceil(bound*scale*5))):
        ax=(u*ct+z*st)/stretch;zz=-u*st+z*ct;rad=np.sqrt(v*v+zz*zz)
        hit=np.isnan(depth)&((rad-R)**2+ax*ax<=r*r)
        depth[hit]=z
    mask=np.isfinite(depth);z=np.nan_to_num(depth);ax=(u*ct+z*st)/stretch;zz=-u*st+z*ct;rad=np.maximum(np.sqrt(v*v+zz*zz),1e-8)
    gu=ax/stretch;gv=(rad-R)*v/rad;gz=(rad-R)*zz/rad
    nu=gu*ct-gz*st;nz=gu*st+gz*ct;nx=nu*ca-gv*sa;ny=nu*sa+gv*ca
    norm=np.maximum(np.sqrt(nx*nx+ny*ny+nz*nz),1e-8);nx/=norm;ny/=norm;nz/=norm
    diffuse=np.maximum(0,-.45*nx-.5*ny+.74*nz)
    spec=np.maximum(0,-.25*nx-.28*ny+.926*nz)**24
    light=.42+.68*diffuse+.55*spec
    return light.astype('float32'),mask

@lru_cache(maxsize=192)
def bead_sprite(color,diameter,length,angle,scale):
    light,mask=bead_shape(diameter,length,angle,scale);return rgba(color,light,mask)

def render(result,options=None):
    opt={**DEFAULTS,**(options or {})};base_color=rgb(opt['base_color']);ppm=float(opt['pixels_per_mm']);dia=float(opt['bead_diameter']);bl=float(opt['bead_length']);tw=float(opt['thread_width']);top=opt['top_diagonal']
    if not all(math.isfinite(v) for v in (ppm,dia,bl,tw)) or not (2<=ppm<=40 and .5<=dia<=6 and .3<=bl<=6 and .1<=tw<=.95) or top not in ('/','\\'):raise ValueError('Invalid visualization parameters')
    c=result['settings'];sx,sy=25.4/c['count_x'],25.4/c['count_y'];width=tw*min(sx,sy);scale=ppm*2
    g=result['base'];x0,y0,x1,y1=g.bounds
    # Include ornaments extending outside the base, without clipping them.
    for o in [*result['adapted'],*result.get('pending',[])]:
        x=o['x']*sx;y=o['y']*sy;pad=max(dia,bl,3 if o in result.get('pending',[]) else 0)/2+width
        x0=min(x0,x-pad);y0=min(y0,y-pad);x1=max(x1,x+sx+pad);y1=max(y1,y+sy+pad)
        if o['kind']=='line':x0=min(x0,o['x2']*sx-width);y0=min(y0,o['y2']*sy-width);x1=max(x1,o['x2']*sx+width);y1=max(y1,o['y2']*sy+width)
    x0-=2;y0-=2;x1+=2;y1+=2
    W,H=math.ceil((x1-x0)*ppm),math.ceil((y1-y0)*ppm)
    requested=ppm
    if W*H>8_000_000 or max(W,H)>10000:
        ppm=min(ppm,math.sqrt(8_000_000/((x1-x0)*(y1-y0))),10000/max(x1-x0,y1-y0))
        ppm=math.floor(ppm*100)/100
        while ppm>0:
            W,H=math.ceil((x1-x0)*ppm),math.ceil((y1-y0)*ppm)
            if W*H<=8_000_000 and max(W,H)<=10000:break
            ppm-=.01
        if ppm<2:raise ValueError('Схема слишком велика даже при 2 пикс/мм.')
        scale=ppm*2
    def pix(x,y):return (round((x-x0)*scale),round((y-y0)*scale))
    image=Image.new('RGBA',(W*2,H*2),(0,0,0,0));draw=ImageDraw.Draw(image)
    # Base silhouette and drilled holes are taken from the production result.
    # Draw polygonal geometry, including all attachment and manual holes.
    for p in core.polys(result['drilled']):
        draw.polygon([pix(x,y) for x,y in p.exterior.coords],fill=(*base_color,255))
        for ring in p.interiors:draw.polygon([pix(x,y) for x,y in ring.coords],fill=(0,0,0,0))
    def color(o):
        value=result['pattern']['palette'].get(o['pal'],{}).get('color','888888')
        try:return rgb('#'+value.lstrip('#'))
        except (ValueError,AttributeError):return (136,136,136)
    def paste(sprite,x,y):
        a,b=pix(x,y);image.alpha_composite(sprite,(a-sprite.width//2,b-sprite.height//2))
    def thread(x,y,x2,y2,col,w,back=False):
        dx=x2-x;dy=y2-y
        if math.hypot(dx,dy)<1e-8:return
        # Bound long line sprite memory; break long backstitch into sections only if necessary.
        if max(abs(dx),abs(dy))*scale>1800:
            n=math.ceil(max(abs(dx),abs(dy))*scale/1200)
            for i in range(n):thread(x+dx*i/n,y+dy*i/n,x+dx*(i+1)/n,y+dy*(i+1)/n,col,w,back)
            return
        paste((backstitch_sprite if back else thread_sprite)(col,round(dx,6),round(dy,6),round(w,5),scale),(x+x2)/2,(y+y2)/2)
    def diagonal(o,d):
        x=o['x']*sx;y=o['y']*sy
        if d=='/':thread(x,y+sy,x+sx,y,color(o),width)
        else:thread(x,y,x+sx,y+sy,color(o),width)
    cells=[o for o in result['adapted'] if o['kind'] not in ('line','knot')]
    # Understitches first, then the chosen visible upper diagonal.
    for o in cells:
        if o['mode']=='cross':diagonal(o,'\\' if top=='/' else '/')
        elif o['mode'].startswith('half'):diagonal(o,o['mode'][-1])
    for o in cells:
        if o['mode']=='cross':diagonal(o,top)
    for o in cells:
        if o['mode'].startswith('bead'):
            x=(o['x']+.5)*sx;y=(o['y']+.5)*sy;angle=math.degrees(math.atan2(-sy if o['mode'].endswith('/') else sy,sx))
            paste(bead_sprite(color(o),dia,bl,round(angle,5),scale),x,y)
    # Decorative stitches sit over the main stitch layer.
    for o in result['adapted']:
        x=o['x']*sx;y=o['y']*sy
        if o['kind']=='line':thread(x,y,o['x2']*sx,o['y2']*sy,color(o),width*.48,True)
        elif o['kind']=='knot':
            paste(knot_sprite(color(o),round(.54*min(sx,sy),6),scale),x,y)
    for o in result.get('pending',[]):
        a,b=pix((o['x']+.5)*sx,(o['y']+.5)*sy);r=scale*.65
        draw.ellipse((a-r,b-r,a+r,b+r),outline=(165,100,35,255),width=max(1,round(scale*.09)))
        draw.line((a-r,b-r,a+r,b+r),fill=(165,100,35,255),width=max(1,round(scale*.09)))
    image=image.resize((W,H),Image.Resampling.LANCZOS)
    if opt['background']!='transparent':
        bg=Image.new('RGBA',image.size,(*rgb(opt['background']),255));bg.alpha_composite(image);image=bg.convert('RGB')
    image.info.update(actual_ppm=ppm,requested_ppm=requested)
    return image

def save(result,path,options=None):
    opt={**DEFAULTS,**(options or {})};image=render(result,opt);dpi=image.info['actual_ppm']*25.4
    image.save(path,dpi=(dpi,dpi))
    return image
