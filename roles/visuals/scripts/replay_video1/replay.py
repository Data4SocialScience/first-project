"""The clip step of test video 1 once more, free: real code, real booking in a temporary folder,
saved answers and files with the delays they really had. The network is blocked.

    replay.py <code folder> <things at once> <result.json> [speed]      speed 10: delays ten times shorter

Two results are the same choice when compare.py says so. Measure time only with pc_turn.py --alone.
"""
import base64, collections, hashlib, json, os, re, socket, sqlite3, sys, tempfile, threading, time
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

code, at_once, result = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]).resolve()
speed = float(sys.argv[4]) if len(sys.argv) > 4 else 1.0
RUN = Path('E:/content-engine/runs/test-video-1/20261229-012433')
HERE = Path(__file__).resolve().parent
work = Path(tempfile.mkdtemp(prefix='replay_'))
sys.path.insert(0, str(code / 'src'))

def no_network(*a, **k): raise OSError('the replay has no network')
socket.socket.connect = no_network; socket.create_connection = no_network; socket.getaddrinfo = no_network

(work / 'approvals').mkdir()
RUN_ID = 'job_replay'
os.environ.update(VP_RUN_APPROVALS_DIR=str(work / 'approvals'), VP_NETWORK_POLICY='allow_listed', VP_M1_PROVIDER='openrouter',
    OPENROUTER_API_KEY='replay', PIXABAY_API_KEY='replay', PEXELS_API_KEY='', COVERR_API_KEY='', VP_COVERR='off',
    VP_PICTURE_DIRECTION='on', VP_PICTURES_AT_ONCE=at_once, VP_JOBS_REGISTRY_DIR=str(work))
(work / 'approvals' / f'{RUN_ID}.json').write_text(json.dumps({'provider': 'replay', 'max_budget_minor': 300, 'currency': 'USD',
    'purpose': 'free replay, no real call', 'approved_by': 'nobody: nothing is paid', 'expires_at': '2099-01-01T00:00:00Z'}))

from vp.ledger import shared
real_record = shared.SPEND_DB_PATH; before = real_record.stat().st_mtime if real_record.exists() else None
shared.SPEND_DB_PATH = work / 'spend.db'; shared.init(by='replay')
import httpx
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import StockSearchRequest
from vp.db.models import Job, LedgerEntry
from vp.db.session import make_engine
from vp.failures import PipelineFailure
from vp.ledger.service import LedgerService
from vp.profiles.targets import load_targets_document, resolve_targets
from vp.providers import pixabay

# ---- what was saved
def saved_files():
    cache = HERE / 'index.json'
    if cache.exists(): return json.loads(cache.read_text())
    found = {}
    for path in sorted((RUN / 'provider_calls').iterdir(), key=lambda p: p.stat().st_mtime):
        head = path.open(encoding='utf-8').read(3000)
        url = json.loads(re.search(r'"url": (".*?")', head).group(1))
        if 'openrouter' in url: continue
        took = float(re.search(r'"elapsed_s": ([\d.]+)', head).group(1))
        found[name_of(url)] = [path.name, took]
    cache.write_text(json.dumps(found)); return found
def name_of(url):
    parts = urlsplit(url); q = parse_qs(parts.query)
    if parts.path.startswith('/api'): return '|'.join([parts.path, *(q.get(k, [''])[0] for k in ('q', 'page', 'video_type'))])
    return parts.hostname + parts.path
saved = saved_files()

COPY = work / 'jobs_copy.db'; COPY.write_bytes((RUN / 'jobs.db').read_bytes())
answers = collections.defaultdict(list); reviews = {}; per_shot = collections.defaultdict(lambda: collections.defaultdict(list))
with sqlite3.connect(COPY) as db:
    rows = db.execute("select idempotency_key from ledger_entries where provider_id='openrouter' and idempotency_key like 'picture-%' "
        "and created_at>='2026-12-29 21:41' and created_at<'2026-12-29 21:53' order by created_at").fetchall()
for (key,) in rows:
    kind = key.split(':')[0].removeprefix('picture-')
    call = json.loads((RUN / 'provider_calls' / (hashlib.sha256(f'tenant_default\n{key}'.encode()).hexdigest() + '.json')).read_text())
    body = json.loads(base64.b64decode(call['body_b64'])); text = body['choices'][0]['message']['content']; data = json.loads(text)
    answers[kind].append((text, call['elapsed_s'], body['usage']['cost']))
    for shot in data.get('shots', []) if kind == 'compare' else []:
        for r in shot['reviews']: reviews[shot['id'], str(r['id'])] = r
    for item in data.get('clips', data.get('items', [])) if kind in ('describe', 'judge') else []: per_shot[kind][item['id']].append(item)
mean = {k: (sum(a[1] for a in v) / len(v), sum(a[2] for a in v) / len(v)) for k, v in answers.items()}

# ---- the other side
lock = threading.Lock(); log = {'questions': collections.Counter(), 'files': collections.Counter(), 'missing': collections.Counter()}
turn = collections.Counter(); given = {}; now = collections.Counter(); most = collections.Counter(); kinds = collections.Counter()
def answer(prompt):
    if 'You are the picture editor' in prompt: return ('rethink', answers['rethink'][0][0]) if 'still open' in prompt else ('direct_0', answers['direct_0'][0][0])
    if 'You choose the clips for several shots' in prompt:
        out = []
        for part in prompt.split('Shot id: ')[1:]:
            shot = json.loads(part.splitlines()[0]); ids = [json.loads(c) for c in re.findall(r'^Candidate id: (.*)$', part, re.M)]
            out.append({'id': shot, 'reviews': [reviews.get((shot, c)) or {'id': c, 'score': 4, 'obviously_else': False, 'setting_ok': True,
                'against_words': False, 'mood_ok': True, 'shot_size': 'medium'} for c in ids]})
            log['missing']['review'] += sum((shot, c) not in reviews for c in ids)
        return 'compare', json.dumps({'shots': out})
    if 'Candidate ids in image order' in prompt: return 'compare', '{"reviews": []}'
    if 'These pictures follow each other' in prompt: return 'film', answers['film'][0][0]
    kind = 'describe' if 'say only what is really' in prompt else 'judge'
    items = []
    for shot in [json.loads(x) for x in re.findall(r'^(?:Clip|Item) id: (.*)$', prompt, re.M)]:
        known = per_shot[kind][shot]; n = turn[kind, shot]; turn[kind, shot] += 1
        items.append(known[min(n, len(known) - 1)] if known else {'id': shot, 'shows': 'thing', 'things': 'a thing', 'different_thing': False,
            'against_words': False, 'text_card': False, 'brand': False, 'reason': 'not saved'})
    return kind, json.dumps({'clips' if kind == 'describe' else 'items': items})
def handler(request):
    url = str(request.url); model = request.url.host == 'openrouter.ai'; name = 'question' if model else 'file'
    with lock:
        now[name] += 1; most[name] = max(most[name], now[name])
        if model:
            digest = hashlib.sha256(request.content).hexdigest(); log['questions'][digest] += 1
            content = json.loads(request.content)['messages'][0]['content']
            prompt = '\n'.join(p['text'] for p in content if p['type'] == 'text')
            if digest not in given: given[digest] = answer(prompt)
            kind, text = given[digest]; kinds[kind] += 1; took, cost = mean[kind]
            response = httpx.Response(200, json={'model': 'openai/gpt-6-luna', 'choices': [{'message': {'content': text}}], 'usage': {'cost': cost}})
        else:
            key = name_of(url); log['files'][key] += 1; hit = saved.get(key)
            if hit: took = hit[1]
            else: log['missing'][key.split('|')[0][:40]] += 1; took = 0.5
    try:
        if not model:
            if hit:
                call = json.loads((RUN / 'provider_calls' / hit[0]).read_text(encoding='utf-8'))
                response = httpx.Response(200, content=base64.b64decode(call['body_b64']), headers={'content-type': call['headers'].get('content-type', '')})
            elif 'openverse' in url: response = httpx.Response(200, json={'results': []})
            elif '/api' in url: response = httpx.Response(200, json={'hits': []})
            else: response = httpx.Response(404)
        time.sleep(took / speed); return response
    finally:
        with lock: now[name] -= 1

# ---- the run
cfg = Config(str(code / 'alembic.ini')); cfg.set_main_option('script_location', str(code / 'src/vp/db/migrations'))
url = f'sqlite:///{(work / "job.db").as_posix()}'; cfg.set_main_option('sqlalchemy.url', url)
os.environ['VP_DATABASE_URL'] = url; command.upgrade(cfg, 'head')
session = Session(make_engine(url), expire_on_commit=False)
session.add(Job(id=RUN_ID, tenant_id='tenant_default', state='running', format='long_form')); session.commit()
targets = resolve_targets(load_targets_document(code / 'config' / 'targets.yaml'), fmt='long_form')
LedgerService.register_for_job(RUN_ID, LedgerService(session, targets, job_id=RUN_ID))
class Context:
    tenant_id = 'tenant_default'; job_id = RUN_ID; stage_ctx = None
    def __init__(self): self.data = {}; self.extra = {'run_id': RUN_ID, 'http_transport': httpx.MockTransport(handler)}
    def write_artifact(self, data, media_type='application/json', **k):
        n = f'art_{len(self.data)}'; self.data[n] = data
        return ArtifactRef(artifact_id=n, tenant_id=self.tenant_id, object_key=n, sha256='0' * 64, media_type=media_type)
    def read_bytes(self, n): return self.data[n]
scenes = json.loads((HERE.parent / 'subject_proof' / 'ai_scenes.json').read_text(encoding='utf-8'))
ctx = Context(); started = time.monotonic(); failure = ''; clips = []
try:
    found = pixabay.PixabayStock(ctx).execute(StockSearchRequest(tenant_id='tenant_default', job_id=RUN_ID, queries=('x',), aspect_ratio='16:9', scenes=scenes))
    clips = [(c.scene_id, c.provider_clip_id, c.grade, c.visual_score) for c in found['candidates']]
except PipelineFailure as exc: failure = exc.message
seconds = time.monotonic() - started
entries = session.query(LedgerEntry).filter(LedgerEntry.provider_id == 'openrouter').all()
exact = sum(int(m[1]) for e in entries if (m := re.search(r'exact cost (\d+) millionths', e.evidence or ''))) / 1e6
after = real_record.stat().st_mtime if real_record.exists() else None
assert before == after, 'the real spend record changed'
out = {'at_once': at_once, 'speed': speed, 'seconds': round(seconds, 1), 'failure': failure, 'clips': clips, 'checks': ctx.extra.get('stock_picture_checks'),
    'questions': dict(sorted(log['questions'].items())), 'files': dict(sorted(log['files'].items())), 'kinds': dict(kinds), 'missing': dict(log['missing']),
    'most_at_once': dict(most), 'booked': sum(e.settled_minor for e in entries), 'exact': round(exact, 3), 'states': dict(collections.Counter(e.state for e in entries))}
result.write_text(json.dumps(out, indent=1))
print({k: v for k, v in out.items() if k not in ('clips', 'checks', 'questions', 'files')}, 'questions', sum(out['questions'].values()), 'files', sum(out['files'].values()))
os._exit(0)
