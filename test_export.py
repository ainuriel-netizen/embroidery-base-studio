import core,tempfile,xml.etree.ElementTree as ET,ezdxf,trimesh
from pathlib import Path
p={'objects':[{'kind':'cross','x':0,'y':0,'pal':1}], 'palette':{1:{'color':'888888'}},'warnings':[]}
r=core.build(p,{'hole_edits':{'0,0':{'at':[0,0],'diameter':.8}}})
with tempfile.TemporaryDirectory() as t:
 core.export(r,t,True)
 assert trimesh.load(Path(t)/'front.stl').is_watertight
 assert any(abs(e.dxf.radius-.4)<1e-8 for e in ezdxf.readfile(Path(t)/'front.dxf').modelspace().query('CIRCLE'))
 assert any(abs(float(e.attrib['r'])-.4)<1e-8 for e in ET.parse(Path(t)/'front.svg').getroot().iter('{http://www.w3.org/2000/svg}circle'))
print('PASS: edited diameter exported in SVG/DXF; small STL watertight')
