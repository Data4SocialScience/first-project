"""The test of two cheap picture models: which one shows our people and homes believably?

    two_models.py rehearse              free: made-up answers, no network, own temporary records
    two_models.py real <approval id>    PAID, at most 50 cents. Only after the owner's own words in the Visuals chat.
    two_models.py sheet <run folder>    free: the test sheet, two made pictures and the best real one, mixed

A real run makes the ten scenes of orders.py with both models: 20 wide pictures. The upright film is cut out of the wide
picture by the program, so the sheet shows three scenes cut upright as well; that costs nothing.
Then the program's own check (branch feat/pictures-know-their-words, with the new question "is it to be seen?") looks at
them and at the real ones, twice; at most 10 cents of the 50. A second try only for named ones:
AGAIN=recraft-3,flux-7 real <id>. Never a third. The same start again pays nothing twice.
Start it through pc_turn.py. Rules, approval, key, records and booking are those of orders.py, trial.py and the program.
"""
import hashlib, json, os, sys
from pathlib import Path
MADE = Path(__file__).resolve().parent; sys.path.insert(0, str(MADE))
from orders import ORDERS, order_text
MIDDLE = ' The main person or thing stands in the middle third of the wide picture, so that an upright cut still shows all of it.'
TEXTS = {n: order_text(what) + MIDDLE for n, _, _, what, _, _ in ORDERS}  # stops here at any name
MODELS = {'recraft': ('recraft/recraft-v4.1-flash-v2', 'recraft', {}),
          'flux': ('black-forest-labs/flux-3-image-klein', 'black-forest-labs', {'resolution': '2K', 'output_format': 'jpeg'})}  # 0.7 and 1.4 cents a picture
# Not meta/muse-image-2: Meta does not offer it in our region, and OpenRouter's terms (5.7) forbid going round that.
UPRIGHT = (3, 8, 9); RESERVE, MOST, MOST_CHECK = 2, 50, 10
ALL = [f'{m}-{n}' for m in MODELS for n in TEXTS]

def files(run, name): return sorted((run / 'pictures').glob(f'{name}_*.jpg'))
if sys.argv[1:2] == ['sheet'] and len(sys.argv) == 3:
    import cv2, random, secrets
    run = Path(sys.argv[2]); out = run / 'sheet'; out.mkdir(exist_ok=True); rnd = random.Random(secrets.randbits(64)); key = {}; items = []
    if (out / 'key.json').exists(): sys.exit('The sheet exists already; a new mix would make the old answers useless.')
    def put(path, name, wide=True):  # the same size and the same file kind for all, so that nothing gives one away
        W, H = (1376, 768) if wide else (576, 1024)
        m = cv2.imread(str(path)); s = max(W / m.shape[1], H / m.shape[0]); m = cv2.resize(m, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        y, x = (m.shape[0] - H) // 2, (m.shape[1] - W) // 2; cv2.imwrite(str(out / name), m[y:y + H, x:x + W], [1, 88])
    pages = [(n, '') for n in TEXTS] + [(n, 'u') for n in UPRIGHT]
    for n, u in pages:
        _, _, (ur, en), _, real, _ = ORDERS[n - 1]
        have = {m: files(run, f'{m}-{n}') for m in MODELS}; have = {m: f[-1] for m, f in have.items() if f} | {'real': MADE / 'real' / f'{real}.jpg'}
        if len(have) < 2: continue
        who = list(have); rnd.shuffle(who); key[f'{n}{u}'] = dict(zip('ABC', who)); sides = list('ABC'[:len(who)])
        for side, w in zip(sides, who): put(have[w], f'{n}{u}{side}.jpg', not u)
        items.append({'id': f'{n}{u}', 'title': 'Which picture fits these words best?' + (' (upright film)' if u else ''), 'words': ur, 'words_en': en,
            'media': [{'label': s, 'file': f'{n}{u}{s}.jpg'} for s in sides], 'ask': [
            {'id': 'better', 'q': 'Which one fits best?', 'type': 'choice', 'options': [*sides, 'None is good']},
            {'id': 'false', 'q': 'Does one look false, or not like our people and homes?', 'type': 'choice', 'options': ['No', *sides, 'More than one']},
            {'id': 'why', 'q': 'What disturbs you most?', 'type': 'text'}]})
    (out / 'sheet.json').write_text(json.dumps({'title': 'Which pictures fit the people and the words?', 'minutes': 8, 'from': 'Visuals',
        'intro': 'Each page shows still pictures for the same words. Some are made by a computer; we do not say which. Please judge as a viewer, quickly and by feeling.',
        'items': items, 'overall': [{'id': 'note', 'q': 'Anything else?', 'type': 'text'}]}, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'key.json').write_text(json.dumps(key, indent=1), encoding='utf-8'); print('written', out, len(items), 'pages - key.json stays with Visuals'); sys.exit()

HEAD = MADE.parent / 'subject_trial' / 'trial.py'; text = HEAD.read_text(encoding='utf-8')
for old, new in {"HERE = Path(__file__)": f"HERE = Path({str(HEAD)!r})", "MOST_CENTS, MOST_SEARCHES = 25, 150": f"MOST_CENTS, MOST_SEARCHES = {MOST}, 0",
        "Path('E:/content-engine/work/visuals')": "Path('E:/content-engine/work/visuals-parts')", "'picture trial' not in": "'two picture models' not in",
        "for the picture trial with at most 25 cents": "for the test of two picture models with at most 50 cents", "rehearsal of the picture trial": "rehearsal of the test of two picture models"}.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new)
exec(compile(text.split('report = {}\n')[0], 'trial.py', 'exec'))
import base64, functools
from vp.providers import openrouter
from vp.providers.config import get_provider_config
from vp.visuals import direct, judge

# ---- the rehearsal's other side. REFUSE=black-forest-labs: this maker refuses our rule about data
import cv2, numpy as np
sent = []
def handler(request):
    body = json.loads(request.content); sent.append((request.url.path, body))
    if request.url.path.endswith('/images'):
        if os.environ.get('REFUSE') == body['provider']['only'][0]: return httpx.Response(404, json={'error': {'message': 'No endpoints found matching your data policy'}})
        size = (1024, 1820, 3)
        raw = cv2.imencode('.png', np.full(size, 40 + 10 * (len(sent) % 20), np.uint8))[1].tobytes()
        return httpx.Response(200, json={'created': 1, 'data': [{'b64_json': base64.b64encode(raw).decode()}], 'usage': {'cost': .007 if 'recraft' in body['model'] else .014}})
    words = '\n'.join(p['text'] for p in body['messages'][0]['content'] if p['type'] == 'text'); ids = [json.loads(x) for x in re.findall(r'^(?:Clip|Item) id: (.*)$', words, re.M)]
    rows = {'clips': [{'id': i, 'things': 'x'} for i in ids]} if 'say only what is really' in words else {'items': [{'id': i, 'shows': 'thing', 'different_thing': False,
        'against_words': False, 'text_card': False, 'brand': False, 'words_visible': 'yes', 'reason': 'rehearsal'} for i in ids]}
    return httpx.Response(200, json={'model': 'openai/gpt-6-luna', 'choices': [{'message': {'content': json.dumps(rows)}}], 'usage': {'cost': .002}})

ctx = Context(work / 'made'); (work / 'pictures').mkdir(exist_ok=True)
again = [x for x in os.environ.get('AGAIN', '').split(',') if x]
if not set(again) <= set(ALL): sys.exit('AGAIN: only names like recraft-3 or flux-9')
if not REAL:  # rehearse the stop at the limit (LIMIT=20) and the second try (AGAIN=recraft-3)
    MOST = int(os.environ.get('LIMIT', MOST))
    for n in again: cv2.imwrite(str(work / 'pictures' / f'{n}_1.jpg'), np.full((768, 1376, 3), 90, np.uint8))
service = pixabay.ProviderHTTPClient(allowed_hosts=('openrouter.ai',), run_id=RUN_ID)._get_ledger()
left = int(shared.status(*service._owner_daily_limits())['left_minor']); need = MOST - paid()[2]
if REAL and left < need + 10: sys.exit(f'Not started: {left} cents are left today, this needs {need} and 10 to spare. Passing the limit of the day would stop every session.')

refused = set()
def make(name, attempt):
    """One picture. Sent once; what may have been paid is never sent again by itself."""
    file = work / 'pictures' / f'{name}_{attempt}.jpg'; maker, number = name.split('-')
    if file.exists() or maker in refused: return
    if paid()[2] + RESERVE > MOST: raise SystemExit('stopped: the money of this test is used up')
    model, provider, more = MODELS[maker]; text = TEXTS[int(number)]
    cfg = get_provider_config('openrouter'); client = pixabay.ProviderHTTPClient(allowed_hosts=cfg.allowed_hosts, redirect_policy='deny', run_id=RUN_ID, transport=ctx.extra.get('http_transport'))
    body = {'model': model, 'prompt': text, 'n': 1, 'aspect_ratio': '16:9', **more, 'provider': {'only': [provider], 'allow_fallbacks': False, 'data_collection': 'deny'}}
    began = time.monotonic()
    call = openrouter._send(client, f"{cfg.base_url.rstrip('/')}/images", os.environ['OPENROUTER_API_KEY'], body, f'made_{name}_{attempt}:' + hashlib.sha256(text.encode()).hexdigest()[:24], RESERVE)
    try: answer = call.json()
    except ValueError: answer = {}
    data = answer.get('data') if call.status == 200 else None
    if not data or not data[0].get('b64_json'):
        print(name, 'no picture, status', call.status, str((answer.get('error') or {}).get('message'))[:200])
        if call.status in (400, 403, 404): refused.add(maker)  # the same request would be refused every time
        return
    raw = base64.b64decode(data[0]['b64_json']); (work / 'as_received').mkdir(exist_ok=True); (work / 'as_received' / f'{name}_{attempt}').write_bytes(raw); m = cv2.imdecode(np.frombuffer(raw, np.uint8), 1); cv2.imwrite(str(file), m, [1, 95])
    print(name, attempt, m.shape, round(time.monotonic() - began, 1), 's, cents so far', paid()[1:])
for name in again or ALL:
    tries = len(files(work, name))
    if again and tries != 1: print(name, 'has', tries, 'tries: nothing ordered'); continue
    make(name, 2 if again else 1)

# ---- the program's own check, on the made pictures and on the real ones
def frame(path): m = cv2.imread(str(path)); s = 768 / m.shape[1]; return cv2.imencode('.jpg', cv2.resize(m, None, fx=s, fy=s, interpolation=cv2.INTER_AREA), [1, 90])[1].tobytes()
items = []
for name in again or ALL:
    n = int(name.split('-')[1])
    if f := files(work, name): items.append((name, f[-1], ORDERS[n - 1][2][0], ''))
if not again:
    items += [(f'real-{o[0]}', MADE / 'real' / f'{o[4]}.jpg', o[2][0], '') for o in ORDERS]
    items += [(x['id'], MADE / 'video_2' / x['file'], x['words'], x['topic']) for x in json.loads((MADE / 'video_2' / 'items.json').read_text(encoding='utf-8'))]
spent = paid()[2]; said = {}; turn = ''
def ask(prompt, images, kind):
    if paid()[2] - spent + 3 > MOST_CHECK or paid()[2] + 3 > MOST: print('check stopped: its money is used up'); return ''
    pictures = [base64.b64encode(p).decode('ascii') for p in images]
    status, content = pixabay.stock_vision_text(ctx, prompt=prompt, images=pictures, idempotency_key=f'words_{kind}{turn}:' + hashlib.sha256((turn + prompt + ''.join(pictures)).encode()).hexdigest(), max_tokens=4000)
    return content if status == 200 else ''
for turn in 'ab':
    for topic in sorted({x[3] for x in items}):
        some = [judge.Item(i, judge.Picture(i, (frame(p),)), judge.Line(words)) for i, p, words, t in items if t == topic]
        for i, one in direct.check(some, ask, topic).items(): said.setdefault(i, []).append([one.verdict.value, one.answers.get('words_visible'), one.answers.get('shows'), one.reason])
for i, rows in said.items(): print(i, '|', ' / '.join(f'{r[0]} {r[1]}' for r in rows), '|', rows[0][3][:110])
total = paid(); print('paid (rows, exact cents, booked cents)', total, 'pictures', len(list((work / 'pictures').glob('*.jpg'))), work)
(work / ('second.json' if again else 'first.json')).write_text(json.dumps({'said': said, 'refused': sorted(refused), 'paid': total}, indent=1, ensure_ascii=False), encoding='utf-8')
if not REAL:
    made = [b for p, b in sent if p.endswith('/images')]; print('rehearsal:', len(made), 'pictures,', len(sent) - len(made), 'questions, no network, nothing paid')
    assert total[2] <= MOST and all(b['provider']['only'] and b['provider']['data_collection'] == 'deny' for b in made) and len(made) <= (len(again) or len(ALL))
sys.stdout.flush(); os._exit(0)
