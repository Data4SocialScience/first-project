import sys,ctypes,json,time,threading,tempfile,subprocess
from ctypes import wintypes as w
from pathlib import Path
class PMC(ctypes.Structure): _fields_=[('cb',w.DWORD),('f',w.DWORD)]+[(n,ctypes.c_size_t) for n in ('peak_ws','ws','a','b','c','d','pagefile','peak_pagefile')]
O=subprocess.Popen; L=[]
class P(O):
    def __init__(s,*a,**k): super().__init__(*a,**k); L.append((s,' '.join(map(str,a[0]))[-60:] if a else ''))
subprocess.Popen=P; top={}; now=[0]
def size(h): c=PMC(); c.cb=ctypes.sizeof(c); ctypes.windll.kernel32.K32GetProcessMemoryInfo(w.HANDLE(h),ctypes.byref(c),c.cb); return c.pagefile/2**30
def watch():
    while True:
        s=[(size(int(p._handle)),'browser' if 'file:' in n else 'film' if n.endswith('.mov -y') else 'sheet') for p,n in list(L) if p.poll() is None]+[(size(-1),'python')]
        t=sum(a for a,_ in s); d={}
        for a,k in s: d[k]=round(d.get(k,0)+a,2); top[k]=max(top.get(k,0),d[k])
        if t>now[0]: now[:]=[t,d]
        time.sleep(.1)
threading.Thread(target=watch,daemon=True).start()
from vp.domain.timeline import Timeline
from vp.media.graphics import draw_text_layers
tl=Timeline.model_validate(json.load(open(sys.argv[1],encoding='utf-8')))
t=time.time()
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d: draw_text_layers(tl,width=1920,height=1080,fonts=Path('config/fonts').resolve(),work=Path(d))
print(round(time.time()-t),'s; most together',[round(now[0],1),now[1]],'; each kind at most',top)
