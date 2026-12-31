import cv2,numpy as np,sys,subprocess
from pathlib import Path
from presenter_jobs.__main__ import face_model
from presenter_jobs.faces import FaceFinder
new,old,wav,S=sys.argv[1:]
a,b=cv2.VideoCapture(new),cv2.VideoCapture(old); gap=[];crop_n=[];crop_o=[];sh=[];out=[];col=[]
with FaceFinder(face_model(Path.home()/'.presenter_jobs/cache')) as f:
    for i in range(514):
        x,y=a.read()[1],b.read()[1]
        q=f.find(cv2.cvtColor(x,cv2.COLOR_BGR2RGB))
        if q is None: print('no face',i); gap.append(np.nan); continue
        p=q.points; h=np.linalg.norm(p[10]-p[152]); gap.append(np.linalg.norm(p[13]-p[14])/h)
        c=(p[13]+p[14])/2; r=int(h*.24); s=lambda z: z[int(c[1])-r:int(c[1])+r,int(c[0])-r:int(c[0])+r]
        m,o=s(x),s(y); g=lambda z: cv2.Laplacian(cv2.cvtColor(z,cv2.COLOR_BGR2GRAY),cv2.CV_64F).var()
        sh.append((g(m),g(o))); t=int(h*.75); u=x[int(c[1]-t*1.15):int(c[1]+t*.45),int(c[0]-t*.8):int(c[0]+t*.8)]
        d=np.abs(x.astype(int)-y).mean(2); d[int(c[1])-int(h*.55):int(c[1])+int(h*.45),int(c[0])-int(h*.5):int(c[0])+int(h*.5)]=0; out.append(d.mean())
        if i%13==0: crop_n.append(cv2.resize(m,(240,240)))
        if i%43==0: crop_o.append(cv2.resize(u,(400,400)))
g=np.array(gap); sh=np.array(sh)
raw=subprocess.run(['ffmpeg','-v','error','-i',wav,'-ac','1','-ar','16000','-f','s16le','-'],capture_output=True).stdout; w=np.frombuffer(raw,np.int16).astype(float)
e=np.array([np.sqrt((w[k*640:(k+1)*640]**2).mean()) if len(w[k*640:(k+1)*640]) else 0 for k in range(514)]); le=np.log1p(e)
k=lambda L: np.corrcoef(g[max(0,L):514+min(0,L)],le[max(0,-L):514-max(0,L)])[0,1]
print('mouth against sound, shift in pictures:',{L:round(k(L),2) for L in range(-8,9)})
quiet=le<np.log1p(np.percentile(e,95)*.03); print('quiet pictures',quiet.sum(),'mouth open in them',round(100*np.mean(g[quiet]>.03)) if quiet.any() else '-','%','| mouth opening loud/quiet',round(np.median(g[~quiet]),3),round(np.median(g[quiet]),3))
print('sharpness of mouth new/old, first 5 s',np.median(sh[:125],0).round(),'last 5 s',np.median(sh[-125:],0).round(),'lowest new',sh[:,0].min().round(),'at',sh[:,0].argmin()); print('change outside the face',np.mean(out).round(2),'max',np.max(out).round(2))
cv2.imwrite(S+'/mouths.jpg',np.vstack([np.hstack(crop_n[j:j+8]) for j in range(0,40,8)])); cv2.imwrite(S+'/faces_new.jpg',np.vstack([np.hstack(crop_o[j:j+4]) for j in (0,4,8)]))
