"""where.py <folder with wide.json tall.json> [seconds]: where the time of the full-size film goes, on its first seconds.
Start it from the working copy with pc_turn.py --alone. No provider is called."""
import json,sys,time,tempfile,subprocess
from pathlib import Path
import vp.media.renderer as M
from vp.domain.timeline import Timeline
from vp.media.graphics import draw_text_layers
from vp.media.ffmpeg import run_ffmpeg
from vp.adapters.builtins.render_adapters import RenderPreset
OUT=Path(sys.argv[1]); S=float((sys.argv[2:] or ['8'])[0]); OBJ=Path('E:/content-engine/runs/test-video-1/20261229-012433/objects/tenant_default'); FONTS=Path('config/fonts').resolve()
def lap(name,f,film=S):
    t=time.perf_counter(); r=f(); t=time.perf_counter()-t; print(f'  {name:52}{t:6.1f} s = {t/film:4.2f} s for each second of film',flush=True); return r
for which in ('wide','tall'):
    t=Timeline.model_validate_json((OUT/f'{which}.json').read_text(encoding='utf-8')); print(which,t.duration_s,'s,',len(t.video_clips),'clips',flush=True)
    paths={c.artifact.artifact_id:next(OBJ.glob(c.artifact.artifact_id+'.*')) for c in (*t.video_clips,*t.audio_clips)}
    with tempfile.TemporaryDirectory(prefix='vp_where_',ignore_cleanup_errors=True) as d:
        d=Path(d); size=RenderPreset.for_timeline(t,'master')
        text=lap('draw all texts and captions (whole film)',lambda:draw_text_layers(t,width=size.width,height=size.height,fonts=FONTS,work=d),t.duration_s)
        def plan(name,layers,parts):
            M.MOST_CLIPS_AT_ONCE=0 if parts else 20; (d/name).mkdir()
            c=t.caption_clips[0]; return M.build_render_plan(t if layers else t.model_copy(update=dict(caption_clips=(),graphics_clips=())),paths,d/name/'o.mp4',preset='master',font_dir=FONTS,font_asset=c.font_asset_id,font_size_px=c.font_size_px,text_layers=layers)
        one=plan('one',text,False); bare=plan('bare',(),False); split=plan('split',text,True)
        def go(p,enc): a=p.args; g=a[a.index('-graph_file')+1]; return run_ffmpeg(['-f','lavfi','-graph_file',g,'-i','dummy','-t',str(S),*enc])
        x264=['-r','30','-c:v','libx264','-preset','medium','-crf','20','-pix_fmt','yuv420p']; null=['-f','null','-']
        lap('as today, whole film in one go',lambda:go(one,[*x264,str(d/'a.mp4')]))
        lap('the same without packing (pictures only)',lambda:go(one,null))
        lap('the same without packing and without text',lambda:go(bare,null))
        lap('packed by the Intel graphics chip',lambda:go(one,['-r','30','-c:v','h264_qsv','-global_quality','21','-pix_fmt','nv12',str(d/'q.mp4')]))
        cut=M.build_render_plan  # noqa
        n=[int(a[a.index('-frames:v')+1])/30 for a in split.part_args]; print('   parts of',[round(x,1) for x in n],'s; two at once')
        lap('first two parts, both at once',lambda:[p.wait() for p in [subprocess.Popen(['ffmpeg','-v','error','-y',*a]) for a in split.part_args[:2]]],sum(n[:2]))
        def decode():
            left=S
            for c in t.video_clips:
                L=min(left,c.source_out_s-c.source_in_s); left-=L
                if L<=0: break
                run_ffmpeg(['-ss',str(c.source_in_s),'-t',str(L),'-i',str(paths[c.artifact.artifact_id]),'-an','-f','null','-'])
        lap('only reading the clips',decode)
