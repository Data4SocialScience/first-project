import sys,re
import vp.media.renderer as M
S,sec=sys.argv[1:3]; src=open(S+'/long/film.py',encoding='utf-8').read()
from pathlib import Path
O=Path(S)/'long'/sec
sys.argv=['film.py',S,sec,'plan']; exec(compile(src,'film.py','exec'),{'__name__':'__main__'})
for name,most,per in (('one',9999,24),('parts',20,12)):
    M.MOST_CLIPS_AT_ONCE,M.CLIPS_PER_PART=most,per; b=M.build_render_plan
    def show(*a,**k):
        r=b(*a,**k); print(name,'parts',len(r.part_args),flush=True); return r
    import vp.adapters.builtins.render_adapters as R; R.build_render_plan=show
    sys.argv=['film.py',S,sec,'timeline_proxy']; exec(compile(src,'film.py','exec'),{'__name__':'__main__'})
    (O/'timeline_proxy.mp4').replace(O/f'{name}.mp4'); R.build_render_plan=b
from vp.media.ffmpeg import run_ffmpeg,ffprobe
out=run_ffmpeg(['-loglevel','info','-i',str(O/'one.mp4'),'-i',str(O/'parts.mp4'),'-lavfi','[0:v][1:v]psnr=stats_file=-','-f','null','-'],full_stderr=True)
import subprocess; from vp.media.ffmpeg import ffmpeg_bin
o=subprocess.run([ffmpeg_bin(),'-i',str(O/'one.mp4'),'-i',str(O/'parts.mp4'),'-lavfi','[0:v][1:v]psnr=stats_file=-','-f','null','-'],capture_output=True,text=True,encoding='utf-8',errors='replace')
v=[(float(m[2]),int(m[1])) for m in re.finditer(r'n:(\d+).*?psnr_avg:([\d.]+|inf)',o.stdout)]
print('frames compared',len(v),'worst',sorted(v)[:8]); print(ffprobe(O/'one.mp4')); print(ffprobe(O/'parts.mp4'))
