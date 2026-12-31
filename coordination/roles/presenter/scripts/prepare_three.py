"""Free, this PC only: the lips test of 30 December. Three people, Amjid's voice, one job per model.

1. check NAME VIDEO   brings one recording to a clean base clip (slow; one at a time)
2. cut                cuts the pieces, checks them and writes items.json, both plans and hashes.json
"""
import json
import sys
import time
from pathlib import Path

from presenter_jobs import footage, plan
from presenter_jobs.__main__ import face_model

here = Path(__file__).parent
voice = Path('E:/content-engine/runs/voice-trial-amjid/amjid.wav')
model = face_model(Path.home() / '.presenter_jobs/cache')
# name: (first picture of the person, first picture of the voice, pictures); 25 a second
PIECES = json.loads((here / 'pieces.json').read_text(encoding='utf-8'))
if sys.argv[1] == 'check':
    began = time.time()
    folder = here / 'bases' / sys.argv[2]
    base = footage.make_base(sys.argv[3], folder)
    halfway = time.time()
    report = {**base, **footage.look(base['base'], model, moved=base['movement'])}
    (folder / 'report.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(sys.argv[2], 'seconds: clip', round(halfway - began), 'look', round(time.time() - halfway))
    print(json.dumps({k: report[k] for k in ('frames', 'movement', 'passed', 'problems', 'warnings', 'numbers')}))
else:
    items, notes = [], {}
    (here / 'input3').mkdir(exist_ok=True)
    for name, (start, spoken, frames) in PIECES.items():
        base = json.loads((here / 'bases' / name / 'report.json').read_text(encoding='utf-8'))
        picture, sound = here / f'input3/{name}.mp4', here / f'input3/{name}.wav'
        footage.cut_picture(base, start, frames, picture)
        footage.cut_sound(voice, spoken, frames, sound)
        notes[name] = footage.look(picture, model)
        items.append({'id': name, 'frames': frames, 'video': str(picture), 'audio': str(sound),
                      'canvas': base['canvas']})
        print(name, json.dumps(notes[name]))
    (here / 'items.json').write_text(json.dumps({'items': items}, indent=1), encoding='utf-8')
    for engine, minutes in (('tbdub', 21), ('latentsync', 34)):
        made = plan.make_plan(engine, items, minutes=minutes, hourly_usd=2.5)
        (here / f'plan-{engine}.json').write_text(json.dumps(made, indent=2), encoding='utf-8')
        print(engine, made['identity'], made['limits'])
        hashes = {x['id']: (x['video']['sha256'], x['audio']['sha256']) for x in made['items']}
    (here / 'hashes.json').write_text(json.dumps(hashes, indent=1), encoding='utf-8')
