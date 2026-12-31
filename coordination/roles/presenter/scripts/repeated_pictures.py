import sys, subprocess, numpy as np
f,start,dur=sys.argv[1:4]
p=subprocess.run(['ffmpeg','-v','error','-threads','1','-ss',start,'-t',dur,'-i',f,'-vf','scale=320:180:flags=area,format=gray','-f','rawvideo','-'],capture_output=True)
a=np.frombuffer(p.stdout,np.uint8).reshape(-1,180,320).astype(np.int16); m=np.abs(np.diff(a,axis=0)).mean((1,2))
loc=np.array([np.median(m[max(0,i-3):i+4]) for i in range(len(m))]); near=np.where((m<0.25*loc)&(loc>0.05))[0]; big=np.where((m>1.6*loc)&(loc>0.05))[0]
print(f.split('/')[-1],len(a),'near repeats',len(near),'big jumps',len(big),'phase6',np.bincount(near%6,minlength=6),'phase5',np.bincount(near%5,minlength=5),'big phase5',np.bincount(big%5,minlength=5))
print('  gaps',np.bincount(np.diff(near))[:14] if len(near)>2 else '','per 5 s',np.histogram(near,bins=np.arange(0,len(a)+150,150))[0])
