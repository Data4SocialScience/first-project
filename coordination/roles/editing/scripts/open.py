import json,sys,re
from pathlib import Path
def toks(s): return re.findall(r"[\w]+",s.lower())
def show(d):
    d=Path(d); P=d/"plan" if (d/"plan").exists() else d
    pl=json.load(open(P/"edit_plan.json",encoding="utf-8")); w=json.load(open(P/"words.json",encoding="utf-8")); w=w if isinstance(w,list) else w.get("word_timings") or w.get("words")
    print("=====",d.name,"direction",{k:v for k,v in (pl.get("direction") or {}).items() if k!="choices"})
    sp=[(t,x["start_s"]) for x in w for t in toks(x["word"])]
    cur=0;prev=None;st={}
    S=pl["scenes"]
    for i,s in enumerate(S):
        k=s.get("sentence")
        if k and k!=prev:
            prev=k; want=toks(k)[:4]
            for a in range(cur,len(sp)):
                if [t for t,_ in sp[a:a+len(want)]]==want: st[i]=sp[a][1]; cur=a+1; break
    last=0
    for i,s in enumerate(S):
        if i in st: last=st[i]
        if s["timeline_start_s"]>16: break
        print(f'{s["scene_id"]:9}{s["source_policy"]["primary"]:7}{str(s.get("recipe")):13} at {s["timeline_start_s"]:6.2f} len {s["target_duration_s"]:5.2f} sentence {last:6.2f} beat {s["beat_id"]} fade {s.get("section_start")} emph {s.get("emphasis_points")} win {(s.get("window") or {}).get("index")} {s["sentence"][:42]}')
    out=[]
    for i in sorted(st):
        out.append((S[i]["beat_id"],round(st[i],2),round(S[i]["timeline_start_s"],2),round(S[i]["timeline_start_s"]-st[i],2)))
    print("sentence starts, picture, late:",out)
for a in sys.argv[1:]:
    try: show(a)
    except Exception as e: print(a,repr(e))
