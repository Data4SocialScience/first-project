import json,sqlite3,base64,hashlib,collections
S='C:/Users/codex/AppData/Local/Temp/claude/s/160636804395/scratchpad/'
calls=json.load(open(S+'calls.json'))
R='E:/content-engine/runs/test-video-1/20261229-012433/'
db=sqlite3.connect(f'file:{R}jobs.db?mode=ro',uri=True)
q=db.execute("select tenant_id,idempotency_key,created_at from ledger_entries where idempotency_key like 'picture-%' order by created_at").fetchall()
out=[]
for i,k,t in q:
    f=hashlib.sha256(f'{i}\n{k}'.encode()).hexdigest()+'.json'
    d=calls.get(f or '')
    if not d: print(t[11:19],k[:30],'no file'); continue
    b=json.loads(base64.b64decode(d['body_b64'])); m=b['choices'][0]; c=m['message'].get('content') or ''
    print(t[11:19],k.split(':')[0],d['elapsed_s'],b['usage'].get('cost'),b['usage']['prompt_tokens'],b['usage']['completion_tokens'],m.get('finish_reason'),len(c)); out.append((k,c))
json.dump(out,open(S+'answers.json','w'))
hosts=collections.Counter(d['url'].split('/')[2] for d in calls.values()); print(hosts)
