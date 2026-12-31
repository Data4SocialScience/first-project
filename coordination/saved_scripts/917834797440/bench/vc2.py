"""the sounds made by vc.py, judged by the final check"""
import sys
from pathlib import Path
import vp.media.voice_check as v
S=Path(sys.argv[1]); W=S/'vt'; T=W/'t'; T.mkdir(exist_ok=True); n=sys.argv[2]
a=v._samples(S/'blind'/f'{n}.wav',T); e=v._audible_end(a); g=max(0,e-4000)
for f in sorted(W.glob(f'{n}_*.m4a')): print(f.stem, round(v._likeness(a[g:e],v._samples(f,T),g),2))
