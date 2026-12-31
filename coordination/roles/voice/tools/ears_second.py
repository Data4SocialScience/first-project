"""(The judging part needs the rules of commit c092bc1; for today's rules use ears_places.py.)
The second fresh test: new clips, and a judge that looks at the place of every fault.

ears_second.py <tools folder> list              the clips, nothing is heard
ears_second.py <tools folder> hear [seconds]    saves ears/heard_second.jsonl; leaves with 3 when clips are left
ears_second.py <tools folder> judge <set> [n]   set: second, fresh or bad; n: how far a fault by time may be (default 2 words)
Marks: reports/2026-12-30_listener-pass-marks-2.md"""
import io,json,random,sys,time,wave
from collections import Counter,defaultdict
from pathlib import Path
from vp.voice import listen,sound
from vp.voice.parts import split_into_parts
T=Path(sys.argv[1]); E=T/"ears"; what=sys.argv[2]; OUT=E/"heard_second.jsonl"
read=lambda p:[json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]
def wav(pcm,rate):
    b=io.BytesIO()
    with wave.open(b,"wb") as h: h.setnchannels(1);h.setsampwidth(2);h.setframerate(rate);h.writeframes(pcm)
    return b.getvalue()
def at(text,said):
    t,s=text.split(),said.split(); return [i for i in range(len(t)) if t[i:i+len(s)]==s]

def second_clips():
    """26 clips: 7 x 2 words twice, 7 x 3, 6 x 5, 6 x 3 skipped. No planted word was planted before."""
    rnd=random.Random(2032); used=defaultdict(set)
    parts=[]; sources=[(f.stem[-4:],f,T/"snd"/(f.stem+".wav")) for f in sorted(E.glob("art_*.json"))]
    sources.append(("amjd",Path("E:/content-engine/runs/voice-trial-amjid/words_c686.json"),T/"snd/amjid.wav"))
    for name,f,w in sources:
        d=json.loads(f.read_text(encoding="utf-8")); W=d.get("words") or d["word_timings"]; text=d.get("text") or " ".join(x["word"] for x in W)
        with wave.open(str(w)) as h: rate=h.getframerate(); pcm=h.readframes(h.getnframes())
        pos=0
        for n,p in enumerate(split_into_parts([("s",text)],"ur",240)):
            caps=" ".join(t.caption for t in p.tokens).split(); ws=W[pos:pos+len(caps)]; assert [x["word"] for x in ws]==caps
            b=W[pos+len(caps)]["start_s"] if pos+len(caps)<len(W) else len(pcm)/2/rate; pos+=len(caps)
            parts.append((f"{name}.{n}",p,ws,max(0,ws[0]["start_s"]-.02),b,rate,pcm))
    old=[x for s in (E/"beam5/heard_bad.jsonl",E/"heard_fresh.jsonl") for x in read(s)]
    for x in old:
        for i in at(x["text"],x["said"]): used[x["name"]]|=set(range(i,i+len(x["said"].split())))
    rnd.shuffle(parts); kinds=[("repeat",2),("repeat",3),("repeat",5),("skip",3)]*6+[("repeat",2),("repeat",3)]; out=[]
    for name,p,ws,a,b,rate,pcm in parts:
        if len(out)==len(kinds): break
        kind,m=kinds[len(out)]; first=[]; k=0                     # first spoken word of each script word
        for t in p.tokens:
            c,s=len(t.caption.split()),len(t.spoken.split()); first+=[(k,k+s)]*c if c!=s else [(k+j,k+j+1) for j in range(c)]; k+=s
        cut=lambda x,y: pcm[int(x*rate)*2:int(y*rate)*2]
        ok=[i for i in range(2,len(ws)-m-2) if all(w["end_s"]-w["start_s"]>.05 for w in ws[i:i+m]) and not set(range(first[i][0],first[i+m-1][1]))&used[name]]
        if not ok: continue
        i=rnd.choice(ok); s,e=ws[i]["start_s"],ws[i+m]["start_s"]
        out.append(dict(name=name,kind=f"{kind}{m}",said=" ".join(w["word"] for w in ws[i:i+m]),text=p.text,place=[first[i][0],first[i+m-1][1]-1],rate=rate,pcm=cut(a,s)+cut(e,b) if kind=="skip" else cut(a,e)+cut(s,b)))
    return out

def places(text,heard,audio_s,quiet):
    """The faults and doubts of listen.compare, each with the words of the script it speaks about."""
    v=listen.compare(text,heard,language="ur",audio_s=audio_s,chars_per_second=13.5,pauses=quiet)
    said=listen._spoken_form(heard,"ur"); L=listen.letters_of; words=text.split()
    sent_at=[i for i,w in enumerate(words) for _ in L(w)]; heard_at=[i for i,o in enumerate(said) for _ in L(o.word)]
    changes,_=listen._differences("".join(map(L,words)),"".join(L(o.word) for o in said)); last=len(sent_at)-1; spots=[]
    def spot(x):                                                   # letter of the heard text -> letter of the script
        shift=0
        for a,ae,b,be in changes:
            if x<b: break
            if x<be: return min(a,last),min(max(a,ae-1),last)
            shift=ae-be
        return min(x+shift,last),min(x+shift,last)
    for a,ae,b,be in changes:
        group=said[heard_at[b]:heard_at[be-1]+1] if be>b else []; ends=(sent_at[min(a,last)],sent_at[min(max(a,ae-1),last)])
        spots.append((" ".join(words[sent_at[a]:sent_at[ae-1]+1]) if ae>a else ""," ".join(o.word for o in group),round(group[0].start_s,3) if group else None,ends))
    def word(k):
        x=heard_at.index(k); y=len(heard_at)-1-heard_at[::-1].index(k); return sent_at[spot(x)[0]],sent_at[spot(y)[1]]
    stretch=[(s,k) for s,k in listen._stretched(said,changes,quiet,audio_s) if s>=listen.STRETCH_DOUBT_S]
    faults=[]; doubts=[]
    for f in v.faults:
        if " too much sound at " in f:
            k=[k for s,k in stretch if f'{s:.1f}s too much sound at "{said[k].word}"' in f]; assert len(k)==1,f; faults.append((f,"time",word(k[0])))
        elif f.startswith("it "):
            z=[e for w,h,_,e in spots if f in (f'it skips "{w}"',f'it adds "{h}"')]; assert len(z)==1,f; faults.append((f,"words",z[0]))
        else: faults.append((f,"none",None))
    for d in v.doubts:
        if "too much sound" in d["heard"]: z=[word(k) for s,k in stretch if round(said[k].start_s,3)==d["start_s"]]
        else: z=[e for w,h,t,e in spots if w==d["written"] and h==d["heard"] and t in (None,d["start_s"])]
        assert z,d; doubts.append((f'{d["written"]} | {d["heard"]}',"doubt",z[0]))
    return faults,doubts
far=lambda p,q: 999 if q is None else max(0,q[0]-p[1],p[0]-q[1])

if what=="judge":
    which=sys.argv[3]; near=int(sys.argv[4]) if len(sys.argv)>4 else 2; c=defaultdict(Counter)
    if which=="second": pcm={(x["name"],x["kind"],x["said"]):(wav(x["pcm"],x["rate"]),x["place"]) for x in second_clips()}
    else:
        src=(T/"ears.py").read_text(encoding="utf-8").split("print(which,len(cases)")[0]; keep=sys.argv; g={"__name__":"x"}; sys.argv=["ears.py",str(T),which]; exec(src,g); sys.argv=keep
        pcm={k[:3]:(g["wav"](k[4],g["rate"]),None) for k in g["cases"]}
    for x in read(E/f"heard_{which}.jsonl"):
        sd,p=pcm[(x["name"],x["kind"],x["said"])]; snd=sound.read(sd)
        if p is None: i=at(x["text"],x["said"]); assert len(i)==1,(x["name"],x["said"],i); p=[i[0],i[0]+len(x["said"].split())-1]
        quiet=((0.0,snd.lead_s),*snd.pauses,(snd.seconds-snd.tail_s,snd.seconds))
        faults,doubts=places(x["text"],[listen.Heard(*w) for w in x["heard"]],x["s"],quiet)
        good=[f for f in faults if far(p,f[2])<=(near if f[1]=="time" else 1)]; bad=[f for f in faults if f not in good]; d=[f for f in doubts if far(p,f[2])<=1]
        r="found" if good else "doubt" if d else "nothing"; k=c[x["kind"]]; k["clips"]+=1; k[r]+=1; k["false alarms"]+=len(bad)
        print(x["name"],x["kind"],f'[{x["said"]}]',r.upper(),*[f"{f[0]} (distance {far(p,f[2])})" for f in faults],"" if not bad else "  <-- FALSE ALARM")
    for k,v in sorted(c.items()): print(k,dict(v))
    r=read(E/f"heard_{which}.jsonl"); print("time",round(sum(x["el"] for x in r)/sum(x["s"] for x in r),2),"times the length"); sys.exit()
clips=second_clips(); sec=lambda x: len(x["pcm"])/2/x["rate"]
print(len(clips),"clips",round(sum(map(sec,clips))),"s",dict(Counter(x["kind"] for x in clips)),flush=True)
if what=="list":
    for x in clips: print(x["name"],x["kind"],f'[{x["said"]}]',x["place"],round(sec(x)),"s",[" ".join(x["text"].split()[x["place"][0]:x["place"][1]+1])])
    sys.exit()
had=read(OUT) if OUT.exists() else []; done={(x["name"],x["kind"],x["said"]) for x in had}; todo=[x for x in clips if (x["name"],x["kind"],x["said"]) not in done]
if not todo: print("ALL HEARD"); sys.exit(0)
limit=float(sys.argv[3]) if len(sys.argv)>3 else 1e9; ear=listen.find(); assert ear; t0=time.time(); slow=5
for n,x in enumerate(todo):
    if n and time.time()-t0+slow*sec(x)>limit: ear.close(); print("time is up"); sys.exit(3)
    t=time.time(); hd=ear.hear(wav(x["pcm"],x["rate"]),"ur",sec(x)); el=time.time()-t; slow=el/sec(x)
    with OUT.open("a",encoding="utf-8") as h: h.write(json.dumps({k:x[k] for k in("name","kind","said","text")}|{"s":sec(x),"el":el,"heard":[list(w) for w in hd]},ensure_ascii=False)+"\n")
    print(x["name"],x["kind"],round(sec(x)),"s took",round(el),flush=True)
ear.close(); print("ALL HEARD")
