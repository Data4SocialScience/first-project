"""offs.py <repo> <SP>: how far pictures stand from the words they were chosen for."""
import sys,json,random,re,statistics as st
sys.path.insert(0,sys.argv[1]+'/src'); sys.path.insert(0,sys.argv[1])
from pathlib import Path
import yaml,vp
assert str(Path(vp.__file__).resolve()).replace('\\','/').lower().startswith(sys.argv[1].lower()),vp.__file__
import vp.visual_story as V,vp.recipes as R
from tests.test_every_style_passes_its_own_check import _narration
SP=sys.argv[2]; O=Path('E:/content-engine/runs/test-video-1/20261229-012433/objects/tenant_default'); L=lambda p:json.loads(Path(p).read_text(encoding='utf-8'))
w1=L(O/'art_2cddc8779444.json')['word_timings']; old=L(O/'art_b0f3351d247c.json')['scenes']
def offs(plan,scenes,words,n=None):
    s=R.beat_starts(scenes,words); return [(plan[i]['scene_id'],round(plan[i]['timeline_start_s'],1),round(plan[i]['timeline_start_s']-at,1)) for i,at in sorted(s.items()) if i]
print('film of 29 Dec      ',offs(old,old,w1))
drop=('timeline_start_s','target_duration_s','recipe','window','emphasis_points','punch_in_scale','section_start','wanted_treatment','wanted_pace','graphics')
sc=[{k:v for k,v in s.items() if k not in drop} for s in old]; Y=lambda n:yaml.safe_load(Path(sys.argv[1]+f'/config/style_profiles/{n}.yaml').read_text(encoding='utf-8'))['pacing']
p=Y('task15_news')
for name,pc in (('as remade',{k:p[k] for k in ('min_shot_s','max_shot_s','punch_in_max_zoom')}),('with all style values',p)):
    print('video 1',name,offs(V.story_plan(sc,dict(total_duration_s=58.6 if 'editing' in sys.argv[1] else 58.02,pacing=pc,word_timings=w1)),sc,w1))
T='E:/content-engine/coordination/roles/editing/test_material/arch/cp/'; W={'video1':w1}
for j in ('job_8414348dd4c7','job_ac61b1a9ff8d'): W[j[4:8]]=L(T+j+'.json')['word_timings']
for t in (45,60,90):
    for k in range(3): W[f'made{t}_{k}']=_narration(t,random.Random(t*10+k))
group=getattr(V,'_sentence_groups',V._contiguous_groups)
print('NEW VIDEOS: pictures against their words: mean, worst; share more than 3 s away; early/late mean')
for y in sorted(Path(sys.argv[1]+'/config/style_profiles').glob('*.yaml')):
    pc=yaml.safe_load(y.read_text(encoding='utf-8'))['pacing']; al=[]; line=[]
    for name,words in W.items():
        words=[x for x in words if x['end_s']<=180]; total=round(words[-1]['end_s']+.3,3)
        sents=[x.strip() for x in re.split(r'(?<=[۔.!؟?])\s+',' '.join(x['word'] for x in words)) if x.strip()]
        n=V.fitted_beat_count(total,pc,len(sents))
        if not n: continue
        g=group(sents,n)
        scenes=[dict(scene_id=f's{i}',beat_id=f'b{i//3}',section_id=f'p{i//12}',shot_size=('wide','medium','close')[i%3],sentence=' '.join(g[i//3]),visual_source='stock') for i in range(3*len(g))]
        o=[x[2] for x in offs(V.story_plan(scenes,dict(total_duration_s=total,pacing=pc,word_timings=words)),scenes,words)]
        al+=o; line.append((name,max(map(abs,o),default=0)))
    print(f'{y.stem:24} mean {st.mean(map(abs,al)):.1f} worst {max(map(abs,al)):.1f}  over 3 s: {sum(abs(x)>3 for x in al)}/{len(al)}  signed {st.mean(al):+.1f} ',[f'{a} {b}' for a,b in line if b>3])
