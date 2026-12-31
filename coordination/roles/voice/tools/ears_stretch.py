"""Can too much sound for one heard word show a repeat, and too little show a skip? Uses saved results and the same clips."""
import json,sys,statistics as st
from pathlib import Path
from vp.voice import listen,sound
T=Path(sys.argv[1]); src=(T/"ears.py").read_text(encoding="utf-8").split("print(which,len(cases)")[0]
clips={}
for which in ("good","bad"):
    g={"__name__":"x"}; sys.argv=["ears.py",str(T),which]; exec(src,g)
    for c in g["cases"]: clips[c[:3]]=(g["wav"](c[4],g["rate"]),which)
rows=[]
for which in ("good","bad"):
    for l in (T/f"ears/heard_{which}.jsonl").read_text(encoding="utf-8").splitlines():
        x=json.loads(l); snd=sound.read(clips[(x["name"],x["kind"],x["said"])][0]) if hasattr(sound,"read") else None
        W=[listen.Heard(*w) for w in x["heard"]]; P=snd.pauses
        quiet=lambda a,b: sum(max(0,min(b,q[1])-max(a,q[0])) for q in P)
        said=listen._spoken_form(W,"ur"); L=[len(listen.letters_of(w.word)) for w in said]
        span=[w.end_s-w.start_s-quiet(w.start_s,w.end_s) for w in said]
        pace=sum(span)/max(1,sum(L)); ex=[(round(s-pace*(n+1),2),w.word,n,round(w.start_s,1)) for s,n,w in zip(span,L,said)]
        rows.append((x["kind"],x["name"],x["said"],round(pace,3),sorted(ex,reverse=True)[:3]))
for r in sorted(rows,key=lambda r:(r[0],-r[4][0][0])): print(*r)
