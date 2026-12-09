import unittest, tempfile, json, math, time, sys, os
from pathlib import Path
from unittest.mock import patch
import xml.etree.ElementTree as ET
import numpy as np
import core

def pattern(cells):
    return {'objects':[dict(kind='cross',x=x,y=y,pal=1) for x,y in cells], 'palette':{1:{'color':'447755','number':'Test'}},'warnings':[]}

def fixture(path):
    r=ET.Element('chart'); ET.SubElement(r,'properties',chartwidth='12',chartheight='12',stitchesperinch='14'); p=ET.SubElement(r,'palette'); ET.SubElement(p,'palette_item',index='1',color='447755',number='Test'); f=ET.SubElement(r,'fullstitches')
    for x in range(12):
        for y in range(12):
            if min(x,y,11-x,11-y)<2: ET.SubElement(f,'stitch',x=str(x),y=str(y),palindex='1')
    ET.SubElement(r,'backstitches'); ET.ElementTree(r).write(path,encoding='utf-8',xml_declaration=True)

class CoreTests(unittest.TestCase):
    def test_tent_import_and_geometry(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'tent.oxs'
            path.write_text('<chart><properties/><palette><palette_item index="1" color="447755"/></palette><ornaments_inc_knots_and_beads><object objecttype="tent" x1="2" y1="3" palindex="1" direction="1"/><object objecttype="tent" x1="4" y1="3" palindex="1" direction="2"/></ornaments_inc_knots_and_beads></chart>',encoding='utf8')
            p=core.parse(path);self.assertEqual([o['kind'] for o in p['objects']],['half','half']);self.assertFalse(p['warnings'])
            r=core.build(p,{'count_x':12.5,'count_y':18});sx,sy=25.4/12.5,25.4/18
            expected=sorted([(2*sx,3*sy),(3*sx,4*sy),(4*sx,4*sy),(5*sx,3*sy)])
            self.assertTrue(np.allclose(r['xy'],expected));self.assertEqual(r['metrics']['holes_outside'],0)
            self.assertEqual([o['mode'] for o in r['adapted']],['half'+chr(92),'half/'])
            self.assertEqual(core.build(p,{'techniques':{'1':'cross'}})['metrics']['holes'],8)
            self.assertEqual(core.build(p,{'techniques':{'1':'bead/'}})['metrics']['holes'],4)
            path.write_text(path.read_text().replace('direction="1"','direction="9"'),encoding='utf8');p=core.parse(path);self.assertEqual(len(p['objects']),1);self.assertIn('Unsupported tent direction',p['warnings'][0])
    def test_tent_shared(self):
        p=pattern([(0,0)]);p['objects'].append(dict(kind='half',x=1,y=0,pal=1,direction='/'))
        self.assertEqual(core.build(p)['metrics']['holes'],5)
    def test_half_policy_precedence(self):
        p=pattern([]);p['palette'][2]={'color':'aa5533'};p['objects']=[dict(kind='half',x=i*2,y=0,pal=1 if i<3 else 2,direction=chr(92)) for i in range(4)]
        hp={'global':'/','palette':{'1':chr(92)},'region':{'1':'/','2':'original'},'source':core.half_source(p)}
        r=core.build(p,{'half_policy':hp});self.assertEqual([o['mode'] for o in r['adapted']],['half'+chr(92),'half/','half'+chr(92),'half/'])
        step=25.4/14;xy=set(map(tuple,r['xy']))
        for i,o in enumerate(r['adapted']):
            x=o['x'];offsets=[(0,1),(1,0)] if o['mode'].endswith('/') else [(0,0),(1,1)]
            self.assertTrue({(round((x+a)*step,8),round(b*step,8)) for a,b in offsets}<=xy)
        self.assertEqual([o['direction'] for o in p['objects']],[chr(92)]*4)
        with self.assertRaises(ValueError):core.build(p,{'half_policy':{**hp,'source':'wrong'}})
        with self.assertRaises(ValueError):core.build(p,{'half_policy':{'global':'invalid'}})
    def test_half_universal(self):
        p=pattern([]);p['objects']=[dict(kind='half',x=0,y=0,pal=1,direction='/')];r=core.build(p);u=core.build(p,{'half_policy':{'global':chr(92),'universal':True}})
        self.assertEqual(u['metrics']['holes'],4);self.assertEqual(u['adapted'][0]['mode'],'half'+chr(92));self.assertEqual(r['base'].wkb,u['base'].wkb)
        self.assertEqual(core.build(p,{'half_policy':{'universal':True},'techniques':{'1':'bead/'}})['metrics']['holes'],2)
        c=pattern([(0,0)]);self.assertEqual(core.build(c,{'techniques':{'1':'half/'},'half_policy':{'universal':True}})['metrics']['holes'],4)
    def test_knot_proposal_and_approval(self):
        from knot_adaptation import proposals
        p=pattern([(0,0)]);p['objects'].append(dict(kind='knot',x=.2,y=.1,pal=1));r=core.build(p);q=proposals(r)[0];self.assertEqual(q['candidates'][0]['action'],'reuse');self.assertEqual(r['knots'][0]['status'],'manual_off_grid')
        kp={'source':core.half_source(p),'edits':{'1':q['candidates'][0]}};a=core.build(p,{'knot_policy':kp});self.assertEqual(a['knots'][0]['status'],'shared');self.assertEqual(a['metrics']['holes'],4);self.assertEqual(p['objects'][1]['x'],.2);self.assertEqual(a['drilled'].wkb,r['drilled'].wkb)
        with self.assertRaises(ValueError):core.build(p,{'knot_policy':{**kp,'source':'wrong'}})
    def test_knot_add_and_conflict(self):
        from knot_adaptation import proposals
        p=pattern([(0,0)]);p['objects'].append(dict(kind='knot',x=-1,y=0,pal=1));r=core.build(p,{'outer':4});q=proposals(r)[0];self.assertEqual(q['candidates'][0]['action'],'add');kp={'source':core.half_source(p),'edits':{'1':q['candidates'][0]}};a=core.build(p,{'outer':4,'knot_policy':kp});self.assertEqual(a['metrics']['holes'],5)
        kp['edits']['1']={'at':[.5,.5],'action':'add'}
        with self.assertRaises(ValueError):core.build(p,{'outer':4,'knot_policy':kp})
    def test_knot_global_assignment(self):
        from knot_adaptation import allocate,target_key
        def v(x,d):return dict(at=[x,0],action='reuse',distance_mm=d)
        rows=[dict(index=1,candidates=[v(0,.1),v(1,.2)]),dict(index=2,candidates=[v(0,.1)])]
        a=allocate(rows);self.assertEqual(len(a),2);self.assertEqual(a['1']['at'],[1,0]);self.assertEqual(len({target_key(q['at']) for q in a.values()}),2)
        self.assertEqual(len(allocate(rows,{'1':v(0,.1)})),1)
        p=pattern([(0,0)]);p['objects'] += [dict(kind='knot',x=.2,y=0,pal=1),dict(kind='knot',x=.3,y=0,pal=1)]
        with self.assertRaises(ValueError):core.build(p,{'knot_policy':{'source':core.half_source(p),'edits':{'1':v(0,.1),'2':v(0,.1)}}})
    def test_back_adaptation(self):
        from backstitch_adaptation import plan,grid,endpoints
        p=pattern([(0,0),(1,0),(2,0)]);p['objects'] += [dict(kind='line',x=0,y=0,x2=.5,y2=.5,pal=1),dict(kind='line',x=.5,y=.5,x2=2,y2=1,pal=1)]
        r=core.build(p);self.assertEqual(r['fractional_lines'],2);step=25.4/14
        edits,u=plan(p,r['settings'],r['xy']/step);self.assertFalse(u);policy={'source':core.half_source(p),'edits':edits};a=core.build(p,{'back_policy':policy});self.assertEqual(a['fractional_lines'],0)
        lines=[o for o in a['adapted'] if o['kind']=='line'];self.assertEqual(endpoints(lines[0])[1],endpoints(lines[1])[0]);self.assertTrue(all(grid(q) for o in lines for q in endpoints(o)));self.assertEqual(p['objects'][-1]['x'],.5)
        with self.assertRaises(ValueError):core.build(p,{'back_policy':{**policy,'edits':{'0.5,0.5':[0,0]}}})
    def test_back_merge_preserves_line(self):
        from backstitch_adaptation import plan, endpoints
        p=pattern([(0,0),(1,0),(2,0)])
        p['objects'] += [dict(kind='line',x=0,y=0,x2=.5,y2=0,pal=1),dict(kind='line',x=.5,y=0,x2=2,y2=0,pal=1)]
        r=core.build(p);ed,u=plan(p,r['settings'],r['xy']/(25.4/14));self.assertEqual(ed,{'0.5,0':None});self.assertFalse(u)
        a=core.build(p,{'back_policy':{'source':core.half_source(p),'edits':ed}})
        self.assertEqual(a['fractional_lines'],0);self.assertEqual(a['metrics']['holes'],r['metrics']['holes']-1)
        self.assertEqual(set(endpoints([o for o in a['adapted'] if o['kind']=='line'][0])),{(0,0),(2,0)})
        self.assertEqual(len(p['objects']),5)
    def test_back_extend_preserves_angle(self):
        from backstitch_adaptation import plan, endpoints
        p=pattern([(0,0),(1,0),(2,0)])
        p['objects'] += [dict(kind='line',x=0,y=0,x2=1.5,y2=.5,pal=1),dict(kind='line',x=0,y=1,x2=2,y2=1,pal=1)]
        # An exact continuation exists within one step for a diagonal with slope 1.
        p['objects'][-2].update(x2=0.5,y2=0.5)
        r=core.build(p);ed,u=plan(p,r['settings'],r['xy']/(25.4/14));self.assertEqual(ed,{'0.5,0.5':[1,1]});self.assertFalse(u)
        a=core.build(p,{'back_policy':{'source':core.half_source(p),'edits':ed}})
        self.assertEqual(endpoints([o for o in a['adapted'] if o['kind']=='line'][-1]),((0,1),(2,1)))
    def test_back_merge_protect_junctions_and_colors(self):
        from backstitch_adaptation import plan
        p=pattern([(0,0),(1,0)]);p['palette'][2]={'color':'aa5533'}
        p['objects'] += [dict(kind='line',x=0,y=0,x2=.5,y2=0,pal=1),dict(kind='line',x=.5,y=0,x2=2,y2=0,pal=2)]
        r=core.build(p);ed,u=plan(p,r['settings']);self.assertIsNotNone(ed['0.5,0'])
        with self.assertRaises(ValueError):core.build(p,{'back_policy':{'source':core.half_source(p),'edits':{'0.5,0':None}}})
    def test_single_cross(self):
        r=core.build(pattern([(0,0)])); self.assertEqual(r['metrics']['holes'],4); self.assertEqual(r['metrics']['components'],1); self.assertEqual(r['metrics']['holes_outside'],0)
    def test_shared_holes(self): self.assertEqual(core.build(pattern([(0,0),(1,0)]))['metrics']['holes'],6)
    def test_techniques(self):
        for mode,expected in [('cross',4),('bead/',2),('bead\\',2),('half/',2),('half\\',2)]:
            with self.subTest(mode=mode): self.assertEqual(core.build(pattern([(0,0)]),{'techniques':{'1':mode}})['metrics']['holes'],expected)
    def test_diagonal_coordinates(self):
        a=core.build(pattern([(0,0)]),{'techniques':{'1':'bead/'}})['xy']; b=core.build(pattern([(0,0)]),{'techniques':{'1':'bead\\'}})['xy']; self.assertTrue(np.allclose(a,[[0,25.4/14],[25.4/14,0]])); self.assertTrue(np.allclose(b,[[0,0],[25.4/14,25.4/14]]))
    def test_fractional_anisotropic_count(self):
        r=core.build(pattern([(0,0)]),{'count_x':14.5,'count_y':18}); self.assertAlmostEqual(np.ptp(r['xy'][:,0]),25.4/14.5); self.assertAlmostEqual(np.ptp(r['xy'][:,1]),25.4/18)
    def test_invalid_dimensions(self):
        for k,v in [('count_x',0),('diameter',-1),('thickness',0),('outer',-1),('count_y',float('nan'))]:
            with self.subTest(k=k):
                with self.assertRaises((ValueError,ZeroDivisionError)): core.build(pattern([(0,0)]),{k:v})
    def test_empty_pattern(self):
        with self.assertRaises(ValueError): core.build(pattern([]))
    def test_cutouts(self):
        p=pattern([(x,y) for x in range(12) for y in range(12) if min(x,y,11-x,11-y)<2]); a=core.build(p); b=core.build(p,{'exclude':[1]}); self.assertEqual(a['metrics']['cutouts'],1); self.assertEqual(b['metrics']['cutouts'],0); self.assertGreater(b['metrics']['area_mm2'],a['metrics']['area_mm2'])
    def test_manual_edit(self):
        r=core.build(pattern([(0,0)]),{'hole_edits':{'0,0':{'at':[.1,.1],'diameter':.8},'1,1':None,'2,0':{'at':[2,0],'diameter':.6}}}); self.assertEqual(r['metrics']['holes'],4); self.assertTrue(np.any(np.isclose(r['radii'],.3))); self.assertTrue(np.any(np.isclose(r['radii'],.4)))
    def test_overlap_warning(self): self.assertLess(core.build(pattern([(0,0)]),{'diameter':2})['metrics']['nearest_web_mm'],0)
    def test_outside_warning(self): self.assertEqual(core.build(pattern([(0,0)]),{'hole_edits':{'5,5':{'at':[5,5],'diameter':1}}})['metrics']['holes_outside'],1)
    def test_parse_unicode_and_bad_xml(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'Тест с пробелом.oxs'; fixture(p); self.assertEqual(len(core.parse(p)['objects']),80); p.write_text('<bad');
            with self.assertRaises(ET.ParseError): core.parse(p)
    def test_knot_import_and_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.oxs';fixture(p);tree=ET.parse(p);root=tree.getroot();root.find('properties').set('charttitle','Åæèê ñ êëóáêîì'); ornaments=ET.SubElement(root,'ornaments_inc_knots_and_beads');ET.SubElement(ornaments,'object',objecttype='knot',x1='1',y1='1',palindex='1');tree.write(p,encoding='utf-8');parsed=core.parse(p)
            self.assertEqual(parsed['properties']['charttitle'],'Ежик с клубком');self.assertEqual(parsed['original_properties']['charttitle'],'Åæèê ñ êëóáêîì');self.assertEqual(parsed['objects'][-1]['kind'],'knot');self.assertEqual(parsed['objects'][-1]['x'],1);self.assertFalse(parsed['warnings']);self.assertEqual(core.repair_metadata('Café'),'Café');self.assertEqual(core.repair_metadata('Кролик'),'Кролик')
    def test_knot_shared(self):
        p=pattern([(0,0),(1,0),(0,1),(1,1)]); a=core.build(p);p['objects'].append(dict(kind='knot',x=1,y=1,pal=1));b=core.build(p);self.assertEqual(b['knots'][0]['status'],'shared');self.assertTrue(np.array_equal(a['xy'],b['xy']));self.assertTrue(a['drilled'].equals(b['drilled']));self.assertEqual(b['adapted'][-1]['kind'],'knot')
    def test_knot_unresolved_and_manual(self):
        p=pattern([(0,0)]);p['objects'] += [dict(kind='knot',x=2,y=1,pal=1),dict(kind='knot',x=.5,y=.5,pal=1),dict(kind='knot',x=0,y=0,pal=1)];a=core.build(p);self.assertEqual([o['status'] for o in a['knots']],['manual_grid','manual_off_grid','shared']);self.assertEqual(a['metrics']['holes'],4);b=core.build(p,{'hole_edits':{'2,1':{'at':[2,1],'diameter':.6},'0,0':None}});self.assertEqual([o['status'] for o in b['knots']],['shared','manual_off_grid','manual_grid']);self.assertTrue(any('off grid' in w for w in b['warnings']))
    def test_knot_only(self):
        p=pattern([]);p['objects']=[dict(kind='knot',x=1,y=1,pal=1)];a=core.build(p);self.assertEqual(a['metrics']['holes'],0);self.assertEqual(a['knots'][0]['status'],'manual_grid')
    def test_local_risks(self):
        r=core.build(pattern([(0,0)]),{'count_x':18,'count_y':18,'outer':.8})
        self.assertAlmostEqual(r['metrics']['nearest_web_mm'],25.4/18-1,places=6)
        self.assertEqual(len(r['risks']['web']),4)
        self.assertTrue(all(0<q['gap_mm']<.7 for q in r['risks']['web']))
        self.assertEqual(len(r['risks']['edge']),4)
        b=core.build(pattern([(0,0)]),{'diameter':2})
        self.assertTrue(any(q['gap_mm']<0 for q in b['risks']['web']))
        p=pattern([]);p['objects']=[dict(kind='knot',x=1,y=1,pal=1)]
        self.assertEqual(core.build(p)['risks']['edge'],[])
    def test_variable_radius_risks(self):
        r=core.build(pattern([(0,0),(1,0)]),{'hole_edits':{'0,0':{'at':[0,0],'diameter':2.4}}})
        expected=[]
        for i,(a,ra) in enumerate(zip(r['xy'],r['radii'])):
            for j in range(i+1,len(r['xy'])):
                gap=float(np.linalg.norm(a-r['xy'][j])-ra-r['radii'][j])
                if gap<.7:expected.append((i,j,gap))
        self.assertEqual([(q['i'],q['j']) for q in r['risks']['web']],[(i,j) for i,j,gap in expected]);self.assertTrue(np.allclose([q['gap_mm'] for q in r['risks']['web']],[g for i,j,g in expected]))
    def test_exports(self):
        import ezdxf,trimesh
        r=core.build(pattern([(0,0),(1,0)]),{'thickness':1.2,'hole_edits':{'0,0':{'at':[0,0],'diameter':.8}}})
        with tempfile.TemporaryDirectory() as d:
            core.export(r,d,True); d=Path(d)
            for name,n in [('front',6),('back',0)]:
                svg=ET.parse(d/f'{name}.svg').getroot(); self.assertEqual(len(list(svg.iter('{http://www.w3.org/2000/svg}circle'))),n)
                dx=ezdxf.readfile(d/f'{name}.dxf'); self.assertEqual(dx.units,4); self.assertEqual(len(dx.modelspace().query('CIRCLE')),n); self.assertTrue(all(e.closed for e in dx.modelspace().query('LWPOLYLINE')))
                mesh=trimesh.load(d/f'{name}.stl'); self.assertTrue(mesh.is_watertight); self.assertTrue(mesh.is_winding_consistent); self.assertAlmostEqual(mesh.extents[2],1.2,places=5); self.assertAlmostEqual(mesh.volume,(r['drilled'] if name=='front' else r['base']).area*1.2,places=2)

class ProductionTests(unittest.TestCase):
    def test_attachment(self):
        p=pattern([(0,0)]);r=core.build(p,{'attachments':[dict(at=[.5,-2],outer_diameter=6,hole_diameter=2)]});self.assertEqual(r['metrics']['holes'],5);self.assertEqual(r['metrics']['components'],1);self.assertEqual(r['metrics']['holes_outside'],0)
        with tempfile.TemporaryDirectory() as d:
            core.export(r,d,True);self.assertEqual(len(list(ET.parse(Path(d)/'back.svg').getroot().iter('{http://www.w3.org/2000/svg}circle'))),1)
    def test_kerf(self):
        r=core.build(pattern([(0,0)]),{'profile':'LASER','kerf':.2})
        with tempfile.TemporaryDirectory() as d:
            core.export(r,d);a=next(ET.parse(Path(d)/'front_laser.svg').getroot().iter('{http://www.w3.org/2000/svg}circle'));self.assertAlmostEqual(float(a.get('r')),.4)
    def test_bundle(self):
        import production
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'test.oxs';fixture(p);r=core.build(core.parse(p));z=Path(d)/'package.zip';production.bundle(r,p.read_text(),p.name,z);self.assertTrue(production.compare(z)['pass_all'])

    def test_profiles(self):
        import production
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'profile.json';c={**core.DEFAULT,'profile':'LASER','kerf':.12,'diameter':.9,'thickness':1.2,'density':1.1,'attachments':[{'at':[0,0]}]}
            production.save_profile(f,c);r=production.load_profile(f)
            self.assertEqual(r,{k:c[k] for k in production.PROFILE_FIELDS});self.assertNotIn('attachments',r)
            bad=json.loads(f.read_text());bad['settings']['diameter']=-1
            with self.assertRaises(ValueError):production.validate_profile(bad)
    def test_calibration_specs(self):
        import calibration
        rows=list(calibration.specs());self.assertEqual(len(rows),8)
        self.assertEqual([r[3] for r in rows if r[0].startswith('C')],[.6,.8,1,1.2,1.5])
        a,b=rows[:2];self.assertEqual(len(a[4]),210);self.assertEqual(len(b[4]),245)
        self.assertAlmostEqual(b[4][56][0]-b[4][49][0],25.4/12.5,places=8)
    def test_calibration_export(self):
        import calibration
        with tempfile.TemporaryDirectory() as d:
            rows=calibration.generate(d);self.assertEqual(len(rows),8)
            for ext in ('STL','SVG','DXF'):self.assertEqual(len(list((Path(d)/ext).glob('*'))),8)
            self.assertTrue(all(r['watertight'] for r in rows));self.assertAlmostEqual(rows[-1]['min_edge_mm'],.3);self.assertAlmostEqual(rows[-1]['min_web_mm'],25.4/28-.8,places=6)

class GuiTests(unittest.TestCase):
    def test_editor_workflow(self):
        import tkinter as tk
        from app import Studio
        from types import SimpleNamespace
        try: root=tk.Tk()
        except tk.TclError as e: self.skipTest(str(e))
        errors=[]; root.report_callback_exception=lambda *a:errors.append(str(a[1])); a=Studio(root); root.update()
        def wait():
            end=time.monotonic()+45
            while a.busy and time.monotonic()<end: root.update(); time.sleep(.02)
            self.assertFalse(a.busy); self.assertFalse(a.dirty); self.assertFalse(errors,errors)
        def widgets(w):
            for c in w.winfo_children(): yield c; yield from widgets(c)
        def button(label): return next(w for w in widgets(root) if w.winfo_class()=='TButton' and w.cget('text')==label)
        def event(x,y):
            u,v=a.screen(x,y); return SimpleNamespace(x=u-a.canvas.canvasx(0),y=v-a.canvas.canvasy(0))
        try:
            with tempfile.TemporaryDirectory() as td, patch('app.messagebox.showerror',side_effect=AssertionError), patch('app.messagebox.showinfo'), patch('app.messagebox.askyesno',return_value=True):
                p=Path(td)/'Тест.oxs'; fixture(p); tree=ET.parse(p); ornaments=ET.SubElement(tree.getroot(),'ornaments_inc_knots_and_beads'); ET.SubElement(ornaments,'object',objecttype='knot',x1='1',y1='1',palindex='1'); tree.write(p,encoding='utf-8')
                with patch('app.filedialog.askopenfilename',return_value=str(p)): button('Открыть OXS').invoke()
                wait(); n=a.result['metrics']['holes']; self.assertEqual(a.result['metrics']['cutouts'],1)
                for layer in ['Контур','Вышивка','Исходная схема','Основа + отверстия']: a.layer.set(layer); a.draw(); self.assertTrue(a.canvas.find_all())
                a.layer.set('Вышивка'); a.draw(); self.assertEqual(len(a.canvas.find_withtag('knot')),1); a.layer.set('Основа + отверстия'); a.draw()
                old=a.mm_scale; button('+').invoke(); self.assertGreater(a.mm_scale,old); button('−').invoke(); button('Вписать').invoke()
                q=a.result['candidates'][0][1]; a.click(event(q.x,q.y)); wait(); self.assertEqual(a.result['metrics']['cutouts'],0)
                button('↶ Отменить').invoke(); wait(); self.assertEqual(a.result['metrics']['cutouts'],1); button('↷ Повторить').invoke(); wait(); self.assertEqual(a.result['metrics']['cutouts'],0)
                a.mm_scale=40; a.draw(); a.snap.set(False); xy=a.result['xy'][0].copy(); a.tool.set('Диаметр')
                with patch('app.simpledialog.askfloat',return_value=.8): a.click(event(*xy))
                wait(); self.assertAlmostEqual(min(a.result['radii']),.4)
                a.tool.set('Переместить'); a.click(event(*xy)); a.release(event(*(xy+[.15,.1]))); wait(); self.assertLess(np.min(np.linalg.norm(a.result['xy']-(xy+[.15,.1]),axis=1)),.001)
                a.tool.set('Добавить'); s=25.4/14; a.click(event(5*s,5*s)); wait(); self.assertEqual(a.result['metrics']['holes'],n+1)
                a.tool.set('Удалить'); a.click(event(5*s,5*s)); wait(); self.assertEqual(a.result['metrics']['holes'],n)
                ebs=Path(td)/'project.ebs'; before=a.result['xy'].copy()
                with patch('app.filedialog.asksaveasfilename',return_value=str(ebs)): button('Сохранить проект').invoke()
                with patch('app.filedialog.askopenfilename',return_value=str(ebs)): button('Открыть проект').invoke()
                wait(); self.assertTrue(np.allclose(before,a.result['xy'])); self.assertAlmostEqual(min(a.result['radii']),.4)
                button('Сброс ручных правок').invoke(); wait(); self.assertEqual(a.result['metrics']['cutouts'],1)
                button('Все цвета → бисер /').invoke(); button('Пересчитать основу').invoke(); wait(); self.assertLess(a.result['metrics']['holes'],n)
                with patch('app.filedialog.askdirectory',return_value=td): button('Экспорт основы и задника…').invoke()
                wait(); self.assertTrue(list(Path(td).glob('*_base/front.svg')))
                button('Стандартные параметры').invoke(); button('Пересчитать основу').invoke(); wait(); self.assertEqual(a.result['metrics']['holes'],n)
        finally: root.after_cancel(a.poll_id);root.destroy()

    def test_half_policy_gui(self):
        import tkinter as tk
        from app import Studio
        from types import SimpleNamespace
        root=tk.Tk();a=Studio(root);root.update();errors=[];root.report_callback_exception=lambda *e:errors.append(str(e[1]))
        def wait():
            end=time.monotonic()+45
            while a.busy and time.monotonic()<end:root.update();time.sleep(.02)
            self.assertFalse(a.busy);self.assertFalse(a.dirty);self.assertFalse(errors,errors)
        def event(x,y):
            u,v=a.screen(x,y);return SimpleNamespace(x=u-a.canvas.canvasx(0),y=v-a.canvas.canvasy(0))
        try:
            with tempfile.TemporaryDirectory() as td,patch('app.messagebox.showerror',side_effect=AssertionError):
                p=Path(td)/'half.oxs';p.write_text('<chart><properties/><palette><palette_item index="1" color="447755"/></palette><ornaments_inc_knots_and_beads><object objecttype="tent" x1="0" y1="0" palindex="1" direction="1"/><object objecttype="tent" x1="2" y1="0" palindex="1" direction="2"/></ornaments_inc_knots_and_beads></chart>',encoding='utf8');a.open_path(p);wait()
                a.half_dialog();root.update();win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));win.destroy()
                self.assertTrue(a.apply_half_policy({'global':'/','universal':True}));wait();self.assertEqual(a.result['metrics']['holes'],8)
                a.layer.set('Вышивка');a.tool.set('Полукрест: участок');a.draw();step=25.4/14
                with patch.object(a,'half_region_dialog',wraps=a.half_region_dialog) as select:
                    a.click(event(0,0));a.half_drag(event(step,step));a.release(event(step,step));root.update();select.assert_called_once()
                win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));next(w for w in win.winfo_children() if w.winfo_class()=='TButton' and w.cget('text')=='Диагональ '+chr(92)).invoke();wait()
                self.assertEqual([o['mode'] for o in a.result['adapted']],['half'+chr(92),'half/']);a.undo();wait();self.assertEqual(a.result['adapted'][0]['mode'],'half/');a.redo();wait();self.assertEqual(a.result['adapted'][0]['mode'],'half'+chr(92))
                dest=Path(td)/'test.ebs'
                with patch('app.filedialog.asksaveasfilename',return_value=str(dest)):a.save_project()
                with patch('app.filedialog.askopenfilename',return_value=str(dest)):a.open_project()
                wait();self.assertEqual(a.result['adapted'][0]['mode'],'half'+chr(92));self.assertEqual(a.result['metrics']['holes'],8)
        finally:root.after_cancel(a.poll_id);root.destroy()

    def test_adaptation_gui(self):
        import tkinter as tk
        from app import Studio
        root=tk.Tk();a=Studio(root);root.update();errors=[];root.report_callback_exception=lambda *e:errors.append(str(e[1]))
        def wait():
            end=time.monotonic()+60
            while a.busy and time.monotonic()<end:root.update();time.sleep(.02)
            root.update();self.assertFalse(a.busy);self.assertFalse(a.dirty);self.assertFalse(errors,errors)
        def button(win,text):return next(w for w in win.winfo_children() if w.winfo_class()=='TButton' and w.cget('text')==text)
        try:
            with tempfile.TemporaryDirectory() as td,patch('app.messagebox.showerror',side_effect=AssertionError),patch('app.messagebox.showwarning',side_effect=AssertionError):
                p=Path(td)/'adapt.oxs';fixture(p);tree=ET.parse(p);r=tree.getroot();ET.SubElement(r.find('backstitches'),'backstitch',x1='0.5',y1='0.5',x2='2',y2='1',palindex='1');o=ET.SubElement(r,'ornaments_inc_knots_and_beads');ET.SubElement(o,'object',objecttype='knot',x1='.2',y1='0',palindex='1');ET.SubElement(o,'object',objecttype='knot',x1='.3',y1='0',palindex='1');tree.write(p,encoding='utf8');a.open_path(p);wait()
                a.back_dialog();root.update();win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));bar=next(w for w in win.winfo_children() if w.winfo_class()=='TFrame' and any(c.winfo_class()=='TButton' for c in w.winfo_children()));button(bar,'Применить выбранные').invoke();wait();self.assertEqual(a.result['fractional_lines'],0)
                a.knot_dialog();root.update();win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));button(win,'Принять свободные существующие проколы').invoke();root.update();button(win,'Применить и пересчитать').invoke();wait();self.assertEqual(sum(o['status']=='shared' for o in a.result['knots']),1)
                a.undo();wait();self.assertFalse(a.result['settings']['knot_policy']);a.redo();wait();self.assertTrue(a.result['settings']['knot_policy'])
                dest=Path(td)/'test.ebs'
                with patch('app.filedialog.asksaveasfilename',return_value=str(dest)):a.save_project()
                with patch('app.filedialog.askopenfilename',return_value=str(dest)):a.open_project()
                wait();self.assertEqual(a.result['fractional_lines'],0);self.assertTrue(a.result['settings']['knot_policy'])
        finally:root.after_cancel(a.poll_id);root.destroy()

    def test_production_gui(self):
        import tkinter as tk
        from app import Studio
        from types import SimpleNamespace
        try:root=tk.Tk()
        except tk.TclError as e:self.skipTest(str(e))
        errors=[];root.report_callback_exception=lambda *a:errors.append(str(a[1]));a=Studio(root);root.update()
        def wait(require_clean=True):
            end=time.monotonic()+90
            while a.busy and time.monotonic()<end:root.update();time.sleep(.02)
            root.update();self.assertFalse(a.busy);self.assertFalse(errors,errors)
            if require_clean:self.assertFalse(a.dirty)
        def event(x,y):
            u,v=a.screen(x,y);return SimpleNamespace(x=u-a.canvas.canvasx(0),y=v-a.canvas.canvasy(0))
        try:
            with tempfile.TemporaryDirectory() as td,patch('app.messagebox.showerror',side_effect=AssertionError),patch('app.messagebox.showinfo'),patch('app.messagebox.showwarning',side_effect=AssertionError):
                p=Path(td)/'sample.oxs';fixture(p);a.open_path(p);wait()
                a.count_preset.set('12.5');a.preset_box.event_generate('<<ComboboxSelected>>');root.update();a.calculate();wait();self.assertEqual(a.result['settings']['count_x'],12.5);self.assertEqual(a.result['settings']['count_y'],12.5)
                a.link.set(False);a.vars['count_y'].set('18');a.count_preset.set('14');a.apply_count_preset();a.calculate();wait();self.assertEqual(a.result['settings']['count_y'],18)
                a.show_risks.set(True);a.draw();self.assertTrue(a.canvas.find_withtag('web_risk'))
                n=a.result['metrics']['holes'];a.snap.set(False);x0,y0,x1,y1=a.result['base'].bounds;xx=(x0+x1)/2;yy=y0-.5
                a.tool.set('Ушко')
                with patch('app.simpledialog.askfloat',side_effect=[5.,1.5]):a.click(event(xx,yy))
                wait();self.assertEqual(len(a.result['attachment_holes']),1);self.assertEqual(a.result['metrics']['holes'],n+1)
                a.undo();wait();self.assertFalse(a.result['attachment_holes']);a.redo();wait();self.assertEqual(len(a.result['attachment_holes']),1)
                a.tool.set('Убрать крепление');a.click(event(xx,yy));wait();self.assertFalse(a.result['attachment_holes'])
                a.tool.set('Бахрома')
                with patch('app.simpledialog.askfloat',side_effect=[3.,.8]):a.click(event(xx,yy))
                wait();self.assertEqual(len(a.result['attachment_holes']),1)
                profile=Path(td)/'profile.json'
                with patch('app.filedialog.asksaveasfilename',return_value=str(profile)):a.save_production_profile()
                self.assertTrue(profile.exists());a.vars['diameter'].set('.8');a.calculate();wait()
                with patch('app.filedialog.askopenfilename',return_value=str(profile)):a.load_production_profile()
                wait();self.assertAlmostEqual(a.result['settings']['diameter'],1.);self.assertEqual(len(a.result['attachment_holes']),1)
                with patch('app.filedialog.askdirectory',return_value=td):a.calibration_export()
                wait();self.assertEqual(len(list(Path(td).glob('EBS_Calibration_*/STL/*.stl'))),8)
        finally:root.after_cancel(a.poll_id);root.destroy()

class VisualizationTests(unittest.TestCase):
    def test_read_only_and_deterministic(self):
        import visualization as v
        r=core.build(pattern([(0,0),(1,0)]));before=r['drilled'].wkb;coords=r['xy'].copy();metrics=r['metrics'].copy()
        a=v.render(r);b=v.render(r);self.assertEqual(a.tobytes(),b.tobytes());self.assertEqual(r['drilled'].wkb,before);self.assertTrue(np.array_equal(r['xy'],coords));self.assertEqual(r['metrics'],metrics)
        self.assertEqual(a.mode,'RGBA');self.assertEqual(a.getpixel((0,0))[3],0)
    def test_technique_and_direction(self):
        import visualization as v
        p=pattern([(0,0),(1,0)]);r=core.build(p);a=v.render(r);b=v.render(r,{'top_diagonal':'\\'});self.assertNotEqual(a.tobytes(),b.tobytes())
        r=core.build(p,{'techniques':{'1':'bead/'}});c=v.render(r);self.assertNotEqual(a.tobytes(),c.tobytes());d=v.render(r,{'bead_diameter':1.5});self.assertNotEqual(c.tobytes(),d.tobytes())
        r=core.build(p,{'techniques':{'1':'bead\\'}});self.assertNotEqual(c.tobytes(),v.render(r).tobytes())
    def test_physical_scaling_and_export(self):
        import visualization as v
        from PIL import Image
        p=pattern([(0,0),(1,0)]);r=core.build(p,{'count_x':12.5,'count_y':18});a=v.render(r,{'pixels_per_mm':8});b=v.render(r,{'pixels_per_mm':16});self.assertLessEqual(abs(b.width-a.width*2),1);self.assertLessEqual(abs(b.height-a.height*2),1)
        with tempfile.TemporaryDirectory() as td:
            file=Path(td)/'Превью.png';v.save(r,file,{'pixels_per_mm':10,'background':'#ffffff'});
            with Image.open(file) as im:self.assertEqual(im.mode,'RGB');self.assertAlmostEqual(im.info['dpi'][0],254,places=1)
    def test_drilled_base_and_options(self):
        import visualization as v
        r=core.build(pattern([(0,0)]),{'hole_edits':{'2,0':{'at':[2,0],'diameter':1}}});a=v.render(r,{'base_color':'#123456'});b=v.render(r,{'base_color':'#ffffff'});self.assertNotEqual(a.tobytes(),b.tobytes());self.assertTrue(np.any(np.all(np.asarray(a)==[18,52,86,255],axis=2)))
        for opt in ({'bead_diameter':0},{'pixels_per_mm':100},{'top_diagonal':'x'},{'thread_width':float('nan')}):
            with self.assertRaises(ValueError):v.render(r,opt)
    def test_tent_render(self):
        import visualization as v
        p=pattern([]);p['objects']=[dict(kind='half',x=0,y=0,pal=1,direction=chr(92))]
        r=core.build(p);a=v.render(r);b=v.render(r,{'top_diagonal':chr(92)});self.assertEqual(a.tobytes(),b.tobytes())
        self.assertNotEqual(a.tobytes(),v.render(core.build(p,{'techniques':{'1':'half/'}})).tobytes())
        self.assertNotEqual(a.tobytes(),v.render(core.build(p,{'techniques':{'1':'cross'}})).tobytes())
    def test_special_stitches(self):
        import visualization as v
        p=pattern([(0,0)]);p['objects'] += [dict(kind='knot',x=1,y=1,pal=1),dict(kind='line',x=0,y=0,x2=2,y2=1,pal=1)];r=core.build(p);a=v.render(r);self.assertGreater(a.width,0);self.assertGreater(a.height,0)
    def test_auto_resolution(self):
        import visualization as v
        r=core.build(pattern([(0,0),(140,120)]));a=v.render(r,{'pixels_per_mm':40});self.assertLessEqual(a.width*a.height,8000000);self.assertLess(a.info['actual_ppm'],40)
    def test_visual_window(self):
        import tkinter as tk
        from visualization_ui import VisualWindow
        root=tk.Tk();root.withdraw();r=core.build(pattern([(0,0),(1,0)]));w=None
        try:
            w=VisualWindow(root,r)
            def wait():
                deadline=time.monotonic()+30
                while w.working and time.monotonic()<deadline:root.update();time.sleep(.025)
                self.assertFalse(w.working);self.assertIsNotNone(w.image)
            wait();before=w.image.tobytes();w.vars['base_color'].set('#224488');w.refresh();wait();self.assertNotEqual(before,w.image.tobytes())
            w.zoom.set('150%');w.show();self.assertTrue(w.canvas.find_all())
            with tempfile.TemporaryDirectory() as td:
                dest=Path(td)/'preview.png'
                with patch('visualization_ui.filedialog.asksaveasfilename',return_value=str(dest)):w.export()
                self.assertTrue(dest.exists())
        finally:
            if w and not w.closed:w.close()
            root.destroy()

if __name__=='__main__': unittest.main(verbosity=2)
