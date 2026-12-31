"""Free trial on this PC: the worker's own LivePortrait class with the maker's sample picture."""
import sys, shutil, time, subprocess, json
from pathlib import Path
S=Path(sys.argv[1]).resolve(); E=Path(sys.argv[2])
sys.path.insert(0,str(E/'src'))
from presenter_jobs import worker
if __name__=='__main__':
    out=S/'lp_out'; shutil.rmtree(out,ignore_errors=True); (out/'bundle').mkdir(parents=True)
    shutil.copy(E/'src/presenter_jobs/faces.py',out/'bundle/faces.py'); shutil.copy(S/'src/face_landmarker.task',out/'bundle/face_landmarker.task')
    src=out/'source'; worker.unpack(S/'src/liveportrait.tar.gz',src)
    ex=src/'assets/examples'
    subprocess.run(['ffmpeg','-y','-loglevel','error','-i',str(ex/'driving/d0.mp4'),'-frames:v','12','-r','25','-an','-crf','10',str(out/'movement.mp4')],check=True)
    t=time.time(); m=worker.LivePortrait(src,S/'models',{'driving_multiplier':1.0},out/'bundle',cpu=True); print('loaded',round(time.time()-t))
    f=out/'item'; f.mkdir(); t=time.time()
    made,_=m({'id':'A'},{'photo':ex/'source/s0.jpg','motion':out/'movement.mp4'},f)
    print('made',made,round(time.time()-t),'s'); print(worker.count_frames(made))
