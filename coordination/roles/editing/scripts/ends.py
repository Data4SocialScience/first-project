"""ends.py <style> <plan folder>...: the same saved scenes and voice cut with the program of the current folder."""
import json,sys,time
from pathlib import Path
import yaml
from vp.visual_story import story_plan
from vp.recipes import planned_share,plan_passes,beat_starts,planned_rhythm
STYLE=sys.argv[1]
for d in sys.argv[2:]:
    P=Path(d); pl=json.load(open(P/"edit_plan.json",encoding="utf-8")); w=json.load(open(P/"words.json",encoding="utf-8")); w=w if isinstance(w,list) else w.get("word_timings") or w["words"]
    S=pl["scenes"]; sh=json.load(open(P/"shots.json",encoding="utf-8"))["scenes"]; src={s["scene_id"]:s["source_policy"]["primary"] for s in S}
    sty=yaml.safe_load(open("config/style_profiles/"+STYLE+".yaml",encoding="utf-8"))["pacing"]
    total=max(s["timeline_start_s"]+s["target_duration_s"] for s in S)
    sc=[{**s,"visual_source":src.get(s["scene_id"],s["visual_source"])} for s in sh]
    pr=dict(total_duration_s=total,pacing=sty,word_timings=w); t=time.time(); p=story_plan(sc,pr); t=time.time()-t
    print(P.parent.name,len(p),"pictures of",len(sc),f"share {planned_share(p,pr):.3f} passes {plan_passes(p,pr)} plan {t:.1f}s total {total:.2f}")
    b=beat_starts(p,w); r=planned_rhythm(p,total)
    print("  changes start",[round(x,2) for x in r.changes_s if x<15],"end",[round(x,2) for x in r.changes_s if x>total-8])
    print("  pictures",[(x["scene_id"][6:],x["shot_size"][0],round(x["timeline_start_s"],2),x["recipe"],[round(e,2) if isinstance(e,float) else e for e in x.get("emphasis_points") or []]) for x in p if x["timeline_start_s"]<17 or x["timeline_start_s"]>total-10])
    print("  late:",[(p[i]["scene_id"],round(p[i]["timeline_start_s"]-b[i],2)) for i in b if abs(p[i]["timeline_start_s"]-b[i])>.3])
    print("  person seconds",round(sum((p[i+1]["timeline_start_s"] if i+1<len(p) else total)-x["timeline_start_s"] for i,x in enumerate(p) if x["visual_source"]=="avatar"),2),[(x["scene_id"][6:],round((p[i+1]["timeline_start_s"] if i+1<len(p) else total)-x["timeline_start_s"],2)) for i,x in enumerate(p) if x["visual_source"]=="avatar"])
