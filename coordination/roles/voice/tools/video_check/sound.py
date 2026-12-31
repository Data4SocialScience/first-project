import json,sys,wave
import numpy as np
R,S=sys.argv[1:3]
def rd(p):
    with wave.open(p) as h: return np.frombuffer(h.readframes(h.getnframes()),"<i2").astype(float)/32768
a=rd(R+"/objects/tenant_default/art_7d353bc4fbfe.wav"); m=rd(S+"/master.wav"); sr=24000
d=json.load(open(R+"/objects/tenant_default/art_2cddc8779444.json",encoding="utf-8"))
j=np.abs(np.diff(a)); o=np.argsort(j)[::-1][:400]; t=[]
for i in o:
    if all(abs(i/sr-x[0])>.05 for x in t): t.append((round(i/sr,3),round(j[i],3),round(np.abs(a[max(0,i-240):i+240]).max(),2),int((j[max(0,i-240):i+240]>.5*j[i]).sum())))
    if len(t)>=8: break
print("jumps (time, jump, local peak, similar jumps within 10ms)",t)
w=[x for x in d["word_timings"] if x["start_s"]<=55.77<=x["end_s"]]; print("word there",w)
L=min(len(a),len(m)); h=sr//10; A=a[:L//h*h].reshape(-1,h); M=m[:L//h*h].reshape(-1,h); ra=10*np.log10((A**2).mean(1)+1e-12); rm=10*np.log10((M**2).mean(1)+1e-12); sp=ra>-35
g=(rm-ra)[sp]; print("gain speech p5/50/95",np.percentile(g,[5,50,95]).round(1),"per 10 s",[round(float(np.median((rm-ra)[i:i+100][sp[i:i+100]])),1) for i in range(0,len(ra),100)])
q=ra<-50; print("quiet frames",q.sum(),"raw",np.median(ra[q]).round(),"master",np.median(rm[q]).round())
def f0(x):
    out=[]
    for i in range(0,len(x)-1200,600):
        y=x[i:i+1200]; y=y-y.mean()
        if (y**2).mean()<1e-3: continue
        c=np.correlate(y,y,"full")[1199:]; k=60+np.argmax(c[60:343])
        if c[k]>.6*c[0]: out.append(sr/k)
    return np.percentile(out,[10,50,90]).round()
cut=int(26.66*sr); print("pitch part1",f0(a[:cut]),"part2",f0(a[cut:]))
for p in d["parts"]:
    s,e=p["start_s"],p["end_s"]; pa=sum(x["end_s"]-x["start_s"] for x in d["pauses"] if s<=x["start_s"]<e); n=len(" ".join(x["word"] for x in d["word_timings"] if s<=x["start_s"]<e)); print("part speed without pauses",round(n/(e-s-pa),2),"pause share",round(pa/(e-s),3))
for x in d["sentences"]: print(round(len(x["text"])/(x["end_s"]-x["start_s"]),1),end=" ")
b=a[int(26.2*sr):int(26.75*sr)]; print("\njoin max jump",np.abs(np.diff(b)).max().round(4))
