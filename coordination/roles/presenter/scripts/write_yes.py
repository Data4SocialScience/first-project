"""Writes down the owner's yes of 30 December 2026 for exactly the two plans here."""
import json
from pathlib import Path
here = Path(__file__).parent
said = ('Run the test: the three clips, at most $2.64. The three people agree to the upload to our '
        'private storage and to another voice.')
where = "Presenter lead's chat, typed by the owner"
word = json.loads((here / 'owner_word.json').read_text(encoding='utf-8'))
assert word['status'] == 'WAITING_FOR_THE_OWNER'
word.update(status='OWNER_SAID_YES', person_agreed=True, owner_said=said, said_by='Raza',
            said_on='2026-12-30', said_where=where)
folder = here / 'run_approvals'; folder.mkdir(exist_ok=True)
total = 0
for engine in ('tbdub', 'latentsync'):
    plan = json.loads((here / f'plan-{engine}.json').read_text(encoding='utf-8'))
    cents = plan['limits']['highest_cost_cents']; total += cents
    with (folder / f"presenter_{plan['identity'][:24]}.json").open('x', encoding='utf-8') as out:
        json.dump({'provider': 'huggingface_jobs', 'currency': 'USD', 'max_budget_minor': cents,
                   'maximum_paid_jobs': 1, 'package_identity': plan['identity'], 'purpose': 'lips-test',
                   'approved_by': 'Raza', 'approved_how': f'"{said}" 30 December 2026, about 10:39 '
                   f'Pakistan time, {where}. Written down by the Presenter lead (Claude session).',
                   'expires_at': '2026-12-30T23:59:00+05:00'}, out, indent=1)
assert total <= 264
(here / 'owner_word.json').write_text(json.dumps(word, indent=1), encoding='utf-8')
print('written', total)
