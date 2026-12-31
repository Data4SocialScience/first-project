"""again.py <out folder> plan|wide|tall|sheet [preset]: test video 1 once more from its saved clips, voice and
picture plan, with the code of the working copy it is started from. No provider is called, nothing is paid."""
import json,sqlite3,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace as N
import yaml
import vp.adapters.builtins.edit_adapters as E, vp.adapters.builtins.render_adapters as R
from vp.contracts.base import ArtifactRef,Capability
from vp.contracts.capabilities import *
from vp.visual_story import story_plan
RUN=Path('E:/content-engine/runs/test-video-1/20261229-012433'); JOB='job_bb62dca1bbe0'
OUT=Path(sys.argv[1]); OUT.mkdir(parents=True,exist_ok=True); DO=sys.argv[2]; PRE=(sys.argv[3:] or ['master'])[0]
OBJ=RUN/'objects/tenant_default'; STY=yaml.safe_load(open('config/style_profiles/task15_news.yaml',encoding='utf-8'))
def file(a): return next(OBJ.glob(a+'.*'))
def saved(a): return json.loads(file(a).read_text(encoding='utf-8'))
MT={'.mp4':'video/mp4','.jpg':'image/jpeg','.png':'image/png','.wav':'audio/wav','.mp3':'audio/mpeg','.json':'application/json','.webp':'image/webp'}
class Ctx:
    tenant_id='tenant_default'; job_id=JOB; extra={'run_id':'again'}
    def __init__(s): s.data={}; s.kind={}; s.store=s
    def get_row(s,a): return N(media_type=s.kind.get(a) or MT[file(a).suffix])
    def add(s,name,data,mt='application/json'):
        s.data[name]=data; s.kind[name]=mt; return ArtifactRef(artifact_id=name,tenant_id=s.tenant_id,object_key=name,sha256=f'{len(s.data):064x}',media_type=mt)
    def write_artifact(s,data,media_type='application/json',**k): return s.add(f'made_{len(s.data)}',data,media_type)
    def read_bytes(s,a): return s.data[a] if a in s.data else file(a).read_bytes()
c=Ctx(); OLD=saved('art_0cec68b23b75'); T=OLD['duration_s']; VOICE=T; words=saved('art_2cddc8779444')['word_timings']
try:
    from vp.media.voice_check import calm_end_s
    T=max(T,calm_end_s(file('art_7d353bc4fbfe').read_bytes()))
except ImportError: print('this code has no calm ending yet')
def length(a):
    x=json.loads(subprocess.run(['ffprobe','-v','error','-select_streams','v:0','-show_entries','stream=width,height:format=duration','-of','json',str(file(a))],capture_output=True,text=True,check=True).stdout)
    return dict(duration_s=float(x['format']['duration']),width=x['streams'][0]['width'],height=x['streams'][0]['height'])
def ok(name,r):
    bad=[x for x in r['checks'] if not x['passed'] or x.get('warning')]; print(name,r['overall'].upper(),[(x['check'],x['message'][:200]) for x in bad],flush=True)
if DO=='plan':
    old=saved('art_b0f3351d247c'); lists=[]
    for s in old['scenes']: lists+=[(s['timeline_start_s']+g['at_s'],g) for g in s.pop('graphics',None) or []]
    drop=('timeline_start_s','target_duration_s','recipe','window','emphasis_points','punch_in_scale','section_start','wanted_treatment','wanted_pace')
    scenes=[{k:v for k,v in s.items() if k not in drop} for s in old['scenes']]
    pacing={k:STY['pacing'][k] for k in ('min_shot_s','max_shot_s','punch_in_max_zoom')}
    old['scenes']=[{**a,**b} for a,b in zip(old['scenes'],story_plan(scenes,dict(total_duration_s=T,pacing=pacing,word_timings=words)),strict=True)]
    for at,g in lists:  # a list stays with the spoken words
        s=[s for s in old['scenes'] if s['timeline_start_s']<=at+1e-6][-1]; s['graphics']=[{**g,'at_s':round(at-s['timeline_start_s'],3)}]
    stock=[]; meta={'art_7d353bc4fbfe':dict(duration_s=VOICE)}
    for v in OLD['video_clips']:
        i=v['visual_intent']; a=v['artifact']['artifact_id']; meta[a]={**length(a),**(dict(kind='photo',duration_s=15.0) if v['kind']!='video' else {})}
        stock.append({**v['artifact'],'scene_id':i['scene_id'],'query':i.get('visual_query'),'provider':i.get('provider'),'provider_clip_id':i.get('provider_clip_id'),'actual_shot_size':i.get('actual_shot_size'),'source_in_s':v['source_in_s'],'media_kind':i.get('media_kind')})
    b=E.EditPlanCompiler(c).execute(TimelineBuildingRequest(tenant_id=c.tenant_id,job_id=JOB,edit_plan_ref=c.add('plan',json.dumps(old).encode()),style_profile_hash='h',format='long_form',params=dict(
        assets=dict(stock_clips=stock,narration=OLD['audio_clips'][0]['artifact']),media_meta=meta,timeline_id='tl_again',job_id=JOB,tenant_id=c.tenant_id,style_transitions=STY['transitions'],transition_duration_s=.5,total_duration_s=T,narration_duration_s=VOICE,
        width=1920,height=1080,fps=30.0,language='ur',captions_burned=True,word_timings=words,caption_style=STY['captions']['style'],font_size_px=160,font_asset=STY['captions']['font'],color_look=STY['color_look'])))
    ref=b['artifacts'][0]; wide=json.loads(c.data[ref.artifact_id]); (OUT/'wide.json').write_text(json.dumps(wide,ensure_ascii=False),encoding='utf-8')
    ok('edit check',R.EditQCChecker(c).execute(QCRequest(capability=Capability.EDIT_QC,tenant_id=c.tenant_id,job_id=JOB,subject_ref=ref,checks=(),params=dict(max_shot_s=6.0))))
    class Q(N):
        def model_dump(s,**k): return {'x':1}
    r=E.FakeReframing(c).execute(Q(tenant_id=c.tenant_id,job_id=JOB,timeline_ref=ref,style_profile=STY,target_width=1080,target_height=1920,params={},capability=None,request_id='r'))
    tall=json.loads(c.data[r['artifacts'][0].artifact_id]); (OUT/'tall.json').write_text(json.dumps(tall,ensure_ascii=False),encoding='utf-8')
    for name,t in (('old',OLD),('new wide',wide),('new tall',tall)):
        print(name,'pictures start at',[v['timeline_start_s'] for v in t['video_clips']][:8]); print('   captions',[x['text'] for x in t['caption_clips']][:7]); print('   texts',[(g['spec']['template'],g['spec'].get('place')) for g in t['graphics_clips']],repr(t['notes']))
    assert [v['artifact']['artifact_id'] for v in wide['video_clips']]==[v['artifact']['artifact_id'] for v in OLD['video_clips']],'other clips than before'
else:
    ref=c.add('tl',(OUT/f'{DO}.json').read_bytes()); t0=time.time(); f='shorts' if DO=='tall' else 'long_form'
    m=R.FFmpegRenderer(c).execute(RenderRequest(tenant_id=c.tenant_id,job_id=JOB,timeline_ref=ref,format=f,preset=PRE))['artifacts'][0]
    (OUT/f'{DO}_{PRE}.mp4').write_bytes(c.data[m.artifact_id]); print(DO,PRE,'made in',round(time.time()-t0),'s',flush=True)
    w,h=(1080,1920) if DO=='tall' else (1920,1080); w,h=(w,h) if PRE=='master' else (w//2,h//2)
    ok('check',R.FFMpegTechnicalQC(c).execute(QCRequest(capability=Capability.TECHNICAL_QC,tenant_id=c.tenant_id,job_id=JOB,subject_ref=m,timeline_ref=ref,checks=(f'width:{w}',f'height:{h}',f'min_duration:{T-1}',f'max_duration:{T+1}','has_audio:true','stream_duration_match','loudness_lufs:-14.0','true_peak_dbtp:-1.0'),params={})))
