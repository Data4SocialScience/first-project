"""The test sheet for the owner: the same words with the clip alone and with our drawing over it.

    make.py     writes sheet.json, key.json (stays with Visuals) and drawings-test.html. Free, no search.

What an answer means was written down before sending: MEANING.md.
"""
import json, random, shutil, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent; V = HERE / 'versions'
SAID = {1: ('اس نے فون سے تصویر بھیجی، اور ایک ایپ نے علاج بتا دیا۔', 'He sent a photo from his phone, and an app told him the cure. (The sentence before: in India, a farmer\'s mango plants fell ill.)'),
        2: ('پاکستان میں سو میں سے ترانوے مردوں کے پاس موبائل ہے، مگر عورتوں میں صرف اڑسٹھ کے پاس۔', 'In Pakistan, 93 of 100 men have a mobile phone, but only 68 of 100 women.')}
PAGES = [('P1', 1, '1_wide', 'mp4', 'Please play both films. They have no sound.'), ('P2', 2, '2_wide', 'jpg', 'Two pictures for a wide video'),
         ('P3', 1, '1_tall', 'jpg', 'The same for an upright video (phone)'), ('P4', 2, '2_tall', 'jpg', 'And the last one, upright')]
BELONGS = {'id': 'belongs', 'q': 'Which one belongs in the video?', 'type': 'choice', 'options': ['A', 'B', 'Both are fine', 'Neither']}
ONCE = {'id': 'once', 'q': 'Without reading the words below: where do you see at once what it is about?', 'type': 'choice', 'options': ['In A', 'In B', 'In both', 'In neither']}
AI = lambda side: {'id': f'ai_{side}', 'q': f'Is artificial intelligence visible in {side}?', 'type': 'choice', 'options': ['Clearly', 'A little', 'No']}
WRONG = {'id': 'disturbs', 'q': 'What disturbs you, in A or in B?', 'type': 'text'}
rnd = random.SystemRandom(); first = [True, True, False, False]; rnd.shuffle(first)  # the drawing is A twice and B twice
key, items = {}, []
for (page, n, name, kind, title), drawing_first in zip(PAGES, first):
    order = ['drawing', 'clip'] if drawing_first else ['clip', 'drawing']; key[page] = dict(zip('AB', order))
    ask = [BELONGS, ONCE, AI('A'), AI('B'), WRONG] if name.endswith('wide') else [BELONGS, WRONG]
    items.append({'id': page, 'title': title, 'words': SAID[n][0], 'words_en': SAID[n][1], 'ask': ask,
                  'media': [{'label': side, 'file': f'versions/{name}_{what}.{kind}'} for side, what in key[page].items()]})
(HERE / 'sheet.json').write_text(json.dumps({'title': 'Real clip alone, or with a drawing?', 'minutes': 5, 'from': 'Visuals', 'items': items,
    'intro': 'In video 1 you missed pictures that show what is said. Here you see two sentences, each with two versions, A and B. Please choose the one you want in your video. The words at the bottom are the captions; they are the same in A and B.'}, ensure_ascii=False, indent=1), encoding='utf-8')
(HERE / 'key.json').write_text(json.dumps(key, indent=1), encoding='utf-8')
subprocess.run([sys.executable, 'E:/content-engine/coordination/tools/test_sheet/make_sheet.py', str(HERE / 'sheet.json'), str(HERE / 'drawings-test.html')], check=True)
