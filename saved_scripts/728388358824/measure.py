"""Light, one thread: repeated pictures, real sharpness and movement jumps of a clip."""
import sys, subprocess, numpy as np
f,start,dur=sys.argv[1],sys.argv[2],sys.argv[3]
w,h=480,270
if len(sys.argv)>4: w,h=270,480
p=subprocess.run(['ffmpeg','-v','error','-threads','1','-ss',start,'-t',dur,'-i',f,'-vf',f'scale={w}:{h}:flags=area,format=gray','-f','rawvideo','-'],capture_output=True)
a=np.frombuffer(p.stdout,np.uint8).reshape(-1,h,w).astype(np.int16)
d=np.abs(np.diff(a,axis=0)); m=d.mean((1,2)); hi=np.percentile(d.reshape(len(d),-1),99,axis=1)
print(f.split('/')[-1],'pictures',len(a),'median change',round(float(np.median(m)),2),'exact repeats',int((d.max((1,2))==0).sum()),'nearly none (<20% of median)',int((m<0.2*np.median(m)).sum()))
# rhythm: is every nth change bigger or smaller?
for n in (5,6): 
    k=len(m)//n*n; r=m[:k].reshape(-1,n); print('  phase',n,[round(float(x),2) for x in np.median(r,axis=0)/np.median(m)])
