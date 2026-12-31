import json,sys,hashlib,os
from PIL import Image,ImageDraw
n=sys.argv[1]; todo=json.load(open(f'todo_{n}.json')); th=json.load(open('thumbs.json')); W=230;H=165
rows=[(s,todo[s][i:i+10]) for s in todo for i in range(0,len(todo[s]),10)]
for part in range(0,len(rows),6):
    r=rows[part:part+6]; im=Image.new('RGB',(W*10,H*len(r)),'white'); d=ImageDraw.Draw(im)
    for y,(s,cs) in enumerate(r):
        for x,c in enumerate(cs):
            u,t,k,a=th[c]; p='img/'+hashlib.sha1(u.encode()).hexdigest()+'.jpg'
            if os.path.exists(p):
                q=Image.open(p).convert('RGB'); q.thumbnail((W-4,H-32)); im.paste(q,(x*W,y*H+28))
            d.text((x*W,y*H),f"{s[6:]}  {c} {k} {'AI!' if a else ''}\n{t[:36].encode('ascii','replace').decode()}",fill='black')
    im.save(f'sheet_{n}_{part//6}.jpg',quality=82); print(f'sheet_{n}_{part//6}.jpg',im.size)
