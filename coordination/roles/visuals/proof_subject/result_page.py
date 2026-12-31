"""Makes trial_result.html: every picture the real model chose in the paid trial of 30 December. Pictures inside the file."""
import base64, html, json
from pathlib import Path
import cv2, numpy as np
H = Path(__file__).parent; R = Path(r'E:\content-engine\runs\picture-trial-20261230')
d = json.loads((R / 'report.json').read_text(encoding='utf-8'))['ai']
said = {s['scene_id']: s['sentence'] for s in json.loads((H.parent / 'scripts/subject_proof/ai_scenes.json').read_text(encoding='utf-8'))}
part = {(1, 2, 3): 'How is AI changing work in finance, health and education? It makes work better, but not everyone gains equally.',
        (4, 5, 6): 'AI makes work in these fields more efficient and changes how services are made and given.',
        (7, 8, 9): 'But mostly the city elite and people used to technology have gained.',
        (10, 11, 12): 'Workers with low income, women and village people face barriers in digital skills and access.',
        (13, 14, 15): 'The study warns: missing groups in the data can repeat unfairness in jobs and decisions.',
        (16, 17, 18): 'The effect of AI also depends on who gets its benefits.'}
mine = {1: ('ok', 'Shows technology at once. A computer graphic, no real work.'), 2: ('ok', 'Fits very well.'), 3: ('ok', 'Clearly AI, but a drawn symbol instead of a classroom.'),
        4: ('ok', 'Fits finance. Pale, almost without colour.'), 5: ('ok', 'Fits health.'), 6: ('ok', 'Fits education.'), 7: ('ok', 'Fits an office. No AI.'),
        8: ('ok', 'The same office as shot 7.'), 9: ('ok', 'Program code: fits people used to technology.'),
        10: ('no', 'Wrong: a woman at ease with her laptop, but the words speak of barriers.'), 11: ('so', 'A phone in two hands. Says little.'),
        12: ('no', 'Wrong for the same reason as shot 10, and black and white.'), 13: ('so', 'Fits jobs, but it is a cartoon among real pictures.'),
        14: ('so', 'Clearly AI and jobs, but full of English words.'), 15: ('ok', 'Fits data.'), 16: ('ok', 'Fits people. No AI.'),
        17: ('no', 'Heads and a cube in space. Loud, and says nothing about people.'), 18: ('ok', 'Fits health. No AI.')}
subject = {1, 3, 14, 17}; weak = {10, 12, 14}
def picture(shot):
    clip = d['clips'][f'scene_{shot}'][0]; f = [p for p in (R / 'ai').iterdir() if p.stem.split('_')[-1] == clip][-1]
    if f.suffix == '.mp4':
        v = cv2.VideoCapture(str(f)); v.set(1, int(v.get(7) / 2)); p = v.read()[1]
    else: p = cv2.imdecode(np.fromfile(str(f), np.uint8), 1)
    h, w = p.shape[:2]; p = cv2.resize(p, (480, round(480 * h / w)), interpolation=cv2.INTER_AREA)
    return base64.b64encode(cv2.imencode('.jpg', p, [1, 82])[1]).decode()
body = ''
for shots, words in part.items():
    body += f'<section><p class="ur" lang="ur" dir="rtl">{html.escape(said[f"scene_{shots[0]}"])}</p><p class="en">{words}</p><div class="row">'
    for n in shots:
        kind = d['clips'][f'scene_{n}'][3]; mark, note = mine[n]
        tags = ('<b class="ai">AI seen</b>' if n in subject else '') + ('<b class="weak">Model: does not fit well</b>' if n in weak else '')
        body += f'<figure><img alt="Shot {n}" src="data:image/jpeg;base64,{picture(n)}"><figcaption><span>Shot {n}, {"photo" if kind == "photo" else "clip"}</span>{tags}<br><i class="{mark}">{note}</i></figcaption></figure>'
    body += '</div></section>'
old = base64.b64encode((H / 'ai.jpg').read_bytes()).decode()
(H / 'trial_result.html').write_text(f'''<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Picture trial: result</title>
<style>body{{font:17px/1.5 "Segoe UI",sans-serif;max-width:1160px;margin:32px auto;padding:0 20px;color:#111;background:#fff}}h1{{font-size:28px;margin:0 0 8px}}h2{{font-size:20px;margin:40px 0 8px}}
p,li{{max-width:75ch}}section{{border-top:1px solid #ccc;padding:14px 0 8px}}.ur{{font-size:19px;line-height:2;margin:0 0 0 auto}}.en{{margin:4px 0 12px;color:#333}}
.row{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:16px}}figure{{margin:0}}figure img{{width:100%;aspect-ratio:16/9;object-fit:contain;background:#222}}figcaption{{font-size:15px;margin-top:4px}}
figcaption b{{font-size:13px;padding:1px 7px;margin-left:8px;border-radius:3px}}.ai{{background:#d7ecff}}.weak{{background:#ffe0d6}}i{{font-style:normal}}.no{{color:#a32100}}.so{{color:#7a5200}}.full{{width:100%;height:auto;border:1px solid #ddd}}</style>
<h1>Picture trial: the AI topic</h1>
<p>These are all 18 pictures that the real picture model chose by itself. For a clip you see its middle.</p>
<ul><li><b>Subject:</b> the model sees AI in only 4 of 18 shots. All 4 are graphics or symbols, none shows people really using AI.</li>
<li><b>Longest stretch without AI:</b> shots 4 to 13, ten in a row.</li><li><b>No fitting picture:</b> shots 10, 12 and 14, says the model.</li>
<li><b>Honey and prices:</b> not tested. The trial stopped at its limit of 150 free searches; AI alone used 147.</li><li><b>Cost:</b> 15 cents.</li></ul>
<p>The coloured line under each picture is Claude's own opinion.</p>{body}
<h2>To compare: video 1 and the free test</h2><p>In the free test Claude chose the search words and judged the pictures. It counted 9 of 18, with a more generous eye than the real model. With that same eye, this trial has about 8.</p>
<img class="full" alt="Old pictures of video 1 and pictures of the free test" src="data:image/jpeg;base64,{old}"></html>''', encoding='utf-8')
