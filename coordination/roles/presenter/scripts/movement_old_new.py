import sys,time,json
from pathlib import Path
sys.path.insert(0,'E:/content-engine/work/avatar-engine/src')
from presenter_jobs import movement as m, footage as f
name,src,secs=sys.argv[1],sys.argv[2],float(sys.argv[3])
s=time.time();ti=time.time()
c,t=m.small_pictures(src,secs);shown,r=m.study(c,t,int(secs*25));print(name,json.dumps(r))
m.write(src,name+'-new.mp4',(1920,1080),shown,secs,['-crf',12,*f.QUALITY,'-g',25],f._colours(src));w=time.time()-ti
f.ffmpeg('-i',src,'-t',secs,'-an','-vf','fps=25,scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,crop=1920:1080,setsar=1','-crf',12,*f.QUALITY,'-g',25,name+'-old.mp4')
for k in('old','new'):
    c,t=m.small_pictures(f'{name}-{k}.mp4');a=m.repeats(c)
    import numpy as np
    print(' ',k,len(t),'repeats',len(a),'beat of jumps/s',m.regular_jumps(np.delete(c,np.array(a,int)-1)))
print('  seconds to make',round(w))
