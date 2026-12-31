import glob,wave,math,sys
from array import array
def q(v,p): v=sorted(v); return round(v[min(len(v)-1,int(p*len(v)))],1)
for g in sorted(glob.glob(sys.argv[1]+'/*.wav')):
    with wave.open(g) as h: rate=h.getframerate(); a=array('h'); a.frombytes(h.readframes(h.getnframes()))
    n=rate//100; db=[10*math.log10(sum(x*x for x in a[i:i+n])/n/32768**2+1e-12) for i in range(0,len(a)-n+1,n)]
    t=q(db,.9)-35
    idx=[i for i,d in enumerate(db) if d>t]
    if not idx: print(g,'silent'); continue
    runs=sorted((b-a for a,b in zip(idx,idx[1:]) if b-a>=12),reverse=True)
    L=lambda x:(lambda v: round(10*math.log10(sum(v)/len(v)),1) if v else None)([10**(d/10) for d in x if d>t])
    print(g.split('\\')[-1],round(len(a)/rate,2),'peak',max(max(a),-min(a)),'full',sum(1 for x in a if abs(x)>=32760),'lead',idx[0]/100,'tail',(len(db)-1-idx[-1])/100,'n',len(runs),'pauses',[r/100 for r in runs[:14]],'loud',L(db),[L(db[i:i+1900]) for i in range(0,len(db)-900,1900)],'floor',q(db,.02),'p90',q(db,.9))
