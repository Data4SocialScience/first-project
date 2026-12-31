"""cuts_seen.py <film> <timeline.json> ...: every jump the rhythm check sees in a film, whether the edit has a new picture there,
and how much changes outside the 5 of 16 rows that change most (rest: 1 = as much as the whole picture, 0 = nothing),
and how many times that rest is larger than its largest change in the half second around it (jump). Only reads."""
import json,subprocess,sys,tempfile
from pathlib import Path
from vp.media.rhythm import _FRAME,_SCORE,_peaks,timeline_rhythm,measure_rhythm,picture_moments
from vp.media.ffmpeg import run_ffmpeg
N=16
def look(film):
    with tempfile.TemporaryDirectory() as d:
        o=Path(d)/'g'
        log=run_ffmpeg(['-loglevel','info','-i',str(film),'-an','-filter_complex',f'[0:v]split[a][b];[a]scale=320:-2,scdet=t=100,metadata=mode=print:key=lavfi.scd.score[f];[b]scale=320:-2,format=gray,tblend=all_mode=difference,scale={N}:{N}:flags=area[s]','-map','[f]','-f','null','-','-map','[s]','-f','rawvideo','-pix_fmt','gray',str(o)],timeout_s=900,full_stderr=True)
        raw=o.read_bytes()
    fr=[];at=0.
    for l in log.splitlines():
        if m:=_FRAME.search(l): at=float(m.group(1))
        elif m:=_SCORE.search(l): fr.append((at,float(m.group(1))))
    return fr,raw
if __name__=='__main__':
  for film,tl in zip(sys.argv[1::2],sys.argv[2::2]):
    t=json.load(open(tl,encoding='utf-8')); fr,raw=look(film); plan=timeline_rhythm(t); idx={a:i for i,(a,_) in enumerate(fr)}
    print('==',film,'frames',len(fr),len(raw)//(N*N),'plan range',plan.pace_range,len(plan.changes_s))
    text=[(x[k],n) for n,l in (('caption',t['caption_clips']),('text',t['graphics_clips'])) for x in l for k in ('timeline_start_s','timeline_end_s')]
    for a in _peaks(fr):
        i=idx[a]
        if not i: continue
        k=i-(len(fr)-len(raw)//(N*N)); d=raw[k*N*N:(k+1)*N*N]; R=[sum(d[r*N:r*N+N])/N for r in range(N)]
        def out(k,b): x=raw[k*N*N:(k+1)*N*N]; return (sum(x)-sum(x[b*N:(b+5)*N]))/(11*N)
        b=min(range(12),key=lambda b:out(k,b)); rest=out(k,b); near=max([.1]+[out(q,b) for q in range(max(0,k-15),min(len(fr),k+16)) if abs(q-k)>1])
        whole=sum(R)/N; p=min(plan.changes_s,key=lambda q:abs(q-a)); c=min(text,key=lambda q:abs(q[0]-a))
        print(f"{a:7.2f} score {fr[i][1]:5.2f} {'PICTURE' if abs(p-a)<.12 else 'extra  '} {c[1] if abs(c[0]-a)<.12 else '-':8} rest {rest/max(whole,.01):4.2f} of {whole:5.2f} jump {rest/near:5.1f}x rows {' '.join(str(round(r)) for r in R)}")
    r=measure_rhythm(Path(film),t['duration_s'],cuts_s=picture_moments(t,client=True)); print('range measured',r.pace_range,'changes',len(r.changes_s),'missed',[p for p in plan.changes_s if min(abs(p-x) for x in r.changes_s)>.3],'extra',[x for x in r.changes_s if min(abs(p-x) for p in plan.changes_s)>.3])
