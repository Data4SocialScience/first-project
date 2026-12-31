import json,sys,wave,time
from pathlib import Path
from vp.adapters.lipsync_jobs import Engine
from vp.adapters.lipsync_presenters import *
from vp.adapters.lipsync_presenters import Presenter,Appearance,plan_video
E='E:/content-engine/work/avatar-engine'; T=Path(sys.argv[1])/'real'; t=time.time()
e=Engine(E,E+'/.venv/Scripts/python.exe'); e.check(); print('engine pin ok')
p=Presenter(T/'presenters','trial'); r=p.set_up(e,E+'/private/lips-test/input/urdu-30s.mp4',route='video')
print('problems',r['problems'],'face',r['face_area'],round(time.time()-t),'s')
p.approve(by='Offline Trial',seen_sha256=r['base']['base_sha256'])
a=[Appearance('intro',0,8.04),Appearance('outro',20,30.5)]
out=plan_video(e,p,'video-1',E+'/private/lips-test/input/urdu-30s.wav',30.72,a,T/'plans',model='tbdub',hourly_usd=2.5)
print(json.dumps(out,indent=1)); print(round(time.time()-t),'s')
