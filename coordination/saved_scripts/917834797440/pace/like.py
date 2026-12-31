import sys,random,time
sys.path.insert(0,'tests')
from pathlib import Path
from test_every_style_passes_its_own_check import _scenes,_seen,_narration
from vp.profiles import load_style_profile
from vp.visual_story import fitted_beat_count,story_plan
from vp.media.rhythm import opening_likeness,rhythm_checks
p=load_style_profile(Path(f'config/style_profiles/{sys.argv[1]}.yaml')).pacing.model_dump()
for d in map(int,sys.argv[2].split(",")):
    t0=time.time(); worst=0;bad=[];free=0
    for k in range(int(sys.argv[3])):
        g=random.Random(f'l{d}{k}'); T=round(d*g.uniform(.86,1.14),3); w=_narration(T,g); b=fitted_beat_count(d,p,max(1,sum(x['word'].endswith('.') for x in w)))
        rec=[]
        for n in range(4):   # the very same narration four times: the hardest case
            q=dict(total_duration_s=T,pacing=p,word_timings=w,recent_changes_s=rec[-3:])
            r=_seen(story_plan(_scenes(b,w),q),T)
            if rec: worst=max(worst,max(opening_likeness(r.changes_s,o) for o in rec[-3:]))
            bad+=[(n,m) for _,ok,m in rhythm_checks(r,rec[-3:]) if not ok]
            rec.append(list(r.changes_s))
    print(sys.argv[1],d,'worst likeness',worst,'fails',bad[:2],len(bad),f'{time.time()-t0:.0f}s',flush=True)
