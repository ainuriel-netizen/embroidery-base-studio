import tkinter as tk, sys, time
from pathlib import Path
from app import Studio
r=tk.Tk(); a=Studio(r); a.open_path(sys.argv[1]); deadline=time.monotonic()+100
while a.busy and time.monotonic()<deadline:r.update();time.sleep(.03)
assert a.result is not None and not a.dirty
assert a.result['metrics']['holes']==3232, a.result['metrics']
a.set_all('Бисер /');a.calculate()
while a.busy and time.monotonic()<deadline:r.update();time.sleep(.03)
assert a.result['metrics']['holes']==2713,a.result['metrics']
print('GUI smoke test OK:',a.result['metrics']);r.destroy()
