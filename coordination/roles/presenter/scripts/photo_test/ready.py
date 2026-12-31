"""Free, read-only: login, storage, price, model files, no such job yet. Sends nothing."""
import json, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from presenter_jobs.plan import PINS
from presenter_jobs.hub import HuggingFace
hub = HuggingFace('razadeve', 'latentsync16-canary-storage')
def head(url):
    with urllib.request.urlopen(urllib.request.Request(url, method='HEAD'), timeout=30) as r: return r.status, r.headers.get('Content-Length')
def attempt(f):
    try: return f()
    except Exception as e: return f'PROBLEM {type(e).__name__}: {str(e)[:200]}'
work = {'price, login, private storage': lambda: hub.check('a100-large')}
plan = Path(__file__).parent / 'people/man-blue-suit/photo/plan.json'
if plan.exists(): work['first job already there'] = lambda: hub.find(json.loads(plan.read_text())['identity'])
for e in ('liveportrait', 'tbdub'):
    pin = PINS['engines'][e]; work[e + ' code'] = lambda u=pin['source']['url']: head(u)
    for m in pin['models']: work[f"{e} {m['file'][-40:]}"] = lambda m=m: head(f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{m['file']}")
with ThreadPoolExecutor(6) as pool:
    for k, v in zip(work, pool.map(attempt, work.values())): print(k, '->', v)
