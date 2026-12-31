import pickle,os,re,collections as C,bisect
exec(open(os.path.join(os.path.dirname(__file__),"usage2.py")).read().split("big=[(")[0])
T=sum(cost(m,u) for d in out.values() for _,m,u in d["msgs"].values())
wait=re.compile(r"\b(wait|waiting|look again|progress|how far|follow the|still running|until)\b|sleep \d{2,}",re.I)
main=[(f,d) for f,d in out.items() if "subagents" not in f and len(d["msgs"])>100]
W=0
for f,d in main:
    ms=sorted(d["msgs"].values(),key=lambda x:x[0]);c=sum(cost(m,u) for _,m,u in ms)
    ts_=[m[0] for m in ms];w=0;n=0;wh=0
    for x in d["tools"].values():
        if x[1] in("Bash","PowerShell") and wait.search(str(x[2].get("description",""))+" "+str(x[2].get("command",""))[:3000] if re.search(r"sleep \d{2,}",str(x[2].get("command",""))) else str(x[2].get("description",""))):
            i=bisect.bisect_right(ts_,x[3]) if len(x)==4 else None
            n+=1
            if len(x)==4: wh+=x[3]-x[0]
            if i is not None and i<len(ms): w+=cost(ms[i][1],ms[i][2])
    W+=w
    # simultaneous-tool-safe busy hours
    e=d["ev"];busy=sum(min(b-a,1e9) for (a,ka),(b,kb) in zip(e,e[1:]) if kb!="u" and b-a<3600)
    big=sum(cost(m,u) for _,m,u in ms if u["in"]+u["cw"]+u["cr"]>250000)
    print(f"{(d['title'] or '')[:24]:25} waiting checks {n:4} = {wh/3600:4.1f} h, {100*w/c:3.0f}% of its use | with chat over 250k: {100*big/c:3.0f}% | max chat {max(u['in']+u['cw']+u['cr'] for _,_,u in ms)//1000}k")
print("waiting checks, all:",f"{100*W/T:.0f}%")
p=[(m,u) for f,d in main if (d['title'] or '').startswith('Tasks 49') for _,m,u in d["msgs"].values()]
a=sum(cost(m,u) for m,u in p);b=sum(cost("claude-opus-5-6",u) for m,u in p)
print(f"Platform now {100*a/T:.0f}% ; same work on newer model {100*b/T:.0f}% of today's total")
