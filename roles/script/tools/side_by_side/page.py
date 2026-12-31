import json,hashlib,base64,html,glob,urllib.parse,gzip,cv2
from script import S
from shots import SHOTS
E=html.escape
cand=json.load(open('cand_film.json')); film=json.load(open('web_film.json')); allw=json.load(open('web_all.json')); ph=json.load(open('photo11.json')); old=json.load(open('old.json'))
PICK={1:49809,2:100218,3:49808,4:73634,5:45702,6:168485,7:159030,8:168312,9:355580,10:108604,11:1883453,12:1625,13:83869,14:243239,15:9490,16:38084,17:88223,18:95393}
AI_NEW={2:'drawn',6:'name',8:'name',10:''}; AI_OLD={1,3,14,17}
WHY={2:'I passed over three medical films without AI, a phone and a face.',5:'A woman, not the farmer. My searches found no farmer with a phone.',7:'Not from Nigeria. The search "african students" had no fitting film.',9:'The first results were medical examinations.',11:'A photo. As films my searches found mostly banknotes and books.',13:'The first films showed a judge and a sports field.',12:'',15:'',14:'Real Pakistan.'}
def b64(p,w):
    m=cv2.imread(p); s=w/m.shape[1]; m=cv2.resize(m,None,fx=s,fy=s,interpolation=cv2.INTER_AREA); h=round(w*9/16); 
    if m.shape[0]>h: y=(m.shape[0]-h)//2; m=m[y:y+h]
    return 'data:image/jpeg;base64,'+base64.b64encode(cv2.imencode('.jpg',m,[1,78])[1]).decode()
loc=lambda u:'img/'+hashlib.sha1(u.encode()).hexdigest()+'.jpg'
import os,urllib.request
def have(u):
    p=loc(u)
    if not os.path.exists(p): open(p,'wb').write(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'content-engine'}),timeout=30).read())
    return p
def strip(hits):
    return '<div class="st">'+''.join(f'<img alt="" src="{b64(have(u),104)}">' for u in hits[:4])+'</div>'
R='E:/content-engine/runs/picture-trial-20261230/'; saved={}
for f in glob.glob(R+'provider_calls/*.json'):
    d=json.load(open(f,encoding='utf-8'))
    if 'pixabay.com/api' in d['url']:
        b=base64.b64decode(d['body_b64'])
        try:j=json.loads(b)
        except Exception:j=json.loads(gzip.decompress(b))
        saved[('v' if '/videos' in d['url'] else 'p',urllib.parse.parse_qs(urllib.parse.urlparse(d['url']).query)['q'][0])]=j['hits']
th=lambda h:h['videos']['tiny']['thumbnail'] if 'videos' in h else h['webformatURL']
def fig(n,img,ai,label,found,strp,note):
    tag=''
    if ai is not None: tag='<b class="ai">AI seen'+({'drawn':', drawn','name':', name readable'}.get(ai,''))+'</b>'
    return f'<figure><img class="big" alt="Shot {n}: {E(label)}" src="{img}"><figcaption><b>Shot {n}</b> {tag}<br>{found}{("<br>"+E(note)) if note else ""}</figcaption>{strp}</figure>'
left={}; ranks_old=[]
for n in range(1,19):
    o=old[str(n)]; kind='p' if o['kind']=='photo' else 'v'
    order=o['searches']+[q for k,q in saved if k==kind and q not in o['searches']]
    q=next(q for q in order if any(str(h['id'])==o['clip'] for h in saved.get((kind,q),[]))); hs=saved[(kind,q)]; r=[str(h['id']) for h in hs].index(o['clip'])+1
    left[n]=fig(n,b64(f'old_{n}.jpg',420),('drawn' if n in AI_OLD else None),o['see'],f'Search "{q}", result {r}'+(', photo' if kind=='p' else ''),strip([th(h) for h in hs]),'Our check: does not fit well.' if o['grade']=='weak' else ''); ranks_old.append(r)
right={}; first=0; info=[]
for n,si,see,ss in SHOTS:
    pid=PICK[n]
    if n==11: x=next(c for c in ph if c['id']==pid); q=x['q']; t=x['t']; k=[c['id'] for c in ph].index(pid)+1; hs=[c['t'] for c in ph]; extra=', photo'
    else:
        cs=cand[str(n)]['cand']; k=[c['id'] for c in cs].index(pid)+1; x=cs[k-1]; q=x['q']; t=x['t']; hs=[th(h) for h in film[q]['hits']]; r=[h['id'] for h in film[q]['hits']].index(pid)+1; extra=''
        k=r
    first+=k==1; info.append((n,q,k))
    right[n]=fig(n,b64(have(t),420),AI_NEW.get(n),see,f'Search "{q}", result {k}'+extra,strip(hs),WHY.get(n,''))
late=sum(q!=ss[0] for (n,q,k),(_,_,_,ss) in zip(info,SHOTS)); print('late',late); print('new first results',first,info); print('old ranks',ranks_old)
OLD=[((1,2,3),'How is AI changing work in finance, health and education? It makes work better, but not everyone gains equally.'),((4,5,6),'AI makes work in these fields more efficient and changes how services are made and given.'),((7,8,9),'But mostly the city elite and people used to technology have gained.'),((10,11,12),'Workers with low income, women and village people face barriers in digital skills and access.'),((13,14,15),'The study warns: missing groups in the data can repeat unfairness in jobs and decisions.'),((16,17,18),'The effect of AI also depends on who gets its benefits.')]
sc={s['scene_id']:s['sentence'] for s in json.load(open('E:/content-engine/coordination/roles/visuals/scripts/subject_proof/ai_scenes.json',encoding='utf-8'))}
SRC={'tb':('Annals of Medicine and Surgery, 2025','https://pmc.ncbi.nlm.nih.gov/articles/PMC12577930/'),'mango':('The Better India','https://thebetterindia.com/web-stories/farming/farmerchat-ai-app-digital-green-india-identifying-crop-diseases-in-minutes-right-solutions-better-harvest-12778134'),'nigeria':('World Bank','https://blogs.worldbank.org/en/education/From-chalkboards-to-chatbots-Transforming-learning-in-Nigeria'),'amazon':('The Irish Times, from Reuters','https://www.irishtimes.com/business/technology/amazon-scraps-secret-ai-recruiting-tool-that-showed-bias-against-women-1.3658651'),'gsma':('Arab News, on the GSMA report 2026','https://www.arabnews.pk/node/2649428/pakistan')}
J=('Journal of Contemporary and Applied Social Sciences','https://doi.org/10.36902/jcas.v1.i1.9')
def block(ur,en,src,figs):
    s=f'Source: <a href="{src[1]}">{E(src[0])}</a>' if src else 'A question or a closing thought, no fact.'
    return f'<section><p class="u" lang="ur" dir="rtl">{E(ur)}</p><p class="en">{E(en)}</p><p class="s">{s}</p><div class="g">{"".join(figs)}</div></section>'
L=''.join(block(sc[f'scene_{ns[0]}'],en,J,[left[n] for n in ns]) for ns,en in OLD)
Rr=''.join(block(ur,en,SRC.get(k),[right[n] for n,i,*_ in SHOTS if i==si]) for si,(ur,en,k) in enumerate(S))
open('E:/content-engine/coordination/roles/script/reports/2026-12-30_side-by-side_ai-urdu.html','w',encoding='utf-8').write(f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>AI in Urdu: two ways, side by side</title><style>
body{{font:16px/1.45 system-ui,sans-serif;color:#1d2530;background:#fff;max-width:1320px;margin:0 auto;padding:22px 16px 50px}}h1{{font-size:26px;margin:0 0 6px}}h2{{font-size:20px;margin:0 0 2px}}p{{margin:5px 0}}
table{{border-collapse:collapse;margin:12px 0}}th,td{{border-bottom:1px solid #d5dbe3;padding:7px 18px 7px 0;text-align:left;vertical-align:top}}td:nth-child(n+2){{min-width:150px}}
.s{{color:#5b6675;font-size:14px}}.two{{display:grid;grid-template-columns:1fr 1fr;gap:0 36px;margin-top:22px}}.two>div{{min-width:0}}section{{border-top:2px solid #c9d1db;padding:12px 0 18px}}
.u{{font:20px/2.1 "Noto Nastaliq Urdu","Jameel Noori Nastaleeq","Urdu Typesetting",serif}}.g{{display:grid;grid-template-columns:repeat(auto-fill,minmax(180px,1fr));gap:14px;margin-top:8px}}
figure{{margin:0;min-width:0}}.big{{width:100%;aspect-ratio:16/9;object-fit:cover;border-radius:4px;display:block}}figcaption{{font-size:13px;margin:4px 0;color:#3b4655;overflow-wrap:anywhere}}.ai{{background:#cfe9ff;color:#0b3a5e;border-radius:3px;padding:1px 6px}}
.st{{display:grid;grid-template-columns:repeat(4,1fr);gap:3px}}.st img{{width:100%;aspect-ratio:16/9;object-fit:cover;opacity:.85}}li{{margin:3px 0}}@media(max-width:820px){{.two{{grid-template-columns:1fr}}}}
</style></head><body><h1>AI in Urdu: today's way and the new way, side by side</h1>
<p>Both films have the same length and 18 shots. Read a sentence, then look at its pictures. Below each picture, small: the first four results of the search that found it.</p>
<table><tr><th></th><th>Today's way</th><th>New way: cases first</th></tr>
<tr><td>AI seen without sound</td><td><b>4 of 18</b>, all drawn</td><td><b>4 of 18</b>, 1 drawn and 3 filmed.<br>Only 2 if a readable "ChatGPT" is not allowed, as today.</td></tr>
<tr><td>Longest stretch without AI</td><td>10 shots</td><td>8 shots</td></tr></table>
<p><b>What this shows:</b> the new way does not put more AI on the screen. The difference is that the words now name something that can be seen: an X-ray, a mango plant, an exam. <b>Your eye decides:</b> which film would you rather watch, and is this enough AI?</p>
<p class="s"><b>Not equal, please know:</b> today's script and pictures come from the real models (script of video 1, pictures of the trial on 30 December; the script is older than the last repairs). In the new way I, Claude, wrote the script and chose each picture among the results, with search words fixed before the first search. {first} of my 18 pictures were the first result; the number is under each picture. In {late} shots my first search words found nothing that fitted, and the second or third did. The new way uses five other pages, because it looks for cases; the program cannot open one of them yet (the X-rays), I read it in the browser. My script has not been through the fact check. I counted AI in the new way; for today's way the real model did, and I agree with its count. The ideas robot, robot arm, program code and AI chat on a phone come from Visuals; the other search words are mine. Still pictures only.</p>
<div class="two"><div><h2>Today's way</h2><p class="s">Real program</p>{L}</div><div><h2>New way</h2><p class="s">By hand, real pages, real search results</p>{Rr}</div></div></body></html>''')
