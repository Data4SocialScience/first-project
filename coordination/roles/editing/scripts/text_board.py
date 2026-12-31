"""text_board.py <out.jpg> [tall]: every drawn text on a dark, light and half-half ground, both cards. Run with a working copy's python, in that copy."""
import sys,tempfile
from pathlib import Path
import cv2,numpy as np
import vp.media.graphics as G
from vp.domain.timeline import GraphicsClip,GraphicSpec
OUT=Path(sys.argv[1]); tall='tall' in sys.argv; FONTS=Path('config/fonts')
S=[dict(template='hook_pop',text='اے آئی: مدد یا تبدیلی؟',accent=('مدد',)),dict(template='hook_slam',text='اے آئی: مدد یا تبدیلی؟'),dict(template='hook_band',text='کیا مشین فیصلہ کرے گی؟'),dict(template='hook_rise',text='مفت بجلی؟'),
 dict(template='hook_band',language='en',text='Will machines decide for us?'),dict(template='number',text='دفتری کام بدل سکتے ہیں',value='47%'),dict(template='list',text='کون پیچھے رہا',items=('کم آمدنی والے کارکن','صحت','تعلیم')),dict(template='chapter',text='آگے کیا ہو گا',value='2')]
box=G._TEXT_TALL if tall else G._TEXT_WIDE
def draw(tone):
    cells=[]
    for s in S:
        s={'language':'ur',**s}; ch=s['template']=='chapter'
        place=None if ch else ((.05,.12,.9,.4) if tall else (.3,.06,.6,.6))
        c=GraphicsClip(clip_id='g',track_id='G1',graphic_kind='x',spec=GraphicSpec(**s,place=place,size=.85 if place else 1,tone=tone),timeline_start_s=0,timeline_end_s=4)
        cells.append(G._graphic(c,2.5,tall))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        sh=G._draw_sheet(G.find_browser(),cells,box,.5,FONTS,Path(d),'s'); im=cv2.imdecode(np.frombuffer(sh.read_bytes(),np.uint8),-1)
    w,h=box.w//2,box.h//2; col=min(len(cells),G._fits(box.w,.5)); return [im[n//col*h:n//col*h+h,n%col*w:n%col*w+w] for n in range(len(cells))]
rows=[]
for tone in('light','dark'):
    for a in draw(tone):
        r=[]
        for g in('dark','light','half'):
            b=np.full(a.shape[:2]+(3,),20 if g=='dark' else 250,np.uint8)
            if g=='half': b[:,:b.shape[1]//2]=20
            o=a[...,3:]/255; r.append((a[...,:3]*o+b*(1-o)).astype(np.uint8))
        rows.append(np.hstack(r))
half=len(rows)//2; im=np.hstack([np.vstack(rows[:half]),np.vstack(rows[half:])]); s=1900/im.shape[1]
cv2.imwrite(str(OUT),cv2.resize(im,None,fx=s,fy=s,interpolation=cv2.INTER_AREA))
