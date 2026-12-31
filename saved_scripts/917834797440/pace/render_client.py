"""blind.py <scratch> <old|new> [pair...]  -> <scratch>/blind/<pair>_<version>.mp4 (+ .json timeline)"""
import json,sys,time
from pathlib import Path
from types import SimpleNamespace
S=Path(sys.argv[1]); V=sys.argv[2]; ONLY=[a for a in sys.argv[4:] if a[0]!='-']
from vp.adapters.builtins.edit_adapters import *
import vp.adapters.builtins.edit_adapters as E, vp.adapters.builtins.render_adapters as R
from vp.contracts.base import ArtifactRef,Capability
from vp.contracts.capabilities import *
from vp.media.ffmpeg import run_ffmpeg
import vp; print(vp.__file__,flush=True)
import yaml; ST=sys.argv[3]; PC=yaml.safe_load(open(f'config/style_profiles/{ST}.yaml',encoding='utf-8'))['pacing']; OUT=S/'pace'/'client'; AT={'p1':12.0,'p2':0.0}; OUT.mkdir(exist_ok=True)
UR='bundled/NotoNastaliqUrdu-VF.ttf'
T8=json.load(open(S/'arch/cp/job_8414348dd4c7.json',encoding='utf-8'))['word_timings']
TA=json.load(open(S/'arch/cp/job_ac61b1a9ff8d.json',encoding='utf-8'))['word_timings']
IDS=[r['id'] for r in json.load(open(S/'clips/clips.json'))]; META={r['id']:r for r in json.load(open(S/'clips/clips.json'))}
PAIRS={
 'p1':dict(words=T8,wav='art_0b73ccf89d0a',a=0.0,b=33.62,fmt='long_form',cap='box_word',beats=[
   [(29,'wide',0),(39,'medium',4.04),(1,'close',8.6)],[(9,'wide',12.907),(5,'close',12.907)],
   [(48,'wide',17.227),(46,'medium',17.227),(41,'close',17.227)],[(27,'wide',25.06),(24,'close',25.06)]],
   text=[(0.0,dict(template='hook_pop',text='جنگ، جیب پر بھاری؟',accent=['جیب'],hold_s=2.6)),('سترہ',dict(template='number',value='117.45',text='ڈالر فی بیرل',hold_s=3.0))]),
 'p2':dict(words=TA,wav='art_b75d24b43ab3',a=33.255,b=65.25,fmt='long_form',cap='calm_plate',beats=[
   [(36,'wide',33.27),(45,'medium',33.27),(41,'close',33.27)],[(26,'wide',38.992),(21,'close',40.453)],
   [(25,'wide',44.92),(34,'close',47.74)],[(47,'wide',52.427),(33,'medium',52.427),(28,'close',52.427)]],
   text=[(0.0,dict(template='hook_band',text='تیل کی سپلائی خطرے میں',accent=['خطرے'],hold_s=2.6)),('شائبہ',dict(template='list',text='حملوں کے نشانے',items=['شائبہ آئل فیلڈ','کنگ فہد ایئرپورٹ'],item_times_s=[0.1,1.3],hold_s=3.8))]),
 'p3':dict(words=T8,wav='art_0b73ccf89d0a',a=58.92,b=83.44,fmt='shorts',cap='pop_word',beats=[
   [(37,'wide',58.933),(4,'medium',61.98),(20,'close',64.28)],[(44,'wide',66.752),(12,'close',66.752)],
   [(22,'wide',73.5),(13,'medium',73.5),(7,'close',78.533)]],
   text=[(0.0,dict(template='hook_slam',text='مہنگائی کیوں بڑھ رہی ہے؟',accent=['مہنگائی'],hold_s=2.6)),('مستقبل',dict(template='chapter',text='اب آگے کیا ہوگا؟',hold_s=2.6))]),
}
class Req(SimpleNamespace):
    def model_dump(s,**k): return {'x':1}
class Ctx:
    tenant_id='t'; job_id='blind'
    def __init__(s): s.data={}; s.kind={}; s.extra={'run_id':'blind'}; s.store=s
    def get_row(s,a): return SimpleNamespace(media_type=s.kind[a])
    def write_artifact(s,data,media_type='application/json',**k):
        a=f'art_{len(s.data)}'; s.data[a]=data; s.kind[a]=media_type
        return ArtifactRef(artifact_id=a,tenant_id='t',object_key=a,sha256=f'{len(s.data):064x}',media_type=media_type)
    def read_bytes(s,a): return s.data[a]
def sentence(words,at):
    i=min(range(len(words)),key=lambda k:abs(words[k]['start_s']-at)); r=[]
    for w in words[i:]:
        r.append(w['word'])
        if w['word'][-1] in '۔؟،': break
    return ' '.join(r)
for name,P in PAIRS.items():
    if ONLY and name not in ONLY: continue
    t0=time.time(); c=Ctx(); total=round(P['b']-P['a'],3)
    words=[{**w,'start_s':round(w['start_s']-P['a'],3),'end_s':round(w['end_s']-P['a'],3)} for w in P['words'] if P['a']<=w['start_s']<P['b']]
    wav=OUT/f'{name}.wav'; run_ffmpeg(['-ss',str(P['a']),'-t',str(total),'-i',str(S/'clips'/(P['wav']+'.wav')),str(wav)],timeout_s=60)
    voice=c.write_artifact(wav.read_bytes(),'audio/wav'); scenes=[]; stock=[]; meta={voice.artifact_id:dict(duration_s=total)}
    for b,beat in enumerate(P['beats']):
        for clip,size,at in beat:
            n=f'scene_{len(scenes)+1}'; k=IDS[clip]; r=c.write_artifact((S/'clips'/f'{k}.mp4').read_bytes(),'video/mp4')
            meta[r.artifact_id]=dict(duration_s=META[k]['d'],width=META[k]['w'],height=META[k]['h'])
            stock.append({**r.model_dump(mode='json'),'scene_id':n,'query':n,'provider':'pixabay','provider_clip_id':k,'actual_shot_size':size})
            scenes.append(dict(scene_id=n,script_segment_ids=[f'seg{b}'],visual_source='stock',visual_query=n,main_subject=n,context='x',shot_size=size,beat_id=f'beat_{b+1}',section_id='s1' if b<2 else 's2',sentence=sentence(P['words'],at)))
    cr=c.write_artifact((S/'clips'/'141045.mp4').read_bytes(),'video/mp4'); meta[cr.artifact_id]=dict(duration_s=59.9,has_audio=False,kind='video')
    INS=[dict(insert_id='client',anchor=dict(kind='timecode',t_s=AT[name],narration_frozen=True),media=cr.model_dump(mode='json'),treatment=dict(trim_in_s=5.0,trim_out_s=15.0,audio='mute'))]
    params=dict(owner_inserts=INS,insert_meta={cr.artifact_id:meta[cr.artifact_id]},word_timings=words,pacing=PC,total_duration_s=total,visual_story=True,require_scene_match=True)
    shots=c.write_artifact(json.dumps(dict(scenes=scenes)).encode())
    plan=E.EditPlanner(c).execute(EditPlanningRequest(tenant_id='t',job_id='blind',script_ref=shots,shots_ref=shots,style_profile_hash='h',params=params))
    pl=json.loads(c.data[plan['artifacts'][0].artifact_id])
    if V=='new':
        for at,g in P['text']:
            if isinstance(at,str): at=next(w['start_s'] for w in words if w['word'].startswith(at))-(.0 if g['template']!='number' else 1.6)
            sc=[s for s in pl['scenes'] if s['timeline_start_s']<=at+1e-6][-1]; sc['graphics']=[*sc.get('graphics',[]),{**g,'at_s':round(at-sc['timeline_start_s'],3)}]
    pref=c.write_artifact(json.dumps(pl).encode())
    built=E.EditPlanCompiler(c).execute(TimelineBuildingRequest(tenant_id='t',job_id='blind',edit_plan_ref=pref,style_profile_hash='h',format='long_form',params=dict(assets=dict(stock_clips=stock,narration=voice.model_dump(mode='json')),media_meta=meta,timeline_id='tl',job_id='blind',tenant_id='t',total_duration_s=total,narration_duration_s=total,width=1920,height=1080,language='ur',captions_burned=True,word_timings=words,font_size_px=160,font_asset=UR,color_look='task15_mild',**(dict(caption_style=P['cap']) if V=='new' else {}))))
    ref=built['artifacts'][0]
    if P['fmt']=='shorts':
        cap=dict(style=P['cap'] if V=='new' else 'word_highlight',font=UR,font_size_px=220,position='center',safe_area_margin_pct=.08)
        A=next(x for x in vars(E).values() if isinstance(x,type) and getattr(x,'__module__','')==E.__name__ and '9:16' in (x.__doc__ or ''))
        ref=A(c).execute(Req(tenant_id='t',job_id='blind',timeline_ref=ref,style_profile=dict(shorts_captions=cap),target_width=1080,target_height=1920,params={},capability=Capability.FORMAT_ADAPTATION if hasattr(Capability,'FORMAT_ADAPTATION') else None,request_id='r'))['artifacts'][0]
    tl=json.loads(c.data[ref.artifact_id]); (OUT/f'{name}_{V}.json').write_text(json.dumps(tl,ensure_ascii=False,indent=1),encoding='utf-8')
    for s in pl['scenes']: print(' ',s['timeline_start_s'],s['target_duration_s'],s.get('recipe'),s.get('emphasis_points'))
    if '--plan' in sys.argv: continue
    r=R.FFmpegRenderer(c).execute(RenderRequest(tenant_id='t',job_id='blind',timeline_ref=ref,format=P['fmt'],preset='proxy'))
    m=r['artifacts'][0]; (OUT/f'{name}_{V}.mp4').write_bytes(c.data[m.artifact_id]); print(name,V,'done',round(time.time()-t0),flush=True)
