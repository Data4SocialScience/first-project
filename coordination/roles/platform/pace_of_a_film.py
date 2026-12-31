import sys,json
from pathlib import Path
sys.stdout.reconfigure(encoding="utf-8")
from vp.media.rhythm import measure_rhythm,rhythm_checks
J=Path(sys.argv[1]); f=J/"objects/tenant_default/art_a91acfcb3486.mp4"
e=json.load(open(J.parent/"plan/edit_plan.json",encoding="utf-8")); plan=[s["timeline_start_s"] for s in e["scenes"]][1:]
r=measure_rhythm(f,66.85); print("range",r.pace_range,"changes",len(r.changes_s)); 
for t in r.changes_s:
    near=min(plan,key=lambda p:abs(p-t)); print(t, "planned" if abs(near-t)<0.3 else "EXTRA in "+[s["scene_id"] for s in e["scenes"] if s["timeline_start_s"]<=t][-1])
print("planned but not seen",[p for p in plan if min(abs(p-t) for t in r.changes_s)>=0.3]); print(rhythm_checks(r))
