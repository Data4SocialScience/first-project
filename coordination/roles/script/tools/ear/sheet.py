r"""The owner's blind reading sheet from the finished sample: three texts as A, B and C.

  python sheet.py RUN_FOLDER OUT_FOLDER      then make_sheet.py OUT_FOLDER\sheet.json OUT_FOLDER\SHEET_ear-sample.html

The letters are mixed anew each time, so never run it again after sending. Needs msedge and the .venv of work\script.
"""
import html, json, random, secrets, subprocess, sys, tempfile
from pathlib import Path
import cv2, numpy as np

run, out = Path(sys.argv[1]), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
if (out / 'answers.txt').exists() or (out / 'key.json').exists(): raise SystemExit(f'STOP: {out} has a sheet already')
scripts = json.loads((run / 'scripts.json').read_text(encoding='utf-8'))
assert len(scripts) >= 2, 'fewer than two texts'
CSS = 'body{margin:0;background:#fff;color:#17202b}div{box-sizing:border-box;padding:14px 26px 30px;width:1800px;font:54px/2.1 "Noto Nastaliq Urdu","Jameel Noori Nastaleeq","Urdu Typesetting",serif;direction:rtl;text-align:right}'
HEIGHT = 5000


def picture(text: str, name: str) -> None:  # one running text, so that paragraphs do not show who wrote it
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        page, png = Path(t) / 'p.html', Path(t) / 'p.png'
        page.write_text(f'<meta charset="utf-8"><style>{CSS}</style><div>{html.escape(text)}</div>', encoding='utf-8')
        subprocess.run(['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '--headless', '--disable-gpu', '--hide-scrollbars', '--force-device-scale-factor=1', f'--window-size=1800,{HEIGHT}', f'--user-data-dir={t}/edge', f'--screenshot={png}', page.as_uri()], capture_output=True, timeout=90)
        m = cv2.imdecode(np.frombuffer(png.read_bytes(), np.uint8), 1)
        last = int(np.where((m < 200).any(axis=(1, 2)))[0].max()); assert last < HEIGHT - 60, 'text too long for its picture'
        cv2.imwrite(str(out / name), m[:last + 30, :1800])


names = list(scripts); random.Random(secrets.randbits(64)).shuffle(names)
letters = 'ABC'[:len(names)]; items = []
for letter, name in zip(letters, names):
    picture(' '.join(' '.join(s['text'].split()) for s in scripts[name]['segments']), f'{letter}.png')
    items.append({'id': letter, 'title': f'Text {letter}', 'media': [{'label': f'Text {letter}', 'file': f'{letter}.png'}], 'ask': [
        {'id': 'friend', 'q': 'Read it aloud. Does it sound like a friend talking to you?', 'type': 'choice', 'options': ['Yes', 'Partly', 'No']},
        {'id': 'use', 'q': 'Would you use this text in a video?', 'type': 'choice', 'options': ['Yes, as it is', 'After small corrections', 'No']},
        {'id': 'words', 'q': 'Is there a word or a sentence that nobody would say? What would you say?', 'type': 'text'}]})
sheet = {'title': 'Which text sounds spoken?', 'minutes': 8, 'from': 'Script', 'items': items,
         'intro': f'Our program wrote the topic of test video 2 again, {len(names)} times. Read each text aloud and judge the way of speaking, not the facts.',
         'overall': [{'id': 'best', 'q': 'Which one do you want to hear in the next video?', 'type': 'choice', 'options': [*letters, 'None of them']},
                     {'id': 'note', 'q': 'Anything else?', 'type': 'text'}]}
(out / 'sheet.json').write_text(json.dumps(sheet, ensure_ascii=False, indent=1), encoding='utf-8')
(out / 'key.json').write_text(json.dumps(dict(zip(letters, names)), indent=1), encoding='utf-8')
