import json,hashlib,base64,html,glob,gzip,urllib.parse,os,subprocess,secrets,random,cv2,urllib.request
from script import S
from shots import SHOTS
E=html.escape; OUT='E:/content-engine/coordination/roles/script/reports/sheet_ai-urdu/'
PICK={1:49809,2:100218,3:49808,4:73634,5:45702,6:168485,7:159030,8:168312,9:355580,10:108604,11:1883453,12:1625,13:83869,14:243239,15:9490,16:38084,17:88223,18:95393}
hit={}
for w in ('web_film.json','web_all.json'):
    for v in json.load(open(w)).values():
        for h in v['hits']: hit[h['id']]=h
for c in json.load(open('photo11.json')): hit[c['id']]={'id':c['id'],'webformatURL':c['t']}
R='E:/content-engine/runs/picture-trial-20261230/'
for f in glob.glob(R+'provider_calls/*.json'):
    d=json.load(open(f,encoding='utf-8'))
    if 'pixabay.com/api' in d['url']:
        b=base64.b64decode(d['body_b64'])
        try:j=json.loads(b)
        except Exception:j=json.loads(gzip.decompress(b))
        for h in j['hits']: hit[h['id']]={**hit.get(h['id'],{}),**h}
old=json.load(open('old.json')); OLDP={n:int(old[str(n)]['clip']) for n in range(1,19)}
print('marked as AI-made, new',[ (n,i) for n,i in PICK.items() if hit[i].get('isAiGenerated')],'today',[(n,i) for n,i in OLDP.items() if hit[i].get('isAiGenerated')])
def src(i):
    h=hit[i]; u=h['videos']['tiny']['thumbnail'] if 'videos' in h else h['webformatURL']; p='img/'+hashlib.sha1(u.encode()).hexdigest()+'.jpg'
    if not os.path.exists(p): open(p,'wb').write(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'content-engine'}),timeout=30).read())
    return 'data:image/jpeg;base64,'+base64.b64encode(open(p,'rb').read()).decode()
sc={s['scene_id']:s['sentence'] for s in json.load(open('E:/content-engine/coordination/roles/visuals/scripts/subject_proof/ai_scenes.json',encoding='utf-8'))}
EN={1:'How is artificial intelligence changing work in finance, health and education? The short answer: it makes work in these fields more efficient, but the benefits do not reach everyone equally.',4:'In finance, health and education, artificial intelligence is making work more efficient. It is also changing how services are made, managed and given in different parts of the economy.',7:'But the benefit of this change has mainly reached the city elite and people who know technology better.',10:'Workers with low income, women and people in villages face barriers in digital skills and access to basic infrastructure.',13:'The study warns that missing groups in the algorithm and the concentration of data can repeat unfairness in jobs and decisions.',16:'The effect of artificial intelligence on society also depends on which people its benefits reach.'}
o=lambda k,ns:(sc[f'scene_{k}'],EN[k],[OLDP[n] for n in ns])
def nw(*si): return (' '.join(S[i][0] for i in si),' '.join(S[i][1] for i in si),[PICK[n] for n,i,*_ in SHOTS if i in si])
PAIRS=[('The opening',o(1,(1,2,3)),nw(0,1)),('What AI does',o(4,(4,5,6)),nw(2)),('Who gains from it',o(7,(7,8,9)),nw(3)),('What can go wrong',o(13,(13,14,15)),nw(4)),('Who is left out',o(10,(10,11,12)),nw(5)),('The ending',o(16,(16,17,18)),nw(6))]
CSS='body{margin:0;background:#fff;color:#17202b;font:30px/1.4 "Segoe UI"}#c{padding:22px;width:956px}.u{font:43px/2.05 "Noto Nastaliq Urdu","Jameel Noori Nastaleeq","Urdu Typesetting",serif;direction:rtl;text-align:right;margin:0 0 6px}.e{margin:0 0 18px;color:#465160}.g{display:grid;grid-template-columns:repeat(COL,1fr);gap:12px}img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block}'
def shot(name,body,col):
    p=os.path.abspath(name+'.html'); open(p,'w',encoding='utf-8').write(f'<meta charset="utf-8"><style>{CSS.replace("COL",str(col))}</style><div id="c">{body}</div>')
    png=os.path.abspath(name+'.png'); subprocess.run(['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe','--headless','--disable-gpu','--hide-scrollbars','--window-size=1000,1700','--user-data-dir='+os.path.abspath('edge'),'--screenshot='+png,'file:///'+p.replace('\\','/')],capture_output=True,timeout=90)
    m=cv2.imread(png); return m
def crop(m,h): return m[:h,:1000]
def height(m):
    import numpy as np
    r=np.where((m<250).any(axis=(1,2)))[0]; return int(r.max())+22
g=lambda ids:'<div class="g">'+''.join(f'<img src="{src(i)}">' for i in ids)+'</div>'
rnd=random.Random(secrets.randbits(64)); order=[0,0,0,1,1,1]; rnd.shuffle(order); whole=rnd.randrange(2)
key={}; items=[]
def put(id,a,b,ext):   # a,b: images in final order, same height
    H=max(height(a),height(b))
    for l,m in (('a',a),('b',b)): cv2.imwrite(OUT+f'{id}{l}.jpg',crop(m,H),[1,84])
    return [{'label':'A','file':f'{id}a.jpg'},{'label':'B','file':f'{id}b.jpg'}]
SEE=["Clearly","A little","No"]
w=[shot('w_old',g([OLDP[n] for n in range(1,19)]),3),shot('w_new',g([PICK[n] for n in range(1,19)]),3)]
sides=['today','new']; 
if whole: w.reverse(); sides.reverse()
key['1']={'A':sides[0],'B':sides[1]}
items.append({'id':'1','title':'Pictures only: two whole films, without sound or words','media':put('1',*w,''),'ask':[{'id':'aiA','q':'Film A: do you see that it is about artificial intelligence?','type':'choice','options':SEE},{'id':'aiB','q':'Film B: do you see that it is about artificial intelligence?','type':'choice','options':SEE}]})
for k,((t,od,ne),f) in enumerate(zip(PAIRS,order),2):
    ims=[shot(f'p{k}_{x}',f'<p class="u">{E(u)}</p><p class="e">{E(en)}</p>'+g(ids),2) for x,(u,en,ids) in (('o',od),('n',ne))]; sides=['today','new']
    if f: ims.reverse(); sides.reverse()
    key[str(k)]={'A':sides[0],'B':sides[1]}
    items.append({'id':str(k),'title':f'{t}: read the words, then look at the pictures','media':put(str(k),*ims,''),'ask':[
        {'id':'fitA','q':'A: do the pictures show what the words say?','type':'choice','options':['Yes','Partly','No']},
        {'id':'fitB','q':'B: do the pictures show what the words say?','type':'choice','options':['Yes','Partly','No']},
        {'id':'talk','q':'Which Urdu sounds more like a person talking?','type':'choice','options':['A','B','The same']},
        {'id':'watch','q':'Which one would you rather watch?','type':'choice','options':['A','B','The same','Neither is good']},
        {'id':'why','q':'What disturbs you most here?','type':'text'}]})
sheet={'title':'Video about AI, in Urdu: which way is better?','intro':'On each page you see the same part of the video made in two ways, A and B. A and B are mixed: A is not always the same way. The pictures are still, there is no sound. Please judge as a viewer, quickly and by feeling.','minutes':10,'from':'Script','items':items,
 'overall':[{'id':'visible','q':'With the sound off: must a viewer see that the video is about AI?','type':'choice','options':['Yes, in most shots','Yes, now and then','Not needed, if words and pictures fit together']},{'id':'note','q':'What is the most important thing to change?','type':'text'}]}
json.dump(sheet,open(OUT+'sheet.json','w',encoding='utf-8'),ensure_ascii=False,indent=1); json.dump(key,open(OUT+'key.json','w'),indent=1)
