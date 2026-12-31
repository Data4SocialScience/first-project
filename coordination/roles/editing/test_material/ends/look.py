"""look.py <name> <style> [fewest]: Platform's rehearsal film (saved scenes and voice) cut with the program of the current
folder, over my test clips; preview wide and tall into ends/<name>_wide.mp4, _tall.mp4. The same scene has the same clip in every version."""
import json,subprocess,sys,time
from pathlib import Path
from types import SimpleNamespace as N
import yaml
import vp.adapters.builtins.edit_adapters as E, vp.adapters.builtins.render_adapters as R, vp.visual_story as V
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import *
NAME,STYLE=sys.argv[1:3]; S=Path('E:/content-engine/coordination/roles/editing/test_material'); OUT=S/'ends'; RUN=Path('E:/content-engine/runs/rehearsal-video2')
if 'fewest' in sys.argv: V.story_plan=lambda s,p:V._cut_plan(V.fit_ends_to_speech(s,p),p)
STY=yaml.safe_load(open(f'config/style_profiles/{STYLE}.yaml',encoding='utf-8')); UR='bundled/NotoNastaliqUrdu-VF.ttf'
class Ctx:
    tenant_id='t'; job_id='ends'
    def __init__(s): s.data={}; s.kind={}; s.extra={'run_id':'ends'}; s.store=s
    def get_row(s,a): return N(media_type=s.kind[a])
    def add(s,name,data,mt):
        s.data[name]=data; s.kind[name]=mt; return ArtifactRef(artifact_id=name,tenant_id='t',object_key=name,sha256=f'{len(s.data):064x}',media_type=mt)
    def write_artifact(s,data,media_type='application/json',**k): return s.add(f'art_{len(s.data)}',data,media_type)
    def read_bytes(s,a): d=s.data[a]; return d.read_bytes() if isinstance(d,Path) else d
c=Ctx(); words=json.load(open(RUN/'plan/words.json',encoding='utf-8')); words=words if isinstance(words,list) else words.get('word_timings') or words['words']
old=json.load(open(RUN/'plan/edit_plan.json',encoding='utf-8'))['scenes']; T=max(s['timeline_start_s']+s['target_duration_s'] for s in old); scenes=json.load(open(RUN/'plan/shots.json',encoding='utf-8'))['scenes']
wav=OUT/'voice.wav'
if not wav.exists(): subprocess.run(['ffmpeg','-v','error','-y','-i',str(next(RUN.glob('*_master.mp4'))),'-vn','-ac','1','-ar','48000',str(wav)],check=True)
voice=c.add('voice',wav.read_bytes(),'audio/wav'); meta={'voice':dict(duration_s=T)}
CL=[r for r in json.load(open(S/'clips/clips.json',encoding='utf-8')) if r['d']>=7 and r['id'] not in ('166285','8449')]; stock=[]
for i,s in enumerate(scenes):
    r=CL[i%len(CL)]; cid=f"{r['id']}{i:04d}"; ref=c.add('clip_'+cid,S/'clips'/f"{r['id']}.mp4",'video/mp4'); meta[ref.artifact_id]=dict(duration_s=r['d'],width=r['w'],height=r['h'])
    stock.append({**ref.model_dump(mode='json'),'scene_id':s['scene_id'],'query':s['visual_query'],'provider':'pixabay','provider_clip_id':cid,'actual_shot_size':s['shot_size']})
sr=c.add('shots',json.dumps(dict(scenes=scenes)).encode(),'application/json')
r=E.EditPlanner(c).execute(EditPlanningRequest(tenant_id='t',job_id='ends',script_ref=sr,shots_ref=sr,style_profile_hash='h',params=dict(word_timings=words,pacing={k:STY['pacing'][k] for k in ('min_shot_s','max_shot_s','punch_in_max_zoom')},total_duration_s=T,visual_story=True,require_scene_match=True)))
pl=json.loads(c.data[r['artifacts'][0].artifact_id])
print(NAME,[(s['scene_id'][6:],round(s['timeline_start_s'],2),s['recipe'],s.get('emphasis_points')) for s in pl['scenes'] if s['timeline_start_s']<15 or s['timeline_start_s']>T-8],flush=True)
b=E.EditPlanCompiler(c).execute(TimelineBuildingRequest(tenant_id='t',job_id='ends',edit_plan_ref=r['artifacts'][0],style_profile_hash='h',format='long_form',params=dict(assets=dict(stock_clips=stock,narration=voice.model_dump(mode='json')),media_meta=meta,timeline_id='tl',job_id='ends',tenant_id='t',style_transitions=STY['transitions'],transition_duration_s=.5,total_duration_s=T,narration_duration_s=T,width=1920,height=1080,fps=30.0,language='ur',captions_burned=True,word_timings=words,caption_style=STY['captions']['style'],font_size_px=160,font_asset=UR,color_look=STY['color_look'])))
wide=b['artifacts'][0]
A=next(x for x in vars(E).values() if isinstance(x,type) and x.__module__==E.__name__ and '9:16' in (x.__doc__ or ''))
class Q(N):
    def model_dump(s,**k): return {'x':1}
tall=A(c).execute(Q(tenant_id='t',job_id='ends',timeline_ref=wide,style_profile=STY,target_width=1080,target_height=1920,params={},capability=None,request_id='r'))['artifacts'][0]
for n,ref,f in (('wide',wide,'long_form'),('tall',tall,'shorts')):
    q=R.EditQCChecker(c).execute(QCRequest(capability=Capability.EDIT_QC,tenant_id='t',job_id='ends',subject_ref=ref,checks=(),params={}))
    t=time.time(); m=R.FFmpegRenderer(c).execute(RenderRequest(tenant_id='t',job_id='ends',timeline_ref=ref,format=f,preset='proxy'))['artifacts'][0]
    (OUT/f'{NAME}_{n}.mp4').write_bytes(c.data[m.artifact_id]) if not isinstance(c.data[m.artifact_id],Path) else None
    print(n,'edit check',[(x['check'],x['message']) for x in q['checks'] if not x['passed']] or 'pass',[x['message'] for x in q['checks'] if x['check']=='pictures_with_their_words'],f'{time.time()-t:.0f} s',flush=True)
