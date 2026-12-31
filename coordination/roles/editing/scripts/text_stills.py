"""text_stills.py <job folder> <out folder> wide|tall [keep.json] : the framed timeline of a finished job (saved draft) and one picture for every drawn text and some subtitles,
with the program of this working copy. Reads the job folder only, no provider, no cost. Pictures: <kind>_<second>.jpg"""
import json,re,sys,tempfile,subprocess
from pathlib import Path
from types import SimpleNamespace as N
import yaml
import vp.adapters.builtins.edit_adapters as E, vp.adapters.builtins.render_adapters as R
from vp.contracts.base import ArtifactRef
from vp.domain.timeline import Timeline
from vp.framing import with_people_in_view
from vp.media.graphics import draw_text_layers
from vp.media.renderer import _fit_filters,_transformed_fit
RUN,OUT,DO=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]; OUT.mkdir(parents=True,exist_ok=True); OBJ=next(RUN.glob('objects/tenant_*'))
AT=[float(x) for x in sys.argv[4:]]
MT={'.mp4':'video/mp4','.jpg':'image/jpeg','.png':'image/png'}
def file(a): return next(OBJ.glob(a+'.*'))
class Ctx:
    tenant_id=OBJ.name; job_id='job'; extra={}
    def __init__(s): s.data={}; s.kind={}; s.store=s
    def add(s,name,data,mt='application/json'):
        s.data[name]=data; s.kind[name]=mt; return ArtifactRef(artifact_id=name,tenant_id=s.tenant_id,object_key=name,sha256=f'{len(s.data):064x}',media_type=mt)
    def write_artifact(s,data,media_type='application/json',**k): return s.add(f'made_{len(s.data)}',data,media_type)
    def read_bytes(s,a): return s.data[a] if a in s.data else file(a).read_bytes()
c=Ctx(); T=[x for x in (json.loads(f.read_text(encoding='utf-8')) for f in sorted(OBJ.glob('*.json'),key=lambda f:f.stat().st_mtime) if b'"video_clips"' in f.read_bytes()) if x.get('width',0)>x.get('height',0)][-1]
STY=yaml.safe_load(open('config/style_profiles/task15_news.yaml',encoding='utf-8'))
T['width'],T['height'],T['aspect_ratio'],T['notes']=1920,1080,'16:9',''
for x in T['caption_clips']: x['animation']='pop_word'
for g in T['graphics_clips']:
    if g.get('spec'): g['spec'].update(place=None,size=1.0,tone=None); g['spec']['text']=g['spec']['text'].replace('*','')
for v in T['video_clips']:
    v['crop_fit']={'mode':'cover'}
if DO=='wide': tl=with_people_in_view(Timeline.model_validate(T),c.read_bytes,lambda m:'.jpg' if 'image' in m else '.mp4')
else:
    ref=c.add('wide',json.dumps(T).encode())
    class Q(N):
        def model_dump(s,**k): return {'x':1}
    r=E.FakeReframing(c).execute(Q(tenant_id=c.tenant_id,job_id='job',timeline_ref=ref,style_profile=STY,target_width=1080,target_height=1920,params={},capability=None,request_id='r'))['artifacts'][0]; tl=Timeline.model_validate_json(c.read_bytes(r.artifact_id))
(OUT/f'{DO}.json').write_text(tl.model_dump_json(indent=1),encoding='utf-8'); print(tl.notes)
for g in tl.graphics_clips: print(DO,g.timeline_start_s,g.timeline_end_s,g.spec.template,g.spec.tone,g.spec.place,g.spec.size)
W,H=tl.width,tl.height
at=AT or sorted({round((g.timeline_start_s+g.timeline_end_s)/2+.4,2) for g in tl.graphics_clips}|{5.2,24.6,64.6})
near=lambda x:any(x.timeline_start_s<=a+.05 and x.timeline_end_s>=a-.05 for a in at)
small=tl.model_copy(update={'caption_clips':tuple(x for x in tl.caption_clips if near(x)),'graphics_clips':tuple(x for x in tl.graphics_clips if near(x))})
with tempfile.TemporaryDirectory(dir=OUT,ignore_cleanup_errors=True) as d:
    layers=draw_text_layers(small,width=W,height=H,fonts=Path('config/fonts'),work=Path(d))
    for a in at:
        v=[x for x in tl.video_clips if x.timeline_start_s<=a<x.timeline_start_s+x.timeline_duration_s][-1]; r=v.crop_fit.rect
        f=[f'crop=iw*{r[2]}:ih*{r[3]}:iw*{r[0]}:ih*{r[1]}'] if r else []
        src=file(v.artifact.artifact_id); still=v.kind=='still'; inp=[] if still else ['-ss',str(v.source_in_s+(a-v.timeline_start_s)*v.speed)]
        args=[*inp,'-i',str(src)]; g=','.join(f+_fit_filters(v.crop_fit.mode,W,H,v.crop_fit.middle))+'[b0]'; n=1
        for l in layers:
            if l.start_s<=a<l.end_s: args+=['-ss',str(a-l.start_s),'-i',str(l.path)]; g+=f';[{n}:v]setpts=PTS-STARTPTS[t{n}];[b{n-1}][t{n}]overlay={l.x}:{l.y}[b{n}]'; n+=1
        subprocess.run(['ffmpeg','-v','error','-y',*args,'-filter_complex',g,'-map',f'[b{n-1}]','-frames:v','1','-q:v','2','-update','1',str(OUT/f'{DO}_{a}.jpg')],check=True)
