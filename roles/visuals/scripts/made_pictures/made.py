"""The test of made pictures: ten pictures, and does the model see poor and rich, man and woman?

    made.py rehearse              free: made-up answers, no network, own temporary records
    made.py real <approval id>    PAID, at most 150 cents. Only after the owner's own words in the Visuals chat.
    made.py sheet <run folder>    free: the test sheet, old picture against made one, mixed

A real run makes the 10 pictures and asks nothing. The people check (6 questions on 24 known pictures, asked twice, and
2 on the made ones) runs only with PEOPLE=1, and that only after the owner's own yes to it. Then Visuals looks. A second try only for named numbers: AGAIN=3,7 made.py real <approval id>.
Never a third. The same start again pays nothing twice. Start it through pc_turn.py.

Fixed rules are in orders.py. The approval check, the key, the records and the booking are those of trial.py and of
the program: each picture is reserved at 8 cents and booked at what OpenRouter reports.
"""
import hashlib, json, os, sys
from pathlib import Path
MADE = Path(__file__).resolve().parent; sys.path.insert(0, str(MADE))
from orders import ORDERS, PEOPLE, order_text, people_question
TEXTS = {n: order_text(what) for n, _, _, what, _, _ in ORDERS}  # stops here at any name
MODEL, RESERVE, MOST = 'google/gemini-nano-banana-3', 8, 150

if sys.argv[1:2] == ['sheet'] and len(sys.argv) == 3:
    import cv2, random, secrets
    run = Path(sys.argv[2]); out = run / 'sheet'; out.mkdir(exist_ok=True); rnd = random.Random(secrets.randbits(64))
    sides = ['made'] * 5 + ['real'] * 5; rnd.shuffle(sides); key = {}; items = []
    def put(path, name):  # the same size and the same file kind for both, so that nothing gives it away
        m = cv2.imread(str(path)); s = max(1376 / m.shape[1], 768 / m.shape[0]); m = cv2.resize(m, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
        y, x = (m.shape[0] - 768) // 2, (m.shape[1] - 1376) // 2; cv2.imwrite(str(out / name), m[y:y + 768, x:x + 1376], [1, 88])
    for (n, part, (ur, en), _, real, _), first in zip(ORDERS, sides):
        tries = sorted((run / 'pictures').glob(f'{n}_*.png')); files = {'made': tries[-1], 'real': MADE / 'real' / f'{real}.jpg'}
        key[str(n)] = {'A': first, 'B': 'real' if first == 'made' else 'made', 'try': len(tries)}
        for side in 'AB': put(files[key[str(n)][side]], f'{n}{side}.jpg')
        items.append({'id': str(n), 'title': 'Which picture fits these words better?', 'words': ur, 'words_en': en,
            'media': [{'label': s, 'file': f'{n}{s}.jpg'} for s in 'AB'], 'ask': [
            {'id': 'better', 'q': 'Which one fits better?', 'type': 'choice', 'options': ['A', 'B', 'The same', 'Neither is good']},
            {'id': 'false', 'q': 'Does one of them look false or artificial?', 'type': 'choice', 'options': ['No', 'A', 'B', 'Both']},
            {'id': 'why', 'q': 'What disturbs you most?', 'type': 'text'}]})
    (out / 'sheet.json').write_text(json.dumps({'title': 'Which pictures fit the people and the words?', 'minutes': 6, 'from': 'Visuals',
        'intro': 'Each page shows two still pictures for the same words. Some pictures are made by a computer; we do not say which. Please judge as a viewer, quickly and by feeling.',
        'items': items, 'overall': [{'id': 'allow', 'q': 'May computer-made pictures of ordinary people be used where no real clip fits?', 'type': 'choice',
        'options': ['Yes', 'Yes, but the client must agree first', 'No']}, {'id': 'note', 'q': 'Anything else?', 'type': 'text'}]}, ensure_ascii=False, indent=1), encoding='utf-8')
    (out / 'key.json').write_text(json.dumps(key, indent=1), encoding='utf-8'); print('written', out, '- key.json stays with Visuals'); sys.exit()

HEAD = MADE.parent / 'subject_trial' / 'trial.py'; text = HEAD.read_text(encoding='utf-8')
for old, new in {"HERE = Path(__file__)": f"HERE = Path({str(HEAD)!r})", "MOST_CENTS, MOST_SEARCHES = 25, 150": f"MOST_CENTS, MOST_SEARCHES = {MOST}, 0",
        "Path('E:/content-engine/work/visuals')": "Path('E:/content-engine/work/visuals-people')", "'picture trial' not in": "'made pictures' not in",
        "for the picture trial with at most 25 cents": "for the test of made pictures with at most 150 cents", "rehearsal of the picture trial": "rehearsal of the test of made pictures"}.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new)
exec(compile(text.split('report = {}\n')[0], 'trial.py', 'exec'))
import base64
from vp.providers import openrouter
from vp.providers.config import get_provider_config

# ---- the rehearsal's other side
import cv2, numpy as np
sent = []
def handler(request):
    body = json.loads(request.content); sent.append((request.url.path, body))
    if request.url.path.endswith('/images'):
        png = cv2.imencode('.png', np.full((1536, 2752, 3), 40 + 10 * (len(sent) % 20), np.uint8))[1].tobytes()
        return httpx.Response(200, json={'created': 1, 'data': [{'b64_json': base64.b64encode(png).decode(), 'media_type': 'image/png'}], 'usage': {'cost': .0512}})
    prompt = body['messages'][0]['content'][0]['text']; ids = json.loads(prompt.rsplit('Ids in picture order: ', 1)[1])
    return httpx.Response(200, json={'model': 'openai/gpt-6-luna', 'choices': [{'message': {'content': json.dumps({'pictures': [{'id': i, 'people_fit': 'yes'} for i in ids]})}}], 'usage': {'cost': .002}})

people = os.environ.get('PEOPLE') == '1'
ctx = Context(work / 'made'); (work / 'pictures').mkdir(exist_ok=True)
again = [int(n) for n in os.environ.get('AGAIN', '').split(',') if n]
if not set(again) <= set(TEXTS): sys.exit('AGAIN: only the numbers 1 to 10')
if not REAL:  # rehearse the stop at the limit (LIMIT=20) and the second try (AGAIN=3,7)
    MOST = int(os.environ.get('LIMIT', MOST))
    for n in again: cv2.imwrite(str(work / 'pictures' / f'{n}_1.png'), np.full((768, 1376, 3), 90, np.uint8))
service = pixabay.ProviderHTTPClient(allowed_hosts=('openrouter.ai',), run_id=RUN_ID)._get_ledger()
left = int(shared.status(*service._owner_daily_limits())['left_minor']); need = MOST - paid()[2]
if REAL and left < need + 10: sys.exit(f'Not started: {left} cents are left today, this needs {need} and 10 to spare. Passing the limit of the day would stop every session.')

def question(note, pictures, name):
    ids = [str(i) for i in pictures]
    prompt = people_question(note, ids); images = [base64.b64encode(p).decode('ascii') for p in pictures.values()]
    status, content = pixabay.stock_vision_text(ctx, prompt=prompt, images=images, idempotency_key=f'people_{name}:' + hashlib.sha256((name + prompt + ''.join(images)).encode()).hexdigest(), max_tokens=4000)
    (work / f'people_{name}.txt').write_text(content, encoding='utf-8')
    try: return {str(r['id']): r for r in json.loads(content)['pictures']} if status == 200 else {}
    except (ValueError, KeyError, TypeError): return {}
def small(path): m = cv2.imread(str(path)); return cv2.imencode('.jpg', cv2.resize(m, (768, 432), interpolation=cv2.INTER_AREA), [1, 90])[1].tobytes()

out = {'people': {}, 'pictures': {}}; right = asked = same = 0
if people and not again:
    for q, (note, clips) in enumerate(PEOPLE.items()):
        shown = {c: small(MADE / 'real' / f'{c}.jpg') for c, _ in clips}; two = [question(note, shown, f'{q}{t}') for t in 'ab']
        for clip, truth in clips:
            said = [a.get(str(clip), {}).get('people_fit') for a in two]; want = {'y': 'yes', 'n': 'no', '0': 'nobody'}[truth]
            right += sum(s == want for s in said); asked += 2; same += said[0] == said[1]
            out['people'][f'{note} | {clip}'] = {'truth': want, 'said': said}
    print('people: right', right, 'of', asked, '- both times the same', same, 'of', asked // 2)

def make(n, attempt):
    """One picture. Sent once; what may have been paid is never sent again by itself."""
    file = work / 'pictures' / f'{n}_{attempt}.png'
    if file.exists(): return file
    if paid()[2] + RESERVE > MOST: raise SystemExit('stopped: the money of this test is used up')
    cfg = get_provider_config('openrouter'); client = pixabay.ProviderHTTPClient(allowed_hosts=cfg.allowed_hosts, redirect_policy='deny', run_id=RUN_ID, transport=ctx.extra.get('http_transport'))
    body = {'model': MODEL, 'prompt': TEXTS[n], 'n': 1, 'resolution': '2K', 'aspect_ratio': '16:9', 'provider': {'only': ['google-vertex/global'], 'allow_fallbacks': False, 'data_collection': 'deny'}}
    call = openrouter._send(client, f"{cfg.base_url.rstrip('/')}/images", os.environ['OPENROUTER_API_KEY'], body, f'made_{n}_{attempt}:' + hashlib.sha256(TEXTS[n].encode()).hexdigest()[:24], RESERVE)
    data = call.json().get('data') if call.status == 200 else None
    if not data or not data[0].get('b64_json'): print(n, 'no picture, status', call.status); return None
    raw = base64.b64decode(data[0]['b64_json']); m = cv2.imdecode(np.frombuffer(raw, np.uint8), 1); cv2.imwrite(str(file), m); print(n, attempt, m.shape, 'cents so far', paid()[1:]); return file
for n in again or TEXTS:
    tries = len(list((work / 'pictures').glob(f'{n}_*.png')))
    if again and tries != 1: print(n, 'has', tries, 'tries: nothing ordered'); continue
    make(n, 2 if again else 1)
for part in (ORDERS[:5], ORDERS[5:]):  # one note for each picture: is it what was meant?
    mine = {o[0]: sorted((work / 'pictures').glob(f'{o[0]}_*.png')) for o in part}; mine = {n: small(f[-1]) for n, f in mine.items() if f}
    note = 'other people for each picture, by its id: ' + json.dumps({str(o[0]): o[5] for o in part if o[0] in mine})
    if mine and people: out['pictures'] |= question(note, mine, f"made{part[0][0]}{'_2' if again else ''}")
total = paid(); print('paid (rows, exact cents, booked cents)', total, 'pictures', len(list((work / 'pictures').glob('*.png'))), work)
(work / ('second.json' if again else 'first.json')).write_text(json.dumps(out | {'right': right, 'asked': asked, 'paid': total}, indent=1, ensure_ascii=False), encoding='utf-8')
if not REAL:
    want = (len(again), len(again) + (2 if people else 0)) if again else (10, 18 if people else 10)
    assert ([p for p, _ in sent].count('/api/v1/images'), len(sent)) == want and total[2] <= MOST, (len(sent), total)
    assert all(b['provider']['only'] and b['provider']['data_collection'] == 'deny' for _, b in sent)
    print('rehearsal:', want[0], 'pictures,', len(sent) - want[0], 'questions, no network, nothing paid')
sys.stdout.flush(); os._exit(0)
