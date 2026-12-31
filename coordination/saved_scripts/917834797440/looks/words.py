import sys
from pathlib import Path
from vp.domain.timeline import *
from vp.media.graphics import draw_text_layers
from vp.media.ffmpeg import run_ffmpeg
S=Path(sys.argv[1])
T=["The telecommunications infrastructure and internationalization","responsibilities, misunderstandings: counterproductive","Internationalization telecommunications counterrevolutionaries","We save $1,250,000 a year, up to 45%"]
n=0
for look,(w,h) in (("pop_word",(1080,1920)),):
    caps=[]
    for i,t in enumerate(T):
        ws=t.split(); caps.append(CaptionClip(clip_id=f'c{i}',track_id='C1',language='en',direction='ltr',text=t,words=tuple(CaptionWord(word=x,start_s=i*2+k*.3,end_s=i*2+k*.3+.3) for k,x in enumerate(ws)),animation=look,font_asset_id='x',font_size_px=80,timeline_start_s=i*2,timeline_end_s=i*2+1.9))
    tl=Timeline(timeline_id='x',job_id='j',tenant_id='t',width=w,height=h,aspect_ratio='16:9' if w>h else '9:16',fps=30,duration_s=8,tracks=(Track(track_id='C1',kind='caption'),),video_clips=(),audio_clips=(),caption_clips=tuple(caps))
    work=S/'looks'/f'w_{look}'; work.mkdir(exist_ok=True)
    L=draw_text_layers(tl,width=w,height=h,fonts=Path('config/fonts'),work=work)[0]
    run_ffmpeg(['-f','lavfi','-i',f'color=0x35506b:size={w}x{h}:rate=30:duration=8','-i',str(L.path),'-filter_complex',f'[0][1]overlay={L.x}:{L.y},select=eq(mod(n\\,60)\\,{sys.argv[2]}),scale={360 if h>w else 640}:-1,tile={"4x1" if h>w else "2x2"}','-frames:v','1',str(S/'looks'/f'en_{look}.jpg')])
