import sys,random
sys.path.insert(0,'tests')
from pathlib import Path
from test_every_style_passes_its_own_check import _scenes,_seen,_narration
from vp.profiles import load_style_profile
from vp.visual_story import fitted_beat_count,story_plan
from vp.media.rhythm import opening_likeness,rhythm_checks
p=load_style_profile(Path('config/style_profiles/calm_documentary.yaml')).pacing.model_dump(); d=30; bad=0
for k in range(30):
    g=random.Random(f'l{d}{k}'); T=round(d*g.uniform(.86,1.14),3); w=_narration(T,g); b=fitted_beat_count(d,p,max(1,sum(x['word'].endswith('.') for x in w)))
    rec=[];L=[]
    for n in range(4):
        r=_seen(story_plan(_scenes(b,w),dict(total_duration_s=T,pacing=p,word_timings=w,recent_changes_s=rec[-3:])),T)
        L.append(max([opening_likeness(r.changes_s,o) for o in rec[-3:]] or [0])); rec.append(list(r.changes_s))
    if max(L)>=.8: bad+=1; print(k,T,b,L); [print('   ',x) for x in rec]
print('narrations with a dead end',bad,'of 30')
