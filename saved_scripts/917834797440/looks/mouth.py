import sys
from pathlib import Path
from vp.domain.timeline import *
from vp.contracts.base import ArtifactRef
from vp.media.captions import build_ass,caption_typeface
from vp.media.graphics import draw_text_layers
from vp.media.ffmpeg import run_ffmpeg
S=Path(sys.argv[1])/'looks'; F=Path('config/fonts'); ref=ArtifactRef(artifact_id='v',tenant_id='t',object_key='v',sha256='0'*64,media_type='video/mp4')
person="color=0x8fa6b8:s=1080x1920:r=30:d=1,format=rgba,geq=r='if(lt(hypot((X-540)/250,(Y-760)/330),1),224,if(gt(Y,1150)*lt(abs(X-540),420),50,143))':g='if(lt(hypot((X-540)/250,(Y-760)/330),1),180,if(gt(Y,1150)*lt(abs(X-540),420),60,166))':b='if(lt(hypot((X-540)/250,(Y-760)/330),1),150,if(gt(Y,1150)*lt(abs(X-540),420),90,184))':a=255,drawbox=x=460:y=900:w=160:h=34:color=red:t=fill"
out=[]
for i,(look,txt,lang) in enumerate((('word_highlight','How artificial intelligence changes our daily work','en'),('pop_word','مصنوعی ذہانت ہمارے معاشرے کو کیسے بدل رہی ہے','ur'))):
    W=txt.split(); face,px=caption_typeface(lang,'bundled/NotoNastaliqUrdu-VF.ttf',96)
    c=CaptionClip(clip_id='c',track_id='C1',language=lang,direction='rtl' if lang=='ur' else 'ltr',text=txt,words=tuple(CaptionWord(word=w,start_s=.1*k,end_s=.1*k+.1) for k,w in enumerate(W)),animation=look,position='center',font_asset_id=face,font_size_px=px,timeline_start_s=0,timeline_end_s=1)
    tl=Timeline(timeline_id='x',job_id='j',tenant_id='t',width=1080,height=1920,aspect_ratio='9:16',fps=30,duration_s=1,tracks=(Track(track_id='V1',kind='video'),Track(track_id='C1',kind='caption')),video_clips=(VideoClip(clip_id='v',track_id='V1',artifact=ref,source_in_s=0,source_out_s=1,timeline_start_s=0,visual_intent={'narration_aligned':True}),),audio_clips=(),caption_clips=(c,))
    o=S/f'm{i}.png'
    if look=='word_highlight':
        (S/'m.ass').write_text(build_ass(tl,F,face,px),encoding='utf-8'); from vp.media.renderer import ass_escape_path
        run_ffmpeg(['-f','lavfi','-i',person,'-vf',f"subtitles=filename='{ass_escape_path(S/'m.ass')}':fontsdir='{ass_escape_path(F.resolve())}',scale=360:-1",'-ss','0.4','-frames:v','1',str(o)])
    else:
        d=S/'mw'; d.mkdir(exist_ok=True); L=draw_text_layers(tl,width=1080,height=1920,fonts=F,work=d)[0]
        run_ffmpeg(['-f','lavfi','-i',person,'-i',str(L.path),'-filter_complex',f'[0][1]overlay={L.x}:{L.y},scale=360:-1','-ss','0.4','-frames:v','1',str(o)])
    out+=['-i',str(o)]
run_ffmpeg([*out,'-filter_complex','hstack=2','-frames:v','1',str(S/'mouth.jpg')])
