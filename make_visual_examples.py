"""Generate examples using local OXS sources; source designs not distributed."""
import argparse,time
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
import core,visualization

def main():
    ap=argparse.ArgumentParser();ap.add_argument('advent');ap.add_argument('scottish');ap.add_argument('out');a=ap.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    for label,source in [('Advent',a.advent),('Scottish',a.scottish)]:
        p=core.parse(source);images=[]
        for mode in ['cross','original','bead/']:
            if label=='Advent' and mode=='original':
                ts={str(i):'bead/' for i,v in p['palette'].items() if v.get('number')=='3865'}
            else:ts={str(i):mode for i in p['palette']} if mode!='original' else {}
            s={'techniques':ts};r=core.build(p,s);t=time.monotonic();name={'cross':'thread','original':'mixed','bead/':'bead'}[mode];im=visualization.save(r,out/f'{label}_{name}.png',{'pixels_per_mm':12,'background':'#e9e9e9'});print(label,name,im.size,r['metrics']['holes'],f'{time.monotonic()-t:.2f}s',flush=True);images.append((name,im))
        for name,im in images:im.thumbnail((550,750),Image.Resampling.LANCZOS)
        w,h=max(im.width for _,im in images),max(im.height for _,im in images);comp=Image.new('RGB',(w*3+60,h+95),'#f8f8f8');d=ImageDraw.Draw(comp)
        try:font=ImageFont.truetype('DejaVuSans.ttf',22);titlefont=ImageFont.truetype('DejaVuSans.ttf',26)
        except OSError:font=titlefont=ImageFont.load_default()
        d.text((20,12),label+' — 14 ct / nominal 10/0',font=titlefont,fill='#222222')
        for i,(name,im) in enumerate(images):
            xx=15+i*(w+15);d.text((xx+5,51),name.capitalize(),font=font,fill='#222222');comp.paste(im,(xx+(w-im.width)//2,82))
        comp.save(out/f'{label}_comparison.jpg',quality=94)
if __name__=='__main__':main()
