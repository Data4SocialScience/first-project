import json
from pathlib import Path
from types import SimpleNamespace as N
from vp.script_repair import keep_what_passed, spoken_length, useful_sources, search_queries
from vp.providers.ollama import drop_unsupported_clauses, trim_segments_to_max_chars, _tidy_spoken_text
from vp.contracts.capabilities import ScriptSegment
R=Path("E:/content-engine/runs/test-video-1/20261228-230143/objects/tenant_default")
L=lambda n: json.loads(next(R.glob(f"art_{n}*")).read_bytes())
draft,fixed=L("d36a")["segments"],L("f8c9")["segments"]
ref=lambda n:[N(**c) for c in L(n)["claim_map"] if c["status"] in("unsupported","conflicting")]
still=ref("d3db"); print("refused:",[c.statement for c in still])
m=keep_what_passed(draft,fixed,still,longest=810)
print("draft",spoken_length(draft),"writer",spoken_length(fixed),"merged",spoken_length(m))
for a,b in zip(draft,m): print(a["segment_id"],"same" if a["text"]==b["text"] else "CHANGED -> "+b["text"])
cut=drop_unsupported_clauses(draft,still); print("cut:",spoken_length(cut),"|",cut[2]["text"])
cut2=drop_unsupported_clauses(fixed,ref("4ab5")); print("cut2:",cut2[2]["text"][:120],"|",cut2[3]["text"])
segs=[ScriptSegment.model_validate({k:v for k,v in s.items() if k in ScriptSegment.model_fields}) for s in draft]
t=trim_segments_to_max_chars(segs,810); print("trim",sum(len(s.text) for s in t)); 
for a,b in zip(segs,t):
    if a.text!=b.text: print(" trimmed",a.segment_id,"->",b.text)
extra=L("d3d1")["sources"]; u=useful_sources(extra,[N(**c) for c in L("d3db")["claim_map"]])
print("extra pages",[s["title"][:40] for s in extra]); print("useful",[s["title"][:60] for s in u])
print(search_queries("the impact of AI on society",[still[0].statement]))
for x in ["One, two. , Three.","A۔ ۔ B، ج۔","۔ کمپیوٹر، ڈیٹا۔","First, . Then 3.5, 1,000 go.","A. . B","He said, then left, ","A? , B"]: print(repr(x),"->",repr(_tidy_spoken_text(x)))
R=Path("E:/content-engine/runs/test-video-1/20261228-231228/objects/tenant_default")
d=json.loads(L("2aac")["raw"]) if isinstance(L("2aac")["raw"],str) else None
segs=[ScriptSegment(segment_id=s["segment_id"],text=s["text"],kind=s.get("kind") or "narration") for s in d["segments"]]
t=trim_segments_to_max_chars(segs,810); print("RUN 2: raw",sum(len(s.text) for s in segs),"->",sum(len(s.text) for s in t)); [print(" ",s.segment_id,"|",s.text) for s in t]
