import sys,yaml,random,time,statistics as st; sys.path.insert(0,'.')
import vp.recipes as R, vp.visual_story as V
from pathlib import Path
import tests.test_pictures_with_their_words as W
src=Path(R.__file__).read_text(encoding='utf-8')
def film(seed):
    r=random.Random(seed); s=[]; t=0
    while t<r.choice((45,60,60,75)):
        n=r.choice((1,2,2,3)) if seed%2 else r.choice((1,2)); d=round(r.uniform(2.3,7.5) if n<3 else r.uniform(6,13),1); s.append((d,max(3,int(d*2.7)),n)); t+=d
    return tuple(s)
films=[film(i) for i in range(30)]+[W.REHEARSAL,W.VIDEO_1]
var={'final':[]}
for name,ch in var.items():
    s=src
    for a,b in ch: assert s.count(a)==1; s=s.replace(a,b)
    exec(compile(s,R.__file__,'exec'),R.__dict__)
    for style in ('task15_news','task16_news','calm_documentary'):
        pc=yaml.safe_load(open(f'config/style_profiles/{style}.yaml',encoding='utf-8'))['pacing']; out=[]; bad=0; t0=time.time(); slow=0
        for i,f in enumerate(films):
            sc,w,T=W._film(f); pa=dict(total_duration_s=T,pacing=pc,word_timings=w); t1=time.time()
            try: p=V.story_plan(sc,pa)
            except Exception as e: bad+=1; continue
            slow=max(slow,time.time()-t1); bad+=not R.plan_passes(p,pa); out.append((round(100*W._own(W._timeline(p,[x['timeline_start_s'] for x in p],w,T))[0]),i))
        v=[x for x,_ in out]; print(f'{name:10}{style:17} mean {st.mean(v):.0f} below85 {sum(x<85 for x in v)} below75 {sum(x<75 for x in v)} worst {sorted(out)[:6]} fails {bad} {time.time()-t0:.0f}s slowest {slow:.1f}s',flush=True)
