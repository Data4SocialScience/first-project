"""The complete technical check on one test video, exactly as pipeline.py asks for it."""
import json,sys
from pathlib import Path
from types import SimpleNamespace as N
from vp.adapters.builtins.render_adapters import FFMpegTechnicalQC
import vp.adapters.builtins.render_adapters as R
S=Path(sys.argv[1]); name=sys.argv[2]; p=name[:2]; f=Path(sys.argv[3]) if len(sys.argv)>3 else S/'blind'/f'{name}.mp4'
tl=json.load(open(S/'blind'/f'{name}.json',encoding='utf-8')); D=tl['duration_s']
data={'subject':f.read_bytes(),'tl':json.dumps(tl).encode()}
for a in tl['audio_clips']: data[a['artifact']['artifact_id']]=(S/'blind'/f'{p}.wav').read_bytes()
R._source_moves_under=lambda *a:''   # sources are not loaded here: a freeze would stay a failure
c=N(tenant_id='t',job_id='j',extra={},read_bytes=lambda a:data[a]); R._need_ctx=lambda x:x; R._result=lambda *a,extra,**k:extra
r=FFMpegTechnicalQC(c).execute(N(subject_ref=N(artifact_id='subject'),timeline_ref=N(artifact_id='tl'),params={},checks=(f"width:{tl['width']}",f"height:{tl['height']}",f"min_duration:{D-1}",f"max_duration:{D+1}","has_audio:true","stream_duration_match","loudness_lufs:-14","true_peak_dbtp:-1")))
print(json.dumps({'file':f.name,'overall':r['overall'],'failed':[x for x in r['checks'] if not x['passed']],'sound':[x['message'] for x in r['checks'] if x['check'] in('voice_to_the_end','stream_duration_match','loudness','true_peak')]},ensure_ascii=False,indent=1))
