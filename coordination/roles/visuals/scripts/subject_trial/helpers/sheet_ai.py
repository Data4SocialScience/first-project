import json,os,sys,base64,io,re,urllib.parse
from PIL import Image,ImageDraw
sys.stdout.reconfigure(encoding='utf-8')
S='C:/Users/codex/AppData/Local/Temp/claude/s/963687211178/scratchpad/'
R='E:/content-engine/runs/picture-trial-20261230/provider_calls/'; P='E:/content-engine/coordination/roles/visuals/scripts/subject_proof/'
info={}; pic={}
def add(v):
    for h in v:
        i=str(h['id']); th=(((h.get('videos') or {}).get('tiny') or {}).get('thumbnail'),((h.get('videos') or {}).get('medium') or {}).get('thumbnail'),h.get('webformatURL'),h.get('previewURL'))
        info[i]=(h.get('tags',''),[x for x in th if x])
for f in ('run_searches.json','web.json'):
    for v in json.load(open(P+f,encoding='utf-8')).values(): add(v)
for f in os.listdir(R):
    d=json.loads(open(R+f,encoding='utf-8').read()); u=d.get('url','')
    if 'pixabay.com/api' in u:
        try: add(json.loads(base64.b64decode(d['body_b64'])).get('hits',[]))
        except Exception: pass
    elif 'pixabay' in u: pic[u.split('?')[0]]=d['body_b64']
import pickle
have={i:next((pic[x.split('?')[0]] for x in t[1] if x.split('?')[0] in pic),None) for i,t in info.items()}
pickle.dump((info,{k:v for k,v in have.items() if v}),open(S+'thumbs.pkl','wb'))
L='/'.join(os.listdir('E:/content-engine/coordination/roles/visuals/scripts/subject_trial/previews'))
want="168485 170305 168312 88223 3372 108604 8197 105760 105759 676 53375 385828 42015 76395 132047 150014 141581 100218 79581 172170 176794 181803 203986 209409 23132 138962 27239 42660 183108 208682 129921 360491 109643 264389".split()
print('saved previews',sum(v is not None for v in have.values()),'of',len(info)); print('no preview:',[w for w in want if not have.get(w)])
show=[w for w in want if have.get(w)]; W,Hh=300,195; C=6
im=Image.new('RGB',(W*C,Hh*((len(show)+C-1)//C)),'white'); d=ImageDraw.Draw(im)
for n,w in enumerate(show):
    p=Image.open(io.BytesIO(base64.b64decode(have[w]))).convert('RGB'); p.thumbnail((W-6,169)); x,y=n%C*W,n//C*Hh; im.paste(p,(x,y)); d.text((x+4,y+172),w,fill='black')
im.save(S+'ai_sheet.jpg',quality=85)
