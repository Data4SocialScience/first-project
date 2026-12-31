import sys
sys.path.insert(0,'E:/content-engine/work/avatar-engine/src')
from presenter_jobs import movement as m
import numpy as np,cv2,subprocess
src=sys.argv[1];ss=sys.argv[2];rows=[]
raw=subprocess.run(['ffmpeg','-v','error','-ss',ss,'-i',src,'-frames:v','200','-vf','format=yuv420p','-f','rawvideo','-'],capture_output=True).stdout
F=np.frombuffer(raw,np.uint8).reshape(-1,1620,1920);P=[(f[:1080],f[1080:1350].reshape(540,960),f[1350:].reshape(540,960)) for f in F]
s=[cv2.resize(p[0],(320,180),interpolation=cv2.INTER_AREA).astype(np.int16) for p in P];c=np.array([np.abs(b-a).mean() for a,b in zip(s,s[1:])])
rep=set(m.repeats(c));k=[i for i in range(len(P)) if i not in rep]
cand=[(c2,i) for i in range(len(k)-2) for c2 in [np.abs(s[k[i+2]]-s[k[i]]).mean()] if c2<12]
for d,i in sorted(cand,reverse=True)[::9][:3]:
    a,t,b=(P[k[i+j]] for j in range(3));g=m.in_between(a,b,.5);r=m.in_between(a,t,.4)
    q=cv2.blur(np.abs(b[0].astype(np.float32)-a[0]),(201,201));y,x=np.unravel_index(q.argmax(),q.shape);x=min(max(x-240,0),1440);y=min(max(y-180,0),720)
    bgr=lambda p:cv2.cvtColor(np.concatenate([p[0].ravel(),p[1].ravel(),p[2].ravel()]).reshape(1620,1920),cv2.COLOR_YUV2BGR_I420)[y:y+360,x:x+480]
    rows.append(np.hstack([bgr(z) for z in(a,r,t,g)]))
cv2.imwrite('hands.jpg',np.vstack(rows))
