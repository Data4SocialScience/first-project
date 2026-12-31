"""Free, sends nothing: would the real records open the job? With an invented sentence, in a throw-away folder."""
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
highest = json.loads((here / 'plan.json').read_text(encoding='utf-8'))['limits']['highest_cost_cents']
with tempfile.TemporaryDirectory() as name:
    after_yes.here = Path(name)
    os.environ['VP_RUN_APPROVALS_DIR'] = str(Path(name) / 'run_approvals')
    os.environ['VP_NETWORK_POLICY'] = 'deny'
    from vp.adapters.lipsync_jobs import Engine, PaidPresenterJob
    from vp.failures import PipelineFailure

    for amount in (highest, highest - 1):
        after_yes.records({'words': f'REHEARSAL, nobody said this: run the test, at most ${amount / 100:.2f}.',
                           'said_at': datetime.now(timezone.utc).isoformat(), 'recorded_by': 'rehearsal',
                           'amount_minor': amount})
        job = PaidPresenterJob(Engine(settings['engine'], settings['python']), here / 'plan.json',
                               account=settings['account'], bucket=settings['bucket'], state=Path(name) / 'state',
                               consents=[str(Path(name) / 'material.json')], purpose='photo-test')
        try:
            approval = job._approval(job.check())
            print('START WOULD OPEN', approval['max_budget_minor'], 'cents of', amount)
        except PipelineFailure as exc:
            print('REFUSED with', amount, exc)
        assert not job._sent()
