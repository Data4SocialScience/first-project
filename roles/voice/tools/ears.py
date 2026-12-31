"""Listen to real recordings, whole and with planted mistakes. Saves what was heard.

ears.py <tools folder> good|bad|fresh [seconds]: clips already saved are not heard again. With seconds it
starts no clip that would end later, and leaves with 3 when clips are left."""
import io,json,sys,time,wave,random
from pathlib import Path
from vp.voice import listen
from vp.voice.parts import split_into_parts
S=Path(sys.argv[1]); which=sys.argv[2]; out=S/f"ears/heard_{which}.jsonl"; rnd=random.Random(7 if which!="fresh" else 2031)  # fresh: other places, planted after the rule for repeats was made
def wav(pcm,rate):
    b=io.BytesIO()
    with wave.open(b,"wb") as h: h.setnchannels(1);h.setsampwidth(2);h.setframerate(rate);h.writeframes(pcm)
    return b.getvalue()
cases=[]
for f in sorted((S/"ears").glob("art_*.json")):
    d=json.loads(f.read_text(encoding="utf-8")); W=d["words"]
    with wave.open(str(S/"snd"/(f.stem+".wav"))) as h: rate=h.getframerate(); pcm=h.readframes(h.getnframes())
    cut=lambda a,b: pcm[int(a*rate)*2:int(b*rate)*2]
    for n,p in enumerate(split_into_parts([("s",d["text"])],"ur",608 if which=="good" else 240)):
        k=len([t for t in p.tokens]); caps=" ".join(t.caption for t in p.tokens).split()
        start=globals().get("pos",{}).get(f.stem,0); globals().setdefault("pos",{})[f.stem]=start+len(caps)
        ws=W[start:start+len(caps)]; assert [w["word"] for w in ws]==caps
        a=ws[0]["start_s"]; b=W[start+len(caps)]["start_s"] if start+len(caps)<len(W) else len(pcm)/2/rate
        a=max(0,a-.02); name=f"{f.stem[-4:]}.{n}"
        if which=="good": cases.append((name,"good","",p.text,cut(a,b))); continue
        for i0,(kind,m) in enumerate((("skip",2),("skip",4),("repeat",3)) if which=="bad" else (("repeat",2),("repeat",3),("repeat",5),("skip",3))):
            if (n+m)%3 if which=="bad" else (n+len(cases))%2 or i0!=len(cases)%4: continue
            for _ in range(50):
                i=rnd.randrange(2,len(ws)-m-2); s,e=ws[i]["start_s"],ws[i+m]["start_s"]
                if all(w["end_s"]-w["start_s"]>.05 for w in ws[i:i+m]): break
            said=" ".join(w["word"] for w in ws[i:i+m])
            pc=cut(a,s)+cut(e,b) if kind=="skip" else cut(a,e)+cut(s,b)
            cases.append((name,f"{kind}{m}",said,p.text,pc))
print(which,len(cases),"clips",round(sum(len(c[4]) for c in cases)/2/rate),"s",flush=True)
had=[json.loads(l) for l in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
done={(x["name"],x["kind"],x["said"]) for x in had}; todo=[c for c in cases if c[:3] not in done]
assert len({c[:3] for c in cases})==len(cases); print("saved",len(cases)-len(todo),"left",len(todo),flush=True)
if not todo: sys.exit(0)
limit=float(sys.argv[3]) if len(sys.argv)>3 else 1e9; slow=max([x["el"]/x["s"] for x in had]+[8 if not had else 0])
ear=listen.find(); assert ear; t0=time.time(); tot=0
with out.open("a",encoding="utf-8") as h:
    for name,kind,said,text,pc in todo:
        s=len(pc)/2/rate
        if tot and time.time()-t0+slow*s>limit: ear.close(); print("time is up"); sys.exit(3)
        t=time.time(); hd=ear.hear(wav(pc,rate),"ur",s); el=time.time()-t; tot+=s; slow=el/s
        v=listen.compare(text,hd,language="ur",audio_s=s,chars_per_second=16.0)
        h.write(json.dumps({"name":name,"kind":kind,"said":said,"text":text,"s":s,"el":el,"heard":[[x.word,x.start_s,x.end_s,x.sure] for x in hd]},ensure_ascii=False)+"\n"); h.flush()
        print(name,kind,f"[{said}]",f"{s:.0f}s took {el:.0f}s share {v.share}","PLACES",[(x['what'],x['written'],x['heard']) for x in v.places],flush=True)
ear.close(); print("sum",round(tot),"s in",round(time.time()-t0),"s")
