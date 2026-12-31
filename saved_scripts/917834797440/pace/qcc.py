import json,sys
from pathlib import Path
from types import SimpleNamespace as N
import vp.adapters.builtins.render_adapters as R
S=Path(sys.argv[1])
for p in ('p1','p2'):
    d=S/'pace/client'; tl=json.load(open(d/f'{p}_old.json',encoding='utf-8')); data={'subject':(d/f'{p}_old.mp4').read_bytes(),'tl':json.dumps(tl).encode()}
    for a in tl['audio_clips']: data[a['artifact']['artifact_id']]=(d/f'{p}.wav').read_bytes()
    R._source_moves_under=lambda *a:''
    c=N(tenant_id='t',job_id='j',extra={},read_bytes=lambda a:data[a]); R._need_ctx=lambda x:x; R._result=lambda *a,extra,**k:extra
    r=R.FFMpegTechnicalQC(c).execute(N(subject_ref=N(artifact_id='subject'),timeline_ref=N(artifact_id='tl'),params={},checks=('has_audio:true','stream_duration_match')))
    print(p,r['overall'],[(x['check'],x['passed'],x['message']) for x in r['checks'] if x['check'] in('opening_change','longest_unchanged','pace_changes','client_clips') or not x['passed']])
    seen=R.measure_rhythm(d/f'{p}_old.mp4',tl['duration_s']); print('  whole film, client counted:',seen.first_change_s,seen.longest_unchanged_s,seen.changes_s)
