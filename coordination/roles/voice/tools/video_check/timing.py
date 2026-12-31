import json,sys,wave,re
import numpy as np
R,S=sys.argv[1:3]
def rd(p):
    with wave.open(p) as h: return np.frombuffer(h.readframes(h.getnframes()),"<i2").astype(float)/32768
a=rd(R+"/objects/tenant_default/art_7d353bc4fbfe.wav"); sr=24000
d=json.load(open(R+"/objects/tenant_default/art_2cddc8779444.json",encoding="utf-8")); W=d["word_timings"]
text=" ".join(s["text"] for s in d["sentences"]); segs={}
for s in d["sentences"]: segs.setdefault(s["segment_id"],[]).append(s["text"])
n=sum(len(" ".join(v)) for v in segs.values())
print("chars",n,"with spaces between",len(text),"cps",round(n/(len(a)/sr),2),round(len(text)/(len(a)/sr),2))
for p in d["parts"]:
    t=[w["word"] for w in W if p["start_s"]<=w["start_s"]<p["end_s"]]; print("part",p,"cps",round(len(" ".join(t))/(p["end_s"]-p["start_s"]),2))
pt=sum(b["end_s"]-b["start_s"] for b in d["pauses"]); print("pause total",round(pt,2),"cps without pauses",round(len(text)/(len(a)/sr-pt),2))
print("words",len(W),"match text",[w["word"] for w in W]==text.split(),"ordered",all(x["end_s"]<=y["start_s"]+1e-6 for x,y in zip(W,W[1:])),"zero len",[w for w in W if w["end_s"]-w["start_s"]<=.03])
h=sr//100; db=10*np.log10(np.array([np.mean(a[i:i+h]**2) for i in range(0,len(a)-h+1,h)])+1e-12); thr=np.percentile(db,90)-35
print("thr",round(thr,1),"last loud",np.where(db>thr)[0][-1]/100,"first",np.where(db>thr)[0][0]/100,"end db",db[-15:].round())
for p in d["pauses"]:
    near=min(W,key=lambda w:abs(w["start_s"]-p["end_s"])); prev=W[max(0,W.index(near)-1)]
    print("pause",p["start_s"],p["end_s"],round(p["end_s"]-p["start_s"],2),"after",prev["word"],"word end",prev["end_s"],"| next",near["word"],near["start_s"],"diff",round(near["start_s"]-p["end_s"],2))
# long silences the file missed; odd words
odd=[(w["word"],w["start_s"],round((w["end_s"]-w["start_s"])/len(re.sub(r"[^\w]","",w["word"])),3)) for w in W]
v=sorted(odd,key=lambda x:x[2]); print("fast",v[:8]); print("slow",v[-10:])
srt=open(R+"/outputs/job_bb62dca1bbe0_captions.srt",encoding="utf-8-sig").read().strip().split("\n\n"); i=0; off=[];gap=[]
f=lambda t:(lambda x:int(x[0])*3600+int(x[1])*60+float(x[2].replace(",",".")))(t.split(":"))
for c in srt:
    L=c.split("\n"); s,e=map(f,L[1].split(" --> ")); k=L[2].split(); g=W[i:i+len(k)]; assert [w["word"] for w in g]==k; i+=len(k); off.append(s-g[0]["start_s"]); gap.append(e-g[-1]["end_s"])
print("captions",len(srt),"cover",i==len(W),"start off",min(off),max(off),"end off",min(gap),max(gap))
print("mid-sentence captions",sum(bool(re.search(r"[۔؟] ",c.split(chr(10))[2])) for c in srt))
for v in ("master","vertical"):
    m=rd(S+f"/{v}.wav"); N=1<<21; L=min(len(a),len(m)); x=np.fft.irfft(np.fft.rfft(m[:L],N)*np.conj(np.fft.rfft(a[:L],N)),N); k=int(np.argmax(x)); k=k-N if k>N//2 else k
    print(v,"len",round(len(m)/sr,3),"shift ms",round(k/sr*1000,1),"corr",round(x[k]/np.sqrt((a[:L]**2).sum()*(m[:L]**2).sum()),4),"tail peak",np.abs(m[-240:]).max().round(4))
print("tail raw peak last 10ms",np.abs(a[-240:]).max().round(4),"clipped",int((np.abs(a)>=.999).sum()),"max jump",np.abs(np.diff(a)).max().round(3),"at",np.argmax(np.abs(np.diff(a)))/sr)
P=np.abs(np.fft.rfft(a))**2; F=np.fft.rfftfreq(len(a),1/sr); print("band dB",{f"{l}-{u}":round(10*np.log10(P[(F>=l)&(F<u)].sum()/P.sum()),1) for l,u in((0,80),(80,300),(300,3000),(3000,6000),(6000,9000),(9000,12001))})
sp=db[db>thr]; print("quiet p2/p5/p10",np.percentile(db,[2,5,10]).round(),"loud per 5s",[round(float(10*np.log10(np.mean(10**(q[q>thr]/10)))),1) for q in np.array_split(db,12)])
