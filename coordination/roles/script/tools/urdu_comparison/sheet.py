r"""Builds the owner's blind reading sheet from a finished comparison.

  python sheet.py RUN_FOLDER OUT_FOLDER      then make_sheet.py OUT_FOLDER\sheet.json OUT_FOLDER\SHEET_urdu-comparison.html

RUN_FOLDER holds scripts.json of real_scripts.py. A and B are mixed anew each time, so never run it again after sending.
"""
import html, json, os, random, re, secrets, subprocess, sys, tempfile
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, 'E:/content-engine/work/script/src')
from vp.scripting.examples import MODEL_TEXTS

run, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
if (out / 'answers.txt').exists() or (out / 'key.json').exists(): raise SystemExit(f'STOP: {out} has a sheet already')
scripts = json.loads((run / 'scripts.json').read_text(encoding='utf-8'))
TITLE = {'ai_ur': 'Artificial intelligence and society', 'solar_ur': 'How solar panels make electricity', 'flood_ur': 'Why cities flood in heavy rain'}
NEW, OLD = 'new_luna', 'old_luna'
SLOT, PER_CALL = 1500, 6
CSS = f'body{{margin:0;background:#fff;color:#17202b}}div{{box-sizing:border-box;height:{SLOT}px;overflow:hidden;padding:14px 26px 0;width:1000px;font:46px/2.1 "Noto Nastaliq Urdu","Jameel Noori Nastaleeq","Urdu Typesetting",serif;direction:rtl;text-align:right}}'


def words(script):  # one running text, so that paragraphs do not show who wrote it
    return ' '.join(' '.join(s['text'].split()) for s in script['segments'])


def halves(text):
    ends = [m.end() for m in re.finditer(r'[۔؟!.?]["”’»)]*(?=\s)', text)]
    cut = min(ends, key=lambda e: abs(e - len(text) / 2))
    return text[:cut].strip(), text[cut:].strip()


def pictures(texts):
    done = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        for n in range(0, len(texts), PER_CALL):
            part = texts[n:n + PER_CALL]; page, png = Path(t) / f'{n}.html', Path(t) / f'{n}.png'
            page.write_text(f'<meta charset="utf-8"><style>{CSS}</style>' + ''.join(f'<div>{html.escape(x)}</div>' for x in part), encoding='utf-8')
            subprocess.run(['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '--headless', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1', f'--window-size=1000,{SLOT * len(part)}', f'--user-data-dir={t}/edge', f'--screenshot={png}', page.as_uri()], capture_output=True, timeout=90)
            m = cv2.imdecode(np.frombuffer(png.read_bytes(), np.uint8), 1); assert m.shape[0] >= SLOT * len(part), m.shape
            done += [m[k * SLOT:(k + 1) * SLOT, :1000] for k in range(len(part))]
    return done


def low(m):
    last = int(np.where((m < 200).any(axis=(1, 2)))[0].max())
    assert last < SLOT - 40, 'a text is too long for its picture'
    return last + 26


both = [t for t in TITLE if {NEW, OLD} <= set(scripts.get(t, {}))]
print('topics with both scripts:', both, '| missing:', [t for t in TITLE if t not in both])
assert both
rnd = random.Random(secrets.randbits(64))
flip = [rnd.randrange(2) for _ in both]
while len(both) > 1 and len(set(flip)) == 1: flip = [rnd.randrange(2) for _ in both]
texts = []
for topic, f in zip(both, flip):
    order = [OLD, NEW] if f else [NEW, OLD]
    a, b = (halves(words(scripts[topic][name])) for name in order)
    texts += [a[0], b[0], a[1], b[1]]
wash = ' '.join(MODEL_TEXTS['ur'][1].spoken)
pics = pictures([*texts, wash])
items, key = [], {}
def save(name, pair):
    h = max(map(low, pair))
    for letter, m in zip('ab', pair): cv2.imwrite(str(out / f'{name}{letter}.png'), m[:h])
    return [{'label': L, 'file': f'{name}{L.lower()}.png'} for L in 'AB'][:len(pair)]
for n, (topic, f) in enumerate(zip(both, flip)):
    p = pics[4 * n:4 * n + 4]
    key[topic] = {'A': 'today' if f else 'new', 'B': 'new' if f else 'today', 'pages': [f'{n + 1}-1', f'{n + 1}-2']}
    items += [
        {'id': f'{n + 1}-1', 'title': f'{TITLE[topic]}: the first half', 'media': save(f'{n + 1}-1', p[:2]), 'ask': [
            {'id': 'teacher', 'q': 'Read both aloud. Which one sounds more like a good teacher talking?', 'type': 'choice', 'options': ['A', 'B', 'No difference', 'Neither']}]},
        {'id': f'{n + 1}-2', 'title': f'{TITLE[topic]}: the second half', 'media': save(f'{n + 1}-2', p[2:]), 'ask': [
            {'id': 'take', 'q': 'You now know both texts to the end. Which one would you take for a video?', 'type': 'choice', 'options': ['A', 'B', 'Both are equally good', 'Neither is good']},
            {'id': 'words', 'q': 'Is there a word or a sentence that nobody would say? Write it here, with A or B.', 'type': 'text'}]}]
alone = save('wash', [pics[-1]]); alone[0]['label'] = 'One text'
items.append({'id': 'wash', 'title': 'One text alone: washing hands', 'media': alone, 'ask': [
    {'id': 'ok', 'q': 'Would a good teacher say it like this?', 'type': 'choice', 'options': ['Yes', 'Mostly', 'No']},
    {'id': 'words', 'q': 'What would you say differently?', 'type': 'text'}]})
sheet = {'title': 'Which Urdu text would you take?', 'minutes': 10, 'from': 'Script',
         'intro': f'Our program wrote each of {len(both)} topics twice, as A and B. Read both aloud and choose by ear. A and B are mixed anew for each topic. Judge the Urdu, not the facts. At the end there is one text alone.',
         'items': items, 'overall': [
             {'id': 'publish', 'q': 'Think of the texts you chose. Would you use them in a video?', 'type': 'choice', 'options': ['Yes, as they are', 'After small corrections', 'No']},
             {'id': 'note', 'q': 'Anything else about the Urdu?', 'type': 'text'}]}
(out / 'sheet.json').write_text(json.dumps(sheet, ensure_ascii=False, indent=1), encoding='utf-8')
(out / 'key.json').write_text(json.dumps(key, indent=1), encoding='utf-8')
