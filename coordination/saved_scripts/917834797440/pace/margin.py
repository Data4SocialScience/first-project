import sys,random,yaml,time
sys.path.insert(0,'tests')
from test_every_style_passes_its_own_check import _scenes,_seen,_narration
from vp.visual_story import fitted_beat_count,story_plan
from pathlib import Path
from vp.profiles import load_style_profile
p=load_style_profile(Path(f'config/style_profiles/{sys.argv[1]}.yaml')).pacing.model_dump()
for pp in (p,{k:p[k] for k in('min_shot_s','max_shot_s')}):
  for d in map(int,sys.argv[3].split(',')):
    t0=time.time(); pr=[];op=[];lo=[]
    for k in range(int(sys.argv[2])):
        g=random.Random(f'm{d}{k}'); T=round(d*g.uniform(.86,1.14),3); w=_narration(T,g)
        b=fitted_beat_count(d,pp,max(1,sum(x['word'].endswith('.') for x in w)))
        r=_seen(story_plan(_scenes(b,w),dict(total_duration_s=T,pacing=pp,word_timings=w)),T)
        if len(r.shots_s)>=9: pr.append(r.pace_range)
        op.append(r.first_change_s); lo.append(r.longest_unchanged_s)
    pr.sort(); print(sys.argv[1],'zoom' if len(pp)>2 else 'default',d,'pace min/2nd/median',pr[:2],pr[len(pr)//2] if pr else '-','| opening max',max(op),'| longest',max(lo),f'{time.time()-t0:.0f}s',flush=True)
