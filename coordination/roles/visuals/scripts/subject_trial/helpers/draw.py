import pickle,sys,io,base64
from PIL import Image,ImageDraw
S='C:/Users/codex/AppData/Local/Temp/claude/s/963687211178/scratchpad/'; info,pic=pickle.load(open(S+'thumbs.pkl','rb'))
out,*ids=sys.argv[1:]; ids=[i for i in ids if i in pic]; W,H,C=300,195,6
im=Image.new('RGB',(W*C,H*((len(ids)+C-1)//C)),'white'); d=ImageDraw.Draw(im)
for n,i in enumerate(ids):
    p=Image.open(io.BytesIO(base64.b64decode(pic[i]))).convert('RGB'); p.thumbnail((W-6,169)); x,y=n%C*W,n//C*H; im.paste(p,(x,y)); d.text((x+4,y+172),i,fill='black')
im.save(S+out,quality=85)
