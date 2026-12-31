"""The smallest paid question: does the real model now name and see things a camera films?

    small.py rehearse              free: made-up answers, no network, own temporary records
    small.py real <approval id>    PAID, at most 6 cents. Only after the owner's own yes in the Visuals chat.

Six questions: the new editor question for AI, honey and prices, then one comparison, one description
and one check on preview pictures of clips that are already known. At most 24 free searches at Pixabay
(does the library have the things?). No video, no clip is loaded. Start it through pc_turn.py.
The start, the approval check, the key and the booking are those of trial.py.
"""
import hashlib, sys
from pathlib import Path
text = (Path(__file__).resolve().parent / 'trial.py').read_text(encoding='utf-8')
for old, new in {"MOST_CENTS, MOST_SEARCHES = 25, 150": "MOST_CENTS, MOST_SEARCHES = 6, 24", "Path('E:/content-engine/work/visuals')": "Path('E:/content-engine/work/visuals-brands')",
        "'picture trial' not in": "'small picture question' not in", "for the picture trial with at most 25 cents": "for the small picture question with at most 6 cents"}.items():
    assert text.count(old) == 1, old
    text = text.replace(old, new)
exec(compile(text.split('report = {}\n')[0], 'trial.py', 'exec'))
import base64
from vp.visuals import direct, subject
from vp.visuals.judge import Line

ctx = Context(work / 'small'); asked = []; out = {}
def ask(prompt, pictures, name):
    images = [base64.b64encode(p).decode('ascii') for p in pictures]
    if len(asked) >= 6: raise SystemExit('stopped: six questions')
    asked.append(name)
    status, content = pixabay.stock_vision_text(ctx, prompt=prompt, images=images, idempotency_key=f'small_{name}:' + hashlib.sha256((prompt + ''.join(images)).encode()).hexdigest(), max_tokens=4000)
    (work / f'{len(asked)}_{name}.txt').write_text(content, encoding='utf-8'); return content if status == 200 else ''
def stocked(query):  # the program's own rule, on one free search
    client = pixabay.ProviderHTTPClient(allowed_hosts=('pixabay.com',), redirect_policy='same_host', run_id=RUN_ID, transport=ctx.extra.get('http_transport'))
    from urllib.parse import urlencode
    body, _ = client.request_json('GET', 'https://pixabay.com/api/videos/?' + urlencode({'key': os.environ['PIXABAY_API_KEY'], 'q': query, 'page': 1, 'per_page': 40, 'video_type': 'film', 'safesearch': 'true'}),
        estimated_minor=0, provider_id='pixabay')
    return sum(pixabay.has_every_word(h, query) and not h.get('isAiGenerated') for h in body['hits'])
if not REAL:  # the editor's made-up answer, in the new form
    made = json.loads((HERE / 'editor.json').read_text(encoding='utf-8')); old_answer = answer
    def answer(prompt, images): return ('direct', made) if 'You are the picture editor' in prompt else old_answer(prompt, images)
names_seen = ()
for name, (topic, audience, scenes, _, aspect) in TOPICS.items():
    topic_now[0] = name
    found = direct.direct([s | {'topic': topic, 'audience': audience} for s in scenes], ask); about = found.subject
    stock = {s: stocked(s) for s in about.searches}
    shown = [i.shows_subject and any(stock.get(s, 0) >= subject.IN_STOCK for s in i.searches) for i in found.ideas.values()]
    gap = max(map(len, ''.join('x' if s else '.' for s in shown).split('x')), default=0)
    out[name] = {'things': dict(zip(about.names, about.searches)), 'in_stock': stock, 'shots_with_a_thing': sum(shown), 'of': len(scenes), 'longest_gap': gap}
    if name == 'ai': names_seen = about.names
    print(name, json.dumps(out[name], ensure_ascii=False))
# What a viewer without sound sees, by my own eye: y yes, n no, ? code and servers (either answer is honest)
WANT = {'88223': 'y', '108604': 'y', '168485': 'y', '172170': 'y', '27092': 'n', '49809': 'n', '148867': 'n', '35070': 'n', '4733': '?', '377880': '?'}
pictures = {c: (HERE / 'previews' / f'{c}.jpg').read_bytes() for c in WANT}
topic, audience, scenes, *_ = TOPICS['ai']; topic_now[0] = 'ai'; first = scenes[0]
line = Line(first['sentence'], '', '', topic)
scene = first | {'topic': topic, 'audience': audience, 'line': line, 'world': 'present day, ordinary workplaces', 'see': 'the subject itself at work', 'wrong': '', 'subject_things': names_seen}
rows = direct.compare_together([(scene, pictures)], ask).get(first['scene_id'], [])
said = {r['id']: r.get('shows_subject') for r in rows}
checked = {}; ids = list(WANT)[:8]
checked = direct.check([(c, line, (pictures[c],)) for c in ids], ask, topic, names_seen)
sees = {c: direct.sees_subject(j) for c, j in checked.items()}
out['seeing'] = {c: {'wanted': w, 'comparison': said.get(c), 'check': sees.get(c), 'brand': checked[c].answers.get('brand') if c in checked else None} for c, w in WANT.items()}
sure = [c for c, w in WANT.items() if w != '?']
out['comparison_right'] = sum(said.get(c) is (WANT[c] == 'y') for c in sure); out['check_right'] = sum(sees.get(c) is (WANT[c] == 'y') for c in sure); out['of'] = len(sure)
print(json.dumps(out['seeing'])); print('right: comparison', out['comparison_right'], 'check', out['check_right'], 'of', len(sure))
print('questions', asked, 'paid (rows, exact cents, booked cents)', paid(), 'searches', sum(searches.values()), work)
(work / 'small.json').write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding='utf-8')
sys.stdout.flush(); os._exit(0)
