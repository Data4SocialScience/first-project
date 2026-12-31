import json,sys
from pathlib import Path
r=Path("E:/content-engine/runs/test-video-1/20261228-230143/objects/tenant_default")
for n in sys.argv[1:]:
    f=next(r.glob(f"art_{n}*")); d=json.loads(f.read_bytes())
    print("=====",f.name,[k for k in d] if isinstance(d,dict) else type(d))
    if "segments" in d:
        print("chars",sum(len(s["text"]) for s in d["segments"]), {k:(v if len(str(v))<600 else str(v)[:600]) for k,v in d.items() if k not in("segments",)})
        for s in d["segments"]: print("-",s.get("segment_id"),s.get("heading") or s.get("role") or "",s.get("source_ids"),"|",s["text"])
    elif "claim_map" in d:
        for c in d["claim_map"]: print("-",c["status"],"|",c["statement"],"|",(c.get("note") or "")[:300],"|q:",(c.get("quote") or "")[:120])
        print({k:str(v)[:500] for k,v in d.items() if k!="claim_map"})
    else: print(json.dumps(d,ensure_ascii=False)[:5000])
