import sys,time,re,hashlib,subprocess
from pathlib import Path
sys.argv=[sys.argv[0],sys.argv[1],'pop_word','42']; sys.path.insert(0,sys.argv[1]+'/fast')
from prof import *
kept={}
orig=G._run_browser
def grab(command,sheet):
    if not kept:
        kept['c']=command; kept['s']=sheet; kept['html']=Path(__import__('urllib.request',fromlist=['x']).url2pathname(command[-1][8:])).read_text(encoding='utf-8')
    raise SystemExit
G._run_browser=grab
work=S/'fast'/'b'; shutil.rmtree(work,ignore_errors=True); work.mkdir()
try: G.draw_text_layers(timeline(),width=w,height=h,fonts=Path('config/fonts'),work=work)
except SystemExit: pass
html=kept['html']; print('page',len(html)//1000,'kB')
V={'as is':html,'contain':html.replace('.cell{position:absolute;overflow:hidden}','.cell{position:absolute;overflow:hidden;contain:strict}'),
   'no fit':re.sub(r'then\(\(\)=>\{.*\}\)</script>','then(()=>{})</script>',html,flags=re.S),
   'empty':re.sub(r'(<div class="cell"[^>]*>).*?(?=<div class="cell"|<script>)',r'\1</div>',html,flags=re.S)}
for r in range(2):
    for n,t in V.items():
        d=S/'fast'/'pages'; d.mkdir(exist_ok=True); f=d/(n.replace(' ','_')+'.html'); f.write_text(t,encoding='utf-8'); out=d/(n.replace(' ','_')+'.png'); out.unlink(missing_ok=True)
        c=[x for x in kept['c'][:-2] if not x.startswith('--screenshot')]+[f'--screenshot={out}',f'--user-data-dir={d/("p"+n[:2]+str(r))}',f.as_uri()]
        a=time.time(); ok=orig(c,out); print(r,n,ok,f'{time.time()-a:.1f}s',out.stat().st_size//1000,'kB',flush=True)
raw=lambda n: hashlib.md5(subprocess.run(['ffmpeg','-v','error','-i',str(S/'fast/pages'/n),'-f','rawvideo','-pix_fmt','rgba','-'],capture_output=True).stdout).hexdigest()
print('contain same pixels:',raw('as_is.png')==raw('contain.png'))
