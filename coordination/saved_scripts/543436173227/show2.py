import json,sys
from pathlib import Path
r=Path(sys.argv[1])
for f in sorted(r.glob("art_*"),key=lambda p:p.stat().st_mtime):
    try: d=json.loads(f.read_bytes())
    except Exception: print("page",f.name,len(f.read_bytes().decode("utf-8","replace"))); continue
    if not isinstance(d,dict): continue
    if "segments" in d:
        print("SCRIPT",f.name,sum(len(s["text"]) for s in d["segments"]),"shortened",d.get("length_shortened"))
        for s in d["segments"]: print("  -",s["segment_id"],s.get("kind"),"|",s["text"])
        o=d.get("outline"); print("  OUTLINE",json.dumps(o,ensure_ascii=False)[:1500])
        raw=json.loads(d["raw"]) if d["raw"].startswith("{") else {}
        print("  RAW", sum(len(s["text"]) for s in raw.get("segments",[])), [s["text"][-90:] for s in raw.get("segments",[])][-2:])
    elif "claim_map" in d and "sources" not in d:
        print("CHECK",f.name)
        for c in d["claim_map"]:
            if c["status"] not in("supported",): print("  -",c["status"],c["statement"],"|",(c.get("note")or"")[:200])
    elif "verdict" in d: print("REVIEW",d["verdict"],d["rubric_scores"],json.dumps(d["reasons"],ensure_ascii=False,indent=1))
    elif "sources" in d: print("SOURCES",f.name,[(s["title"][:60],s["url"][:50]) for s in d["sources"]],d.get("research_summary",{}).get("queries"))
