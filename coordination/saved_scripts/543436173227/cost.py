import sys; sys.stdout.reconfigure(encoding="utf-8")
P={"cheap":(0.10,0.50),"mid":(2,10),"check":(1.5,7.5),"gpt-4o":(2.5,10)}   # $/M in,out (official, 26 Dec; gpt-4o from estimate.py)
def c(m,i,o): a,b=P[m]; return (i*a+o*b)/1e6*100
def video(sec,lang,searches,pages,chars,reader="cheap",writer="mid",checker="check",rounds=1):
    cpt=4 if lang=="en" else 2          # chars per token
    script=sec*(15 if lang=="en" else 16)/cpt
    cards=(3 if sec<=75 else 5 if sec<=150 else 8)*4*75
    r={}
    r["search"]=searches*1.0 + c(reader,searches*8000+1000,searches*800)
    r["understand+cards"]=c(reader,600,500)+c(reader,pages*chars/4+500,cards)
    r["openings+pick"]=c(writer,cards+700,600)+c(checker,cards+900,120)
    r["write"]=c(writer,cards+900,script*2.2+600)          # json overhead + some reasoning
    n=max(sec/5,6); chk=lambda: c(checker,cards+script*1.3+900,n*55)
    r["check"]=chk()*(1+rounds)
    r["repair"]=c(writer,cards+script*1.5+500,script*.35)*rounds
    r["read aloud+check"]=c(writer,script*1.4+300,script*.6)+chk()
    return r
for name,a in {"60s small research":(60,3,4,5000),"60s large research":(60,8,8,12000),"180s large research":(180,8,8,12000)}.items():
    for l in("en","ur"):
        r=video(a[0],l,*a[1:]); print(name,l,round(sum(r.values()),1),"c",{k:round(v,1) for k,v in r.items()})
for l in("en","ur"):
    r=video(60,l,3,4,5000,reader="gpt-4o",writer="gpt-4o",checker="gpt-4o"); print("60s small, gpt-4o prices only",l,round(sum(r.values()),1),{k:round(v,1) for k,v in r.items()})
