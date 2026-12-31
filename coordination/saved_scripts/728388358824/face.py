"""One thread, 2 pictures a second: face size, real sharpness, light, turn, blockiness; saves mouth crops."""
import sys, cv2, numpy as np
from pathlib import Path
cv2.setNumThreads(1)
from presenter_jobs.faces import FaceFinder
from presenter_jobs.__main__ import face_model
f,start,dur,name=sys.argv[1],float(sys.argv[2]),float(sys.argv[3]),sys.argv[4]
c=cv2.VideoCapture(f); fps=c.get(5); rows=[]; crops=[]
with FaceFinder(face_model(Path.home()/'.presenter_jobs/cache')) as finder:
    for k in range(int(dur*2)):
        c.set(cv2.CAP_PROP_POS_FRAMES,int((start+k/2)*fps)); ok,im=c.read()
        if not ok: break
        a=finder.find(cv2.cvtColor(im,cv2.COLOR_BGR2RGB))
        if a is None: rows.append(None); continue
        x1,y1,x2,y2=[int(v) for v in a.box]; p=a.points; g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)[max(0,y1):y2,max(0,x1):x2]
        G=cv2.resize(g,(256,int(256*g.shape[0]/g.shape[1])),interpolation=cv2.INTER_AREA)
        # share of detail lost by halving and doubling: near 0 = the picture holds no more than half its size
        half=cv2.resize(cv2.resize(g,None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA),(g.shape[1],g.shape[0]),interpolation=cv2.INTER_CUBIC)
        fine=float(np.abs(g.astype(float)-half).mean()/max(g.std(),1)*100)
        turn=abs(2*(p[1][0]-p[234][0])/max(p[454][0]-p[234][0],1)-1)
        rows.append((y2-y1,x2-x1,float(cv2.Laplacian(G,cv2.CV_64F).var()),fine,g.mean(),turn,(g>250).mean()*100,a.others))
        m=p[[61,291,0,17]]; cx,cy=m.mean(0)[:2]; s=int((x2-x1)*0.45); crop=im[max(0,int(cy-s*.7)):int(cy+s*.7),max(0,int(cx-s)):int(cx+s)]
        if k%4==0 and crop.size: crops.append(cv2.resize(crop,(300,210)))
v=np.array([r for r in rows if r]); q=lambda i,x:round(float(np.percentile(v[:,i],x)),2)
print(name,'faces',len(v),'/',len(rows),'height',q(0,50),'width',q(1,50),'sharp256 med/min',q(2,50),q(2,5),'fine% med',q(3,50),'light',q(4,50),'turn med/95',q(5,50),q(5,95),'burnt%',q(6,50),'others',int(v[:,7].max()))
crops=crops[:12]; crops+= [np.zeros((210,300,3),np.uint8)]*(12-len(crops))
cv2.imwrite(f'C:/Users/codex/AppData/Local/Temp/claude/s/728388358824/scratchpad/mouth_{name}.jpg',np.vstack([np.hstack(crops[i:i+6]) for i in (0,6)]),[cv2.IMWRITE_JPEG_QUALITY,95])
