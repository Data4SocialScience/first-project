import sys, cv2, numpy as np
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[7])
from presenter_jobs.faces import FaceFinder, as_106
exec(open(sys.argv[7]+'/mask_check.py').read().split("want=set")[0].split("src, out, model")[0].split("def frames")[0]) if 0 else None
src,out,model,mask,png=sys.argv[2:7]
T=np.array([[17,20],[58,20],[37.5,40]])*2.8*2
def transform(p1):
    c1,c2=p1.mean(0),T.mean(0); q1,q0=p1-c1,T-c2; s1,s2=q1.std(ddof=1),q0.std(ddof=1)
    U,_,Vt=np.linalg.svd((q1/s1).T@(q0/s2)); V=Vt.T; R=V@U.T
    if np.linalg.det(R)<0: V[:,-1]*=-1; R=V@U.T
    sR=s2/s1*R; return np.hstack([sR,(c2-sR@c1).reshape(2,1)])
ca,cb=cv2.VideoCapture(src),cv2.VideoCapture(out); acc=np.zeros((512,512)); n=0; i=0; bias=None
with FaceFinder(model) as finder:
    while i<250:
        ok,a=ca.read(); ok2,b=cb.read()
        if not(ok and ok2): break
        f=finder.find(cv2.cvtColor(a,cv2.COLOR_BGR2RGB)); l=as_106(f.points)
        p=np.round(np.array([l[[43,48,49,51,50]].mean(0),l[101:106].mean(0),l[[74,77,83,86]].mean(0)]))
        M=transform(p)
        d=np.abs(a.astype(np.float32)-b).sum(2)
        w=cv2.warpAffine(d,M,(420,560)); acc+=cv2.resize(w,(512,512)); n+=1; i+=1
acc/=n
m=cv2.resize(cv2.imread(mask,0),(512,512))<128   # repainted area is black in the mask
base=np.median(acc[:60]); z=np.log1p(np.maximum(acc-base,0))
best=[]
for sc in np.arange(.8,1.25,.02):
    for dy in range(-90,91,6):
        for dx in range(-24,25,8):
            A=np.array([[sc,0,256-256*sc+dx],[0,sc,256-256*sc+dy]],np.float32)
            mm=cv2.warpAffine(m.astype(np.float32),A,(512,512))
            best.append((np.corrcoef(mm.ravel(),z.ravel())[0,1],round(float(sc),2),dy,dx))
best.sort(reverse=True); print('best fits (correlation, scale, down, right):',best[:4]); 
print('as placed:',np.corrcoef(m.ravel(),z.ravel())[0,1])
v=(255*z/z.max()).astype(np.uint8); v=cv2.applyColorMap(v,cv2.COLORMAP_JET); c,_=cv2.findContours(m.astype(np.uint8),0,1); cv2.drawContours(v,c,-1,(255,255,255),2); cv2.imwrite(png,v)
