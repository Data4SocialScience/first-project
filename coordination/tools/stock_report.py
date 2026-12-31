"""What happened in the clip search of a run. Read only. Usage: stock_report.py <run folder>"""
import json, sys, sqlite3, collections, re
D = sys.argv[1]
ev = [json.loads(l) for l in open(D + r'\vp-log.jsonl', encoding='utf-8') if l.startswith('{')]
i = max(n for n, e in enumerate(ev) if e.get('stage') == 'stock' and e['event'] == 'stage.started'); ev = ev[i:]
c = collections.Counter(e['event'] for e in ev); print(dict(c))
first = next((e['timestamp'][11:19] for e in ev if e['event'] == 'picture_questions.money_used_up'), None)
print('started', ev[0]['timestamp'][11:19], 'money used up at', first, 'ended', ev[-1]['timestamp'][11:19])
for e in ev:
    if e['event'] in ('picture_questions.answer_lost', 'stock.direction', 'stock.direction_failed'): print({k: str(v)[:230] for k, v in e.items() if k not in ('correlation_id', 'level')})
s = sqlite3.connect('file:C:/ProgramData/content-engine/spend.db?mode=ro', uri=True)
job = ev[0]['job_id']
for r in s.execute("select entry_key,state,amount_minor,updated_at from spend where job_id=? and entry_key like '%picture-%' order by updated_at", (job,)): print(re.search(r'picture-([a-z0-9_]*)', r[0]).group(1), r[1], r[2], r[3][11:19])
t = open(D + r'\continue_output.log', encoding='utf-8', errors='replace').read()
m = re.search(r'doubtful_scenes: (\{.*?\})', t, re.S); print(m.group(1)[:2200] if m else 'no list')
