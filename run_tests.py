"""Portable test runner; no private source files or network needed after installation."""
import sys, platform, subprocess, os, datetime
from pathlib import Path
root=Path(__file__).resolve().parent
with (root/'test_report.txt').open('w',encoding='utf-8') as f:
    def emit(s):
        print(s,flush=True);f.write(s+'\n');f.flush()
    emit('Embroidery Base Studio 0.5.5 | '+datetime.datetime.now().isoformat())
    emit(platform.platform()+' | Python '+sys.version)
    env={**os.environ,'PYTHONIOENCODING':'utf-8','MPLBACKEND':'Agg'}
    code=0
    for group in ['CoreTests','ProductionTests','GuiTests.test_editor_workflow','GuiTests.test_production_gui','GuiTests.test_half_policy_gui','GuiTests.test_adaptation_gui','VisualizationTests']:
        try:
            p=subprocess.run([sys.executable,'-u','test_suite.py',group,'-v'],cwd=root,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf-8',errors='replace',timeout=180)
            emit(p.stdout);code=max(code,int(p.returncode!=0 or 'skipped=' in p.stdout))
        except subprocess.TimeoutExpired as e:
            emit(str(e.stdout or ''));emit(group+' TIMEOUT');code=1
    emit('RESULT: '+('PASS' if code==0 else 'FAIL / INCOMPLETE'))
sys.exit(code)
