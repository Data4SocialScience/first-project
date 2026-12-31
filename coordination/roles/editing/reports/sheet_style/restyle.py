"""restyle.py <job folder> <out folder> <style> [proxy|master] [wishes, as 2=windows_2,5=windows_3] [keep.json: scene id -> edges]: a finished film once more in another style, from its saved voice,
clips, texts on screen and the wishes of its AI director, with the program of the working copy it is started from.
No provider is called, nothing is paid; the job folder is only read. Not for films with a speaking person."""
import json,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace as N
import yaml
import vp.adapters.builtins.edit_adapters as E, vp.adapters.builtins.render_adapters as R
from vp.contracts.base import ArtifactRef,Capability
from vp.contracts.capabilities import *
from vp.director import direct
from vp.recipes import plan_passes,planned_share
from vp.visual_story import story_plan
RUN,OUT,STYLE=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]; PRE=(sys.argv[4:] or ['master'])[0]; OUT.mkdir(parents=True,exist_ok=True)
OBJ=next(p for p in RUN.glob('**/objects/tenant_*')); STY=yaml.safe_load(open(f'config/style_profiles/{STYLE}.yaml',encoding='utf-8'))
MT={'.mp4':'video/mp4','.jpg':'image/jpeg','.jpeg':'image/jpeg','.png':'image/png','.wav':'audio/wav','.mp3':'audio/mpeg','.json':'application/json','.webp':'image/webp'}
def file(a): return next(OBJ.glob(a+'.*'))
# --- find the parts of the finished film: the newest wide timeline, its edit plan and its words
found=[]
for f in sorted(OBJ.glob('*.json'),key=lambda f:f.stat().st_mtime):
    try: found.append((f.stem,json.loads(f.read_text(encoding='utf-8'))))
    except ValueError: pass
found=[(n,d) for n,d in found if isinstance(d,dict)]
name,OLD=[(n,d) for n,d in found if d.get('video_clips') and d.get('width',0)>d.get('height',0)][-1]
starts=[round(v['timeline_start_s'],2) for v in OLD['video_clips']]
plans=[(n,d) for n,d in found if d.get('scenes') and 'timeline_start_s' in d['scenes'][0]]
pname,PLAN=[(n,d) for n,d in plans if [round(s['timeline_start_s'],2) for s in d['scenes']]==starts][-1]
wname,W=[(n,d) for n,d in found if d.get('word_timings')][-1]; words=W['word_timings']
voice=OLD['audio_clips'][0]['artifact']; T=OLD['duration_s']; JOB=OLD.get('job_id') or 'job'
print('timeline',name,'plan',pname,'words',wname,'length',T,flush=True)
assert not any((s.get('source_policy') or {}).get('primary')=='avatar' for s in PLAN['scenes']),'a film with the person: its lips are bound to its plan'
assert not OLD.get('pinned_inserts'),"a film with a client's own clips"
class Ctx:
    tenant_id=OBJ.name; job_id=JOB; extra={'run_id':'restyle'}
    def __init__(s): s.data={}; s.kind={}; s.store=s
    def get_row(s,a): return N(media_type=s.kind.get(a) or MT[file(a).suffix])
    def add(s,name,data,mt='application/json'):
        s.data[name]=data; s.kind[name]=mt; return ArtifactRef(artifact_id=name,tenant_id=s.tenant_id,object_key=name,sha256=f'{len(s.data):064x}',media_type=mt)
    def write_artifact(s,data,media_type='application/json',**k): return s.add(f'made_{len(s.data)}',data,media_type)
    def read_bytes(s,a): return s.data[a] if a in s.data else file(a).read_bytes()
c=Ctx()
def length(a):
    x=json.loads(subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height:format=duration','-of','json',str(file(a))],capture_output=True,text=True,check=True).stdout)
    return dict(duration_s=float(x['format'].get('duration') or 15.0),width=x['streams'][0]['width'],height=x['streams'][0]['height'])
def ok(name,r):
    bad=[x for x in r['checks'] if not x['passed'] or x.get('warning')]; print(name,r['overall'].upper(),[(x['check'],x['message'][:200]) for x in bad],flush=True); return r
# --- the same pictures, wishes and texts, planned in the other style
texts=[(s['timeline_start_s']+g.get('at_s',0.0),g) for s in PLAN['scenes'] for g in s.get('graphics') or []]
drop=('timeline_start_s','target_duration_s','recipe','window','emphasis_points','punch_in_scale','section_start','wanted_treatment','wanted_pace','graphics')
KEEP=json.loads(Path(sys.argv[6]).read_text()) if len(sys.argv)>6 else {}
scenes=[{**{k:v for k,v in s.items() if k not in drop},'visual_source':'stock',**({'keep':KEEP[s['scene_id']]} if s['scene_id'] in KEEP else {})} for s in PLAN['scenes']]
params=dict(total_duration_s=T,pacing={k:STY['pacing'][k] for k in ('min_shot_s','max_shot_s','punch_in_max_zoom')},word_timings=words,language=OLD.get('language') or 'ur')
wishes=(PLAN.get('direction') or {}); WISH=dict(x.split('=') for x in (sys.argv[5:] or [''])[0].split(',') if x)
for x in wishes.get('choices',[]): x['treatment']=WISH.get(str(x['n']),x['treatment'])
if wishes.get('used'):
    answer=json.dumps({'phrases':[{**x,'list':None} for x in wishes['choices']]},ensure_ascii=False); new,rec=direct(scenes,params,lambda *_:answer); print('director',rec['used'],rec.get('notes'),rec.get('reason'))
else: new=story_plan(scenes,params)
for at,g in texts:  # every text appears at the same second as before
    s=[s for s in new if s['timeline_start_s']<=at+1e-6][-1]; s['graphics']=[*(s.get('graphics') or []),{**g,'at_s':round(at-s['timeline_start_s'],3)}]
print('pictures',len(scenes),'->',len(new),f'own words {planned_share(new,params):.0%}','rhythm',plan_passes(new,params)); print('starts',[(round(s['timeline_start_s'],1),s['recipe']) for s in new][:9])
stock=[]; meta={voice['artifact_id']:dict(duration_s=OLD['audio_clips'][0].get('duration_s') or T)}; meta[voice['artifact_id']]['duration_s']=float(subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','csv=p=0',str(file(voice['artifact_id']))],capture_output=True,text=True,check=True).stdout)
for v in OLD['video_clips']:
    i=v['visual_intent']; a=v['artifact']['artifact_id']; meta[a]={**length(a),**(dict(kind='photo',duration_s=15.0) if v['kind']!='video' else {})}
    stock.append({**v['artifact'],'scene_id':i['scene_id'],'query':i.get('visual_query'),'provider':i.get('provider'),'provider_clip_id':i.get('provider_clip_id'),'actual_shot_size':i.get('actual_shot_size'),'source_in_s':v['source_in_s'],'media_kind':i.get('media_kind'),'keep':KEEP.get(i['scene_id'])})
b=E.EditPlanCompiler(c).execute(TimelineBuildingRequest(tenant_id=c.tenant_id,job_id=JOB,edit_plan_ref=c.add('plan',json.dumps({**PLAN,'scenes':new}).encode()),style_profile_hash='h',format='long_form',params=dict(
    assets=dict(stock_clips=stock,narration=voice),media_meta=meta,timeline_id='tl_restyle',job_id=JOB,tenant_id=c.tenant_id,style_transitions=STY['transitions'],transition_duration_s=.5,total_duration_s=T,narration_duration_s=meta[voice['artifact_id']]['duration_s'],
    width=1920,height=1080,fps=30.0,language=params['language'],captions_burned=True,word_timings=words,caption_style=STY['captions']['style'],font_size_px=STY['captions'].get('font_size_px') or 160,font_asset=STY['captions']['font'],color_look=STY['color_look'])))
wide=b['artifacts'][0]
class Q(N):
    def model_dump(s,**k): return {'x':1}
tall=E.FakeReframing(c).execute(Q(tenant_id=c.tenant_id,job_id=JOB,timeline_ref=wide,style_profile=STY,target_width=1080,target_height=1920,params={},capability=None,request_id='r'))['artifacts'][0]
bad=0
for n,ref,f in (('wide',wide,'long_form'),('tall',tall,'shorts')):
    (OUT/f'{n}.json').write_bytes(c.data[ref.artifact_id]); t0=time.time()
    r=ok(n+' edit check',R.EditQCChecker(c).execute(QCRequest(capability=Capability.EDIT_QC,tenant_id=c.tenant_id,job_id=JOB,subject_ref=ref,checks=(),params=dict(max_shot_s=6.0)))); bad+=any(not x['passed'] for x in r['checks'])
    m=R.FFmpegRenderer(c).execute(RenderRequest(tenant_id=c.tenant_id,job_id=JOB,timeline_ref=ref,format=f,preset=PRE))['artifacts'][0]; (OUT/f'{n}.mp4').write_bytes(c.data[m.artifact_id]); print(n,'made in',round(time.time()-t0),'s',flush=True)
    w,h=(1080,1920) if n=='tall' else (1920,1080); w,h=(w,h) if PRE=='master' else (w//2,h//2)
    r=ok(n+' film check',R.FFMpegTechnicalQC(c).execute(QCRequest(capability=Capability.TECHNICAL_QC,tenant_id=c.tenant_id,job_id=JOB,subject_ref=m,timeline_ref=ref,checks=(f'width:{w}',f'height:{h}',f'min_duration:{T-1}',f'max_duration:{T+1}','has_audio:true','stream_duration_match','loudness_lufs:-14.0','true_peak_dbtp:-1.0'),params={}))); bad+=any(not x['passed'] for x in r['checks'])
sys.exit(1 if bad else 0)
