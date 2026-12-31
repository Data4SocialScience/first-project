# ruff: noqa
"""How much the timing of the pictures depends on the pace the editor (the paid model) asks for. Free, about 10 seconds.

    .venv\\Scripts\\python.exe E:\\content-engine\\coordination\\first_video\\plan_paces.py [plan folder]

Start it inside a work copy: plans one kept film with that code, once for each kind of wish, and measures each.
Without a folder: the film of the free rehearsal of 30 Dec 2026, 14:46. Reads only.
"""

import json,sys,yaml; from pathlib import Path
sys.path.insert(0,'E:/content-engine/coordination/first_video'); import keep_plan
from vp.director import direct
f=Path(sys.argv[1] if len(sys.argv)>1 else "E:/content-engine/runs/rehearsal-timing-f34b812/plan"); g=lambda n:json.loads((f/n).read_text(encoding='utf-8'))
plan,words,L=g('edit_plan.json'),g('words.json')['word_timings'],g('timeline_wide.json')['duration_s']
src=open('E:/content-engine/coordination/first_video/replan.py',encoding='utf-8').read(); made=eval(src.split('made_here = ')[1].split('\n')[0])
pc=yaml.safe_load(open('config/style_profiles/task15_news.yaml',encoding='utf-8'))['pacing']
P=dict(total_duration_s=L,pacing={k:pc[k] for k in('min_shot_s','max_shot_s','punch_in_max_zoom') if k in pc},word_timings=words,language='ur')
base=plan['direction']['choices']
for name,fn in {'as asked':lambda c:c['pace'],'all normal':lambda c:'normal','calm -> normal':lambda c:'normal' if c['pace']=='calm' else c['pace'],'quick -> normal':lambda c:'normal' if c['pace']=='quick' else c['pace'],'all calm':lambda c:'calm','all quick':lambda c:'quick'}.items():
    w=[{**c,'pace':fn(c)} for c in base]; sc=[{k:v for k,v in s.items() if k not in made} for s in plan['scenes']]
    new,rec=direct(sc,P,lambda *_:json.dumps({'phrases':w},ensure_ascii=False))
    r=keep_plan.measure(plan,words,{'aspect_ratio':'16:9','duration_s':L,'video_clips':[{'timeline_start_s':s['timeline_start_s'],'visual_intent':{'scene_id':s['scene_id']}} for s in new]})
    print(f"{name:16} {r['share']:.0%} {r['at_least_half']}/{r['pictures']} used={rec['used']} {rec.get('notes')}")
