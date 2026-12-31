import sys,shutil,subprocess,wave,json
from pathlib import Path
S=Path(__file__).resolve().parent.parent; E=Path('E:/content-engine/work/avatar-engine')
sys.path.insert(0,str(E/'src'))
def prepare(name,archive,frames):
    from presenter_jobs import worker
    out=S/('try_'+name); shutil.rmtree(out,ignore_errors=True); (out/'bundle').mkdir(parents=True); (out/'item').mkdir()
    shutil.copy(E/'src/presenter_jobs/faces.py',out/'bundle/faces.py'); shutil.copy(S/'src/face_landmarker.task',out/'bundle/face_landmarker.task')
    worker.unpack(S/'src'/archive,out/'source')
    P=E/'private/lips-test/input'
    subprocess.run(['ffmpeg','-y','-loglevel','error','-i',str(P/'urdu-30s.mp4'),'-frames:v',str(frames),'-an','-crf','8',str(out/'in.mp4')],check=True)
    with wave.open(str(P/'urdu-30s.wav'),'rb') as w: data=w.readframes(frames*640)
    with wave.open(str(out/'in.wav'),'wb') as w: w.setparams((1,2,16000,0,'NONE','')); w.writeframes(data)
    return worker,out
def finish(worker,made,out,frames,mask_mouth=False):
    import cv2,numpy as np
    final=out/'final.mp4'; worker.trim(made,final,frames); print('made frames',worker.count_frames(made),'final',worker.count_frames(final))
    a,b=cv2.VideoCapture(str(out/'in.mp4')),cv2.VideoCapture(str(final)); d=[]
    for i in range(frames):
        x,y=a.read()[1],b.read()[1]; d.append(np.abs(x.astype(int)-y).mean())
    print('mean difference with source, first/middle/last',[round(float(d[k]),2) for k in (0,frames//2,-1)],'worst',round(float(max(d)),2))
