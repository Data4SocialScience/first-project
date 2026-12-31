"""plan_time.py: planning alone, in seconds, for the real 20-minute test film (its words and scenes), without and with a person. Run in a working copy."""
import sys,time,re
from pathlib import Path
F=Path('E:/content-engine/coordination/roles/editing/test_material/long/film.py'); src=F.read_text(encoding='utf-8'); src=src[:src.index('def lap(')]
WORST=sys.argv[1:]; sys.argv=['film.py',str(F.parents[1]),'1200','x']; exec(compile(src,'film','exec'))
import vp.visual_story as V
def three(s):  # the worst case: three pictures on the first and the last sentence, cut short
    out=[]
    for b in dict.fromkeys(x['beat_id'] for x in s):
        g=[x for x in s if x['beat_id']==b]
        if g[0] is s[0] or g[-1] is s[-1]: g=[{**g[0],'scene_id':f"{g[0]['scene_id']}_{z}",'shot_size':z} for z in ('wide','medium','close')]
        out+=g
    return out
if 'worst' in WORST: scenes=three(scenes)
print('first sentence',round(sents[1][0]['start_s'],2),'s, last',round(T-sents[-1][0]['start_s'],2),'s')
n=[0]; real=V._cut_plan if hasattr(V,'_cut_plan') else None
if real:
    def counted(*a): n[0]+=1; return real(*a)
    V._cut_plan=counted
for st in ('task15_news','task16_news'):
    P=yaml.safe_load(open(f'config/style_profiles/{st}.yaml',encoding='utf-8'))['pacing']
    for who in ('nobody','person'):
        sc=[{**s,'visual_source':'avatar' if who=='person' and (i%6==0 or i==len(scenes)-1) else 'stock'} for i,s in enumerate(scenes)]; n[0]=0; b=[]
        for _ in range(2):
            t0=time.perf_counter(); p=V.story_plan(sc,dict(total_duration_s=T,pacing=P,word_timings=words)); b.append(time.perf_counter()-t0)
        print(st,who,len(sc),'->',len(p),f'{min(b):.1f} s',f'{n[0]//2} plans' if real else '',flush=True)
