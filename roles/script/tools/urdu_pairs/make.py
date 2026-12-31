"""Builds sheet.json, key.json and the pictures for the ten Urdu pairs. Mixes A and B anew each time.
Run from a temporary folder, then make_sheet.py in OUT."""
import re, json, html, random, secrets, subprocess, os, cv2, numpy as np
R = 'E:/content-engine/coordination/roles/script/reports/'; OUT = R + 'sheet_urdu-pairs/'
found = re.findall(r'<p lang="ur" dir="rtl">(.*?)</p>', open(R + '2026-12-30_ten-urdu-pairs.html', encoding='utf-8').read())
assert len(found) == 20
pairs = [[html.unescape(a), html.unescape(b)] for a, b in zip(found[::2], found[1::2])]
SLOT = 420  # one browser start for all sentences, each in a slot of its own
CSS = 'body{margin:0;background:#fff;color:#17202b}div{box-sizing:border-box;height:%dpx;overflow:hidden;padding:14px 26px 22px;width:1000px;font:46px/2.15 "Noto Nastaliq Urdu","Jameel Noori Nastaleeq","Urdu Typesetting",serif;direction:rtl;text-align:right}' % SLOT
def pictures(texts):
    p, png = os.path.abspath('all.html'), os.path.abspath('all.png')
    if os.path.exists(png): os.remove(png)
    open(p, 'w', encoding='utf-8').write(f'<meta charset="utf-8"><style>{CSS}</style>' + ''.join(f'<div>{html.escape(t)}</div>' for t in texts))
    subprocess.run(['C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe', '--headless', '--disable-gpu', '--hide-scrollbars', f'--window-size=1000,{SLOT * len(texts)}', '--user-data-dir=' + os.path.abspath('edge2'), '--screenshot=' + png, 'file:///' + p.replace('\\', '/')], capture_output=True, timeout=100)
    m = cv2.imread(png); assert m.shape[0] >= SLOT * len(texts), m.shape
    return [m[k * SLOT:(k + 1) * SLOT] for k in range(len(texts))]
low = lambda m: int(np.where((m < 200).any(axis=(1, 2)))[0].max()) + 24
rnd = random.Random(secrets.randbits(64)); flip = [0] * 5 + [1] * 5
while True:  # no more than three in a row on the same side
    rnd.shuffle(flip)
    if not re.search(r'0000|1111', ''.join(map(str, flip))): break
items, key = [], {}
drawn = dict(zip([t for p in pairs for t in p], pictures([t for p in pairs for t in p])))
for n, ((stiff, spoken), f) in enumerate(zip(pairs, flip), 1):
    two = [('stiff', stiff), ('spoken', spoken)]
    if f: two.reverse()
    pics = [drawn[t] for _, t in two]; h = max(map(low, pics))
    for l, m in zip('ab', pics): cv2.imwrite(f'{OUT}{n}{l}.png', m[:h, :1000])
    key[str(n)] = {'A': two[0][0], 'B': two[1][0]}
    items.append({'id': str(n), 'title': f'Pair {n} of 10: read both aloud', 'media': [{'label': L, 'file': f'{n}{L.lower()}.png'} for L in 'AB'], 'ask': [
        {'id': 'say', 'q': 'Which one would you say like this in a video?', 'type': 'choice', 'options': ['A', 'B', 'Both are fine', 'Neither is good']},
        {'id': 'same', 'q': 'Do A and B say the same thing?', 'type': 'choice', 'options': ['Yes', 'No']},
        {'id': 'better', 'q': 'Would you say it differently? Then write your sentence.', 'type': 'text'}]})
sheet = {'title': 'How should our videos speak Urdu?', 'intro': 'Ten times you see two Urdu sentences, A and B. Read both aloud and choose by ear. A and B are mixed. The sentences you approve show our program how to speak. The facts in them are only examples.', 'minutes': 8, 'from': 'Script', 'items': items, 'overall': [
    {'id': 'tone', 'q': 'How should most of our videos speak?', 'type': 'choice', 'options': ['Like a friend', 'Like a good teacher', 'Like a news reader']},
    {'id': 'english', 'q': 'English words such as پاس ورڈ or آن لائن: when may we use them?', 'type': 'choice', 'options': ['Whenever people really say them', 'Only when there is no common Urdu word', 'As few as possible']},
    {'id': 'note', 'q': 'Anything else about the Urdu?', 'type': 'text'}]}
json.dump(sheet, open(OUT + 'sheet.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); json.dump(key, open(OUT + 'key.json', 'w'), indent=1)
