import sys,time
S=sys.argv[1]; sys.argv=['x',S,'pop_word','30']; sys.path.insert(0,S+'/fast'); from prof import *
from vp.media.renderer import build_render_plan,execute_plan
from vp.contracts.base import ArtifactRef
ref=ArtifactRef(artifact_id='v',tenant_id='t',object_key='v',sha256='0'*64,media_type='video/mp4')
base=timeline(); vc=(VideoClip(clip_id='v',track_id='V1',artifact=ref,source_in_s=0,source_out_s=30,timeline_start_s=0),); ac=(AudioClip(clip_id='a',track_id='A1',artifact=ref,source_in_s=0,source_out_s=30,timeline_start_s=0),)
tl=base.model_copy(update=dict(tracks=(Track(track_id='V1',kind='video'),Track(track_id='A1',kind='audio'),*base.tracks),video_clips=vc,audio_clips=ac)); d=S/'fast/lay'; d.mkdir(exist_ok=True)
L=G.draw_text_layers(tl,width=1080,height=1920,fonts=Path('config/fonts'),work=d); no=tl.model_copy(update=dict(caption_clips=()))
for r in range(2):
    for n,t,l in (('with text',tl,L),('without text',no,())):
        a=time.time(); execute_plan(build_render_plan(t,{'v':S/'blind/p3_old.mp4' if False else S/'blind/p1_new.mp4'},d/'o.mp4',preset='master',font_dir=Path('config/fonts'),text_layers=l),timeout_s=900); print(n,f'{time.time()-a:.0f}s',flush=True)
