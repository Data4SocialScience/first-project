"""old_captions.py <plan folder> <new folder>: the planned films with the captions of the old film, so that only the timing
of the pictures differs. Everything else stays as planned. Changes nothing in the plan folder, no provider is called."""
import json,sys
from pathlib import Path
from vp.domain.timeline import Timeline
from vp.recipes import with_own_words
A,B=Path(sys.argv[1]),Path(sys.argv[2]); B.mkdir(parents=True,exist_ok=True)
OBJ=Path('E:/content-engine/runs/test-video-1/20261229-012433/objects/tenant_default')
read=lambda p: json.loads(p.read_text(encoding='utf-8'))
for name,old in (('wide','art_0cec68b23b75'),('tall','art_9581ea36f254')):
    new,was=read(A/f'{name}.json'),read(OBJ/f'{old}.json')
    a,b=new['caption_clips'],was['caption_clips']
    skip=('clip_id','text','words','timeline_start_s','timeline_end_s')
    print(name,'captions',len(a),'->',len(b),'| look differs in',{k:(a[0].get(k),b[0].get(k)) for k in {*a[0],*b[0]}-set(skip) if a[0].get(k)!=b[0].get(k)},'| tracks known',{c['track_id'] for c in b}<={t['track_id'] for t in new['tracks']},'| last ends',b[-1]['timeline_end_s'],'film',new['duration_s'])
    new['caption_clips']=b
    Timeline.model_validate(new)
    share,away,n=with_own_words(new); print('   own words',round(100*share),'%',n-len(away),'of',n)
    (B/f'{name}.json').write_text(json.dumps(new,ensure_ascii=False),encoding='utf-8')
