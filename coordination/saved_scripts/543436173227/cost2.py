from vp.ledger.estimate import openai_rate, gemini_rate
from vp.scripting import prompts as P
O,M,G=openai_rate("gpt-4o"),openai_rate("gpt-4o-mini"),gemini_rate("gemini-3.5-flash-lite")
def c(r,i,o): return (i*r["input_per_million"]+o*r["output_per_million"])/1e4
def total(sec,lang,q,pages,chars,repairs):
    cp={"en":4.5,"ur":2.2}[lang]; script=sec*16; st=script/cp; sents=script/85
    cards=q*4; ct=cards*75; sysl=lambda s: len(s)/4.5
    plan=c(O,sysl(P.UNDERSTAND)+200,350)
    search=q*1.0+c(O,2000+q*1500,1500)
    read=c(M,sysl(P.CARDS)+pages*chars/4.5,cards*110)
    opening=c(O,sysl(P.OPENINGS)+ct+200,350)+c(G,ct+400,60)
    write=c(O,sysl(P.WRITE)+ct+500,st+sents*40)
    check=c(G,sysl(P.CHECK)+ct+st+sents*8,sents*55)
    rep=c(O,sysl(P.REPAIR)+ct+st+300,250)
    read_aloud=c(O,sysl(P.READ_ALOUD)+st+sents*8,st*0.4)
    review=c(O,2500+st*2,400)
    return round(plan+search+read+opening+write+read_aloud+review+check*(2+repairs)+rep*repairs,1)
for sec,q,p,ch in ((60,3,4,5000),(90,5,6,8000),(180,8,8,12000)):
    print(sec,{l:(total(sec,l,q,p,ch,1),total(sec,l,q,p,ch,3)) for l in ("en","ur")})
