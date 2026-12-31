import sys,glob,json,yaml,collections
sys.path.insert(0,'tests')
from test_every_style_passes_its_own_check import _scenes,_seen
from vp.visual_story import fitted_beat_count,story_plan
from vp.media.rhythm import rhythm_checks
seen={}
def walk(o):
    if isinstance(o,dict):
        for k,v in o.items():
            if k=='word_timings' and isinstance(v,list) and v and isinstance(v[0],dict) and 'start_s' in v[0]: yield v
            else: yield from walk(v)
    elif isinstance(o,list):
        for v in o: yield from walk(v)
for f in glob.glob(sys.argv[1]+'/arch/cp/*.json')+['tests/fixtures/herbs_run/edit_inputs.json']:
    for w in walk(json.load(open(f,encoding='utf-8'))): seen[(len(w),round(w[-1]['end_s'],1))]=w
print(len(seen),'real voices:',sorted(k[1] for k in seen))
c=collections.Counter()
for (n,end),w in seen.items():
    total=round(end+.3,3)
    if total<20: continue
    for f in glob.glob('config/style_profiles/*.yaml'):
        p=yaml.safe_load(open(f,encoding='utf-8')); 
        for pp in (p['pacing'],{k:p['pacing'][k] for k in('min_shot_s','max_shot_s')}):
            b=fitted_beat_count(total,pp,max(1,sum(x['word'][-1] in '۔.?!؟' for x in w)))
            try: bad=[m for _,ok,m in rhythm_checks(_seen(story_plan(_scenes(b,w),dict(total_duration_s=total,pacing=pp,word_timings=w)),total)) if not ok]
            except Exception as x: bad=[str(x)[:60]]
            c['ok' if not bad else 'bad']+=1
            if bad: print(p['name'],total,bad)
print(dict(c))
