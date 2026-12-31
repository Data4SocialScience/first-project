import json,sys
from datetime import datetime
r=[];
for l in open(sys.argv[1],encoding="utf-8"):
    try:o=json.loads(l)
    except: continue
    if str(o.get("event","")).startswith(("stage.","pipeline.")): r.append(o)
t=lambda o:datetime.fromisoformat(str(o.get("timestamp") or o.get("ts")).replace("Z","+00:00"))
print("whole:",r[0].get("event"),"->",r[-1].get("event"),round((t(r[-1])-t(r[0])).total_seconds()/60,1),"min")
op={}
for o in r:
    if o["event"]=="stage.started": op[o.get("stage")]=t(o)
    elif o["event"].startswith("stage.") and o.get("stage") in op: 
        d=(t(o)-op.pop(o["stage"])).total_seconds()
        if d>3: print(f"{o['stage']:28}{d:7.0f} s")
