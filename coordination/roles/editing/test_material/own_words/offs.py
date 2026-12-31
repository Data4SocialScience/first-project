"""offs.py <repo> <SP>: how much of the film each picture stands with the words it was chosen for."""
import sys,json,random,re,time,subprocess,statistics as st
sys.path.insert(0,sys.argv[1]+'/src'); sys.path.insert(0,sys.argv[1])
from pathlib import Path
import yaml,vp
assert str(Path(vp.__file__).resolve()).replace('\\','/').lower().startswith(sys.argv[1].lower()),vp.__file__
import vp.visual_story as V,vp.recipes as R
from tests.test_every_style_passes_its_own_check import _narration,_seen
from vp.media.rhythm import rhythm_checks
SP=sys.argv[2]; O=Path('E:/content-engine/runs/test-video-1/20261229-012433/objects/tenant_default'); L=lambda p:json.loads(Path(p).read_text(encoding='utf-8'))
w1=L(O/'art_2cddc8779444.json')['word_timings']; old=L(O/'art_b0f3351d247c.json')['scenes']
def cover(plan,words,T):
    s=sorted(R.beat_starts(plan,words).items()); s[0]=(s[0][0],0.0); on=half=0; a=[p['timeline_start_s'] for p in plan]+[T]
    for i in range(len(plan)):
        k=[j for j,(x,_) in enumerate(s) if x<=i]
        if not k: continue
        k=k[-1]; x,y=s[k][1],(s[k+1][1] if k+1<len(s) else T); d=a[i+1]-a[i]; o=min(d,max(0,min(a[i+1],y+.3)-max(a[i],x-.3))); on+=o; half+=o>=d/2-1e-9
    return round(100*on/T),half,len(plan)
print('film of 29 Dec',cover(old,w1,58.02))
drop=('timeline_start_s','target_duration_s','recipe','window','emphasis_points','punch_in_scale','section_start','wanted_treatment','wanted_pace','graphics')
sc=[{k:v for k,v in s.items() if k not in drop} for s in old]; Y=lambda n:yaml.safe_load(Path(sys.argv[1]+f'/config/style_profiles/{n}.yaml').read_text(encoding='utf-8'))['pacing']
for n in ('task15_news','task16_news'):
    p=V.story_plan(sc,dict(total_duration_s=58.6,pacing=Y(n),word_timings=w1)); r=_seen(p,58.6)
    print('video 1 remade',n,cover(p,w1,58.6),'starts',[round(x['timeline_start_s'],1) for x in p],'pace',r.pace_range,all(o for _,o,_ in rhythm_checks(r)))
T='E:/content-engine/coordination/roles/editing/test_material/arch/cp/'; W={'video1':w1}
for j in ('job_8414348dd4c7','job_ac61b1a9ff8d'): W[j[4:8]]=L(T+j+'.json')['word_timings']
for t in (20,45,60,90,180):
    for k in range(4): W[f'made{t}_{k}']=_narration(t,random.Random(t*10+k))
group=getattr(V,'_sentence_groups',V._contiguous_groups)
print('NEW VIDEOS  share of the time with its own words: mean, worst; pictures at least half; longest still in 15 s mean/max; passes; seconds')
for y in sorted(Path(sys.argv[1]+'/config/style_profiles').glob('*.yaml')):
    pc=yaml.safe_load(y.read_text(encoding='utf-8'))['pacing']; row=[]
    for name,words in W.items():
        words=[x for x in words if x['end_s']<=180]; total=round(words[-1]['end_s']+.7,3)
        sents=[x.strip() for x in re.split(r'(?<=[۔.!؟?])\s+',' '.join(x['word'] for x in words)) if x.strip()]
        n=V.fitted_beat_count(total,pc,len(sents))
        if not n: continue
        g=group(sents,n)
        scenes=[dict(scene_id=f's{i}',beat_id=f'b{i//3}',section_id=f'p{i//12}',shot_size=('wide','medium','close')[i%3],sentence=' '.join(g[i//3]),visual_source='stock') for i in range(3*len(g))]
        t=time.perf_counter(); plan=V.story_plan(scenes,dict(total_duration_s=total,pacing=pc,word_timings=words)); t=time.perf_counter()-t
        r=_seen(plan,total); first=max(l for a,l in zip((0.0,*r.changes_s),r.shots_s) if a<15)
        row.append((name,*cover(plan,words,total),first,all(o for _,o,_ in rhythm_checks(r)),t))
    c=list(zip(*row)); print(f'{y.stem:24} {st.mean(c[1]):.0f}% {min(c[1])}%  {sum(c[2])}/{sum(c[3])}  still {st.mean(c[4]):.1f}/{max(c[4]):.1f}  pass {sum(c[5])}/{len(row)}  {sum(c[6]):.0f}s ',[f'{a} {b}%' for a,b,*_ in row if b<80])
N='E:/content-engine/work/editing-words'
if sys.argv[1].endswith('editing-faces'):
    print('===== REPAIRED',flush=True); subprocess.run([N+'/.venv/Scripts/python.exe',__file__,N,SP],stdout=sys.stdout,stderr=sys.stdout)
