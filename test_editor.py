import sys,time,tempfile,json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import tkinter as tk
import numpy as np
from app import Studio
import core
import tkinter.messagebox as mb
def fail(*a,**k):raise RuntimeError(str(a))
mb.showerror=fail;mb.showwarning=fail
root=tk.Tk(); app=Studio(root);root.update()
def wait():
    end=time.monotonic()+90
    while app.busy and time.monotonic()<end:root.update();time.sleep(.03)
    assert not app.busy and not app.dirty

def event(x,y):
    a,b=app.screen(x,y);return SimpleNamespace(x=a-app.canvas.canvasx(0),y=b-app.canvas.canvasy(0))
app.open_path(sys.argv[1]);wait();r=app.result;n=r['metrics']['holes'];assert n==1966
print("loaded",flush=True)
# toggle a retained cut using real preview click handler
j=next(i for i,(p,q) in enumerate(r['candidates'],1) if p.area>=5);q=r['candidates'][j-1][1];app.click(event(q.x,q.y));wait();assert app.result['metrics']['cutouts']==7
app.undo();wait();assert app.result['metrics']['cutouts']==8
app.redo();wait();assert app.result['metrics']['cutouts']==7
app.undo();wait()
print("cuts done",flush=True)
# diameter and deletion through click handlers
xy=app.result['xy'][0].copy();app.tool.set('Диаметр')
with patch('app.simpledialog.askfloat',return_value=.8):app.click(event(*xy))
wait();assert min(app.result['radii'])==.4
app.tool.set('Удалить');app.click(event(*xy));wait();assert app.result['metrics']['holes']==n-1
app.undo();wait();assert app.result['metrics']['holes']==n
print("diameter done",flush=True)
# move off-grid and undo/redo
app.mm_scale=50;app.draw();app.snap.set(False);app.tool.set('Переместить');app.click(event(*xy));app.release(event(xy[0]+.15,xy[1]+.1));wait();assert app.result['metrics']['holes']==n
assert np.min(np.linalg.norm(app.result['xy']-(xy+[.15,.1]),axis=1))<.03
app.undo();wait();app.redo();wait()
print("move done",flush=True)
with tempfile.TemporaryDirectory() as td:
 p=Path(td)/'test.ebs';
 with patch('app.filedialog.asksaveasfilename',return_value=str(p)):app.save_project()
 assert p.exists() and json.loads(p.read_text())['oxs']
 before=app.result['xy'].copy()
 with patch('app.filedialog.askopenfilename',return_value=str(p)):app.open_project()
 wait();assert np.allclose(before,app.result['xy']);assert min(app.result['radii'])==.4
 print("project done",flush=True)
print('PASS: cut clicks, undo/redo, diameter, deletion, off-grid move, embedded project roundtrip');root.destroy()
