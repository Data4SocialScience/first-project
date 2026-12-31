import json,base64,io,os,glob,textwrap
from PIL import Image,ImageDraw,ImageFont
S='C:/Users/codex/AppData/Local/Temp/claude/s/160636804395/scratchpad/'
R='E:/content-engine/runs/test-video-1/20261229-012433/'
calls=json.load(open(S+'calls.json'))
cdn={};thumb={}
for d in calls.values():
    if 'cdn.pixabay.com' in d['url']: cdn[d['url']]=d
    if '//pixabay.com' in d['url']:
        try: b=json.loads(base64.b64decode(d['body_b64']))
        except Exception: continue
        for h in b.get('hits',[]):
            t=(h['videos'].get('tiny') or {}).get('thumbnail') if 'videos' in h else h.get('webformatURL')
            thumb[str(h['id'])]=(t,h.get('tags'),'v' if 'videos' in h else 'p')
print(len(cdn),len(thumb))
rows={}
n=0
for k,c in json.load(open(S+'answers.json')):
    if not k.startswith('picture-compare'): continue
    n+=1
    for s in json.loads(c)['shots']: rows.setdefault(s['id'],[]).extend(s['reviews'])
json.dump(rows,open(S+'rows.json','w'))
W=240
def sheet(shots,out,top=7):
    im=Image.new('RGB',(W*top,170*len(shots)),'white'); dr=ImageDraw.Draw(im)
    for y,s in enumerate(shots):
        rs=sorted(rows[s],key=lambda r:-r['score'])[:top]
        for x,r in enumerate(rs):
            t=thumb.get(str(r['id']))
            if t and t[0] in cdn:
                p=Image.open(io.BytesIO(base64.b64decode(cdn[t[0]]['body_b64']))).convert('RGB'); p.thumbnail((W-4,135)); im.paste(p,(x*W,y*170+28))
            fl=''.join(a for a,b in (('E',r['obviously_else']),('s',not r['setting_ok']),('m',not r['mood_ok']),('A',r['against_words'])) if b)
            dr.text((x*W,y*170),f"{s} {r['score']}{fl} {t[2] if t else '?'} {r['id']}\n{(t[1] if t else '')[:38]}",fill='black')
    im.save(S+out,quality=80)
if __name__=='__main__':
    a=[f'scene_{i}' for i in range(1,19)]
    for i in range(3): sheet(a[i*6:i*6+6],f'sheet{i}.jpg')
