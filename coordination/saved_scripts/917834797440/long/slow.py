import sys,json,re,subprocess,time,shutil
from pathlib import Path
from vp.domain.timeline import Timeline
import vp.media.renderer as M
from vp.media.graphics import draw_text_layers
from vp.media.ffmpeg import ffmpeg_bin
S=Path(sys.argv[1]); W=S/'long'/'slow'; W.mkdir(exist_ok=True)
tl=Timeline.model_validate(json.load(open(S/'long/150/timeline.json',encoding='utf-8'))); fonts=Path('config/fonts').resolve()
txt=W/'text.json'
if txt.exists(): lay=[M.TextLayer(Path(a),*r) for a,*r in json.load(open(txt))]
else:
    lay=draw_text_layers(tl,width=1920,height=1080,fonts=fonts,work=W); json.dump([[str(l.path),l.x,l.y,l.start_s,l.end_s] for l in lay],open(txt,'w'))
def path(a):
    n=a[5:-4]; return S/'clips'/f'{n}.mp4'
mp={c.artifact.artifact_id:path(c.artifact.artifact_id) for c in tl.video_clips}; mp['voice']=S/'long/150/voice.wav'
pl=M.build_render_plan(tl,mp,W/'o.mp4',preset='master',font_dir=fonts,text_layers=lay)
def run(name,graph,enc,frames=300):
    f=W/'g.txt'; f.write_text(graph,encoding='utf-8'); t=time.time()
    p=subprocess.run([ffmpeg_bin(),'-hide_banner','-loglevel','error','-benchmark','-f','lavfi','-graph_file',str(f),'-i','x','-frames:v',str(frames),*enc,'-y',str(W/'x.mp4')],capture_output=True,text=True)
    b=re.search(r'utime=([\d.]+)s',p.stderr); print(f'{name:34} {frames/(time.time()-t):6.1f} pictures/s  processor {b and b[1]} s',p.stderr[-200:] if p.returncode else '',flush=True)
if __name__=='__main__':
    g=(W/'o.filter_graph1.txt').read_text(encoding='utf-8'); X=['-c:v','libx264','-preset','medium','-crf','20','-pix_fmt','yuv420p']; N=['-f','null']
    print(subprocess.run(['powershell','-c','(Get-CimInstance Win32_Processor).LoadPercentage'],capture_output=True,text=True).stdout.strip(),'% load before')
    run('as it is',g,X); run('no encoding',g,['-c:v','wrapped_avframe','-f','null'])
    run('fast encoding',g,['-c:v','libx264','-preset','veryfast','-crf','20'])
    notext='\n'.join(l for l in g.split('\n') if '[text' not in l or 'overlay' in l); 
    notext=re.sub(r'\[vpad\]\[text\d+\]overlay[^\[]*(\[vt\d+\])',r'[vpad]null\1',notext); notext=re.sub(r'\[(vt\d+)\]\[text\d+\]overlay[^\[]*(\[vt\d+\])',r'[\1]null\2',notext)
    run('no text, no encoding',notext,['-c:v','wrapped_avframe','-f','null'])
    run('no movement, no encoding',re.sub(r'perspective=[^\n]*?eval=frame,','',notext),['-c:v','wrapped_avframe','-f','null'])
    print(sorted(re.findall(r'scale=(\d+:\d+)[^,]*,crop',g))[:14], g.count('perspective'))
