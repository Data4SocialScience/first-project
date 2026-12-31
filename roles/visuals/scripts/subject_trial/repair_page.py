"""Makes proof_subject/repair_choice.html: 18 shots in film order, video 1 / paid trial / repair. Pictures inside the file.

usage: repair_page.py <thumbs.pkl> <chosen_now.json> <chosen_names.json> <out.html>
The repair columns come from replay.py (saved answers, editor's answer and many scores by hand)."""
import base64, html, json, pickle, sys
from pathlib import Path
H = Path(__file__).resolve().parent; P = H.parent / 'subject_proof'
load = lambda p: json.loads(Path(p).read_text(encoding='utf-8'))
thumbs, now, names, out = sys.argv[1:]
info, pic = pickle.load(open(thumbs, 'rb'))
hand = load(H / 'by_hand.json'); strict, wide = set(hand['strict']), set(hand['wide'])
strict |= {'172170', '176794', '2979650', '23132'}  # chosen in the paid trial; the real model saw AI in them
strict -= {'88223'}; wide |= {'88223', '137263'}  # a machine in a factory; program code on a laptop: only with the words
old = {k: v[1] for k, v in load(P / 'old_ai.json').items()}
kept = load(r'E:\content-engine\runs\picture-trial-20261230\report.json')['ai']['clips']
trial = {k: v[0] for k, v in kept.items()}
pick = lambda f: {r['shot']: r for r in load(f)}
now, names = pick(now), pick(names)
said = {s['scene_id']: s['sentence'] for s in load(P / 'ai_scenes.json')}
part = {(1, 2, 3): 'How is AI changing work in finance, health and education? It makes work better, but not everyone gains equally.',
        (4, 5, 6): 'AI makes work in these fields more efficient and changes how services are made and given.',
        (7, 8, 9): 'But mostly the city elite and people used to technology have gained.',
        (10, 11, 12): 'Workers with low income, women and village people face barriers in digital skills and access.',
        (13, 14, 15): 'The study warns: missing groups in the data can repeat unfairness in jobs and decisions.',
        (16, 17, 18): 'The effect of AI also depends on who gets its benefits.'}
cols = [('Video 1 (the owner has seen it)', old), ('Paid trial, main today', trial),
        ('Repair', {k: r['clip'] for k, r in now.items()}), ('Repair, names on screens allowed', {k: r['clip'] for k, r in names.items()})]
graded = {1: {k: {'grade': v[2]} for k, v in kept.items()}, 2: now, 3: names}
def row_of(film): return ['a' if film[f'scene_{n}'] in strict else 't' if film[f'scene_{n}'] in wide else '.' for n in range(1, 19)]
def longest(marks, seen): return max(map(len, ''.join('x' if m in seen else '.' for m in marks).split('x')))
missing = sorted({c for _, f in cols for c in f.values() if c not in pic})
head = ''
for name, film in cols:
    m = row_of(film); head += (f'<tr><td>{name}</td><td>{m.count("a")} of 18</td><td>{longest(m, "a")}</td><td>{m.count("a") + m.count("t")} of 18</td><td>{longest(m, "at")}</td></tr>')
body = ''
for shots, words in part.items():
    body += f'<h2><span lang="ur" dir="rtl">{html.escape(said[f"scene_{shots[0]}"])}</span>{words}</h2><div class="grid"><b></b>' + ''.join(f'<b>{n}</b>' for n, _ in cols)
    for n in shots:
        body += f'<b class="n">{n}</b>'
        for i, (name, film) in enumerate(cols):
            c = film[f'scene_{n}']; mark = 'a' if c in strict else 't' if c in wide else ''
            label = {'a': '<em class="a">AI</em>', 't': '<em class="t">code, servers, machine</em>', '': ''}[mark]
            r = graded.get(i, {}).get(f'scene_{n}'); label += '<em class="w">does not fit well</em>' if r and r['grade'] != 'good' else ''
            img = f'<img alt="{name}, shot {n}" src="data:image/jpeg;base64,{pic[c]}">' if c in pic else '<div class="none">no preview</div>'
            body += f'<figure class="{mark}">{img}<figcaption>{html.escape(c)} {label}</figcaption></figure>'
    body += '</div>'
Path(out).write_text(f'''<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>AI topic: what the picture repair chooses</title>
<style>body{{font:16px/1.5 "Segoe UI",sans-serif;max-width:1240px;margin:28px auto;padding:0 20px;color:#111;background:#fff}}h1{{font-size:26px;margin:0 0 8px}}h2{{font-size:16px;font-weight:600;margin:32px 0 8px;border-top:1px solid #ccc;padding-top:12px}}h2 span{{display:block;font-size:19px;line-height:2;font-weight:400}}
p,li{{max-width:80ch}}table{{border-collapse:collapse;margin:14px 0}}td,th{{padding:5px 14px 5px 0;border-bottom:1px solid #ddd;text-align:left}}
.grid{{display:grid;grid-template-columns:26px repeat({len(cols)},1fr);gap:10px;align-items:start}}.grid>b{{font-size:14px}}.n{{padding-top:6px}}figure{{margin:0;border:3px solid transparent}}figure.a{{border-color:#0a66c2}}figure.t{{border-color:#9cc4ea}}figure img,.none{{width:100%;aspect-ratio:16/9;object-fit:cover;background:#ddd;display:block}}.none{{display:grid;place-items:center;color:#555}}figcaption{{font-size:13px;padding:2px 4px}}em{{font-style:normal;padding:0 6px;margin-left:4px;border-radius:3px}}em.a{{background:#0a66c2;color:#fff}}em.t{{background:#d7e8f8}}em.w{{background:#ffe0d6}}</style>
<h1>AI topic: what the picture repair chooses</h1>
<p>18 shots in the order of the film. The same script everywhere. Dark blue frame: AI chat, robot or AI graphic. Light blue frame: program code, server room or a machine in a factory; without the words nobody thinks of AI there.</p>
<table><tr><th></th><th>AI plainly</th><th>longest row without</th><th>with code, servers, machine</th><th>longest row without</th></tr>{head}</table>
<p><b>Not a proof of what the real program would choose.</b> The repair runs on saved searches. Its editor's answer, and the score of most of the new clips, are written by Claude, not by the real models. Only the small paid question can show that.</p>
{body}</html>''', encoding='utf-8')
print('no preview yet:', *missing)
