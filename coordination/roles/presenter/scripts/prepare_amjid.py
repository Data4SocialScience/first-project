"""Free, this PC only: the 20-second lips test with Amjid's voice."""
import json
from pathlib import Path

from presenter_jobs import footage, plan
from presenter_jobs.__main__ import face_model

here = Path(__file__).parent
clip, voice = here / 'input/urdu-30s.mp4', Path('E:/content-engine/runs/voice-trial-amjid/amjid.wav')
frames = 514  # 20.56 s, the whole recording
picture, sound = here / 'input/amjid-20s.mp4', here / 'input/amjid-20s.wav'
whole = footage.look(clip, face_model(Path.home() / '.presenter_jobs/cache'))
print('whole clip', json.dumps(whole))
footage.cut_picture({'base': str(clip), 'back': str(clip), 'frames': 768}, 150, frames, picture)  # from 6.0 s: before that a hand is at the mouth
footage.cut_sound(voice, 0, frames, sound)
print('cut', json.dumps(footage.look(picture, face_model(Path.home() / '.presenter_jobs/cache'))))
items = [{'id': 'amjid-20s', 'frames': frames, 'video': str(picture), 'audio': str(sound),
          'canvas': [1920, 1080]}]
(here / 'items.json').write_text(json.dumps({'items': items}, indent=1), encoding='utf-8')
for engine, minutes in (('tbdub', 18), ('latentsync', 26)):
    made = plan.make_plan(engine, items, minutes=minutes, hourly_usd=2.5)
    (here / f'plan-{engine}.json').write_text(json.dumps(made, indent=2), encoding='utf-8')
    print(engine, made['identity'][:24], made['limits'], 'expected minutes',
          round(plan.expected_minutes(engine, frames), 1))
