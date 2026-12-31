import sys,time
sys.path.insert(0,'E:/content-engine/work/avatar-engine/src')
from presenter_jobs import movement as m
import numpy as np,cv2
f,ss,name=sys.argv[1],int(sys.argv[2]),sys.argv[3]
P=[]
for i,p in enumerate(m._read(f,(1920,1080),(ss+100)/30+1)):
    if i>=ss: P.append(p)
    if len(P)==90: break
def v(a,b,s,small,interp):
    R=cv2.WARP_RELATIVE_MAP; w,h=small
    way=cv2.DISOpticalFlow_create(1).calc(cv2.resize(a[0],small,interpolation=cv2.INTER_AREA),cv2.resize(b[0],small,interpolation=cv2.INTER_AREA),None)*-s
    way=cv2.remap(way,way,None,cv2.INTER_LINEAR|R,borderMode=cv2.BORDER_REPLICATE)
    def mv(c,i):
        H,W=c.shape;g=cv2.resize(way,(W,H));g=cv2.multiply(g,(W/w,)*4) if W!=w else g
        return cv2.remap(c,g,None,i|R,borderMode=cv2.BORDER_REPLICATE)
    return (mv(a[0],interp),mv(a[1],1),mv(a[2],1))
V={'now':lambda a,b,s:m.in_between(a,b,s),'540lanc':lambda a,b,s:v(a,b,s,(960,540),4),'540cub':lambda a,b,s:v(a,b,s,(960,540),2),'360cub':lambda a,b,s:v(a,b,s,(640,360),2)}
psnr=lambda a,b:10*np.log10(255**2/np.mean((a.astype(float)-b)**2))
for k,g in V.items():
    R=[];T=0
    for i in range(0,88,8):
        a,t,b=P[i:i+3];s=time.time();o=g(a,b,.5);T+=time.time()-s
        d=cv2.blur(np.abs(b[0].astype(np.float32)-a[0]),(31,31));q=d>=np.percentile(d,90)
        R.append((psnr(o[0][q],t[0][q]),psnr(o[1],t[1]),cv2.Laplacian(o[0],6).var()/cv2.Laplacian(t[0],6).var()))
    print(name,k,'psnr moving %.2f colour %.2f sharp share %.3f'%tuple(np.mean(R,0)),'worst %.1f'%min(r[0] for r in R),'ms',round(T/len(R)*1000))
