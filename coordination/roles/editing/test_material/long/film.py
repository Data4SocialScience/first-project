"""film.py <scratch> <seconds> <stage>...  stages: plan proxy master portrait_proxy portrait_master  (outputs in long/<seconds>/)"""
import ctypes,json,subprocess,sys,threading,time
from ctypes import wintypes as w
from pathlib import Path
from types import SimpleNamespace as N
S=Path(sys.argv[1]); T=float(sys.argv[2]); STAGES=sys.argv[3:]; OUT=S/'long'/str(int(T)); OUT.mkdir(parents=True,exist_ok=True)
# --- watch my own ffmpeg/browser processes; stop them if the PC runs out of memory
class PMC(ctypes.Structure): _fields_=[('cb',w.DWORD),('f',w.DWORD)]+[(n,ctypes.c_size_t) for n in ('peak_ws','ws','a','b','c','d','pagefile','peak_pagefile')]
class MS(ctypes.Structure): _fields_=[('l',w.DWORD),('load',w.DWORD)]+[(n,ctypes.c_ulonglong) for n in ('tp','ap','tpf','apf','tv','av','ae')]
K=ctypes.windll.kernel32; LIVE=[]; PEAK={'ws':0,'commit':0,'free':1e9}; O=subprocess.Popen
class P(O):
    def __init__(s,*a,**k): super().__init__(*a,**k); LIVE.append(s)
subprocess.Popen=P
def watch():
    while True:
        m=MS(); m.l=ctypes.sizeof(m); K.GlobalMemoryStatusEx(ctypes.byref(m)); free=m.ap/2**30; PEAK['free']=min(PEAK['free'],free)
        for p in list(LIVE):
            if p.poll() is not None: LIVE.remove(p); continue
            c=PMC(); c.cb=ctypes.sizeof(c); K.K32GetProcessMemoryInfo(w.HANDLE(int(p._handle)),ctypes.byref(c),c.cb)
            PEAK['ws']=max(PEAK['ws'],c.peak_ws/2**30); PEAK['commit']=max(PEAK['commit'],c.peak_pagefile/2**30)
            if free<1.2: print('STOPPED BY MY MEMORY GUARD',PEAK,flush=True); p.kill()
        time.sleep(1)
threading.Thread(target=watch,daemon=True).start()
import yaml
import vp.adapters.builtins.edit_adapters as E, vp.adapters.builtins.render_adapters as R
from vp.contracts.base import ArtifactRef,Capability
from vp.contracts.capabilities import *
from vp.media.ffmpeg import run_ffmpeg
UR='bundled/NotoNastaliqUrdu-VF.ttf'; STY=yaml.safe_load(open('config/style_profiles/task15_news.yaml',encoding='utf-8'))
class Ctx:
    tenant_id='t'; job_id='long'
    def __init__(s): s.data={}; s.kind={}; s.extra={'run_id':'long'}; s.store=s
    def get_row(s,a): return N(media_type=s.kind[a])
    def add(s,name,data,mt):
        s.data[name]=data; s.kind[name]=mt; return ArtifactRef(artifact_id=name,tenant_id='t',object_key=name,sha256=f'{len(s.data):064x}',media_type=mt)
    def write_artifact(s,data,media_type='application/json',**k): return s.add(f'art_{len(s.data)}',data,media_type)
    def read_bytes(s,a): d=s.data[a]; return d.read_bytes() if isinstance(d,Path) else d
c=Ctx(); CL=[r for r in json.load(open(S/'clips/clips.json',encoding='utf-8')) if r['d']>=7 and r['id'] not in ('166285','8449')]
SRC={r['id']:S/'clips'/f"{r['id']}.mp4" for r in CL}
def load(job): return json.load(open(S/f'arch/cp/{job}.json',encoding='utf-8'))['word_timings']
VO=[(load('job_8414348dd4c7'),'art_0b73ccf89d0a',83.2),(load('job_ac61b1a9ff8d'),'art_b75d24b43ab3',80.3)]
words=[]; parts=[]; t=0.0; k=0
while t<T:
    W,f,d=VO[k%2]; k+=1; parts.append((f,min(d,T-t)))
    words+=[{**x,'start_s':round(x['start_s']+t,3),'end_s':round(x['end_s']+t,3)} for x in W if x['end_s']<min(d,T-t)-.2]
    t+=d
wav=OUT/'voice.wav'
if not wav.exists():
    a=[]; g=''
    for i,(f,d) in enumerate(parts): a+=['-t',f'{d:.3f}','-i',str(S/'clips'/(f+'.wav'))]; g+=f'[{i}:a]apad=whole_dur={d:.3f}[a{i}];'
    run_ffmpeg([*a,'-filter_complex',g+''.join(f'[a{i}]' for i in range(len(parts)))+f'concat=n={len(parts)}:v=0:a=1','-ar','48000',str(wav)],timeout_s=300)
voice=c.add('voice',wav.read_bytes(),'audio/wav'); meta={'voice':dict(duration_s=T)}
sents=[[]]
for x in words:
    sents[-1].append(x)
    if x['word'][-1] in '۔؟' or (x['word'][-1]=='،' and x['end_s']-sents[-1][0]['start_s']>6): sents.append([])
sents=[s for s in sents if s]; scenes=[]; stock=[]
def shots(n): return {1:['wide'],2:['wide','close'],3:['wide','medium','close']}[n]
for b,s in enumerate(sents):
    end=sents[b+1][0]['start_s'] if b+1<len(sents) else T; L=end-s[0]['start_s']
    for size in shots(min(3,max(1,round(L/4)))):
        n=f'scene_{len(scenes)+1}'; r=CL[len(scenes)%len(CL)]; cid=f"{r['id']}{len(scenes):04d}"
        ref=c.add('clip_'+cid,SRC[r['id']],'video/mp4'); meta[ref.artifact_id]=dict(duration_s=r['d'],width=r['w'],height=r['h'])
        stock.append({**ref.model_dump(mode='json'),'scene_id':n,'query':n,'provider':'pixabay','provider_clip_id':cid,'actual_shot_size':size})
        scenes.append(dict(scene_id=n,script_segment_ids=[f'seg{b}'],visual_source='stock',visual_query=n,main_subject=n,context='x',shot_size=size,beat_id=f'beat_{b+1}',section_id=f's{b//5+1}',sentence=' '.join(x['word'] for x in s)))
print(len(words),'words',len(sents),'sentences',len(scenes),'shots',flush=True)
def lap(name,f):
    PEAK.update(ws=0,commit=0,free=1e9); t0=time.time()
    try: return f()
    finally: print(f"{name}: {time.time()-t0:.0f} s, one program at most {PEAK['ws']:.1f} GB in memory ({PEAK['commit']:.1f} GB asked), least free on the PC {PEAK['free']:.1f} GB",flush=True)
def plan():
    sr=c.add('shots',json.dumps(dict(scenes=scenes)).encode(),'application/json')
    pc={k:STY['pacing'][k] for k in ('min_shot_s','max_shot_s','punch_in_max_zoom')}
    r=E.EditPlanner(c).execute(EditPlanningRequest(tenant_id='t',job_id='long',script_ref=sr,shots_ref=sr,style_profile_hash='h',params=dict(word_timings=words,pacing=pc,total_duration_s=T,visual_story=True,require_scene_match=True)))
    pl=json.loads(c.data[r['artifacts'][0].artifact_id]); at=0
    def put(when,g):
        s=[s for s in pl['scenes'] if s['timeline_start_s']<=when+1e-6][-1]
        if not s.get('graphics'): s['graphics']=[{**g,'at_s':round(when-s['timeline_start_s'],3)}]
    put(0,dict(template='hook_slam',text='جنگ، جیب پر بھاری؟',accent=['جیب'],hold_s=2.6))
    for i,when in enumerate(range(45,int(T)-20,50)):
        put(when,[dict(template='chapter',text='اب آگے کیا ہوگا؟',hold_s=2.6),dict(template='number',value='117.45',text='ڈالر فی بیرل',hold_s=3.0),dict(template='list',text='حملوں کے نشانے',items=['شائبہ آئل فیلڈ','کنگ فہد ایئرپورٹ'],item_times_s=[.1,1.3],hold_s=3.8)][i%3])
    pr=c.add('plan',json.dumps(pl).encode(),'application/json')
    b=E.EditPlanCompiler(c).execute(TimelineBuildingRequest(tenant_id='t',job_id='long',edit_plan_ref=pr,style_profile_hash='h',format='long_form',params=dict(assets=dict(stock_clips=stock,narration=voice.model_dump(mode='json')),media_meta=meta,timeline_id='tl',job_id='long',tenant_id='t',style_transitions=STY['transitions'],transition_duration_s=.5,total_duration_s=T,narration_duration_s=T,width=1920,height=1080,fps=30.0,language='ur',captions_burned=True,word_timings=words,caption_style=STY['captions']['style'],font_size_px=160,font_asset=UR,color_look=STY['color_look'])))
    tl=json.loads(c.data[b['artifacts'][0].artifact_id]); (OUT/'timeline.json').write_text(json.dumps(tl,ensure_ascii=False),encoding='utf-8')
    print('timeline',len(tl['video_clips']),'clips',len(tl['transitions']),'transitions',len(tl.get('graphics_clips',[])),'texts',len(tl['caption_clips']),'captions',flush=True)
    q=R.EditQCChecker(c).execute(QCRequest(capability=Capability.EDIT_QC,tenant_id='t',job_id='long',subject_ref=c.add('tl',json.dumps(tl).encode(),'application/json'),checks=(),params={}))
    print('edit check',[x for x in q['checks'] if not x['passed']] or 'pass',flush=True)
def timeline(name): return c.add(name,(OUT/f'{name}.json').read_bytes(),'application/json')
def portrait():
    A=next(x for x in vars(E).values() if isinstance(x,type) and x.__module__==E.__name__ and '9:16' in (x.__doc__ or ''))
    class Q(N):
        def model_dump(s,**k): return {'x':1}
    r=A(c).execute(Q(tenant_id='t',job_id='long',timeline_ref=timeline('timeline'),style_profile=STY,target_width=1080,target_height=1920,params={},capability=None,request_id='r'))
    (OUT/'portrait.json').write_bytes(c.data[r['artifacts'][0].artifact_id])
def film(tlname,preset):
    ref=timeline(tlname); fmt='shorts' if tlname=='portrait' else 'long_form'; out=OUT/f'{tlname}_{preset}.mp4'
    r=lap(f'render {tlname} {preset}',lambda:R.FFmpegRenderer(c).execute(RenderRequest(tenant_id='t',job_id='long',timeline_ref=ref,format=fmt,preset=preset)))
    m=r['artifacts'][0]; out.write_bytes(c.data[m.artifact_id]); check(tlname,preset,m,ref)
def check(tlname,preset,m,ref):
    wh=(1080,1920) if tlname=='portrait' else (1920,1080); wh=wh if preset=='master' else (wh[0]//2,wh[1]//2)
    q=lap(f'check {tlname} {preset}',lambda:R.FFMpegTechnicalQC(c).execute(QCRequest(capability=Capability.TECHNICAL_QC,tenant_id='t',job_id='long',subject_ref=m,timeline_ref=ref,checks=(f'width:{wh[0]}',f'height:{wh[1]}',f'min_duration:{T-1}',f'max_duration:{T+1}','has_audio:true','stream_duration_match','loudness_lufs:-14.0','true_peak_dbtp:-1.0'),params={})))
    print(q['overall'].upper(),len(c.data[m.artifact_id])//2**20,'MB'); [print('  ','ok ' if x['passed'] else 'BAD',x['check'],x['message'][:200],flush=True) for x in q['checks']]
for st in STAGES:
    if st=='plan': lap('plan',plan)
    elif st=='portrait': lap('portrait timeline',portrait)
    elif st.startswith('check_'): _,a,b=st.split('_'); check(a,b,c.add('m',(OUT/f'{a}_{b}.mp4').read_bytes(),'video/mp4'),timeline(a))
    else: film(*st.split('_'))
