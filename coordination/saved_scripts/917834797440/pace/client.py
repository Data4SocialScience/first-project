"""client.py <style> <n>: share of plans the check stops, by client clips. The planner knows the clips."""
import sys,random,collections,time
sys.path.insert(0,'tests')
from pathlib import Path
from test_every_style_passes_its_own_check import _scenes,_narration
from vp.profiles import load_style_profile
from vp.visual_story import fitted_beat_count,story_plan
from vp.recipes import planned_rhythm
from vp.client_clips import planned_spans
from vp.media.rhythm import rhythm_checks
p=load_style_profile(Path(f'config/style_profiles/{sys.argv[1]}.yaml')).pacing.model_dump()
def ins(i,t,L): return dict(insert_id=f'i{i}',anchor=dict(kind='timecode',t_s=round(t,3),narration_frozen=True),media=dict(artifact_id=f'm{i}',media_type='video/mp4'),treatment=dict(trim_in_s=0.0,trim_out_s=L))
C={f'{L}s {w}':(lambda T,g,L=L,w=w:[(0.0 if w=='start' else T-L if w=='end' else g.uniform(8,T-L-8),L)]) for L in (3,6,10,20) for w in ('start','middle','end')}
C['two apart']=lambda T,g:[(8.0,7.0),(30.0,9.0)]; C['two touching']=lambda T,g:[(20.0,6.0),(26.0,9.0)]; C['two near']=lambda T,g:[(20.0,6.0),(28.5,6.0)]; C['most']=lambda T,g:[(5.0,15.0),(25.0,20.0)]
R=collections.OrderedDict(); t0=time.time()
import os
W=os.environ.get("CASES","").split(",")
for n,f in C.items():
    if W!=[""] and not any(x in n for x in W): continue
    bad=[]; hid=[]
    for k in range(int(sys.argv[2])):
        g=random.Random(f'c{k}'); T=round(60*g.uniform(.9,1.1),3); w=_narration(T,g); I=[ins(i,t,L) for i,(t,L) in enumerate(f(T,g))]
        b=fitted_beat_count(60,p,5); plan=story_plan(_scenes(b,w),dict(total_duration_s=T,pacing=p,word_timings=w,owner_inserts=I))
        sp=planned_spans(plan,I,{}); hid.append((sum(any(a-.01<=r["timeline_start_s"] and r["timeline_start_s"]+r["target_duration_s"]<=b_+.01 for a,b_ in sp) for r in plan),len(plan)))
        bad+=[m.split(' (')[0][-38:] for _,ok,m in rhythm_checks(planned_rhythm(plan,T,planned_spans(plan,I,{}))) if not ok]
    print(sys.argv[1],n,"stopped",len(bad),bad[:2],"hidden pictures",round(sum(x for x,_ in hid)/len(hid),1),"of",round(sum(y for _,y in hid)/len(hid)),flush=True)
print(sys.argv[1],'done',f'{time.time()-t0:.0f}s',flush=True)
