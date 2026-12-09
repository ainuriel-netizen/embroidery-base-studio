"""Private regression fixture: supply your own unmodified Ключ.oxs file."""
import sys, xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
import core, visualization
import numpy as np

def verify(path):
    pattern=core.parse(path)
    assert Counter(o['kind'] for o in pattern['objects'])=={'cross':133,'half':193,'bead':267,'line':32}
    result=core.build(pattern)
    assert result['metrics']['holes']==659
    assert result['metrics']['holes_outside']==0
    assert result['metrics']['components']==1
    assert result['metrics']['cutouts']==0
    assert not any('Unsupported ornament' in w for w in result['warnings'])
    xy=set(map(tuple,result['xy'])); step=25.4/14
    root=ET.parse(path).getroot()
    tent=[e for e in root.findall('./ornaments_inc_knots_and_beads/object') if e.get('objecttype')=='tent']
    for e in tent:
        x,y=float(e.get('x1')),float(e.get('y1'))
        assert e.get('direction')=='1'
        assert {(round(x*step,8),round(y*step,8)),(round((x+1)*step,8),round((y+1)*step,8))}<=xy
    assert sum(o.get('mode')=='half'+chr(92) for o in result['adapted'])==193
    before=result['drilled'].wkb
    im=visualization.render(result,{'pixels_per_mm':18,'background':'#e9e9e9'})
    assert result['drilled'].wkb==before
    print('Key PASS: 193 tent stitches; 659 holes; 0 cutouts; all 386 endpoint references present; one connected part.')
    return result,im
if __name__=='__main__':
    r,im=verify(sys.argv[1]);print(r['metrics']);print('\n'.join(r['warnings']))
    if len(sys.argv)>2:im.save(sys.argv[2])
