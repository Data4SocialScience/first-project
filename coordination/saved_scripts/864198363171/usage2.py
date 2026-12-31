import pickle,os,collections as C,re
from datetime import datetime,timezone,timedelta
out=pickle.load(open(os.path.join(os.path.dirname(__file__),"usage.pkl"),"rb"))
P={"claude-opus-5":(5,10,.5,25),"claude-opus-5-6":(4,8,.2,20),"claude-sonnet-5-6":(2,4,.1,10),"claude-haiku-5-5":(.1,.2,.01,.5)}
def cost(m,u): 
    p=P.get(m,P["claude-opus-5-6"]);return (u["in"]*p[0]+u["cw"]*p[1]+u["cr"]*p[2]+u["out"]*p[3])/1e6
pk=lambda t:datetime.fromtimestamp(t,timezone(timedelta(hours=5))).strftime("%d %H:%M")
big=[(sum(cost(m,u) for _,m,u in d["msgs"].values()),f,d) for f,d in out.items()]
big.sort(key=lambda x:-x[0]);T=sum(b[0] for b in big)
for c,f,d in big[:8]:
    ms=sorted(d["msgs"].values(),key=lambda x:x[0])
    print(f"\n### {d['title'] or os.path.basename(f)[:8]}  {100*c/T:.0f}% of list-price value")
    # hours by day
    # cold restarts: big rewrite
    cold=[(t,u) for (t,m,u) in ms if u["cw"]>60000]
    cc=sum(cost(m,u) for (t,m,u) in ms if u["cw"]>60000)
    gaps=[(b[0]-a[0])/3600 for a,b in zip(ms,ms[1:]) if b[2]["cw"]>60000]
    print(f" big re-reads of the whole chat: {len(cold)}, {100*cc/c:.0f}% of its use; pauses before them h: {[round(g,1) for g in gaps]}")
    tl=[(x[3]-x[0],x) for x in d["tools"].values() if len(x)==4]
    tl.sort(key=lambda x:-x[0])
    k=C.Counter();n=C.Counter()
    for g,x in tl: k[x[1]]+=g;n[x[1]]+=1
    print(" tool time h:",{a:(round(v/3600,2),n[a]) for a,v in k.most_common(6)})
    for g,x in tl[:6]:
        i=x[2];print(f"  {g/3600:5.2f}h {pk(x[0])} {x[1]} bg={i.get('run_in_background')} | {(i.get('description') or i.get('summary') or str(i))[:100]}")
    te=[x for g,x in tl if x[1] in("Bash","PowerShell") and re.search(r"pytest",str(x[2].get("command","")))]
    tt=[g for g,x in tl if x[1] in("Bash","PowerShell") and re.search(r"pytest",str(x[2].get("command","")))]
    fg=sum(tt)
    print(f" test commands: {len(te)}, direct time {fg/3600:.1f} h; screenshots/images read {sum(1 for g,x in tl if x[1]=='Read' and re.search(r'(png|jpg)$',str(x[2].get('file_path',''))))}; subagents {n['Agent']}")
days=C.Counter()
for f,d in out.items():
    for t,m,u in d["msgs"].values(): days[pk(t)[:2]]+=cost(m,u)
print("\nby day (Pakistan):",{k:f"{100*v/T:.0f}%" for k,v in sorted(days.items())})
kinds=C.Counter()
for f,d in out.items():
    for t,m,u in d["msgs"].values():
        p=P.get(m,P["claude-opus-5-6"])
        for i,k in enumerate(("in","cw","cr","out")): kinds[k]+=u[k]*p[i]/1e6
print("by kind:",{k:f"{100*v/T:.0f}%" for k,v in kinds.items()})
