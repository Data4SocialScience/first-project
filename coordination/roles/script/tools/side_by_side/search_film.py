import json,os,time,urllib.request,urllib.parse,hashlib
from concurrent.futures import ThreadPoolExecutor
from shots import SHOTS
def key():
    for l in open('E:/content-engine/keys/keys.env',encoding='utf-8-sig'):
        n,s,v=l.strip().removeprefix('export ').partition('=')
        if n.strip()=='PIXABAY_API_KEY': return v.strip().strip('"\'')
K=key(); web=json.load(open('web_film.json')) if os.path.exists('web_film.json') else {}
def find(q):
    if q in web: return
    u='https://pixabay.com/api/videos/?'+urllib.parse.urlencode({'key':K,'q':q,'page':1,'per_page':40,'safesearch':'true','video_type':'film'})
    try: j=json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'content-engine'}),timeout=30).read())
    except Exception as e: print('failed',q,type(e).__name__,getattr(e,'code','')); return
    web[q]={'total':j['total'],'hits':j['hits']}; time.sleep(.3)
qs=list(dict.fromkeys(q for *_,s in SHOTS for q in s))
for q in qs: find(q)
json.dump(web,open('web_film.json','w'))
def tags(h): return ' '+h['tags'].lower().replace(',',' ')+' '
def ok(h,q): 
    t=h['tags'].lower(); return all(w in t or w.rstrip('s') in t for w in q.lower().split())
need={}; out={}
for n,_,see,ss in SHOTS:
    cand=[]
    for q in ss:
        if q not in web: continue
        for h in web[q]['hits']:
            if ok(h,q) and h['id'] not in [c['id'] for c in cand] and h['duration']>=4 and h['videos']['tiny']['width']>=h['videos']['tiny']['height']: cand.append({'id':h['id'],'q':q,'tags':h['tags'],'user':h['user'],'t':h['videos']['tiny']['thumbnail'],'dur':h['duration']})
    raw=[{'id':h['id'],'t':h['videos']['tiny']['thumbnail']} for h in web.get(ss[0],{'hits':[]})['hits'][:4]]
    out[n]={'cand':cand[:12],'all':len(cand),'raw':raw}
    print(n,see,'|',{q:(web[q]['total'],sum(ok(h,q) for h in web[q]['hits'])) for q in ss if q in web},'| candidates',len(cand))
json.dump(out,open('cand_film.json','w'))
os.makedirs('img',exist_ok=True)
def pic(u):
    p='img/'+hashlib.sha1(u.encode()).hexdigest()+'.jpg'
    if not os.path.exists(p): open(p,'wb').write(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'content-engine'}),timeout=30).read())
with ThreadPoolExecutor(6) as ex: list(ex.map(pic,{c['t'] for o in out.values() for c in o['cand']+o['raw']}))
print('searches',len(web),'pictures',len(os.listdir('img')))
