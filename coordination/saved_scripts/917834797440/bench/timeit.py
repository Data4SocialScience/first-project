import sys,time,shutil
from pathlib import Path
root=Path(sys.argv[1]); sys.path[:0]=[str(root/'src'),str(root)]
import tests.test_r3_03_long_timeline as T
from vp.media.ffmpeg import run_ffmpeg
class Stop(Exception): pass
got=[]
def grab(plan,**k): got.append(plan); raise Stop
T.execute_plan=grab
d=Path(sys.argv[2]); shutil.rmtree(d,ignore_errors=True); d.mkdir()
try: T.test_render_150_clips_without_winerror_206(d)
except Stop: pass
(d/'args.txt').write_text('\n'.join(got[0].args),encoding='utf-8')
if len(sys.argv)>3:
    t=time.process_time(),time.time(); run_ffmpeg(got[0].args,timeout_s=560); print(sys.argv[1][-4:],'render s',round(time.time()-t[1],1))
