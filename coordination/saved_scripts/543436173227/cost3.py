# Cost through OpenRouter: real cost with the 5.5% fee, and what the spend record would book
# (each call rounded up to a whole cent). think = hidden thinking tokens per call, a guess.
import math
from vp.scripting import prompts as P
LUNA,SOL,TERRA,HAIKU,SONNET,G4O,MINI,LITE=(.1,.5),(2,10),(1,5),(.1,.5),(2,10),(2.5,10),(.15,.6),(.3,2.5)
G38=(1.5,7.5)
def total(sec,lang,repairs,w,r,k,think,srch=0.7,editor=G4O):
    q,pages,chars=(3,4,5000) if sec<=75 else (5,6,8000) if sec<=150 else (8,8,12000)
    cp={"en":4.5,"ur":2.2}[lang]; st=sec*16/cp; sents=sec*16/85; ct=q*4*75; s=lambda x:len(x)/4.5
    calls=[]
    def c(m,i,o,extra=0,t=True):
        th=think if (t and m not in (G4O,MINI)) else 0
        calls.append(((i*m[0]+(o+th)*m[1])/1e4+extra)*1.055)
    c(w,s(P.UNDERSTAND)+200,350)
    for _ in range(q): c(r,700+1500,500,srch)              # one search per question
    c(r,s(P.CARDS)+pages*chars/4.5,q*4*110)
    c(w,s(P.OPENINGS)+ct+200,350); c(k,ct+400,60)
    c(w,s(P.WRITE)+ct+500,st+sents*40)
    for _ in range(2+repairs): c(k,s(P.CHECK)+ct+st+sents*8,sents*55)
    for _ in range(repairs): c(w,s(P.REPAIR)+ct+st+300,250)
    c(w,s(P.READ_ALOUD)+st+sents*8,st*.4)
    c(editor,2500+st*2,400)
    return round(sum(calls),1),sum(max(1,math.ceil(x-1e-9)) for x in calls),len(calls)
for name,a in {"luna+luna+haiku":(LUNA,LUNA,HAIKU),"luna+luna+lite":(LUNA,LUNA,LITE),"sol+luna+lite":(SOL,LUNA,LITE),"terra+luna+lite":(TERRA,LUNA,LITE),"4o+luna+haiku":(G4O,LUNA,HAIKU),"4o+luna+lite":(G4O,LUNA,LITE),"sol+luna+haiku":(SOL,LUNA,HAIKU),"terra+luna+haiku":(TERRA,LUNA,HAIKU),"sol+luna+gem3.8 list":(SOL,LUNA,G38),"sol+luna+sonnet":(SOL,LUNA,SONNET),"4o+mini+lite":(G4O,MINI,LITE),"4o+mini+haiku":(G4O,MINI,HAIKU)}.items():
    print(name)
    for sec in (60,90,180):
        print("  ",sec,{(l,t):total(sec,l,1,*a,t) for l in("en","ur") for t in (0,1500)})
