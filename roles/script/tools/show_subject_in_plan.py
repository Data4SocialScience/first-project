"""Free: the real planner code; the model's answer is played by hand (Claude)."""
import json,sys,pathlib,types
sys.path.insert(0,sys.argv[1]+'/src'); sys.path.insert(0,sys.argv[1])
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ShotPlanningRequest
from vp.providers import ollama
from vp.visual_story import fitted_beat_count
class Ctx:
    tenant_id='t'; job_id='show'; 
    def __init__(s): s.d={}; s.extra={'run_id':'show'}
    def write_artifact(s,data,media_type='application/json',**k):
        a=f'art_{len(s.d)}'; s.d[a]=data
        return ArtifactRef(artifact_id=a,tenant_id='t',object_key=a,sha256='0'*64,media_type=media_type)
    def read_bytes(s,a): return s.d[a]
def plan(script,topic,answer,lang,seconds=60):
    c=Ctx(); put=lambda o:c.write_artifact(json.dumps(o).encode())
    scenes=[{'script_segment_ids':[seg],'visual_source':'stock','main_subject':m,'visual_queries':[m,q],'alternates':[],'exclude_terms':[]} for seg,row in answer.items() for m,q in row]
    calls=[]
    ollama._get_ollama_client=lambda ctx:(None,'x','x')
    def reply(*a,**k): calls.append(a); return json.dumps({'scenes':scenes}),types.SimpleNamespace(provider_request_id='hand')
    ollama._call_ollama_chat=reply
    r=ollama.OllamaCloudShotPlanner(c).execute(ShotPlanningRequest(tenant_id='t',job_id='show',script_ref=put(script),brief_ref=put({'topic':topic,'language':lang,'target_duration_s':seconds,'audience_region':'Pakistan','script_style':'explainer'}),params={'visual_news_guide':'Wide, medium, close.','pacing':{}}))
    assert len(calls)==1
    return [s.model_dump() for s in r['scenes']],calls[0]
R=pathlib.Path('E:/content-engine/runs/test-video-1/20261229-012433')
load=lambda n:json.loads(next(R.rglob(n)).read_text(encoding='utf-8'))
ai=load('art_f6b653ac02af.bin'); old=load('art_25b562c90b69.json')
AI_NEW={
 'seg_1':[('finance office','finance office workers'),('chatbot screen','person using chatbot'),('classroom','classroom students')],
 'seg_2':[('office workers','office workers at desks'),('ai assistant','ai assistant on laptop'),('keyboard','hands on keyboard')],
 'seg_3':[('clinic','clinic staff'),('doctor','doctor at computer'),('medical scan','medical scan computer analysis')],
 'seg_4':[('city office','city office laptops'),('voice assistant','person speaking to smartphone'),('rural woman','rural woman with phone')],
 'seg_5':[('data center','data center server racks'),('face recognition','face recognition on screen'),('job interview','job interview candidate')],
 'seg_6':[('village','village people'),('chatbot','student using chatbot'),('smartphone','smartphone in hand')],
}
AI_SUBJ={'chatbot screen','ai assistant','medical scan','voice assistant','face recognition','chatbot','data center'}
flood={'segments':[{'segment_id':f'seg_{n+1}','text':t} for n,t in enumerate([
 'Why does a city flood after only an hour of heavy rain?',
 'The short answer: the water arrives faster than the ground and the drains can take it.',
 'Open soil soaks up rain. Roads, roofs and car parks do not, so the water runs off at once.',
 'Drains were often built for a smaller city. When waste blocks them, the street itself becomes the channel.',
 'Low districts suffer first, because all the water runs down to them.',
 'Clean drains, parks and open ground give the rain somewhere to go.'])]}
FL_OLD={
 'seg_1':[('city skyline','city skyline aerial'),('commuters','commuters on street'),('umbrella','umbrella in hand')],
 'seg_2':[('street','street traffic'),('engineer','engineer with plan'),('drain','drain on road')],
 'seg_3':[('car park','car park aerial'),('gardener','gardener with soil'),('soil','soil in hand')],
 'seg_4':[('old city','old city street'),('street cleaner','street cleaner with waste'),('waste','waste on street')],
 'seg_5':[('residential area','residential area houses'),('family','family at home'),('front door','front door house')],
 'seg_6':[('park','park trees'),('worker','worker cleaning drain'),('grass','grass lawn')],
}
FL_NEW={
 'seg_1':[('city street','city street rain'),('flooded street','cars in flooded street'),('raindrops','raindrops on road')],
 'seg_2':[('heavy rain','heavy rain on city'),('street flood','street flood water flowing'),('storm drain','storm drain water')],
 'seg_3':[('car park','car park rain'),('rainwater','rainwater running off road'),('soil','soil soaking water')],
 'seg_4':[('old street','old street houses'),('flood water','flood water over drain'),('waste','waste in drain')],
 'seg_5':[('flooded houses','flooded houses street'),('family','family carrying things'),('front door','front door water')],
 'seg_6':[('park','park trees rain'),('worker','worker cleaning drain'),('puddle','puddle on grass')],
}
FL_SUBJ={'flooded street','street flood','heavy rain','storm drain','rainwater','flood water','flooded houses','puddle','raindrops'}
def table(before,after,subj,words):
    out=['| Shot | Words (short) | Before | Now |','|---|---|---|---|']
    mark=lambda s:f'**{s}**' if s in subj else s
    for a,b in zip(before,after): out.append(f"| {b['scene_id'][6:]} | {words(b)} | {mark(a['main_subject'])} | {mark(b['main_subject'])} |")
    n=lambda p:sum(s['main_subject'] in subj for s in p)
    return '\n'.join(out),n(before),n(after),len(after)
a2,call=plan(ai,'the impact of AI on society',AI_NEW,'ur')
f1,_=plan(flood,'why cities flood in heavy rain',FL_OLD,'en'); f2,_=plan(flood,'why cities flood in heavy rain',FL_NEW,'en')
part=lambda s:'part '+', '.join(x[4:] for x in s['script_segment_ids'])
for name,(t,x,y,n) in (('AI',table(old['scenes'],a2,AI_SUBJ,part)),('FLOOD',table(f1,f2,FL_SUBJ,part))): print('##',name,x,y,n); print(t)
