"""Only after the owner's start sentence: record and approval for the one paid job. Sends nothing.

The owner's words are given word for word and kept in yes.json; nothing here can make them up.
Whether the man in the photo or Zeeshan agreed was not asked, and the record says so.
"""
import argparse
import json
from datetime import datetime, timedelta
from pathlib import Path

here = Path(__file__).resolve().parent
PLAN = here / 'plan.json'


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1, ensure_ascii=False), encoding='utf-8')


def records(yes):
    plan = json.loads(PLAN.read_text(encoding='utf-8'))
    save(here / 'material.json', {
        'schema': 'presenter-test-material-1', 'status': 'GIVEN_BY_OWNER', 'person_agreed': 'NOT_ASKED',
        'signed_paper': False, 'shows_a_child': False,
        'material': 'stock photo pexels-vincent-santamaria-194760512-37148308.jpg (an adult man in a suit, smiling), moved '
                    'with the movement of zeeshan_aziz_32sec.mp4; both given by the owner for private tests',
        'owner_said': yes['words'], 'said_by': 'the owner', 'said_on': yes['said_at'][:10],
        'purposes': ['photo-test'], 'provider': 'huggingface_jobs:razadeve',
        'recorded_by': yes['recorded_by'],
        'files': [{'kind': 'face', 'sha256': i[n]['sha256']} for i in plan['items'] for n in ('photo', 'motion')]})
    until = datetime.fromisoformat(yes['said_at']) + timedelta(hours=23)
    save(here / 'run_approvals' / f"presenter_{plan['identity'][:24]}.json", {
        'provider': 'huggingface_jobs', 'currency': 'USD', 'maximum_paid_jobs': 1,
        'max_budget_minor': plan['limits']['highest_cost_cents'], 'package_identity': plan['identity'],
        'purpose': 'photo test with the new model, one job', 'approved_by': 'the owner, in the chat',
        'chat_yes': yes, 'expires_at': until.isoformat()})
    print(plan['identity'][:12], plan['limits'], 'records written')


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--words', required=True, help="the owner's message, word for word")
    p.add_argument('--said-at', required=True, help='2027-01-01T20:00:00+05:00')
    p.add_argument('--amount', required=True, type=int, help='cents, as in the words')
    a = p.parse_args()
    save(here / 'yes.json', {'words': a.words, 'said_at': a.said_at, 'recorded_by': 'Presenter lead',
                             'amount_minor': a.amount})
    records(json.loads((here / 'yes.json').read_text(encoding='utf-8')))
