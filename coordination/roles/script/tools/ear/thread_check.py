r"""Does the new look at the thread judge the three sample texts as the owner did (1 January 2027)?

  ...\.venv\Scripts\python.exe thread_check.py --check      free: only the checks, nothing is sent
  ...\.venv\Scripts\python.exe thread_check.py --rehearse   free: made-up replies, own spend record, no key
  ...\.venv\Scripts\python.exe thread_check.py --paid       PAID, at most $0.10. Only after the owner's sentence in the Script chat.

Three questions to the checking model, no text is written. The owner: friend_cheap (A) and friend_better (B) jump,
teacher_cheap (C) is fine "as it is". Fixed before the run: RIGHT when A and B get a mark and C gets none.
C marked: the judge is too strict, every video would wait; A or B unmarked: it misses what the owner hears.
Either way the instruction THREAD is repaired before anybody relies on it. Three texts are few: a first sign, no proof.
"""
import json, os, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import sample
sample.RUN, sample.LIMIT = 'thread-check-1', 10
sample.OUT = sample.OUT.with_name(sample.RUN)
TEXTS = json.loads(Path('E:/content-engine/runs/ear-sample-2/scripts.json').read_text(encoding='utf-8'))
JUMPS = {'friend_cheap': True, 'friend_better': True, 'teacher_cheap': False}


def go(out: Path, transport=None) -> int:
    from tests.script_eval import real_scripts as rs
    from vp.ledger import shared
    from vp.scripting.adapters import OPENROUTER_CHECKER, CountedModel
    from vp.scripting.thread import jumps
    os.environ.update(VP_M1_PROVIDER='openrouter', VP_M1_MODEL=sample.LUNA, VP_NETWORK_POLICY='allow_listed')
    out.mkdir(parents=True)
    replies, start = {}, shared.status(400, 300)['total_minor']
    judge = CountedModel(rs._MemoryContext(sample.RUN, transport), 'openrouter', OPENROUTER_CHECKER)
    plain = judge.ask
    def ask(step, system, user):
        replies[name] = plain(step, system, user); (out / 'replies.json').write_text(json.dumps(replies, ensure_ascii=False, indent=1), encoding='utf-8')
        return replies[name]
    judge.ask = ask
    right = 0
    for name, jumpy in JUMPS.items():
        marks = jumps({s['sentence_id']: s['text'] for part in TEXTS[name]['segments'] for s in part['sentences']}, judge)
        right += bool(marks) == jumpy
        print(f"{name}: owner {'jumps' if jumpy else 'fine'}, judge marks {len(marks)}", *(f'\n   {m.item_id} {m.reason}\n      {m.text}' for m in marks))
    print(f"{right} of 3 as the owner; {shared.status(400, 300)['total_minor'] - start} cents")
    return 0


def rehearse() -> int:
    import httpx
    from vp.ledger import shared
    real = shared.SPEND_DB_PATH; before = real.stat().st_mtime_ns if real.exists() else 0
    folder = Path(tempfile.mkdtemp(prefix='rehearsal_'))
    shared.SPEND_DB_PATH = folder / 'spend.db'; shared.init(by='rehearsal')
    (folder / f'{sample.RUN}.json').write_text(json.dumps({'provider': 'openrouter', 'max_budget_minor': sample.LIMIT, 'currency': 'USD', 'purpose': 'rehearsal', 'approved_by': 'nobody, rehearsal', 'expires_at': '2099-01-01T00:00:00+00:00'}))
    os.environ.update(VP_RUN_APPROVALS_DIR=str(folder), OPENROUTER_API_KEY='sk-or-rehearsal')
    reply = {'question': 'q', 'answer': 'a', 'items': [{'id': 's03', 'reason': 'made up'}]}
    done = go(folder / 'out', httpx.MockTransport(lambda r: httpx.Response(200, json={'model': json.loads(r.content)['model'], 'choices': [{'message': {'content': json.dumps(reply)}}], 'usage': {'cost': 0.004}})))
    assert (real.stat().st_mtime_ns if real.exists() else 0) == before, 'the real spend record was touched'
    print('REHEARSAL', folder); return done


if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) == 2 else ''
    if mode == '--rehearse': raise SystemExit(rehearse())
    if mode not in ('--check', '--paid'): raise SystemExit(__doc__)
    found = sample.problems()
    print('\n'.join('STOP: ' + f for f in found) or 'Ready.')
    if found or mode == '--check': raise SystemExit(2 if found else 0)
    os.environ.update(VP_RUN_APPROVALS_DIR=str(sample.APPROVALS), OPENROUTER_API_KEY=sample.key())
    raise SystemExit(go(sample.OUT))
