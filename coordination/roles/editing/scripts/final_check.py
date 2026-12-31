"""final_check.py <job folder> <out folder> wide|tall: the final film of a stopped job from its saved draft timeline, with the
program of this working copy, and its technical check. Only reads the job folder; no provider, no cost."""
import json,sys,time
from pathlib import Path
from types import SimpleNamespace as N
import yaml
import vp.adapters.builtins.edit_adapters as E, vp.adapters.builtins.render_adapters as R
from vp.contracts.base import ArtifactRef,Capability
from vp.contracts.capabilities import *
RUN,OUT,DO=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]; OUT.mkdir(parents=True,exist_ok=True); OBJ=next(RUN.glob('objects/tenant_*'))
MT={'.mp4':'video/mp4','.jpg':'image/jpeg','.png':'image/png','.wav':'audio/wav','.mp3':'audio/mpeg','.json':'application/json','.webp':'image/webp'}
def file(a): return next(OBJ.glob(a+'.*'))
def kind(f):
    b=f.read_bytes()[:12]; return MT.get(f.suffix) or ('image/png' if b[:4]==b'\x89PNG' else 'image/jpeg' if b[:2]==b'\xff\xd8' else 'video/mp4')
class Ctx:
    tenant_id=OBJ.name; job_id='job'; extra={'run_id':'final'}
    def __init__(s): s.data={}; s.kind={}; s.store=s
    def get_row(s,a): return N(media_type=s.kind.get(a) or kind(file(a)))
    def add(s,name,data,mt='application/json'):
        s.data[name]=data; s.kind[name]=mt; return ArtifactRef(artifact_id=name,tenant_id=s.tenant_id,object_key=name,sha256=f'{len(s.data):064x}',media_type=mt)
    def write_artifact(s,data,media_type='application/json',**k): return s.add(f'made_{len(s.data)}',data,media_type)
    def read_bytes(s,a): return s.data[a] if a in s.data else file(a).read_bytes()
c=Ctx(); T=json.loads(sorted((f for f in OBJ.glob('*.json') if b'"video_clips"' in f.read_bytes()),key=lambda f:f.stat().st_mtime)[-1].read_text(encoding='utf-8'))
STY=yaml.safe_load(open('config/style_profiles/task15_news.yaml',encoding='utf-8')); ref=c.add('wide',json.dumps(T).encode())
class Q(N):
    def model_dump(s,**k): return {'x':1}
if DO=='tall': ref=E.FakeReframing(c).execute(Q(tenant_id=c.tenant_id,job_id='job',timeline_ref=ref,style_profile=STY,target_width=1080,target_height=1920,params={},capability=None,request_id='r'))['artifacts'][0]
(OUT/f'{DO}.json').write_bytes(c.read_bytes(ref.artifact_id)); t0=time.time(); w,h=(1080,1920) if DO=='tall' else (1920,1080); D=T['duration_s']
m=R.FFmpegRenderer(c).execute(RenderRequest(tenant_id=c.tenant_id,job_id='job',timeline_ref=ref,format='shorts' if DO=='tall' else 'long_form',preset='master'))['artifacts'][0]; (OUT/f'{DO}.mp4').write_bytes(c.data[m.artifact_id]); print(DO,'made in',round(time.time()-t0),'s',flush=True)
r=R.FFMpegTechnicalQC(c).execute(QCRequest(capability=Capability.TECHNICAL_QC,tenant_id=c.tenant_id,job_id='job',subject_ref=m,timeline_ref=ref,checks=(f'width:{w}',f'height:{h}',f'min_duration:{D-1}',f'max_duration:{D+1}','has_audio:true','stream_duration_match','loudness_lufs:-14.0','true_peak_dbtp:-1.0'),params={}))
print(DO,r['overall'].upper()); [print('  ',x['passed'],x['check'],(x.get('message') or '')[:160]) for x in r['checks']]
