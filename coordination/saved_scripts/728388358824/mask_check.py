"""Where did the old route repaint the face, and where would the new face finder put it?"""
import sys, cv2, numpy as np
sys.path.insert(0, sys.argv[1])
from presenter_jobs.faces import FaceFinder, as_106
src, out, model = sys.argv[2:5]
def frames(p, want):
    c=cv2.VideoCapture(p); i=0; r={}
    while True:
        ok,f=c.read()
        if not ok: break
        if i in want: r[i]=cv2.cvtColor(f,cv2.COLOR_BGR2RGB)
        i+=1
    return r,i
want=set(range(8,250,24))
a,na=frames(src,want); b,nb=frames(out,want); print('frames',na,nb)
TEMPLATE=np.array([[17,20],[58,20],[37.5,40]])*2.8*2
def transform(p1):
    p0=TEMPLATE; c1,c2=p1.mean(0),p0.mean(0); q1,q0=p1-c1,p0-c2
    s1,s2=q1.std(ddof=1),q0.std(ddof=1)
    U,S,Vt=np.linalg.svd((q1/s1).T@(q0/s2)); V=Vt.T; R=V@U.T
    if np.linalg.det(R)<0: V[:,-1]*=-1; R=V@U.T
    sR=s2/s1*R; return np.hstack([sR,(c2-sR@c1).reshape(2,1)])
with FaceFinder(model) as finder:
    for i in sorted(a):
        d=np.abs(a[i].astype(int)-b[i].astype(int)).sum(2).astype(np.uint8)
        d=cv2.GaussianBlur(d,(0,0),4); m=d>np.percentile(d,50)+12
        n,lab,st,_=cv2.connectedComponentsWithStats(m.astype(np.uint8)); 
        k=1+st[1:,4].argmax() if n>1 else 0; x,y,w,h=st[k,:4]
        f=finder.find(a[i]); l=as_106(f.points)
        p=np.array([l[[43,48,49,51,50]].mean(0),l[101:106].mean(0),l[[74,77,83,86]].mean(0)])
        M=transform(p); inv=cv2.invertAffineTransform(M)
        q=np.array([[0,0,1],[420,0,1],[420,560,1],[0,560,1]])@inv.T
        print(i,'changed area x%d-%d y%d-%d'%(x,x+w,y,y+h),'| new box x%d-%d y%d-%d'%(q[:,0].min(),q[:,0].max(),q[:,1].min(),q[:,1].max()),'face %d %d %d %d'%f.box, 'score %.2f'%f.score)
        if i==min(a): cv2.imwrite(sys.argv[5],np.hstack([cv2.cvtColor(a[i],cv2.COLOR_RGB2BGR),cv2.cvtColor(b[i],cv2.COLOR_RGB2BGR),cv2.cvtColor(np.clip(d.astype(int)*4,0,255).astype(np.uint8),cv2.COLOR_GRAY2BGR)]))
