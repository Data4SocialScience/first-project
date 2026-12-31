import sys,httpx,concurrent.futures as cf
sys.path.insert(0,'E:/content-engine/work/script/src')
from vp.providers.m1_backend import page_text_and_date
from vp.source_gate import has_real_text
H={"Accept":"text/html,application/xhtml+xml,text/plain;q=0.8,*/*;q=0.5","Accept-Language":"en","User-Agent":"Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"}
def one(u):
    try:
        with httpx.Client(timeout=20,follow_redirects=True) as c: r=c.get(u,headers=H)
        ct=r.headers.get('content-type',''); t=''
        if 'pdf' not in ct and r.status_code==200: t,_=page_text_and_date(r.content,ct)
        return u,r.status_code,ct[:30],len(r.content),len(t),has_real_text(t) if t else False,str(r.url)[:90] if str(r.url)!=u else ''
    except Exception as e: return u,type(e).__name__,str(e)[:80]
if __name__=='__main__':
    urls=[l.strip() for l in sys.stdin if l.strip()]
    with cf.ThreadPoolExecutor(8) as p:
        for x in p.map(one,urls): print(*x)
