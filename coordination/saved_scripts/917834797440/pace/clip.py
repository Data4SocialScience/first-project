"""How often a full-frame client clip makes a good plan fail the rhythm check, by clip length."""
import sys,random,collections
sys.path.insert(0,'tests')
from pathlib import Path
from test_every_style_passes_its_own_check import _scenes,_seen,_narration
from vp.profiles import load_style_profile
from vp.visual_story import fitted_beat_count,story_plan
from vp.media.rhythm import rhythm_of,rhythm_checks,Rhythm
p=load_style_profile(Path('config/style_profiles/task15_news.yaml')).pacing.model_dump()
def without(ch,a,b,T):   # proposal: the clip's own seconds are cut out of the clock
    L=b-a; return Rhythm(T-L,tuple(sorted({round(t if t<=a else t-L,3) for t in ch if t<=a or t>=b}-{0.0})))
R=collections.defaultdict(collections.Counter)
for k in range(60):
    g=random.Random(f'c{k}'); d=60; T=round(d*g.uniform(.9,1.1),3); w=_narration(T,g); b=fitted_beat_count(d,p,5)
    base=_seen(story_plan(_scenes(b,w),dict(total_duration_s=T,pacing=p,word_timings=w)),T).changes_s
    for L in (3,6,10,20):
        for where in ('start','middle'):
            a=0.0 if where=='start' else g.uniform(15,T-L-5); e=a+L
            seen=rhythm_of([t for t in base if t<a or t>e]+([a] if a else [])+[e],T)
            now=[n for n,ok,_ in rhythm_checks(seen) if not ok]; new=[n for n,ok,_ in rhythm_checks(without((*base,a,e),a,e,T)) if not ok]
            R[(L,where)]['now']+=bool(now); R[(L,where)]['proposal']+=bool(new)
            for n in now: R[(L,where)][n]+=1
for k,v in R.items(): print(k,'of 60:',dict(v))
