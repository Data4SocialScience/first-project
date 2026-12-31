"""(The judging part needs the rules of commit c092bc1; for today's rules use ears_places.py.)
Judge saved hearing results with the rules of the working copy, without listening again.
ears_judge.py <tools folder> [name of the saved sets, default: good bad]"""
import json,sys
from collections import Counter,defaultdict
from pathlib import Path
from vp.voice import listen,sound
T=Path(sys.argv[1]); names=sys.argv[2:] or ["good","bad"]; src=(T/"ears.py").read_text(encoding="utf-8").split("print(which,len(cases)")[0]
c=defaultdict(Counter); seen=[]
for which in names:
    g={"__name__":"x"}; sys.argv=["ears.py",str(T),which]; exec(src,g); clip={k[:3]:g["wav"](k[4],g["rate"]) for k in g["cases"]}
    for l in (T/f"ears/heard_{which}.jsonl").read_text(encoding="utf-8").splitlines():
        x=json.loads(l); snd=sound.read(clip[(x["name"],x["kind"],x["said"])]); hd=[listen.Heard(*w) for w in x["heard"]]
        quiet=((0.0,snd.lead_s),*snd.pauses,(snd.seconds-snd.tail_s,snd.seconds))
        v=listen.compare(x["text"],hd,language="ur",audio_s=x["s"],chars_per_second=16.0,pauses=quiet)
        old=listen.STRETCH_DOUBT_S,listen.STRETCH_FAULT_S; listen.STRETCH_DOUBT_S,listen.STRETCH_FAULT_S=-9,99
        top=sorted((float(d["heard"].split("s too")[0]) for d in listen.compare(x["text"],hd,language="ur",audio_s=x["s"],chars_per_second=16.0,pauses=quiet).doubts if "too much" in d["heard"]),reverse=True)[:3]
        listen.STRETCH_DOUBT_S,listen.STRETCH_FAULT_S=old
        r="fault" if v.faults else "doubt" if v.doubts else "nothing"; c[x["kind"]][r]+=1; c[x["kind"]]["all"]+=1; seen.append((x["kind"],top[0],x["name"],x["said"],top,v.faults,[(d["written"],d["heard"]) for d in v.doubts]))
for k,v in c.items(): print(k,dict(v))
for s in sorted(seen,key=lambda s:(s[0],-s[1])): print(*s)
