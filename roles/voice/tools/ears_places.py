"""What the owner's list would show for every saved clip. Listens to nothing. ears_places.py <tools folder>"""
import json,sys
from collections import Counter,defaultdict
from pathlib import Path
from vp.voice import listen,sound
T=Path(sys.argv[1]); E=T/"ears"; c=defaultdict(Counter)
src=(T/"ears_second.py").read_text(encoding="utf-8").split('if what=="judge":')[0]; sys.argv=["x",str(T),"list"]; exec(src)
sets={"second":{(x["name"],x["kind"],x["said"]):wav(x["pcm"],x["rate"]) for x in second_clips()}}
for w in ("good","fresh","bad"):
    s=(T/"ears.py").read_text(encoding="utf-8").split("print(which,len(cases)")[0]; g={"__name__":"x"}; sys.argv=["e",str(T),w]; exec(s,g)
    sets[w]={k[:3]:g["wav"](k[4],g["rate"]) for k in g["cases"]}
for w,f in (("good",E/"heard_good.jsonl"),("bad",E/"beam5/heard_bad.jsonl"),("fresh",E/"heard_fresh.jsonl"),("second",E/"heard_second.jsonl")):
    for x in read(f):
        snd=sound.read(sets[w][(x["name"],x["kind"],x["said"])]); v=listen.compare(x["text"],[listen.Heard(*h) for h in x["heard"]],language="ur",audio_s=x["s"],chars_per_second=13.5,pauses=snd.quiet)
        r=listen.for_report(json.dumps({"listened":{"done":True,"places":v.places}}).encode())["check_by_ear"]; k=x["kind"]
        c[k]["clips"]+=1; c[k]["with a list"]+=bool(r); c[k]["places"]+=len(v.places); c[k]["surely"]+=any(p["sure"] for p in v.places)
        print(w,x["name"],k,f'[{x["said"]}]',*r,sep=" | ")
for k,v in sorted(c.items()): print(k,dict(v))
