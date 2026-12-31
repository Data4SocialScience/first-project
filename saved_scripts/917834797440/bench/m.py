import sys,time; from pathlib import Path
from vp.media.rhythm import *; from vp.media.ffmpeg import ffprobe
R={}
for v in sys.argv[1:]:
    p=Path(v); t=time.time(); r=measure_rhythm(p,ffprobe(p).duration_s); R[p.stem]=r
    print(p.stem,round(time.time()-t),'s | dur',r.duration_s,'first',r.first_change_s,'pace',r.pace_range,'long',r.longest_unchanged_s,'cpm',r.changes_per_minute,r.changes_s,flush=True)
k=list(R)
for i in k: print(i,[opening_likeness(R[i].changes_s,R[o].changes_s) for o in k], [c[0] for c in rhythm_checks(R[i],[R[o].changes_s for o in k if o!=i]) if not c[1]])
