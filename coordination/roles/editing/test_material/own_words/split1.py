import json
from pathlib import Path
from vp.domain.timeline import Timeline
from vp.framing import look_at,_without_bad_splits,_keeps_the_person,_may_move,_in_view,_own_place
O=Path('E:/content-engine/runs/test-video-1/20261229-012433/objects/tenant_default'); A=Path('E:/content-engine/coordination/roles/editing/test_material/video1_again/out_words')
for n in ('wide','tall'):
    t=Timeline.model_validate(json.loads((A/f'{n}.json').read_text(encoding='utf-8')))
    w=[c for c in t.video_clips if c.window]
    seen=look_at(w,lambda a: next(O.glob(a+'.*')).read_bytes(),lambda m:{'video/mp4':'.mp4','image/jpeg':'.jpg'}.get(m,'.mp4'))
    for c in w:
        k=seen[c.clip_id]; d=_in_view(c,k,t,_own_place(c,t)) if _may_move(c,t) else c
        print(n,c.clip_id,'sure',sum(not f.maybe for f in k.faces),'maybe',sum(f.maybe for f in k.faces),'keeps',_keeps_the_person(d,k,t))
    print(n,'left',[c.clip_id for c in _without_bad_splits(t,seen).video_clips if c.window])
