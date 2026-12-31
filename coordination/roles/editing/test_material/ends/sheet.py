"""sheet.py: a still for every half second (start) or second, one row per film; start 0-15 s and the last 8 s."""
import subprocess,sys
from pathlib import Path
from PIL import Image,ImageDraw
def grab(f,t,w):
    o=Path('_.png'); subprocess.run(['ffmpeg','-v','error','-y','-ss',f'{t:.2f}','-i',f,'-frames:v','1','-vf',f'scale={w}:-1',str(o)],check=True); return Image.open(o).convert('RGB').copy()
for kind,w in (('wide',240),('tall',130)):
    for part,times in (('start',[.5+k for k in range(15)]),('end',[56.7+.75*k for k in range(11)])):
        rows=[(n,[grab(f'{n}_{kind}.mp4',t,w) for t in times]) for n in ('old16','new16','old15','new15','few15')]
        h=rows[0][1][0].height; s=Image.new('RGB',(w*len(times)+60,(h+16)*len(rows)),'white'); d=ImageDraw.Draw(s)
        for r,(n,im) in enumerate(rows):
            d.text((2,r*(h+16)+h//2),n,fill='black')
            for k,i in enumerate(im): s.paste(i,(60+k*w,r*(h+16)+14)); d.text((62+k*w,r*(h+16)+1),f'{times[k]:.1f}',fill='black')
        s.save(f'sheet_{kind}_{part}.jpg',quality=88)
