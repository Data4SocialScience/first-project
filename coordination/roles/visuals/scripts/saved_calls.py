import json,sqlite3,os,collections,base64
db=sqlite3.connect('file:jobs.db?mode=ro',uri=True)
q=db.execute("select idempotency_key,state,settled_minor,evidence,created_at from ledger_entries where provider_id='openrouter' and idempotency_key like 'picture-%' order by created_at").fetchall()
print(len(q)); print(q[0][3][:300])
f='provider_calls/'+os.listdir('provider_calls')[0]; d=json.load(open(f,encoding='utf-8')); print({k:str(v)[:120] for k,v in d.items()})
idx={}
for f in os.listdir('provider_calls'):
    d=json.load(open('provider_calls/'+f,encoding='utf-8')); idx[f]=d
json.dump(idx,open(r'C:/Users/codex/AppData/Local/Temp/claude/s/160636804395/scratchpad/calls.json','w'))
print(collections.Counter(tuple(sorted(d)) for d in idx.values()))
