import ctypes,sys,time,threading,tempfile,json
from ctypes import wintypes as w
from pathlib import Path
class PI(ctypes.Structure): _fields_=[('cb',w.DWORD)]+[(n,ctypes.c_size_t) for n in ('total','limit','peak','pt','pa','sc','kt','kp','kn','page')]+[('h',w.DWORD),('p',w.DWORD),('t',w.DWORD)]
def commit(): p=PI(); p.cb=ctypes.sizeof(p); ctypes.windll.kernel32.K32GetPerformanceInfo(ctypes.byref(p),p.cb); return p.total*p.page/2**30,p.limit*p.page/2**30
import vp.media.graphics as G
from vp.domain.timeline import Timeline
tl=Timeline.model_validate(json.load(open(sys.argv[1],encoding='utf-8'))); fonts=Path('config/fonts').resolve()
for n in map(int,sys.argv[2:]):
    G.SHEETS_AT_ONCE=n; base,limit=commit(); top=[base]; go=[1]; line=[]
    def watch():
        k=0
        while go: 
            c=commit()[0]; top[0]=max(top[0],c); k+=1; time.sleep(.05)
            if k%100==0: line.append(round(c-base,1))
    th=threading.Thread(target=watch); th.start(); t=time.time()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d: G.draw_text_layers(tl,width=1920,height=1080,fonts=fonts,work=Path(d))
    go.clear(); th.join(); print(f'{n} at once: {time.time()-t:.0f} s, PC commit {base:.1f} of {limit:.1f} GB, rises by at most {top[0]-base:.1f} GB',line,flush=True)
