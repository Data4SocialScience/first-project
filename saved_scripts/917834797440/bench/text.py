import sys,time
from pathlib import Path
from vp.domain.timeline import *
from vp.media.graphics import draw_text_layers
from vp.media.renderer import build_render_plan, execute_plan
from vp.contracts.base import ArtifactRef
from vp.media.ffmpeg import run_ffmpeg
S=Path(sys.argv[1]); work=S/'txt'; work.mkdir(exist_ok=True)
W,H=(1920,1080) if sys.argv[2]=='w' else (1080,1920)
lang=sys.argv[3]; style=sys.argv[4]
bg=work/'bg.mp4'
if not bg.exists(): run_ffmpeg(['-f','lavfi','-i','testsrc2=s=640x360:r=30:d=30','-vf','eq=saturation=.5:brightness=-.1','-pix_fmt','yuv420p',str(bg)],timeout_s=60)
T={'ur':dict(hook=('تیل اتنا مہنگا کیوں؟',('مہنگا',)),num=('117.45','ڈالر فی بیرل'),items=('ایران کشیدگی','حوثی حملے','آبنائے ہرمز'),lhead='تین وجوہات',ch='اب آگے کیا ہوگا؟',cap='عالمی منڈی میں خام تیل کی قیمتیں اب چھ ماہ کی بلند ترین سطح پر پہنچ چکی ہیں،'),
 'en':dict(hook=('Why is oil so expensive?',('expensive',)),num=('$117.45','per barrel, a six-month high'),items=('Iran tension','Houthi attacks','Strait of Hormuz'),lhead='Three reasons',ch='What happens next',cap='Crude oil prices have now reached their highest level in six months, traders say.')}[lang]
def g(i,t,s,e,**k): return GraphicsClip(clip_id=f'g{i}',track_id='G1',graphic_kind=t,spec=GraphicSpec(template=t,language=lang,**k),timeline_start_s=s,timeline_end_s=e)
gs=[g(i,t,i*2.5,i*2.5+2.4,text=T['hook'][0],accent=T['hook'][1]) for i,t in enumerate(('hook_pop','hook_slam','hook_band','hook_rise'))]
gs+=[g(4,'number',10,12.4,value=T['num'][0],text=T['num'][1]),g(5,'list',12.5,15.4,text=T['lhead'],items=T['items']),g(6,'chapter',15.5,17.9,value='2',text=T['ch'])]
words=T['cap'].split(); caps=[]
from vp.media.captions import group_caption_words
ws=[dict(word=w,start_s=round(.2+i*.36,3),end_s=round(.5+i*.36,3)) for i,w in enumerate(words*3)]
for i,c in enumerate(group_caption_words(ws)): caps.append(CaptionClip(clip_id=f'c{i}',track_id='C1',language=lang,text=' '.join(w['word'] for w in c),words=tuple(CaptionWord(**w) for w in c),animation=style,timeline_start_s=c[0]['start_s'],timeline_end_s=c[-1]['end_s']))
ref=ArtifactRef(artifact_id='a',tenant_id='t',sha256='0'*64,object_key='k',media_type='video/mp4')
tl=Timeline(timeline_id='x',job_id='j',tenant_id='t',width=W,height=H,aspect_ratio='16:9' if W>H else '9:16',duration_s=18.5,fps=30,tracks=tuple(Track(track_id=a,kind=k) for a,k in (('V1','video'),('C1','caption'),('G1','graphics'))),video_clips=(VideoClip(clip_id='v',track_id='V1',artifact=ref,source_in_s=0,source_out_s=18.5,timeline_start_s=0),),caption_clips=tuple(caps),graphics_clips=tuple(gs))
t0=time.time(); layers=draw_text_layers(tl,width=W,height=H,fonts=Path('config/fonts'),work=work); print('draw',round(time.time()-t0,1),[(l.x,l.y,l.start_s,l.end_s) for l in layers])
t0=time.time(); out=work/f'{sys.argv[2]}_{lang}_{style}.mp4'; execute_plan(build_render_plan(tl,{'a':bg},out,preset='master',font_dir=Path('config/fonts'),text_layers=layers)); print('render',round(time.time()-t0,1))
sel='+'.join(f'eq(n,{int(t*30)})' for t in (.25,1.8,2.6,4.4,5.12,7,7.9,9.5,10.3,12,13.6,15.2,15.6,17,18.1))
run_ffmpeg(['-i',str(out),'-vf',f"select='{sel}',scale={'480' if W>H else '270'}:-2,tile=5x3:padding=6",'-frames:v','1',str(S/'bench'/f'{sys.argv[2]}_{lang}.jpg')],timeout_s=100)
