"""Free, read-only: would both plans pass every check before the upload? Sends nothing."""
import json, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from presenter_jobs.plan import check_plan, media_hashes, PINS
from presenter_jobs.hub import HuggingFace
L = Path('private/lips-test'); word = json.loads((L/'owner_word.json').read_text(encoding='utf-8'))
covered = {f['sha256'] for f in word['files']}
hub = HuggingFace('razadeve', 'latentsync16-canary-storage')
def attempt(f):
    try: return f()
    except Exception as e: return f'PROBLEM {type(e).__name__}: {str(e)[:200]}'
def head(url):
    with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=30) as r: return r.status, r.headers.get('Content-Length')
work = {}
for e in ('tbdub', 'latentsync'):
    p = json.loads((L/f'plan-{e}.json').read_text(encoding='utf-8'))
    print(e, p['identity'][:12], 'plan:', attempt(lambda: 'valid' if check_plan(p) else ''),
          '| files not in word file:', [h[:12] for h in set(media_hashes(p)) - covered])
    work[f'{e} already at Hugging Face'] = lambda p=p: hub.find(p['identity'])
    work[f'{e} source'] = lambda e=e: head(PINS['engines'][e]['source']['url'])
work['price a100-large (login and private storage checked)'] = lambda: hub.check('a100-large')
work['face model'] = lambda: head(PINS['face_model']['url'])
work['jobs running now'] = lambda: [(r.get('id'), r.get('status')) for r in hub._json(['jobs', 'list', '--namespace', 'razadeve'])]
with ThreadPoolExecutor(4) as pool:
    for k, v in zip(work, pool.map(attempt, work.values())): print(k, '->', v)
