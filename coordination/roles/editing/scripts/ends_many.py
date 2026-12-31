"""ends_many.py <style> <tries> <plan folder>...: the same film planned with many different draws; averages, for old and new program."""
import json,sys,statistics as st
from pathlib import Path
import yaml
from vp.visual_story import story_plan
from vp.recipes import planned_share,plan_passes,beat_starts
sty=yaml.safe_load(open(f"config/style_profiles/{sys.argv[1]}.yaml",encoding="utf-8"))["pacing"]; N=int(sys.argv[2])
for d in sys.argv[3:]:
    P=Path(d); S=json.load(open(P/"edit_plan.json",encoding="utf-8"))["scenes"]; w=json.load(open(P/"words.json",encoding="utf-8")); w=w if isinstance(w,list) else w.get("word_timings") or w["words"]
    src={s["scene_id"]:s["source_policy"]["primary"] for s in S}; sh=json.load(open(P/"shots.json",encoding="utf-8"))["scenes"]; total=max(s["timeline_start_s"]+s["target_duration_s"] for s in S)
    rows=[]
    for n in range(N):
        sc=[{**s,"visual_source":src.get(s["scene_id"],s["visual_source"]),"scene_id":f"{n}_{s['scene_id']}"} for s in sh]
        p=story_plan(sc,pr:=dict(total_duration_s=total,pacing=sty,word_timings=w)); b=beat_starts(p,w); ends=[x["timeline_start_s"] for x in p[1:]]+[total]
        sec=next(i for i,x in enumerate(p) if x["beat_id"]==sh[3]["beat_id"]); last=next(i for i,x in enumerate(p) if x["beat_id"]==sh[-1]["beat_id"])
        person=[(e-x["timeline_start_s"]) for x,e in zip(p,ends) if x["visual_source"]=="avatar"]
        rows.append((planned_share(p,pr),p[sec]["timeline_start_s"]-b.get(sec,0),p[last]["timeline_start_s"]-b.get(last,0),sum(person),max(e-x["timeline_start_s"] for x,e in zip(p,ends) if x["timeline_start_s"]<15),len(p),plan_passes(p,pr),bool(p[0].get("emphasis_points"))))
    f=lambda k:f"{st.mean(r[k] for r in rows):.2f} ({min(r[k] for r in rows):.2f} to {max(r[k] for r in rows):.2f})"
    print(P.parent.name,f"\n  own words {f(0)}\n  second sentence late {f(1)}\n  last sentence late {f(2)}\n  person seconds {f(3)}\n  longest picture in first 15 s {f(4)}\n  pictures {f(5)}  passes {sum(r[6] for r in rows)}/{N}  jump in the first picture {sum(r[7] for r in rows)}/{N}",flush=True)
