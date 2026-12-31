"""Look at saved hearing results without listening again: speed, counts, and the word times around planted repeats."""
import json,sys
from pathlib import Path
from vp.voice import listen
E=Path(sys.argv[1])/"ears"; R=[json.loads(l) for w in ("good","bad") for l in (E/f"heard_{w}.jsonl").read_text(encoding="utf-8").splitlines()]
from collections import Counter,defaultdict
c=defaultdict(Counter)
for x in R:
    hd=[listen.Heard(*w) for w in x["heard"]]; v=listen.compare(x["text"],hd,language="ur",audio_s=x["s"],chars_per_second=16.0); x["v"]=v
    c[x["kind"]]["fault" if v.faults else "doubt" if v.doubts else "nothing"]+=1; c[x["kind"]]["all"]+=1
for k,v in c.items(): print(k,dict(v))
for k in ("good","bad"):
    q=[x for x in R if (x["kind"]=="good")==(k=="good")]; print(k,"speed",round(sum(x["el"] for x in q)/sum(x["s"] for x in q),2),"max",round(max(x["el"]/x["s"] for x in q),1))
for x in R:
    if x["kind"]!="repeat3": continue
    W=x["heard"]; n=len(x["said"].split()); best=[]
    for i,w in enumerate(W):
        gap=(W[i+1][1] if i+1<len(W) else x["s"])-w[2]; best.append((round(gap,2),"gap after",w[0])); best.append((round(w[2]-w[1],2),"length of",w[0]))
    best.sort(reverse=True); s=" ".join(w[0] for w in W); f=x["said"].split()[0]
    print(x["name"],"|",x["said"],"| times heard",s.count(x["said"]),"|",best[:4])
    j=[i for i,w in enumerate(W) if w[0].strip("،۔")==x["said"].split()[-1].strip("،۔")]
    print("    ",[(w[0],round(w[1],2),round(w[2],2),round(w[3],2)) for w in W[max(0,(j or [n])[0]-n):(j or [n])[0]+n+1]])
g=[]
for x in R:
    if x["kind"]=="good":
        W=x["heard"]; g+= [(round(b[1]-a[2],2),a[0],x["name"]) for a,b in zip(W,W[1:])]; 
print("good: longest gaps",sorted(g,reverse=True)[:8]); print("good: longest words",sorted([(round(w[2]-w[1],2),w[0],x["name"]) for x in R if x["kind"]=="good" for w in x["heard"]],reverse=True)[:10])
