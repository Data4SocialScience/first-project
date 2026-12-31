"""Which saved searches have clips with every word in the tags, and which clips plainly show AI. No network."""
import json,sys,os,re,base64,urllib.parse,collections
sys.stdout.reconfigure(encoding='utf-8'); sys.path.insert(0,'E:/content-engine/work/visuals-brands/src')
from vp.providers import pixabay
P='E:/content-engine/coordination/roles/visuals/scripts/subject_proof/'; saved={}
for f in ('run_searches.json','web.json'):
    for k,v in json.load(open(P+f,encoding='utf-8')).items():
        kind,page,_,q=k.split('|'); saved.setdefault((kind,page,q),v)
R='E:/content-engine/runs/picture-trial-20261230/provider_calls/'; pics=0
for f in sorted(os.listdir(R)):
    t=open(R+f,encoding='utf-8').read()
    if 'cdn.pixabay.com' in t[:3000] and '"url": "https://pixabay.com/api' not in t: pics+=1
    if '"url": "https://pixabay.com/api' not in t: continue
    d=json.loads(t); q=urllib.parse.parse_qs(urllib.parse.urlsplit(d['url']).query)
    try: b=json.loads(base64.b64decode(d['body_b64']))
    except Exception: continue
    if 'hits' in b: saved[('videos' if '/videos/' in d['url'] else 'photos',q.get('page',['1'])[0],q['q'][0])]=b['hits']
rows=[]; info={}
for (k,p,q),v in saved.items():
    for h in v:
        if k=='videos': info[str(h['id'])]=h
    if k=='videos' and p=='1': rows.append((sum(pixabay.has_every_word(h,q) and not h.get('isAiGenerated') for h in v),len(v),q))
print(len(rows),'film searches; saved preview files in the trial',pics)
for r in sorted(rows,reverse=True): print(*r,sep='\t')
print()
for i in "88223 3372 108604 8197 105760 676 53375 2791670 4904915 7925618 168485 170305 168312 100218 79581 176794 172170 172156 23132 209409 203986".split():
    h=info.get(i); print(i,h and (h['pageURL'],h['duration'],h['tags'][:90],bool(h.get('isAiGenerated'))))
print('=====')
json.dump([{"search":q,"with_every_word":n,"of":m} for n,m,q in sorted(rows,reverse=True)],open('C:/Users/codex/AppData/Local/Temp/claude/s/963687211178/scratchpad/counts.json','w'))
pat=re.compile(r'chatgpt|openai|chatbot|artificial.?intell|\bai\b|neural|machine.?learning|robot|humanoid|facial.?recog|voice.?assist|self.?driving|autonomous|drone',re.I)
for i,h in sorted(info.items(),key=lambda x:x[0]):
    m=set(x.lower() for x in pat.findall(h.get('tags','')))
    if m: print(i,h['duration'],'AI-MADE' if h.get('isAiGenerated') else '',sorted(m),h['tags'][:110],sep=' | ')
