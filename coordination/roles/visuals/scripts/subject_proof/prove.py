"""Real code, real free searches. The model's part is played by hand (scores.json). No paid call."""
import sys,os,json,re,base64,hashlib,time,urllib.request,urllib.parse,urllib.error,logging
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0,'E:/content-engine/work/visuals-next/src'); sys.path.insert(0,'E:/content-engine/work/visuals-next/tests'); sys.path.insert(0,'.')
os.environ['VP_PICTURE_DIRECTION']='on'; os.environ['VP_NETWORK_POLICY']='deny'; os.environ.pop('VP_M1_PROVIDER',None)
from types import SimpleNamespace
from topics import TOPICS
MOST=int(os.environ.get('MOST','60'))
def load(p,d):
    try: return json.load(open(p,encoding='utf-8'))
    except FileNotFoundError: return d
name=sys.argv[1]; topic,audience,scenes,editor,aspect=TOPICS[name]
web=load('web.json',{}); count=load('count.json',{"searches":0,"by":{}}); scores=load(f'scores_{name}.json',{})
run=load('run_searches.json',None)
if run is None:
    run={}; R='E:/content-engine/runs/test-video-1/20261229-012433/provider_calls/'
    for f in os.listdir(R):
        t=open(R+f,encoding='utf-8').read()
        if '"url": "https://pixabay.com/api' not in t: continue
        d=json.loads(t); q=urllib.parse.parse_qs(urllib.parse.urlsplit(d['url']).query)
        try: b=json.loads(base64.b64decode(d['body_b64']))
        except Exception: continue
        if 'hits' in b: run['|'.join(['videos' if '/videos/' in d['url'] else 'photos',q.get('page',['1'])[0],q.get('video_type',[''])[0],q['q'][0]])]=b['hits']
    json.dump(run,open('run_searches.json','w'))
def key():
    for l in open('E:/content-engine/keys/keys.env',encoding='utf-8-sig'):
        n,s,v=l.strip().removeprefix('export ').partition('=')
        if n.strip()=='PIXABAY_API_KEY': return v.strip().strip('"\'')
refused=[]; DRAWN={'100218','79581','176794','209409','203986','172170','172156','212818','42660','200609','159053','120848','36503','14912','91696'}
def api(url):
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query); kind='videos' if '/videos/' in url else 'photos'
    k='|'.join([kind,q['page'][0],q.get('video_type',[''])[0],q['q'][0]])
    if k in run: return run[k]
    if k in web: return web[k]
    if count['searches']>=MOST: refused.append(k); return []
    q={a:b[0] for a,b in q.items()}; q['key']=key()
    count['searches']+=1; count['by'][name]=count['by'].get(name,0)+1; json.dump(count,open('count.json','w'))
    try:
        r=urllib.request.urlopen(urllib.request.Request('https://pixabay.com/api/'+('videos/' if kind=='videos' else '')+'?'+urllib.parse.urlencode(q),headers={'User-Agent':'content-engine'}),timeout=30)
        hits=json.loads(r.read())['hits']
    except urllib.error.HTTPError as e: print('search failed',k,e.code); return []
    except Exception as e: print('search failed',k,type(e).__name__); return []
    web[k]=hits; json.dump(web,open('web.json','w')); return hits
def picture(url):
    p='img/'+hashlib.sha1(url.encode()).hexdigest()+'.jpg'
    if not os.path.exists(p):
        os.makedirs('img',exist_ok=True)
        try: b=urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'content-engine'}),timeout=30).read()
        except Exception as e: return b''
        open(p,'wb').write(b)
    return open(p,'rb').read()
from vp.providers import pixabay,openverse
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
class Client:
    def __init__(self,**k): pass
    def request_json(self,m,url,**k): return {"hits":api(url)},SimpleNamespace(provider_request_id='x')
    def request(self,m,url,**k): return SimpleNamespace(status=200,body=url.encode())
todo={}; calls=[]
hit_of={}
def reviews(shot,ids,symbol):
    out=[]
    for c in ids:
        g=scores.get(shot,{}).get(c)
        if g is None: todo.setdefault(shot,[]); c in todo[shot] or todo[shot].append(c); g=[9,True]
        flags=g[2] if len(g)>2 else ''
        out.append({"id":c,"score":g[0],"obviously_else":'E' in flags,"setting_ok":'s' not in flags,"against_words":'A' in flags,"mood_ok":'m' not in flags,"shot_size":"medium","shows_subject":bool(g[1]),"drawn":c in DRAWN,"suits_viewers":'p' in flags})
    return out
def vision(ctx,*,prompt,images,idempotency_key,max_tokens=400):
    if 'You are the picture editor' in prompt:
        again='still open' in prompt; calls.append('rethink' if again else 'direct'); return 200,json.dumps({"shots":load(f"rethink_{name}.json",[])} if again else editor)
    if 'You choose the clips for several shots' in prompt:
        calls.append('compare+subject' if 'searched because they show what the whole video' in prompt else 'compare'); rows=[]
        for part in prompt.split('Shot id: ')[1:]:
            s=json.loads(part.splitlines()[0]); ids=[json.loads(c) for c in re.findall(r'^Candidate id: (.*)$',part,re.M)]
            rows.append({"id":s,"reviews":reviews(s,ids,'symbol' in part)})
        return 200,json.dumps({"shots":rows})
    if 'Candidate ids in image order' in prompt:
        calls.append('alone'); ids=json.loads(re.search(r'image order: (\[.*?\])\.',prompt,re.S).group(1)); return 500,''
    if 'These pictures follow each other' in prompt: calls.append('film'); return 200,'{"outside":[]}'
    ids=[json.loads(x) for x in re.findall(r'^(?:Clip|Item) id: (.*)$',prompt,re.M)]
    if 'say only what is really' in prompt: calls.append('describe'); return 200,json.dumps({"clips":[{"id":c,"things":"x"} for c in ids]})
    calls.append('judge'); rows=[]
    for n,s in enumerate(ids):
        clip=base64.b64decode(images[n*3]).decode(); g=scores.get(s,{}).get(clip,[9,True]); fl=g[2] if len(g)>2 else ''
        rows.append({"id":s,"shows":"thing" if g[0]>=7 else "none","different_thing":'E' in fl,"against_words":'A' in fl,"text_card":False,"brand":'b' in fl,"reason":"by hand","subject_visible":bool(g[1])})
    return 200,json.dumps({"items":rows})
class Ctx:
    tenant_id='tenant_default'; job_id='proof'
    def __init__(s): s.data={}; s.extra={'run_id':'proof'}
    def write_artifact(s,data,media_type='application/json',**k):
        n=f'art_{len(s.data)}'; s.data[n]=str((k.get('exact_params') or {}).get('provider_clip_id','card')).encode()
        return ArtifactRef(artifact_id=n,tenant_id=s.tenant_id,object_key=n,sha256='0'*64,media_type=media_type)
    def read_bytes(s,a): return s.data[a]
pixabay.ProviderHTTPClient=Client; pixabay.stock_vision_text=vision; pixabay.resolve_secret=lambda n:'x'
pixabay.pexels_api_key=lambda:None
from vp.providers import coverr; coverr.coverr_api_key=lambda:None
pixabay.stock_video_has_motion=lambda d:True; pixabay._shown_frames=lambda d,*a:(d,d,d)
pixabay._download_media=lambda c,u,**k:SimpleNamespace(status=200,body=b'v')
pixabay._wait_for_rate_limit=lambda:None
openverse.find_openverse_candidate=lambda *a,**k:None
about={"topic":topic} if not os.environ.get('NOTOPIC') else {}
if audience and about: about["audience"]=audience
ctx=Ctx(); import io,contextlib
buf=io.StringIO(); err=None
with contextlib.redirect_stdout(buf):
    try: res=pixabay.PixabayStock(ctx).execute(StockSearchRequest(tenant_id='tenant_default',job_id='proof',queries=('x',),scenes=scenes,aspect_ratio=aspect,params={"video_about":about}))
    except pixabay.PipelineFailure as e: err=str(e); res=None
print('searches so far',count,'questions',len(calls),{c:calls.count(c) for c in dict.fromkeys(calls)})
print('refused searches',refused); print('error',err)
thumbs={}
for hits in [*run.values(),*web.values()]:
    for h in hits:
        t=((h.get('videos') or {}).get('tiny') or {}).get('thumbnail') or h.get('webformatURL'); thumbs[str(h['id'])]=(t,h.get('tags',''),h.get('type',''),h.get('isAiGenerated'))
json.dump(thumbs,open('thumbs.json','w'))
from concurrent.futures import ThreadPoolExecutor
with ThreadPoolExecutor(6) as pool: list(pool.map(picture,{thumbs[c][0] for v in todo.values() for c in v}))
json.dump(todo,open(f'todo_{name}.json','w'))
print('to judge',sum(map(len,todo.values())),{k:len(v) for k,v in todo.items()})
if res:
    chosen={c.scene_id:[c.provider_clip_id,c.visual_score,c.grade,c.media_kind] for c in res['candidates']}
    json.dump(chosen,open(f'chosen_{name}.json','w'))
    m={x.code:x for x in res['metrics']}; print('subject',(m['subject_shown'].detail if 'subject_shown' in m else None))
    for r in m['picture_checks'].detail['rows']:
        if r['rung']!='first': print(r)
    for k,v in chosen.items(): print(k,v,thumbs.get(str(v[0]),('','','',''))[1][:60])
