"""upright_page.py <keep_by_hand.json> <out.jpg> [as_today]: the wide pictures and what the upright film shows, before and after `keep`. Run in a working copy with its python."""
import json,subprocess,sys,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import cv2,numpy as np
from vp.contracts.base import ArtifactRef
from vp.domain.timeline import CropFit,StillClip,Timeline,Track,TrackKind,CaptionClip
from vp.framing import look_at,_in_view,WHOLE,_kept,Seen
from vp.media.renderer import _fit_filters
D=json.load(open(sys.argv[1],encoding='utf-8')); OUT=Path(sys.argv[2])
F=D['folders']; W,H=360,640
def find(k):
    d=Path(F['flux-*'] if k.startswith('flux') else F['others'])
    n=[p for p in d.rglob('*') if p.suffix.lower() in('.jpg','.jpeg','.png','.webp') and (p.stem==k or p.stem.startswith(k+'_') or p.stem.startswith(k+'-') or k in p.stem)]
    return n[0] if n else None
def one(k):
    p=find(k)
    if p is None: return k,None,'missing'
    ref=ArtifactRef(artifact_id=k,tenant_id='t',object_key=k,sha256='0'*64,media_type='image/jpeg') 
    clip=StillClip(clip_id=k,track_id='V1',artifact=ref,source_in_s=0,source_out_s=3,timeline_start_s=0,crop_fit=CropFit(mode='reframe'),visual_intent={'keep':D['keep'][k]})
    cap=CaptionClip(clip_id='c',track_id='C1',language='ur',text='سب',timeline_start_s=0,timeline_end_s=2)
    tl=Timeline(timeline_id='t',job_id='j',tenant_id='t',width=1080,height=1920,aspect_ratio='9:16',duration_s=3,tracks=(Track(track_id='V1',kind=TrackKind.VIDEO),Track(track_id='C1',kind=TrackKind.CAPTION)),video_clips=(clip,),caption_clips=(cap,))
    seen=look_at([clip],lambda _:p.read_bytes(),lambda _:p.suffix)[k]
    out=[]
    for s in(Seen(seen.shape,seen.faces,None,seen.light),seen):
        c=_in_view(clip,s,tl,WHOLE); r=c.crop_fit.rect; f=[f"crop=iw*{r[2]}:ih*{r[3]}:iw*{r[0]}:ih*{r[1]}"] if r else []
        x=subprocess.run(['ffmpeg','-v','error','-i',str(p),'-filter_complex',','.join(f+_fit_filters(c.crop_fit.mode,W,H,c.crop_fit.middle)),'-frames:v','1','-f','image2pipe','-c:v','bmp','-'],capture_output=True); out.append(cv2.imdecode(np.frombuffer(x.stdout,np.uint8),1)); last=c
    src=cv2.imdecode(np.fromfile(str(p),np.uint8),1); src=cv2.resize(src,(640,round(640*src.shape[0]/src.shape[1])))[:640]
    kp=D['keep'][k]
    if kp:
        for e in kp: cv2.line(src,(int(e*639),0),(int(e*639),src.shape[0]),(0,220,255),4)
    pad=np.full((H,640,3),255,np.uint8); pad[:src.shape[0]]=src
    how='doubtful, as today' if kp and seen.keep is None else ('as today' if last.crop_fit==_in_view(clip,Seen(seen.shape,seen.faces,None,seen.light),tl,WHOLE).crop_fit else('blurred ground' if last.crop_fit.mode=='blur_fill' else 'moved'))
    cv2.putText(pad,k,(10,440),0,1.3,(0,0,0),3); cv2.putText(pad,how,(10,500),0,1.2,(0,0,200) if how!='as today' else (0,120,0),3); cv2.putText(pad,f'keep {kp}',(10,555),0,1.1,(90,90,90),2)
    g=np.full((H,14,3),255,np.uint8); return k,np.hstack([pad,g,out[0],g,out[1],g,g]),how
with ThreadPoolExecutor(1) as e: R=list(e.map(one,D['keep']))
R=[r for r in R if print(r[0],r[2],D['keep'][r[0]]) or r[1] is not None]
cells=[cv2.copyMakeBorder(r[1],0,14,0,0,cv2.BORDER_CONSTANT,value=(255,)*3) for r in R]; col=4
while len(cells)%col: cells.append(np.full_like(cells[0],255))
im=np.vstack([np.hstack(cells[i:i+col]) for i in range(0,len(cells),col)]); s=.45
cv2.imwrite(str(OUT),cv2.resize(im,None,fx=s,fy=s,interpolation=cv2.INTER_AREA),[1,88])
