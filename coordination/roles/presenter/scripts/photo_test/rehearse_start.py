"""Free, sends nothing: would the real records open both jobs? With an invented sentence, in a throw-away folder."""
import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import after_yes  # noqa: E402

settings = json.loads((here / 'settings.json').read_text(encoding='utf-8'))
plans = {'first': here / 'people/man-blue-suit/photo/plan.json', 'second': here / 'standin/lips/plan.json'}
with tempfile.TemporaryDirectory() as name:
    after_yes.here = Path(name)
    os.environ['VP_RUN_APPROVALS_DIR'] = str(Path(name) / 'run_approvals')
    os.environ['VP_NETWORK_POLICY'] = 'deny'
    from vp.adapters.lipsync_jobs import Engine, PaidPresenterJob
    from vp.failures import PipelineFailure

    for amount in (134, 133):
        yes = {'words': f'REHEARSAL, nobody said this: run the test, at most ${amount / 100:.2f}.',
               'said_at': datetime.now(timezone.utc).isoformat(), 'recorded_by': 'rehearsal', 'amount_minor': amount}
        for step, kinds in (('first', {'photo': 'face', 'motion': 'face'}),
                            ('second', {'video': 'face', 'audio': 'computer_voice'})):
            after_yes.records(step, plans[step], yes, kinds)
            job = PaidPresenterJob(Engine(settings['engine'], settings['python']), plans[step],
                                   account=settings['account'], bucket=settings['bucket'], state=Path(name) / 'state',
                                   consents=[str(Path(name) / f'material-{step}.json')], purpose='photo-test')
            try:
                approval = job._approval(job.check())
                job.folder.mkdir(parents=True, exist_ok=True)
                (job.folder / 'pipeline_permit.json').write_text(json.dumps(
                    {'identity': job.identity, 'max_cents': approval['max_budget_minor'], 'chat_yes': yes}))
                print('START WOULD OPEN', step, approval['max_budget_minor'], 'cents of', amount)
            except PipelineFailure as exc:
                print('REFUSED', step, exc)
            assert not job._sent()
