import json,sys
from pathlib import Path
from vp.media.rhythm import measure_rhythm,timeline_rhythm
O=Path(sys.argv[1]); tl=json.load(open(O/'timeline.json',encoding='utf-8'))
C=sorted([c for c in tl['video_clips']],key=lambda c:c['timeline_start_s'])
def at(a,b):
    for c in C:
        s=c['timeline_start_s']; sp=c.get('speed',1) or 1; e=s+(c['source_out_s']-c['source_in_s'])/sp
        if s<b and e>a: print('   ',c['clip_id'],c['artifact']['artifact_id'],'track',c['track_id'],round(s,2),round(e,2),'src',round(c['source_in_s'],2),round(c['source_out_s'],2),'speed',round(sp,3),[ (round(t['t_s'],2),t['scale']) for t in c.get('transforms',[])],c.get('window'))
for a,b in ((198.7,199.83),(395.7,396.8),(793.27,794.87),(987.67,988.67)): print('still',a,b); at(a,b)
if len(sys.argv)>2:
    seen=measure_rhythm(O/sys.argv[2],1200.0,timeout_s=1200).changes_s; plan=timeline_rhythm(tl).changes_s
    pts=[0,*seen,1200]; gaps=sorted(((b-a,a,b) for a,b in zip(pts,pts[1:])),reverse=True)[:6]; print('seen',len(seen),'planned',len(plan))
    for g,a,b in gaps: print('gap',round(g,2),a,b,'planned in it',[p for p in plan if a-.5<p<b+.5])
    miss=[p for p in plan if min(abs(p-s) for s in seen)>1]; print('planned but not seen',len(miss),miss)
