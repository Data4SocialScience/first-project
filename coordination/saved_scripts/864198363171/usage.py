import json,sys,glob,os,re,collections as C
from datetime import datetime,timezone
base=r"C:\Users\codex\.claude\projects"
def ts(s): return datetime.fromisoformat(s.replace("Z","+00:00")).timestamp()
rows=[]
files=[f for d in ("E--content-engine-coordination","E--content-engine") for f in glob.glob(os.path.join(base,d,"*.jsonl"))+glob.glob(os.path.join(base,d,"*","subagents","*.jsonl"))]
W=lambda u:(u["in"]*1+u["cw"]*2+u["cr"]*0.05+u["out"]*5)  # relative to Opus 5.6 input price; 1h cache write x2, read $0.20/4
out={}
for f in files:
    ev=[];msgs={};first=None;tools={};peer=0;own=0;title=None
    for line in open(f,encoding="utf-8",errors="replace"):
        try:o=json.loads(line)
        except: continue
        if o.get("type") in("custom-title","ai-title"): title=o.get("customTitle") or o.get("aiTitle") or title
        if o.get("type") not in("user","assistant") or "timestamp" not in o: continue
        t=ts(o["timestamp"]);m=o.get("message",{});c=m.get("content")
        if o["type"]=="assistant":
            u=m.get("usage")
            if u and m.get("model")!="<synthetic>":
                msgs[m["id"]]=(t,m.get("model"),dict(**{"in":u.get("input_tokens",0),"cw":u.get("cache_creation_input_tokens",0),"cr":u.get("cache_read_input_tokens",0),"out":u.get("output_tokens",0)}))
            k="a"
            for b in c if isinstance(c,list) else []:
                if b.get("type")=="tool_use":
                    tools[b["id"]]=(t,b["name"],b.get("input",{}));k="tu"
            ev.append((t,k))
        else:
            isres=isinstance(c,list) and any(b.get("type")=="tool_result" for b in c)
            if isres:
                ev.append((t,"tr"))
                for b in c:
                    if b.get("type")=="tool_result" and b.get("tool_use_id") in tools:
                        x=tools[b["tool_use_id"]]
                        if len(x)==3: tools[b["tool_use_id"]]=x+(t,)
            elif not o.get("isMeta"):
                txt=c if isinstance(c,str) else " ".join(b.get("text","") for b in c if isinstance(b,dict))
                if first is None: first=txt[:90]
                if "cross-session-message" in txt: peer+=1
                elif "task-notification" in txt or "command-name" in txt: pass
                else: own+=1
                ev.append((t,"u"))
    if not msgs: continue
    out[f]=dict(ev=sorted(ev),msgs=msgs,tools=tools,peer=peer,own=own,title=title,first=first)
import pickle;pickle.dump(out,open(os.path.join(os.path.dirname(__file__),"usage.pkl"),"wb"))
tot=sum(W(u) for d in out.values() for _,_,u in d["msgs"].values())
print("total units M",round(tot/1e6,1))
print(f"{'session':26}{'share%':>7}{'calls':>6}{'span h':>7}{'model h':>8}{'tool h':>7}{'idle h':>7}{'avgctx k':>9}{'out k':>7}{'cr M':>7}{'cw M':>6} peer own | share: write/read/out  models")
for f,d in sorted(out.items(),key=lambda x:-sum(W(u) for _,_,u in x[1]["msgs"].values())):
    e=d["ev"];mod=tool=idle=0
    for (a,ka),(b,kb) in zip(e,e[1:]):
        g=b-a
        if kb in("a","tu"): 
            if g<1200: mod+=g
            else: idle+=g
        elif kb=="tr": tool+=g
        else: idle+=g
    us=[u for _,_,u in d["msgs"].values()];w=sum(map(W,us));n=len(us)
    s=lambda k:sum(u[k] for u in us)
    nm=("SUB " if "subagents" in f else "")+(d["title"] or os.path.basename(f)[:8])
    print(f"{nm[:25]:26}{100*w/tot:7.1f}{n:6}{(e[-1][0]-e[0][0])/3600:7.1f}{mod/3600:8.1f}{tool/3600:7.1f}{idle/3600:7.1f}{(s('in')+s('cw')+s('cr'))/n/1000:9.0f}{s('out')/1000:7.0f}{s('cr')/1e6:7.1f}{s('cw')/1e6:6.2f} {d['peer']:4}{d['own']:4} | {100*2*s('cw')/w:3.0f}/{100*.05*s('cr')/w:3.0f}/{100*5*s('out')/w:3.0f} {dict(C.Counter(m for _,m,_ in d['msgs'].values()))} {os.path.basename(f)[:8]}")
