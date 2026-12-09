"""Create an original, procedurally generated floral-geometric OXS demo."""
from pathlib import Path
import xml.etree.ElementTree as ET

root = ET.Element('chart')
ET.SubElement(root,'properties',chartwidth='41',chartheight='41',stitchesperinch='14')
palette = ET.SubElement(root,'palette')
for i,col in [(1,'175A5A'),(2,'D28F45'),(3,'8C4F76')]:
    ET.SubElement(palette,'palette_item',index=str(i),color=col,number=f'Demo {i}')
full = ET.SubElement(root,'fullstitches')
used = {}
def place(x,y,color):
    if 0 <= x < 41 and 0 <= y < 41:
        used[(x,y)] = color
# Original eightfold symmetric botanical compass motif with open spaces.
for x in range(41):
    for y in range(41):
        dx=abs(x-20);dy=abs(y-20);man=dx+dy
        if 3<=man<=5:place(x,y,3)
        if 13<=man<=15 and (dx<=3 or dy<=3):place(x,y,1)
        if 20<=man<=22 and (dx<=2 or dy<=2):place(x,y,2)
        if 10<=max(dx,dy)<=12 and abs(dx-dy)<=1:place(x,y,1)
        if dx in (6,7) and dy in (6,7):place(x,y,2)
        if dx==dy and 15<=dx<=17:place(x,y,3)
        if (dx,dy) in ((0,8),(8,0),(0,9),(9,0)):place(x,y,2)
for (x,y),c in sorted(used.items()): ET.SubElement(full,'stitch',x=str(x),y=str(y),palindex=str(c))
ET.SubElement(root,'backstitches')
out=Path(__file__).parent/'original_compass_demo.oxs'
ET.ElementTree(root).write(out,encoding='utf-8',xml_declaration=True)
print(f'Created {out} ({len(used)} stitches)')
