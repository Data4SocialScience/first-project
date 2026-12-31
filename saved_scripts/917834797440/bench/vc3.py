import sys
from pathlib import Path
import vp.media.voice_check as v
S=Path(sys.argv[1]); W=S/'vt'; n=sys.argv[2]; T=W/f't_{n}'; T.mkdir(exist_ok=True)
a=v._samples(S/'blind'/f'{n}.wav',T); e=v._audible_end(a); g=e-4000; p=a[g:e]
print(n,'file',len(a)/2000,'speech ends',e/2000)
for c in ('0','1.0'):
    for m in ('None','-20','-8','0'):
        b=v._samples(W/f'{n}_{c}_{m}.m4a',T)
        s=max(range(g-100,g+101,1),key=lambda s:v._alike(p[::1],b[s:s+4000]))
        print(n,'cut',c,'music',m,*(f"{k/2000:g}s:{v._alike(p[-k:],b[s+4000-k:s+4000]):.2f}" for k in (2000,1000,600)),flush=True)
