"""The paid trial of 30 December once more, free: new program, saved searches, no network.

The editor's answer is written by hand (what the new question asks for). Scores of clips that the
real model judged in the trial are its own; the others are judged by hand in `by_hand.json`.
A search that was never made counts, and finds nothing.

REAL=1: the program still asks the editor what it asked in the trial, so the editor's real answers
and the real model's own "shows the subject" are used, and nothing by hand but missing scores.
EYE=1 (with REAL=1): a clip without a real answer for this shot takes the real answer for a shot with the same
words, else my score by eye in `by_eye.json`, else 4 (the usual one). EYE=6 caps my scores at 6: the careful count.
OFF=same switches the rule against two shots of one filming off. TRACE=scene_8 prints all checks of one shot.
ORDER=1 (with the program of the trial, one at a time): every answer of the trial in its true order;
it stops at the first question that does not match, and else writes `true_answers.json`: which
answer belongs to which question. REAL=1 then uses exactly these.
Dark previews are known by the clips in `thumbs.pkl` (the replay itself has no pictures).
"""
import base64, collections, contextlib, io, json, os, re, sys, urllib.parse
from types import SimpleNamespace
sys.stdout.reconfigure(encoding='utf-8')
SRC=os.environ.get('SRC','E:/content-engine/work/visuals-brands'); sys.path.insert(0,SRC+'/src')
os.environ['VP_PICTURE_DIRECTION']='on'; os.environ['VP_NETWORK_POLICY']='deny'
HERE=os.path.dirname(os.path.abspath(__file__)); P=HERE+'/../subject_proof/'
load=lambda p,d=None: json.load(open(p,encoding='utf-8')) if os.path.exists(p) else d
from vp.providers import pixabay,openverse,coverr
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
saved={}
for f in ('run_searches.json','web.json'):
    for k,v in load(P+f).items():
        kind,page,_,q=k.split('|'); saved.setdefault((kind,page,q),v)
R='E:/content-engine/runs/picture-trial-20261230/provider_calls/'
CACHE=os.environ.get('CACHE','')  # reading the saved searches takes most of the time: keep them in this file
if CACHE and os.path.exists(CACHE):
    import pickle; saved=pickle.load(open(CACHE,'rb'))
for f in sorted(os.listdir(R)) if not (CACHE and os.path.exists(CACHE)) else ():
    t=open(R+f,encoding='utf-8').read()
    if '"url": "https://pixabay.com/api' not in t: continue
    d=json.loads(t); q=urllib.parse.parse_qs(urllib.parse.urlsplit(d['url']).query)
    try: b=json.loads(base64.b64decode(d['body_b64']))
    except Exception: continue
    if 'hits' in b: saved[('videos' if '/videos/' in d['url'] else 'photos',q.get('page',['1'])[0],q['q'][0])]=b['hits']
if CACHE and not os.path.exists(CACHE):
    import pickle; pickle.dump(saved,open(CACHE,'wb'))
real=collections.defaultdict(dict)
for a in load(HERE+'/trial_data.json')['answers'][:]:
    an=a['answer']
    if isinstance(an,dict) and 'world' not in an:
        for sh in an.get('shots',[]):
            for r in sh.get('reviews',[]) if isinstance(sh,dict) else []: real[sh['id']][r['id']]=r
hand=load(HERE+'/by_hand.json',{}); sees=hand.get('sees',{}); known=hand.get('scores',{}); todo=collections.defaultdict(list)
drawn=set(hand.get('drawn',[])); names=set(hand.get('names',[])); editor=load(HERE+'/editor.json')
REAL=os.environ.get('REAL')=='1'
worlds=[a['answer'] for a in load(HERE+'/trial_data.json')['answers'] if isinstance(a['answer'],dict) and 'world' in a['answer']]
if REAL: editor=worlds[0]
anywhere={}
for rows in real.values():
    for c,r in rows.items(): anywhere.setdefault(c,r)
scenes=load(P+'ai_scenes.json'); searched=[]; missing=[]; calls=[]; prompts=[]
EYE=int(os.environ.get('EYE','0')); eye=load(HERE+'/by_eye.json',{}); words={s['scene_id']:s['sentence'] for s in scenes}; how=collections.Counter()
def by_eye(shot,clip):
    same=[real[s][clip] for s in real if s!=shot and words.get(s)==words.get(shot) and clip in real[s]]
    if same: how['same words']+=1; return dict(max(same,key=lambda r:r['score']))
    if clip in eye.get(shot,{}): how['by eye']+=1; score,mood=eye[shot][clip]; score=min(score,6) if EYE==6 else score
    else: how['nobody: 4']+=1; todo[shot].append(clip); score,mood=4,True
    seen=anywhere.get(clip,{})
    return {"id":clip,"score":score,"obviously_else":score<3,"setting_ok":True,"against_words":False,"mood_ok":mood,"shot_size":"medium","suits_viewers":True,"shows_subject":seen.get("shows_subject",clip in sees),"drawn":seen.get("drawn",clip in drawn)}
def review(shot,clip):
    if EYE and clip not in real[shot]: return by_eye(shot,clip)
    r=real[shot].get(clip); own=known.get(shot,{}).get(clip)
    if r is None and own is None:
        todo[shot].append(clip); own=0
    base=dict(r) if r else {"id":clip,"score":own,"obviously_else":False,"setting_ok":True,"against_words":False,"mood_ok":True,"shot_size":"medium","suits_viewers":True}
    if own is not None: base["score"]=own
    if REAL:
        if r: return r
        seen=anywhere.get(clip,{}); return base|{"shows_subject":seen.get("shows_subject",clip in sees),"drawn":seen.get("drawn",clip in drawn)}
    # what a viewer without sound sees was the wrong measure in the trial: here by hand, strictly
    return base|{"shows_subject":clip in sees,"drawn":clip in drawn or base.get("drawn") is True}
ORDER=os.environ.get('ORDER')=='1'; stored=load(HERE+'/true_answers.json',{}) if REAL else {}; place=[0]; learned={"compare":{},"judge":{}}
def parts(prompt):
    for part in prompt.split('Shot id: ')[1:]:
        head,*rest=part.split('Candidate id: '); yield json.loads(part.splitlines()[0]),head.split('\n',1)[1].strip(),[json.loads(c.splitlines()[0]) for c in rest]
def in_order(prompt,images):
    a=load.data[place[0]]; together='You choose the clips for several shots' in prompt
    place[0]+=1; got=[]; want=[]
    if together:
        calls.append('compare'); rows={s['id']:s for s in a.get('shots',[])}
        for s,q,clips in parts(prompt):
            want.append((s,len(clips))); got.append((s,len(rows.get(s,{}).get('reviews',[]))))
            for r in rows.get(s,{}).get('reviews',[]):
                assert r['id'] in clips,(place[0],s,r['id']); learned['compare'][f"{s}|{q}|{r['id']}"]=r
    elif 'Candidate ids in image order' in prompt: raise AssertionError('a shot asked alone, not so in the trial')
    elif 'You are the picture editor' in prompt: calls.append('editor'); assert 'world' in a,place
    elif 'These pictures follow each other' in prompt: calls.append('film'); assert 'outside' in a,place
    else:
        ids=[json.loads(x) for x in re.findall(r'^(?:Clip|Item) id: (.*)$',prompt,re.M)]; k='clips' if 'say only what is really' in prompt else 'items'; calls.append(k)
        want=ids; got=[r['id'] for r in a.get(k,[])]
        if k=='items':
            for n,r in enumerate(a[k]): learned['judge'][f"{r['id']}|{base64.b64decode(images[ids.index(r['id'])*3]).decode()}"]=r
    if want!=got: finish_order(False)
    assert want==got,(place[0]-1,want,got)
    return 200,json.dumps(a)
def finish_order(whole):
    true=load(HERE+'/true_clips.json'); mine=[c for c in accepted]
    for a,b in zip(mine,true['accepted']):
        if a!=b: true['refused'].append(a); json.dump(true,open(HERE+'/true_clips.json','w')); print('REFUSED IN THE TRIAL',a,'took',b,file=sys.stderr); os._exit(3)
    print('same clips in the same order:',len(mine),'of',len(true['accepted']),'whole' if whole else 'stopped at answer '+str(place[0]-1),file=sys.stderr)
load.data=[a['answer'] for a in load(HERE+'/trial_data.json')['answers']]
def vision(ctx,*,prompt,images,idempotency_key,max_tokens=400):
    prompts.append(prompt)
    if ORDER: return in_order(prompt,images)
    if 'The library has no clips for these searches' in prompt: calls.append('others'); return 200,'{}'
    if 'You are the picture editor' in prompt:
        again='still open' in prompt; calls.append('rethink' if again else 'direct'); return 200,json.dumps((worlds[1] if REAL else {"shots":[]}) if again else editor)
    if 'You choose the clips for several shots' in prompt:
        calls.append('compare'); rows=[]
        if stored:
            for s,q,clips in parts(prompt): rows.append({"id":s,"reviews":[stored['compare'].get(f"{s}|{q}|{c}") or review(s,c) for c in clips]})
            return 200,json.dumps({"shots":rows})
        for part in prompt.split('Shot id: ')[1:]:
            s=json.loads(part.splitlines()[0]); rows.append({"id":s,"reviews":[review(s,json.loads(c)) for c in re.findall(r'^Candidate id: (.*)$',part,re.M)]})
        return 200,json.dumps({"shots":rows})
    if 'Candidate ids in image order' in prompt: calls.append('alone'); return 500,''
    if 'These pictures follow each other' in prompt: calls.append('film'); return 200,'{"outside":[]}'
    ids=[json.loads(x) for x in re.findall(r'^(?:Clip|Item) id: (.*)$',prompt,re.M)]
    if 'say only what is really' in prompt: calls.append('describe'); return 200,json.dumps({"clips":[{"id":c,"things":"x"} for c in ids]})
    calls.append('judge'); allowed='One exception' in prompt; rows=[]
    for n,s in enumerate(ids):
        clip=base64.b64decode(images[n*3]).decode(); r=review(s,clip) if clip!='card' else {"score":0,"shows_subject":False,"obviously_else":False,"against_words":False}
        if stored and f"{s}|{clip}" in stored['judge']: rows.append(stored['judge'][f"{s}|{clip}"]); continue
        rows.append({"id":s,"shows":"thing" if r["score"]>=7 else "none","different_thing":r["obviously_else"],"against_words":r["against_words"],"text_card":False,"brand":clip in names and not allowed,"reason":"replay","subject_visible":r["shows_subject"]})
    return 200,json.dumps({"items":rows})
class Client:
    def __init__(self,**k): pass
    def request_json(self,m,url,**k):
        q=urllib.parse.parse_qs(urllib.parse.urlsplit(url).query); key=('videos' if '/videos/' in url else 'photos',q['page'][0],q['q'][0])
        searched.append(key)
        if key not in saved: missing.append(key)
        return {"hits":saved.get(key,[])},SimpleNamespace(provider_request_id='x')
    def request(self,m,url,**k): return SimpleNamespace(status=200,body=url.encode())
accepted=[]
class Ctx:
    tenant_id='tenant_default'; job_id='proof'
    def __init__(s): s.data={}; s.extra={'run_id':'proof'}
    def write_artifact(s,data,media_type='application/json',**k):
        n=f'art_{len(s.data)}'; accepted.append(str((k.get('exact_params') or {}).get('provider_clip_id','card'))); s.data[n]=str((k.get('exact_params') or {}).get('provider_clip_id','card')).encode()
        return ArtifactRef(artifact_id=n,tenant_id=s.tenant_id,object_key=n,sha256='0'*64,media_type=media_type)
    def read_bytes(s,a): return s.data[a]
pixabay.ProviderHTTPClient=Client; pixabay.stock_vision_text=vision; pixabay.resolve_secret=lambda n:'x'
pixabay.pexels_api_key=lambda:None; coverr.coverr_api_key=lambda:None
pixabay.stock_video_has_motion=lambda d:True; pixabay._shown_frames=lambda d,*a:(d,d,d)
refused=set(load(HERE+'/true_clips.json',{}).get('refused',[]))  # files the trial loaded and did not take
files={}
for rows in saved.values():
    for h in rows:
        for u in [v.get('url') for v in (h.get('videos') or {}).values()]+[h.get('largeImageURL'),h.get('webformatURL')]:
            if u: files[u.split('?')[0]]=str(h['id'])
pixabay._download_media=lambda c,u,**k:SimpleNamespace(status=404 if files.get(u.split('?')[0]) in refused else 200,body=b'v'); pixabay._wait_for_rate_limit=lambda:None
def no_photo(*a,**k):  # in the trial Openverse was asked four times and gave no picture
    if ORDER and 'reviews' in load.data[place[0]]: place[0]+=1
openverse.find_openverse_candidate=no_photo
if hasattr(pixabay,'shows_nothing'):
    import pickle
    from vp.visuals import settle
    from vp.visuals.frames import shows_nothing
    facts,pics=pickle.load(open(HERE+'/thumbs.pkl','rb')); black={i for i,b in pics.items() if shows_nothing(base64.b64decode(b))}
    addresses={u.encode() for i in black for u in facts.get(i,('',[]))[1]}; dropped=set()
    def dark(data):
        if data in addresses: dropped.add(data.decode().rsplit('/',1)[1])
        return data in addresses
    pixabay.shows_nothing=dark; settle.shows_nothing=lambda d:d.decode() in black
if os.environ.get('OFF')=='same': pixabay.same_filming=lambda *a,**k:False
ctx=Ctx(); trace=[]
if os.environ.get('TRACE'):
    old_parse=pixabay._parse_scene_reviews
    def parse(content,ids,**k):
        out=old_parse(content,ids,**k); trace.append(('answers',[(c,r['score']) for c,r in out[0]])) if set(ids)&set(real[os.environ['TRACE']])|set(ids)&set(eye.get(os.environ['TRACE'],{})) else None
        return out
    pixabay._parse_scene_reviews=parse
buf=io.StringIO(); err=None; res=None
with contextlib.redirect_stdout(buf):
    try: res=pixabay.PixabayStock(ctx).execute(StockSearchRequest(tenant_id='tenant_default',job_id='proof',queries=('x',),scenes=scenes,aspect_ratio='16:9',params={"video_about":load(HERE+'/about.json')}))
    except pixabay.PipelineFailure as e: err=repr(e)+' '+repr(getattr(e,'detail',None) or getattr(e,'details',None) or vars(e))[:1500]
if ORDER:
    finish_order(True)
    print('answers used',place[0]); json.dump(learned,open(HERE+'/true_answers.json','w',encoding='utf-8'),ensure_ascii=False)
info={}
for (k,_,q),v in saved.items():
    for h in v: info.setdefault(str(h['id']),(h.get('tags',''),((h.get('videos') or {}).get('tiny') or {}).get('thumbnail') or h.get('webformatURL') or '',k))
print('searches',len(searched),'of them never made before',len(missing),sorted({f"{k[0][0]}{k[1]}:{k[2]}" for k in missing})); print('questions',dict(collections.Counter(calls)),'error',err)
n=sum(len(set(v)) for v in todo.values()); print('not judged by anybody',n,dict(how))
json.dump({"todo":{k:list(dict.fromkeys(v)) for k,v in todo.items()},"info":{c:info[c] for v in todo.values() for c in v if c in info}},open(os.environ.get('TODO','todo.json'),'w'))
if os.environ.get('TRACE'):  # one shot: every check, and every choice with the clips that stood there
    for r in trace: print('TRACE',r)
    for r in ctx.extra.get('stock_picture_checks',[]):
        if r['scene_id']==os.environ['TRACE']: print('TRACE check',r)
if res and os.environ.get('OUT'):
    json.dump([{'shot':c.scene_id,'clip':str(c.provider_clip_id),'grade':c.grade,'kind':c.media_kind,'score':c.visual_score,'tags':info.get(str(c.provider_clip_id),('','',''))[0],'thumb':info.get(str(c.provider_clip_id),('','',''))[1]} for c in res['candidates']],open(os.environ['OUT'],'w',encoding='utf-8'),ensure_ascii=False,indent=1)
if res:
    m={x.code:x for x in res['metrics']}; print('subject report',m['subject_shown'].detail if 'subject_shown' in m else None)
    row=[]
    for c in res['candidates']:
        s=c.provider_clip_id in sees; row.append(s); print(c.scene_id,c.provider_clip_id,c.visual_score,c.grade,c.media_kind,'SUBJECT' if s else '-',info.get(str(c.provider_clip_id),('',))[0][:70])
    gap=max((len(x) for x in ''.join('x' if s else '.' for s in row).split('x')),default=0); print('subject in',sum(row),'of',len(row),'longest gap',gap)
    print('drawn',sum(bool(anywhere.get(str(c.provider_clip_id),{}).get('drawn',str(c.provider_clip_id) in drawn)) for c in res['candidates']),'dark previews left out',len(dropped) if hasattr(pixabay,'shows_nothing') and 'dropped' in globals() else '-')
