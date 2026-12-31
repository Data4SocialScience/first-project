r"""The paid Urdu comparison: one start, with every check in front of it.

  ...\.venv\Scripts\python.exe start.py --check      free: only the checks, nothing is sent
  ...\.venv\Scripts\python.exe start.py --rehearse   free: the whole run with made-up replies, own spend record, no key
  ...\.venv\Scripts\python.exe start.py --paid       PAID, at most $1.00. Only after the owner's sentence in the Script chat.

Run it with the .venv of work\script, through the waiting line (tools\pc_turn.py script -- ...).
"""
import datetime as dt, functools, json, os, subprocess, sys, tempfile
from pathlib import Path

REPO = Path('E:/content-engine/work/script')
RUN = 'urdu-comparison-20261230'
APPROVALS = Path('E:/content-engine/coordination/approvals')
OUT = Path('E:/content-engine/runs') / RUN
KEYS = Path('E:/content-engine/keys/keys.env')
MAIN = '9be35b2'  # the main on which the coordinator's full run passed
os.chdir(REPO); sys.path[:0] = [str(REPO), str(REPO / 'src')]


def key() -> str:
    lines = [l for l in KEYS.read_text(encoding='utf-8-sig').splitlines() if l.strip().startswith('OPENROUTER_API_KEY=')]
    return lines[-1].split('=', 1)[1].strip().strip('"\'') if lines else ''


def problems() -> list[str]:
    git = lambda *a: subprocess.run(['git', *a], capture_output=True, text=True).stdout.strip()
    from vp.ledger import shared
    from vp.profiles.targets import load_targets_document  # noqa: F401  (the same targets file the run reads)
    found = []
    if git('status', '--porcelain'): found.append('the working copy has changes')
    if not git('rev-parse', 'HEAD').startswith(MAIN): found.append(f'the working copy is not on {MAIN}')
    if not key().startswith('sk-or-'): found.append('no usable OpenRouter key')
    if OUT.exists(): found.append(f'{OUT} exists already: this run was started before')
    day = shared.status(400, 300)
    print(f"day {day['day_utc']} (UTC): {day['total_minor']} cents spent, {day['left_minor']} left")
    if day['kill_switch']: found.append('the kill switch is on')
    if day['left_minor'] < 100: found.append(f"only {day['left_minor']} cents left today; the new day starts at 05:00 Pakistan time")
    file = APPROVALS / f'{RUN}.json'
    if not file.is_file(): return [*found, f'no approval file {file}']
    a = json.loads(file.read_text(encoding='utf-8'))
    if a.get('provider') != 'openrouter' or a.get('max_budget_minor') != 100: found.append('the approval is not for openrouter and 100 cents')
    if a.get('consumed') or a.get('finished'): found.append('the approval is used up')
    if not a.get('expires_at') or dt.datetime.fromisoformat(a['expires_at']) < dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1): found.append('the approval ends in less than an hour')
    return found


def go(out: Path) -> int:
    from tests.script_eval import real_scripts
    os.environ['VP_NETWORK_POLICY'] = 'allow_listed'
    sys.argv = ['real_scripts', '--paid', '--spoken-urdu', '--run-id', RUN, '--out', str(out)]
    return real_scripts.main()


def rehearse() -> int:
    """The same command. Only the network, the spend record, the approval and the key are stand-ins."""
    import replies
    from tests.script_eval import real_scripts
    from vp.ledger import shared
    real = shared.SPEND_DB_PATH; before = real.stat().st_mtime_ns
    folder = Path(tempfile.mkdtemp(prefix='rehearsal_'))
    shared.SPEND_DB_PATH = folder / 'spend.db'; replies.spend_record(shared)
    (folder / f'{RUN}.json').write_text(json.dumps({'provider': 'openrouter', 'max_budget_minor': 100, 'currency': 'USD', 'purpose': 'rehearsal', 'approved_by': 'nobody, rehearsal', 'expires_at': '2099-01-01T00:00:00+00:00'}))
    os.environ.update(VP_RUN_APPROVALS_DIR=str(folder), OPENROUTER_API_KEY='sk-or-rehearsal')
    calls = replies.Service()
    real_scripts.run = functools.partial(real_scripts.run, transport=calls.transport())
    done = go(folder / 'out')
    assert real.stat().st_mtime_ns == before, 'the real spend record was touched'
    print('REHEARSAL', folder); print('paid calls', calls.count, 'pages read', calls.pages, 'approval', json.loads((folder / f'{RUN}.json').read_text()).get('spent_minor'), 'cents of 100')
    return done


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) == 2 else ''
    if mode == '--rehearse':
        sys.path.insert(0, str(Path(__file__).parent)); raise SystemExit(rehearse())
    if mode not in ('--check', '--paid'): raise SystemExit(__doc__)
    found = problems()
    print('\n'.join('STOP: ' + f for f in found) or 'Ready.')
    if found or mode == '--check': raise SystemExit(2 if found else 0)
    os.environ.update(VP_RUN_APPROVALS_DIR=str(APPROVALS), OPENROUTER_API_KEY=key())
    raise SystemExit(go(OUT))
