import random, yaml, glob, collections
from itertools import pairwise
from vp.failures import PipelineFailure
from vp.media import rhythm as R
from vp.recipes import WINDOWS_OPEN_AT
from vp.visual_story import story_plan, fitted_beat_count
def words(total, rng):
    t=0.0; out=[]; n=0
    while t < total-0.6:
        d=rng.uniform(.18,.55); n+=1
        end=n%rng.randint(9,16)==0
        out.append({"word":f"w{n}"+("." if end else ""),"start_s":round(t,3),"end_s":round(min(t+d,total-.3),3)})
        t+=d+(rng.uniform(.25,.6) if end else rng.uniform(0,.06))
    return out
def changes(rows):
    e=set()
    for r in rows:
        s=r["timeline_start_s"]; e.add(round(s,3))
        for at in r.get("emphasis_points",[]): e.add(round(s+at,3))
    out=[]
    for t in sorted(e):
        if t>=.5 and (not out or t-out[-1]>=.9): out.append(t)
    return tuple(out)
import pytest, time
@pytest.mark.parametrize("f", sorted(glob.glob("config/style_profiles/*.yaml")))
def test_pace(f):
    if True:
        y=yaml.safe_load(open(f,encoding="utf-8")); p=y["pacing"]; name=y["name"]
        for dur in (30,60,90):
            c=collections.Counter()
            for k in range(6):
                rng=random.Random(f"{name}{dur}{k}"); total=dur*rng.uniform(.93,1.07); w=words(total,rng)
                sents=max(2,sum(x["word"].endswith(".") for x in w)); beats=fitted_beat_count(total,p,sents)
                if not beats: c["no plan (as before?)"]+=1; continue
                sc=[{"scene_id":f"s{i}","beat_id":f"b{i//3}","shot_size":("wide","medium","close")[i%3],"section_id":f"sec{(i//3)//4}","main_subject":f"m{i//3}","sentence":f"S{i//3}.","visual_source":"stock"} for i in range(beats*3)]
                try: rows=story_plan(sc,{"total_duration_s":round(total,3),"pacing":p,"word_timings":w})
                except PipelineFailure as x: c["stops: "+str(x)[:40]]+=1; continue
                bad=[n for n,ok,_ in R.rhythm_checks(R.Rhythm(round(total,3),changes(rows))) if not ok]
                c["ok" if not bad else "+".join(bad)]+=1
            print("PACE",name,p["min_shot_s"],p["max_shot_s"],p.get("punch_in_max_zoom"),f"{dur}s",dict(c), flush=True)
