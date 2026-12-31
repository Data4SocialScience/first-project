import json,sys,time
from vp.visual_story import story_plan
d=json.load(open('tests/fixtures/herbs_run/edit_inputs.json',encoding='utf-8'))
t=time.time(); p=story_plan(d['scenes'],d); print(time.time()-t)
for s in p: print(s['timeline_start_s'],s['target_duration_s'],s['recipe'],s.get('emphasis_points'),s.get('window'),s['section_id'])
