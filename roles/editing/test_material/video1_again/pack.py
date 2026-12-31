"""pack.py <folder with wide.json tall.json> [seconds]: ways to pack the same film: time, size and likeness to a near-perfect copy.
Every way runs twice, in turn; the quicker time counts. Start it from the working copy with pc_turn.py --alone. No provider is called."""
import re,subprocess,sys,time,tempfile
from pathlib import Path
import vp.media.renderer as M
from vp.domain.timeline import Timeline
from vp.media.graphics import draw_text_layers
from vp.adapters.builtins.render_adapters import RenderPreset
OUT=Path(sys.argv[1]); S=(sys.argv[2:] or ['12'])[0]; OBJ=Path('E:/content-engine/runs/test-video-1/20261229-012433/objects/tenant_default'); FONTS=Path('config/fonts').resolve()
def x(preset,crf): return ['-r','30','-c:v','libx264','-preset',preset,'-crf',str(crf),'-pix_fmt','yuv420p']
def q(n): return ['-r','30','-c:v','h264_qsv','-preset','slow','-global_quality',str(n),'-look_ahead','1','-pix_fmt','nv12']
WAYS={'pictures only, not packed':['-r','30','-pix_fmt','yuv420p','-f','null'],'today: medium 20':x('medium',20),'fast 20':x('fast',20),'veryfast 19':x('veryfast',19),'chip 21':q(21),'chip 18':q(18)}
def run(a): subprocess.run(['ffmpeg','-v','error','-y',*a],check=True)
def like(a,b):
    e=subprocess.run(['ffmpeg','-hide_banner','-i',str(a),'-i',str(b),'-lavfi','ssim','-f','null','-'],capture_output=True,text=True,encoding='utf-8',errors='replace').stderr
    return float(re.findall(r'All:([\d.]+)',e)[-1])
for which in ('wide','tall'):
    t=Timeline.model_validate_json((OUT/f'{which}.json').read_text(encoding='utf-8')); c=t.caption_clips[0]
    paths={k.artifact.artifact_id:next(OBJ.glob(k.artifact.artifact_id+'.*')) for k in (*t.video_clips,*t.audio_clips)}
    with tempfile.TemporaryDirectory(prefix='vp_pack_',ignore_cleanup_errors=True) as d:
        d=Path(d); z=RenderPreset.for_timeline(t,'master'); M.MOST_CLIPS_AT_ONCE=20; (d/'p').mkdir()
        text=draw_text_layers(t,width=z.width,height=z.height,fonts=FONTS,work=d)
        a=M.build_render_plan(t,paths,d/'p'/'o.mp4',preset='master',font_dir=FONTS,font_asset=c.font_asset_id,font_size_px=c.font_size_px,text_layers=text).args; g=a[a.index('-graph_file')+1]
        head=['-f','lavfi','-graph_file',g,'-i','dummy','-t',S]; run([*head,*x('ultrafast',4),str(d/'ref.mp4')])
        best={}
        for turn in (1,2):
            for n,(w,e) in enumerate(WAYS.items()):
                b=time.perf_counter(); run([*head,*e,'-' if 'null' in e else str(d/f'{n}.mp4')]); best[w]=min(best.get(w,1e9),time.perf_counter()-b)
        for n,w in enumerate(WAYS):
            f=d/f'{n}.mp4'; more=f'{f.stat().st_size*8/float(S)/1e6:5.1f} Mbit/s, likeness {like(f,d/"ref.mp4"):.4f}' if f.exists() else ''
            print(f'{which} {w:28}{best[w]:6.1f} s = {best[w]/float(S):4.2f} s for each second  {more}',flush=True)
