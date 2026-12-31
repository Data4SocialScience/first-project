import sys
from pathlib import Path
from vp.domain.timeline import *
from vp.media.graphics import draw_text_layers
from vp.media.ffmpeg import run_ffmpeg
S=Path(sys.argv[1]); shots=[]
for n,(lang,head,items,(w,h),src) in enumerate((('ur','حملوں کے نشانے',('شائبہ آئل فیلڈ','کنگ فہد انٹرنیشنل ایئرپورٹ'),(1920,1080),'p2_old'),('ur','',('شائبہ آئل فیلڈ','کنگ فہد انٹرنیشنل ایئرپورٹ'),(1080,1920),'p3_old'),('en','',('King Fahd International Airport','Strait of Hormuz','Abu Dhabi'),(1920,1080),'p1_old'))):
    g=GraphicsClip(clip_id='g',track_id='G1',graphic_kind='list',spec=GraphicSpec(template='list',language=lang,text=head,items=items,item_times_s=tuple(.1+.5*i for i in range(len(items)))),timeline_start_s=0,timeline_end_s=4)
    tl=Timeline(timeline_id='x',job_id='j',tenant_id='t',width=w,height=h,aspect_ratio='16:9' if w>h else '9:16',fps=30,duration_s=4,tracks=(Track(track_id='G1',kind='graphics'),),video_clips=(),audio_clips=(),graphics_clips=(g,))
    work=S/f'looks/l{n}'; work.mkdir(exist_ok=True); L=draw_text_layers(tl,width=w,height=h,fonts=Path('config/fonts'),work=work)[0]; o=S/f'looks/l{n}.png'
    run_ffmpeg(['-ss','9','-i',str(S/f'blind/{src}.mp4'),'-ss','3','-i',str(L.path),'-filter_complex',f'[0]scale={w}:{h}[b];[b][1]overlay={L.x}:{L.y},scale=-1:540','-frames:v','1',str(o)]); shots+=['-i',str(o)]
run_ffmpeg([*shots,'-filter_complex','[0][1][2]hstack=3','-frames:v','1',str(S/'looks/list.jpg')])
