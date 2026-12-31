import cv2, numpy as np, glob
from pathlib import Path
cv2.setNumThreads(1)
from presenter_jobs.faces import FaceFinder
from presenter_jobs.__main__ import face_model
import sys; S=sys.argv[1]+'/'  # folder with fr2/NAME_01.png ...; names are the other arguments
with FaceFinder(face_model(Path.home()/'.presenter_jobs/cache')) as finder:
    for name in sys.argv[2:]:
        rows=[]; crops=[]
        for f in sorted(glob.glob(S+f'fr2/{name}_*.png')):
            im=cv2.imread(f); a=finder.find(cv2.cvtColor(im,cv2.COLOR_BGR2RGB))
            if a is None: rows.append(None); continue
            x1,y1,x2,y2=[max(0,int(v)) for v in a.box]; p=a.points; g=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY)[y1:y2,x1:x2]
            G=cv2.resize(g,(256,int(256*g.shape[0]/g.shape[1])),interpolation=cv2.INTER_AREA)
            h=cv2.resize(cv2.resize(g,None,fx=.5,fy=.5,interpolation=cv2.INTER_AREA),(g.shape[1],g.shape[0]),interpolation=cv2.INTER_CUBIC)
            m=p[[61,291,0,17]].mean(0)[:2]; w=np.linalg.norm(p[61][:2]-p[291][:2])
            rows.append((y2-y1,x2-x1,w,cv2.Laplacian(G,cv2.CV_64F).var(),np.abs(g.astype(float)-h).mean()/g.std()*100,g.mean(),abs(2*(p[1][0]-p[234][0])/max(p[454][0]-p[234][0],1)-1),(g>250).mean()*100,a.others))
            s=int((x2-x1)*.45); c=im[max(0,int(m[1]-s*.7)):int(m[1]+s*.7),max(0,int(m[0]-s)):int(m[0]+s)]; crops.append(cv2.resize(c,(320,224)))
        v=np.array([r for r in rows if r],float); q=lambda i,x=50:round(float(np.percentile(v[:,i],x)),2)
        print(name,'faces',len(v),'/',len(rows),'height',q(0),'width',q(1),'mouth width',q(2),'sharp',q(3),'worst',q(3,5),'fine%',q(4),'light',q(5),'turn',q(6),q(6,95),'burnt%',q(7),'others',v[:,8].max(),flush=True)
        crops=crops[::max(1,len(crops)//10)][:10]
        cv2.imwrite(S+f'mouth_{name}.jpg',np.vstack([np.hstack(crops[:5]),np.hstack(crops[5:10])]),[1,95])
