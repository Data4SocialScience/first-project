import json,hashlib,os,urllib.request
from PIL import Image,ImageDraw,ImageFont
th=json.load(open('thumbs.json')); F=lambda s:ImageFont.truetype('C:/Windows/Fonts/segoeui.ttf',s)
B=lambda s:ImageFont.truetype('C:/Windows/Fonts/segoeuib.ttf',s)
def pic(c):
    u=th[c][0]; p='img/'+hashlib.sha1(u.encode()).hexdigest()+'.jpg'
    if not os.path.exists(p): open(p,'wb').write(urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'content-engine'}),timeout=30).read())
    return Image.open(p).convert('RGB')
W,H=300,169; OUT='E:/content-engine/coordination/roles/visuals/proof_subject/'; os.makedirs(OUT,exist_ok=True)
def put(im,c,x,y,green):
    q=pic(c); r=max(W/q.width,H/q.height); q=q.resize((round(q.width*r),round(q.height*r))); a,b=(q.width-W)//2,(q.height-H)//2
    im.paste(q.crop((a,b,a+W,b+H)),(x,y))
    if green: ImageDraw.Draw(im).rectangle((x,y,x+W-1,y+H-1),outline=(0,170,70),width=7)
def film(name,title,captions,shows_new,old=None,shows_old=(),cols=6):
    new=json.load(open(f'chosen_{name}.json')); n=len(captions); rows=-(-n//cols); rh=H*(2 if old else 1)+(66 if old else 44)
    im=Image.new('RGB',((W+14)*cols+100,80+rows*rh),'white'); d=ImageDraw.Draw(im); d.text((12,10),title,font=B(26),fill='black')
    d.text((12,46),'Green frame: the subject of the video is seen.',font=F(18),fill=(0,130,50))
    for k,t in enumerate(captions):
        s=f'scene_{k+1}'; x=90+(k%cols)*(W+14); y=80+(k//cols)*rh
        d.text((x,y),f'{k+1}. {t}',font=F(15),fill='black')
        if old: put(im,old[s][1],x,y+24,s in shows_old); put(im,new[s][0],x,y+30+H,s in shows_new)
        else: put(im,new[s][0],x,y+24,s in shows_new)
        if k%cols==0:
            if old: d.text((12,y+90),'OLD',font=B(24),fill=(170,0,0))
            d.text((12,y+90+(H+6 if old else 0)),'NEW',font=B(24),fill=(0,130,50))
    im.save(OUT+f'{name}.jpg',quality=86); print(OUT+f'{name}.jpg',im.size)
S=lambda *n:{f'scene_{i}' for i in n}
ai=['AI changes finance ...','... health ...','... and education','AI improves work in finance ...','... health ...','... and education','Benefits reach the city elite ...','... and those who know technology ...','... and use it well','Low-income workers, women, villages ...','... have little digital skill ...','... and poor access','Algorithms and data ...','... can bring inequality in jobs ...','... and in decisions','The effect of AI on society ...','... depends on whom ...','... the benefits reach']
film('ai','The impact of AI on society (test video 1, 18 shots)',ai,S(1,4,5,6,7,8,9,13,16),json.load(open('old_ai.json')),S(7))
film('bees','How bees make honey (8 shots, new way only)',['One jar, thousands of bees','A worker leaves the hive','She drinks the nectar','Passed from mouth to mouth','Spread in the cells','Closed with wax','The beekeeper takes the rest','Honey in your tea'],S(1,2,3,4,5,6,7),cols=4)
film('prices','Why prices rise (8 shots, new way only)',['The same bag costs more','Oil makes transport dearer','Farmers pay more','Each note buys less','Shopkeepers change prices','Families feel it at the table','Wages follow slowly','The central bank reacts'],S(1,2,4,5,7),cols=4)
