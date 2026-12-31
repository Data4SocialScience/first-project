"""One turn of the listener's measurement, about 13 minutes. Leaves with 3 when something is left, 0 when all is heard."""
import os,subprocess,sys,time
from pathlib import Path
T=Path(__file__).parent; end=time.time()+13*60
env={**os.environ,"VP_VOICE_LISTENER":str(T/"listener"),"PYTHONUTF8":"1"}
amjid=T/"ears/amjid.txt"
print("TURN",time.strftime("%H:%M:%S"),flush=True)
if not amjid.exists():
    x=subprocess.run([sys.executable,str(T/"ears_amjid.py"),str(T)],env=env,capture_output=True,text=True,encoding="utf-8")
    print(x.stdout,x.stderr[-1500:],flush=True)
    if x.returncode: sys.exit(1)
    amjid.write_text(x.stdout,encoding="utf-8")
for which in ("fresh","good","bad"):
    left=end-time.time()
    if left<120: sys.exit(3)
    code=subprocess.call([sys.executable,str(T/"ears.py"),str(T),which,str(int(left))],env=env)
    if code: sys.exit(code)
print("ALL HEARD",flush=True)
