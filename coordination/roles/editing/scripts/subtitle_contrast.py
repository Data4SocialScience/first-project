"""subtitle_contrast.py <out folder> : how well the subtitle letters stand out on white, light grey, mid grey and black, at phone size
(wide 800, upright 390 points wide), with the program of this working copy ("new") and of origin/main ("before"). Middle value / weakest tenth of
the letters; 4.5 is good for normal text, 3 for large. Free; needs the browser. Run in a working copy."""
import subprocess,sys,types
from pathlib import Path
import cv2,numpy as np
import vp.media.graphics as NEW
from vp.domain.timeline import CaptionClip,CaptionWord,Timeline,Track,TrackKind
OUT=Path(sys.argv[1]); OUT.mkdir(parents=True,exist_ok=True)
old=types.ModuleType('vp.media.graphics_before'); old.__file__=NEW.__file__; old.__package__='vp.media'; sys.modules[old.__name__]=old
exec(compile(subprocess.run(['git','show','origin/main:src/vp/media/graphics.py'],capture_output=True,check=True).stdout.decode('utf-8'),NEW.__file__,'exec'),old.__dict__)
TEXT={'ur':'کچھ نوکریاں کم ہو سکتی','en':'some jobs may go away'}
def lum(x): x=x/255; x=np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4); return x@np.array([.0722,.7152,.2126])
def line(lang,w,h):
    ws=TEXT[lang].split(); words=tuple(CaptionWord(word=t,start_s=i*.4,end_s=i*.4+.38) for i,t in enumerate(ws))
    c=CaptionClip(clip_id='c',track_id='C1',language=lang,text=TEXT[lang],words=words,animation='pop_word',timeline_start_s=0,timeline_end_s=len(ws)*.4)
    return Timeline(timeline_id='t',job_id='j',tenant_id='t',width=w,height=h,aspect_ratio='16:9' if w>h else '9:16',duration_s=3,fps=25,tracks=(Track(track_id='C1',kind=TrackKind.CAPTION),),caption_clips=(c,))
for lang in TEXT:
    for kind,(w,h),pts in (('wide',(1920,1080),800),('tall',(1080,1920),390)):
        for name,mod in (('before',old),('new',NEW)):
            d=OUT/f'{lang}_{kind}_{name}'; d.mkdir(exist_ok=True)
            layer=mod.draw_text_layers(line(lang,w,h),width=w,height=h,fonts=Path('config/fonts'),work=d)[0]
            png=d/'frame.png'; subprocess.run(['ffmpeg','-v','error','-y','-ss','1.0','-i',str(layer.path),'-frames:v','1','-update','1',str(png)],check=True)
            f=cv2.imdecode(np.frombuffer(png.read_bytes(),np.uint8),cv2.IMREAD_UNCHANGED).astype(np.float32); f=cv2.copyMakeBorder(f,30,30,30,30,cv2.BORDER_CONSTANT)
            a=f[...,3:]/255; row=[]
            for ground,g in (('white',255),('light',200),('mid',128),('black',0)):
                p=f[...,:3]*a+g*(1-a); k=pts/w; small=lambda x:cv2.resize(x.astype(np.float32),None,fx=k,fy=k,interpolation=cv2.INTER_AREA)
                letter=(a[...,0]>.45)&(f[...,:3].max(-1)>205); m=small(letter); y=small(lum(p)); near=(m<.08).astype(np.float32); K=(9,9)
                around=cv2.blur(y*near,K)/np.maximum(cv2.blur(near,K),1e-3); on=(m>.6)&(cv2.blur(near,K)>.1)
                q,r=y[on],around[on]; c=(np.maximum(q,r)+.05)/(np.minimum(q,r)+.05); row.append(f'{ground} {np.median(c):4.1f}/{np.percentile(c,10):4.1f}')
            print(f'{lang} {kind} {name:6}','  '.join(row),flush=True)
