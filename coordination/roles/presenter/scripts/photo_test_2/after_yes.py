"""Only after the owner's start sentence: writes the records for the two paid jobs. Sends nothing.

first   record and approval for the job that moves the photo
second  after its result: sets the man up, cuts the lips job, writes record and approval

The owner's words are given word for word and kept in yes.json; nothing here can make them up.
Whether the man in the photo or Zeeshan agreed was not asked, and the record says so.
"""
import argparse
import json
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

here = Path(__file__).resolve().parent
PIPELINE = Path('E:/content-engine/work/presenter')
PYTHON = str(PIPELINE / '.venv/Scripts/python.exe')
PHOTO = 'E:/content-engine/videos_for_test/pics_for_test/pexels-vincent-santamaria-194760512-37148308.jpg'
MOVEMENT = "E:/content-engine/work/avatar-engine/private/photo-test/input/movement-zeeshan.mp4"
VOICE = 'Amjid, ElevenLabs vH5LP38dcYJ3CIbC2rKX, eleven_v4'
MAN = here / 'people/man-smiling'


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding='utf-8')


def records(step, plan_path, yes, kinds):
    plan = json.loads(plan_path.read_text(encoding='utf-8'))
    files = [{'kind': kind, 'sha256': item[name]['sha256'], **({'voice': VOICE} if name == 'audio' else {})}
             for item in plan['items'] for name, kind in kinds.items()]
    save(here / f'material-{step}.json', {
        'schema': 'presenter-test-material-1', 'status': 'GIVEN_BY_OWNER', 'person_agreed': 'NOT_ASKED',
        'signed_paper': False, 'shows_a_child': False,
        'material': 'stock photo pexels-vincent-santamaria-194760512-37148308.jpg (an adult man in a suit, smiling), moved with the head '
                    'movement of zeeshan_aziz_32sec.mp4; both given by the owner for private tests',
        'owner_said': yes['words'], 'said_by': 'the owner', 'said_on': yes['said_at'][:10],
        'purposes': ['photo-test'], 'provider': 'huggingface_jobs:razadeve',
        'recorded_by': yes['recorded_by'], 'files': files})
    until = datetime.fromisoformat(yes['said_at']) + timedelta(hours=23)
    save(here / 'run_approvals' / f"presenter_{plan['identity'][:24]}.json", {
        'provider': 'huggingface_jobs', 'currency': 'USD', 'maximum_paid_jobs': 1,
        'max_budget_minor': plan['limits']['highest_cost_cents'], 'package_identity': plan['identity'],
        'purpose': f'photo test, {step} job', 'approved_by': 'the owner, in the chat', 'chat_yes': yes,
        'expires_at': until.isoformat()})
    print(step, plan['identity'][:12], plan['limits'], 'records written')


def tool(*args):
    made = subprocess.run([PYTHON, '-m', 'vp.adapters.lipsync_presenters', *args, '--settings',
                           str(here / 'settings.json')], cwd=PIPELINE, capture_output=True, text=True)
    if made.returncode:
        raise SystemExit(made.stdout + made.stderr)
    return json.loads(made.stdout)


def second_plan(clip, folder, name='man-smiling', photo=PHOTO, movement=MOVEMENT):
    """The real way on: the moving photo becomes a prepared person, then one lips job."""
    from presenter_jobs import plan
    from presenter_jobs.__main__ import cut

    shown = tool('photo-result', name, '--clip', str(clip), '--photo', photo, '--movement', movement)
    print('SET UP', json.dumps({k: shown[k] for k in ('problems', 'warnings', 'face_area', 'fills_vertical')}))
    base = json.loads((here / 'people' / name / 'presenter.json').read_text(encoding='utf-8'))['base']
    items = cut({'base': base, 'voice': 'E:/content-engine/runs/voice-trial-amjid/amjid.wav', 'appearances': [
        {'id': 'smile-amjid', 'base_start': 0, 'voice_start': 0, 'frames': 514}]}, folder)
    made = plan.make_plan('tbdub', items, minutes=plan.suggested_minutes('tbdub', 514), hourly_usd=2.5)
    save(folder / 'plan.json', made)
    print('LIPS PLAN', made['identity'][:12], made['limits'])
    return folder / 'plan.json'


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('step', choices=('first', 'second'))
    p.add_argument('--words', help='the owner\'s message, word for word')
    p.add_argument('--said-at', help='2026-12-31T20:00:00+05:00')
    p.add_argument('--amount', type=int, help='cents, as in the words')
    a = p.parse_args()
    if a.step == 'first':
        if not (a.words and a.said_at and a.amount):
            raise SystemExit('the owner\'s words, their time and the amount are needed')
        save(here / 'yes.json', {'words': a.words, 'said_at': a.said_at, 'recorded_by': 'Presenter lead',
                                 'amount_minor': a.amount})
        records('first', MAN / 'photo/plan.json', json.loads((here / 'yes.json').read_text(encoding='utf-8')),
                {'photo': 'face', 'motion': 'face'})
    else:
        first = json.loads((MAN / 'photo/plan.json').read_text(encoding='utf-8'))['identity']
        made = second_plan(here / 'state' / first / 'results/photo.mp4', here / 'lips')
        records('second', made, json.loads((here / 'yes.json').read_text(encoding='utf-8')),
                {'video': 'face', 'audio': 'computer_voice'})
