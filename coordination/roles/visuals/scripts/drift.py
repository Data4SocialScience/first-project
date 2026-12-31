import json,sys
import types
class _P(Exception): pass
class _F: INTEGRITY_FAILED="x"
m=types.ModuleType("vp.failures"); m.FailureType=_F; m.PipelineFailure=type("PF",(Exception,),{"__init__":lambda s,a,b,*c:Exception.__init__(s,b)}); sys.modules["vp.failures"]=m
sys.stdout.reconfigure(encoding='utf-8')
from vp.visual_story import story_plan
d=json.load(open('tests/fixtures/herbs_run/edit_inputs.json',encoding='utf-8'))
p=story_plan(d['scenes'],{k:d[k] for k in('word_timings','total_duration_s','pacing')})
for s in p:
    a=s['timeline_start_s'];b=a+s['target_duration_s']
    said=' '.join(w['word'] for w in d['word_timings'] if a-.05<=w['start_s']<b-.05)
    print(f"{s['scene_id']:9}{s['beat_id']} {s['shot_size']:6} {a:5.1f}-{b:5.1f} [{s['main_subject']}]  <- {said}")
