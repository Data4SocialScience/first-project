"""The picture trial: only the picture step, three topics, the real model and the real library.

    trial.py rehearse              free: made-up answers, no network, own temporary records
    trial.py real <approval id>    PAID. Only after the owner's own yes in the Visuals chat.

real needs E:/content-engine/coordination/approvals/<approval id>.json with at most 25 cents, written after
that yes. One approval counts for all three topics; the program itself refuses the question that would pass it.
Start it through pc_turn.py. Everything is kept in runs/<approval id>; the same start again goes on
from there and pays no answered question twice.
"""
import collections, io, json, os, re, sys, tempfile, time, traceback
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

REAL = sys.argv[1:2] == ['real']
if not REAL and sys.argv[1:] != ['rehearse'] or REAL and len(sys.argv) != 3: sys.exit(__doc__)
HERE = Path(__file__).resolve().parent; PROOF = HERE.parent / 'subject_proof'; CODE = Path('E:/content-engine/work/visuals')
MOST_CENTS, MOST_SEARCHES = 25, 150
sys.path[:0] = [str(CODE / 'src'), str(PROOF)]
os.chdir(PROOF); from topics import TOPICS  # noqa: E402  reads its files from there
saved = {n: json.loads((PROOF / f'scores_{n}.json').read_text(encoding='utf-8')) for n in TOPICS}
web = json.loads((PROOF / 'run_searches.json').read_text(encoding='utf-8')) | json.loads((PROOF / 'web.json').read_text(encoding='utf-8'))
RUN_ID = sys.argv[2] if REAL else 'job_rehearsal'
work = Path('E:/content-engine/runs') / RUN_ID if REAL else Path(tempfile.mkdtemp(prefix='trial_'))
os.environ.update(VP_NETWORK_POLICY='allow_listed', VP_M1_PROVIDER='openrouter', VP_PICTURE_DIRECTION='on', VP_COVERR='off',
    PEXELS_API_KEY='', COVERR_API_KEY='', VP_JOBS_REGISTRY_DIR=str(work))
hidden = []
if REAL:
    approvals = Path('E:/content-engine/coordination/approvals'); file = approvals / f'{RUN_ID}.json'
    if not file.is_file(): sys.exit('No approval file: the owner has not said yes, or it is not written down yet.')
    said = json.loads(file.read_text(encoding='utf-8'))
    if said['provider'] != 'openrouter' or said['max_budget_minor'] > MOST_CENTS or 'picture trial' not in said['purpose'].lower():
        sys.exit('This approval is not for the picture trial with at most 25 cents.')
    for name in ('OPENROUTER_API_KEY', 'PIXABAY_API_KEY'):
        found = [v.strip().strip('"\'') for n, s, v in (line.strip().removeprefix('export ').partition('=')
            for line in open('E:/content-engine/keys/keys.env', encoding='utf-8-sig')) if s and n.strip() == name]
        if len(found) != 1 or not found[0]: sys.exit(f'{name}: expected one entry, found {len(found)}')
        os.environ[name] = found[0]; hidden.append(found[0])
else:
    import socket
    def no_network(*a, **k): raise OSError('the rehearsal has no network')
    socket.socket.connect = no_network; socket.create_connection = no_network; socket.getaddrinfo = no_network
    approvals = work / 'approvals'; approvals.mkdir(); os.environ.update(OPENROUTER_API_KEY='x', PIXABAY_API_KEY='x')
    (approvals / f'{RUN_ID}.json').write_text(json.dumps({'provider': 'openrouter', 'max_budget_minor': MOST_CENTS, 'currency': 'USD',
        'purpose': 'rehearsal of the picture trial, nothing is paid', 'approved_by': 'nobody: nothing is paid', 'expires_at': '2099-01-01T00:00:00+00:00'}))
os.environ['VP_RUN_APPROVALS_DIR'] = str(approvals); work.mkdir(exist_ok=True)

class Clean(io.TextIOBase):  # no key ever reaches the screen or a log
    def __init__(self, out): self.out = out
    def write(self, text):
        for key in hidden: text = text.replace(key, '[key]')
        return self.out.write(text)
    def flush(self): self.out.flush()
for out in (sys.stdout, sys.stderr): out.reconfigure(encoding='utf-8')
sys.stdout, sys.stderr = Clean(sys.stdout), Clean(sys.stderr)

from vp.ledger import shared
real_record = shared.SPEND_DB_PATH; before = real_record.stat().st_mtime_ns if real_record.exists() else None
if not REAL: shared.SPEND_DB_PATH = work / 'spend.db'; shared.init(by='rehearsal')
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

searches = collections.Counter(); topic_now = ['']
ask_library = pixabay.ProviderHTTPClient.request_json
def counted(self, method, url, **k):
    if str(url).startswith('https://pixabay.com/api/'):
        if sum(searches.values()) >= MOST_SEARCHES: raise SystemExit(f'stopped: {MOST_SEARCHES} searches')
        searches[topic_now[0]] += 1
    return ask_library(self, method, url, **k)
pixabay.ProviderHTTPClient.request_json = counted

# ---- the rehearsal's other side: the same answers as in the free proof
COST = {'direct': .0009, 'rethink': .0004, 'compare': .0031, 'film': .0008, 'describe': .0014, 'judge': .0015, 'alone': .003}  # video 1
kinds = collections.Counter()
def answer(prompt, images):
    name = topic_now[0]; scores = saved[name]; g = lambda shot, clip: [*scores.get(shot, {}).get(clip, [9, True]), ''][:3]
    if 'You are the picture editor' in prompt: return ('rethink', {'shots': []}) if 'still open' in prompt else ('direct', TOPICS[name][3])
    if 'You choose the clips for several shots' in prompt:
        rows = []
        for part in prompt.split('Shot id: ')[1:]:
            shot = json.loads(part.splitlines()[0]); ids = [json.loads(c) for c in re.findall(r'^Candidate id: (.*)$', part, re.M)]
            rows.append({'id': shot, 'reviews': [{'id': c, 'score': g(shot, c)[0], 'obviously_else': 'E' in g(shot, c)[2], 'setting_ok': 's' not in g(shot, c)[2],
                'against_words': 'A' in g(shot, c)[2], 'mood_ok': 'm' not in g(shot, c)[2], 'shot_size': 'medium', 'shows_subject': bool(g(shot, c)[1]),
                'drawn': False, 'suits_viewers': 'p' in g(shot, c)[2]} for c in ids]})
        return 'compare', {'shots': rows}
    if 'Candidate ids in image order' in prompt: return 'alone', {'reviews': []}
    if 'These pictures follow each other' in prompt: return 'film', {'outside': []}
    ids = [json.loads(x) for x in re.findall(r'^(?:Clip|Item) id: (.*)$', prompt, re.M)]
    if 'say only what is really' in prompt: return 'describe', {'clips': [{'id': c, 'things': 'x'} for c in ids]}
    import base64
    clips = [base64.b64decode(i).decode('utf-8', 'replace') for i in images]
    return 'judge', {'items': [{'id': s, 'shows': 'thing' if g(s, c)[0] >= 7 else 'none', 'different_thing': False, 'against_words': 'A' in g(s, c)[2],
        'text_card': False, 'brand': 'b' in g(s, c)[2], 'reason': 'rehearsal', 'subject_visible': bool(g(s, c)[1])} for s, c in zip(ids, clips[::3])]}
unknown = collections.Counter()
def missing(q): unknown[topic_now[0], q['q'][0]] += 1; return []
def handler(request):
    if request.url.host == 'openrouter.ai':
        parts = json.loads(request.content)['messages'][0]['content']
        kind, data = answer('\n'.join(p['text'] for p in parts if p['type'] == 'text'), [p['image_url']['url'].split(',', 1)[1] for p in parts if p['type'] == 'image_url'])
        kinds[kind] += 1
        return httpx.Response(200, json={'model': 'openai/gpt-6-luna', 'choices': [{'message': {'content': json.dumps(data)}}], 'usage': {'cost': COST[kind]}})
    if request.url.host == 'pixabay.com' and request.url.path.startswith('/api'):
        q = parse_qs(urlsplit(str(request.url)).query); kind = 'videos' if '/videos/' in request.url.path else 'photos'
        return httpx.Response(200, json={'hits': web[k] if (k := '|'.join([kind, q['page'][0], q.get('video_type', [''])[0], q['q'][0]])) in web else missing(q)})
    if 'openverse' in request.url.host: return httpx.Response(200, json={'results': []})
    return httpx.Response(200, content=str(request.url).encode())
if not REAL:
    pixabay.stock_video_has_motion = lambda data: True; pixabay._shown_frames = lambda data, *a, **k: (data, data, data)

class Context:
    tenant_id = 'tenant_default'; job_id = RUN_ID; stage_ctx = None
    def __init__(self, folder):
        self.folder = folder; folder.mkdir(exist_ok=True); self.data = {}
        self.extra = {'run_id': RUN_ID} | ({} if REAL else {'http_transport': httpx.MockTransport(handler)})
    def write_artifact(self, data, media_type='application/json', **k):
        n = f'art_{len(self.data)}'; clip = str((k.get('exact_params') or {}).get('provider_clip_id', ''))
        self.data[n] = data if REAL else clip.encode()
        if REAL: (self.folder / f"{n}_{re.sub('[^0-9A-Za-z]', '', clip)}.{media_type.split('/')[-1]}").write_bytes(data)
        return ArtifactRef(artifact_id=n, tenant_id=self.tenant_id, object_key=n, sha256='0' * 64, media_type=media_type)
    def read_bytes(self, n): return self.data[n]

cfg = Config(str(CODE / 'alembic.ini')); cfg.set_main_option('script_location', str(CODE / 'src/vp/db/migrations'))
url = f"sqlite:///{(work / 'jobs.db').as_posix()}"; cfg.set_main_option('sqlalchemy.url', url); os.environ['VP_DATABASE_URL'] = url
command.upgrade(cfg, 'head'); session = Session(make_engine(url), expire_on_commit=False)
if session.get(Job, RUN_ID) is None: session.add(Job(id=RUN_ID, tenant_id='tenant_default', state='running', format='long_form')); session.commit()
targets = resolve_targets(load_targets_document(CODE / 'config' / 'targets.yaml'), fmt='long_form')
LedgerService.register_for_job(RUN_ID, LedgerService(session, targets, job_id=RUN_ID))

def paid():
    rows = session.query(LedgerEntry).filter(LedgerEntry.provider_id == 'openrouter').all()
    return len(rows), sum(int(m[1]) for e in rows if (m := re.search(r'exact cost (\d+) millionths', e.evidence or ''))) / 1e6, sum(e.settled_minor or 0 for e in rows)
report = {}
for name, (topic, audience, scenes, _, aspect) in TOPICS.items():
    topic_now[0] = name; ctx = Context(work / name); started = time.monotonic(); had = paid(); row = {'topic': topic}
    try:
        found = pixabay.PixabayStock(ctx).execute(StockSearchRequest(tenant_id='tenant_default', job_id=RUN_ID, queries=('x',), scenes=scenes,
            aspect_ratio=aspect, params={'video_about': {'topic': topic} | ({'audience': audience} if audience else {})}))
        row['clips'] = {c.scene_id: [c.provider_clip_id, c.visual_score, c.grade, c.media_kind] for c in found['candidates']}
        row['metrics'] = {m.code: m.detail for m in found['metrics']}
    except PipelineFailure as exc: row['stopped'] = exc.message
    now = paid(); row |= {'questions': now[0] - had[0], 'exact_cents': round(now[1] - had[1], 2), 'searches': searches[name], 'seconds': round(time.monotonic() - started)}
    report[name] = row; (work / 'report.json').write_text(json.dumps(report, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
    print(name, {k: v for k, v in row.items() if k not in ('clips', 'metrics')}, 'subject', (row.get('metrics') or {}).get('subject_shown'))
print('all: questions, exact cents, booked cents', paid(), 'searches', sum(searches.values()), dict(kinds), 'searches with no saved answer', sum(unknown.values()), work)
if not REAL: assert before == (real_record.stat().st_mtime_ns if real_record.exists() else None) or print('note: the real spend record changed meanwhile (another program)')
sys.stdout.flush(); os._exit(0)
