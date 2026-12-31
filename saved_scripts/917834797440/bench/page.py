"""Builds the blind page. The key goes to a separate file outside the page folder."""
import json,random,shutil,sys
from pathlib import Path
S=Path(sys.argv[1]); out=Path(sys.argv[2]); key=Path(sys.argv[3]); out.mkdir(parents=True,exist_ok=True)
pairs=[('p1','Pair 1 · wide video',0),('p2','Pair 2 · wide video',0),('p3','Pair 3 · phone video',1)]
rng=random.SystemRandom(); k={}; cards=[]
for i,(p,title,tall) in enumerate(pairs,1):
    order=['old','new']; rng.shuffle(order); k[f'pair{i}']={'A':order[0],'B':order[1]}
    for side,v in zip('AB',order): shutil.copyfile(S/'blind'/f'{p}_{v}.web.mp4',out/f'pair{i}_{side}.mp4')
    vids=''.join(f'<div class="v"><h3>{x}</h3><video controls preload="metadata" playsinline src="pair{i}_{x}.mp4?v=2"></video><label>Score {x} (1 to 10)<input type="range" min="1" max="10" step="0.5" value="5" data-k="pair{i}_{x}"><output>not set</output></label></div>' for x in 'AB')
    cards.append(f'<section><h2>{title}</h2><div class="pair{" tall" if tall else ""}">{vids}</div><fieldset><legend>Which one would you rather publish?</legend>'+''.join(f'<label><input type="radio" name="pair{i}_choice" value="{x}">{t}</label>' for x,t in (('A','A'),('B','B'),('same','No difference')))+f'</fieldset><textarea data-k="pair{i}_note" rows="2" placeholder="What did you notice? (optional)"></textarea></section>')
key.write_text(json.dumps(k,indent=1))
html='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Which edit is better?</title><style>
:root{--bg:#f6f5f2;--ink:#1c1d21;--soft:#676a73;--card:#fff;--line:#dcdad4;--go:#1f5fbf}
@media(prefers-color-scheme:dark){:root{--bg:#15161a;--ink:#ececee;--soft:#a2a5ae;--card:#1f2127;--line:#363942;--go:#7fb0ff}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 system-ui,sans-serif}main{max-width:1120px;margin:auto;padding:32px 20px 60px}
h1{font-size:30px;margin:0 0 6px}h2{font-size:21px;margin:0 0 12px}h3{margin:0 0 6px;font-size:18px}p{margin:0 0 8px;color:var(--soft);max-width:68ch}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px;margin:22px 0}.pair{display:grid;grid-template-columns:1fr 1fr;gap:20px}.tall{max-width:640px}
video{width:100%;border-radius:8px;background:#000;display:block}.v label{display:grid;grid-template-columns:auto 1fr 62px;gap:12px;align-items:center;margin-top:10px;font-size:15px}
input[type=range],input[type=radio]{accent-color:var(--go)}output{color:var(--soft);font-variant-numeric:tabular-nums}fieldset{border:0;padding:0;margin:16px 0 10px;display:flex;gap:22px;flex-wrap:wrap}legend{font-weight:600;padding:0;margin-bottom:4px}
textarea{width:100%;font:inherit;padding:10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--ink)}button{font:600 16px system-ui;padding:11px 18px;border-radius:8px;border:0;background:var(--go);color:var(--bg);cursor:pointer}
button:focus-visible,input:focus-visible,textarea:focus-visible{outline:3px solid var(--go);outline-offset:2px}#out{margin-top:14px;min-height:150px}@media(max-width:640px){.pair:not(.tall){grid-template-columns:1fr}}
</style><main><h1>Which edit is better?</h1><p>Three pairs, about 3 minutes. Both videos of a pair have the same voice and the same clips. Only the editing differs. Watch A and B with sound, then score them.</p><p>There is no music in any of them. Some clips fit the words loosely; please judge the editing.</p>CARDS<section><h2>Your result</h2><p id="left"></p><button id="b">Copy my result</button><textarea id="out" readonly aria-label="Your result as text"></textarea><p>Paste the text into the chat.</p></section></main><script>
const d={},K='edit-test-2';try{Object.assign(d,JSON.parse(localStorage.getItem(K)||'{}'))}catch{}
const need=[1,2,3].flatMap(i=>[`pair${i}_A`,`pair${i}_B`,`pair${i}_choice`]);
function show(){const l=need.filter(k=>!(k in d)).length;left.textContent=l?`${l} of 9 answers still open.`:'All answers are in.';
 out.value=[1,2,3].map(i=>`Pair ${i}: A ${d[`pair${i}_A`]??'-'}, B ${d[`pair${i}_B`]??'-'}, better: ${d[`pair${i}_choice`]??'-'}${d[`pair${i}_note`]?', note: '+d[`pair${i}_note`]:''}`).join('\\n');try{localStorage.setItem(K,JSON.stringify(d))}catch{}}
document.querySelectorAll('[data-k]').forEach(e=>{const k=e.dataset.k,o=e.nextElementSibling;if(k in d){e.value=d[k];if(e.type=='range')o.textContent=d[k]}
 const f=()=>{d[k]=e.value;if(e.type=='range')o.textContent=e.value;show()};e.oninput=f;if(e.type=='range')e.onclick=f});
document.querySelectorAll('[type=radio]').forEach(e=>{e.checked=d[e.name]==e.value;e.onchange=()=>{d[e.name]=e.value;show()}});
document.querySelectorAll('video').forEach(v=>v.onplay=()=>document.querySelectorAll('video').forEach(o=>o!=v&&o.pause()));
b.onclick=()=>{out.select();(navigator.clipboard?.writeText(out.value)??Promise.reject()).catch(()=>document.execCommand('copy'));b.textContent='Copied'};show()</script></html>'''
(out/'index.html').write_text(html.replace('CARDS',''.join(cards)),encoding='utf-8')
