import json,os,urllib.request,urllib.parse,hashlib,glob,base64,gzip,cv2,numpy as np
from search_film import key,pic
K=key(); ph={}
for q in ("job application","resume"):
    u='https://pixabay.com/api/?'+urllib.parse.urlencode({'key':K,'q':q,'page':1,'per_page':40,'safesearch':'true','image_type':'photo'})
    ph[q]=json.loads(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'content-engine'}),timeout=30).read())['hits']
c=[]
for q,hs in ph.items():
    for h in hs:
        if all(w in h['tags'].lower() for w in q.split()) and h['id'] not in [x['id'] for x in c] and h['imageWidth']>h['imageHeight']: c.append({'id':h['id'],'q':q,'tags':h['tags'],'t':h['webformatURL']})
json.dump(c[:12],open('photo11.json','w')); [pic(x['t']) for x in c[:12]]
# today's way: chosen clip (middle of the file) and the first four hits of its first search
R='E:/content-engine/runs/picture-trial-20261230/'; rep=json.load(open(R+'report.json',encoding='utf-8'))['ai']; saved={}
for f in glob.glob(R+'provider_calls/*.json'):
    d=json.load(open(f,encoding='utf-8'))
    if '/api/videos' in d['url']:
        b=base64.b64decode(d['body_b64'])
        try:j=json.loads(b)
        except Exception:j=json.loads(gzip.decompress(b))
        saved[urllib.parse.parse_qs(urllib.parse.urlparse(d['url']).query)['q'][0]]=j['hits']
ideas=rep['metrics']['picture_direction']['ideas']; old={}
for n in range(1,19):
    i=ideas[f'scene_{n}']; clip,score,grade,kind=rep['clips'][f'scene_{n}']; q=i['searches'][0]
    fn=[p for p in glob.glob(R+'ai/*') if os.path.splitext(p)[0].split('_')[-1]==clip][-1]
    if fn.endswith('mp4'): v=cv2.VideoCapture(fn); v.set(1,int(v.get(7)/2)); p=v.read()[1]
    else: p=cv2.imdecode(np.fromfile(fn,np.uint8),1)
    s=640/p.shape[1]; cv2.imwrite(f'old_{n}.jpg',cv2.resize(p,None,fx=s,fy=s),[1,82])
    raw=[{'id':h['id'],'t':h['videos']['tiny']['thumbnail']} for h in saved.get(q,[])[:4]]; [pic(r['t']) for r in raw]
    old[n]={'clip':clip,'kind':kind,'grade':grade,'see':i['see'],'searches':i['searches'],'raw':raw}
json.dump(old,open('old.json','w'))
W,H=300,190; S=np.zeros((H*3+0,W*6,3),np.uint8)
for n in range(1,19):
    p=cv2.imread(f'old_{n}.jpg'); s=min(W/p.shape[1],(H-18)/p.shape[0]); p=cv2.resize(p,None,fx=s,fy=s); y,x=(n-1)//6*H,(n-1)%6*W
    S[y+18:y+18+p.shape[0],x:x+p.shape[1]]=p; cv2.putText(S,f'{n} {old[n]["clip"]} {old[n]["grade"]}',(x+2,y+13),0,.4,(0,255,255),1)
cv2.imwrite('old.png',S)
S=np.zeros((190*2,1800,3),np.uint8)
for i,x in enumerate(c[:12]):
    p=cv2.imread('img/'+hashlib.sha1(x['t'].encode()).hexdigest()+'.jpg'); s=min(300/p.shape[1],172/p.shape[0]); p=cv2.resize(p,None,fx=s,fy=s); y,xx=i//6*190,i%6*300
    S[y+18:y+18+p.shape[0],xx:xx+p.shape[1]]=p; cv2.putText(S,f'{i+1} {x["id"]} {x["q"]}',(xx+2,y+13),0,.4,(0,255,255),1)
cv2.imwrite('ph11.png',S); print(len(c),{n:len(o['raw']) for n,o in old.items()})
