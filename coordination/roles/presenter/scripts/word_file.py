"""Writes owner_word.json for the clips now in both plans. It never writes a yes."""
import json
from pathlib import Path

here = Path(__file__).parent
hashes = json.loads((here / 'hashes.json').read_text(encoding='utf-8'))
for engine in ('tbdub', 'latentsync'):
    made = json.loads((here / f'plan-{engine}.json').read_text(encoding='utf-8'))
    assert {x['id']: [x['video']['sha256'], x['audio']['sha256']] for x in made['items']} == hashes
voice = 'Amjid, ElevenLabs vH5LP38dcYJ3CIbC2rKX, eleven_v4'
(here / 'owner_word.json').write_text(json.dumps({
    'schema': 'presenter-owner-word-1', 'status': 'WAITING_FOR_THE_OWNER',
    'person': 'the three people in mehwish_1min.mp4, zeeshan_aziz_32sec.mp4 and man_with glasses.mp4',
    'person_agreed': None, 'signed_paper': False, 'owner_said': '', 'said_by': '', 'said_on': '', 'said_where': '',
    'purposes': ['lips-test'], 'provider': 'huggingface_jobs:razadeve',
    'recorded_by': 'Presenter lead (Claude session)',
    'files': [{'kind': 'face', 'sha256': x[0]} for x in hashes.values()]
    + [{'kind': 'computer_voice', 'sha256': x[1], 'voice': voice} for x in hashes.values()],
    'how_the_person_agreed': "Owner, 30 December 2026, coordinator's chat: 'It contains videos that can be used for "
    "testing. I have permission from these people.' Nothing is signed."}, indent=1), encoding='utf-8')
print('written, still waiting for the owner')
