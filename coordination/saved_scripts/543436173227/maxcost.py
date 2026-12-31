import math
from vp.ledger.estimate import openai_token_minor as c, openai_reserve_minor as r, OPENAI_WEB_SEARCH_CALL_MINOR as SC, OPENAI_SEARCH_CONTENT_TOKENS as ST
from vp.providers.ollama import MAX_RECHECK_QUERIES as Q
CPT=4.5
def run(sec, pages, page_chars, supp_pages, writer_calls, checks, search, factor):
    # factor: script characters per second
    script=sec*factor; sents=max(6,script/85)
    def check(p):
        chars=p*page_chars+2500+script*1.3
        return c("gpt-4o",int(chars/CPT),int(sents*110)), r(model="gpt-4o",input_chars=int(chars),search_calls=0)
    first,later=check(pages),check(pages+supp_pages)
    writer_in=(pages+supp_pages)*2000+9000+script*3
    w=c("gpt-4o",int(writer_in/CPT),int(sec*12+900))
    s=(c("gpt-4o",ST*0+2000+Q*1000,1500)+Q*SC) if search else 0
    return dict(first_check=first[0], later_check=later[0], writer_call=w, search=s,
      one_refusal_typical=(first[0]+ s + later[0]*2 + w) if search else (first[0]*2+w),
      highest=(first[0]*2+(checks-1)*2*later[0]+s+writer_calls*w), highest_no_retries=(first[0]+(checks-1)*later[0]+s+w),
      reserve_first=first[1],reserve_later=later[1])
for sec in (60,90,180):
    print("news/explainer",sec,run(sec,8,12000,8,5,4,True,16))
    print("marketing     ",sec,run(sec,1,1500,0,5,3,False,16))
print("search reserve",r(model="gpt-4o",input_chars=2500,search_calls=Q))
