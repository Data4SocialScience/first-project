"""Clip step of video 1 by kind of call. Reads a COPY of jobs.db and the stored calls (read only)."""
import sqlite3,sys,json,hashlib
from collections import Counter,defaultdict
from datetime import datetime as D
from pathlib import Path
from urllib.parse import urlsplit
c=sqlite3.connect(sys.argv[1]); folder=Path(sys.argv[2]); p=D.fromisoformat
runs=c.execute("select stage,started_at,ended_at from stage_runs where ended_at is not null order by started_at desc").fetchall()
st=next(r for r in runs if r[0]=='stock' and (p(r[2])-p(r[1])).total_seconds()>60)
rows=c.execute("select provider_id,idempotency_key,state,created_at,updated_at from ledger_entries where created_at>=? and created_at<=? order by created_at",(st[1],st[2])).fetchall()
def kind(r):
    if r[0]=='openrouter': return 'model:'+r[1].split(':')[0][8:],0
    f=folder/(hashlib.sha256(f"tenant_default\n{r[1]}".encode()).hexdigest()+'.json')
    if not f.exists(): return 'unknown '+r[2],0
    d=json.loads(f.read_text(encoding='utf-8')); u=urlsplit(d['url']); size=len(d['body_b64'])*3//4
    if u.hostname=='pixabay.com' and u.path.startswith('/api'): return 'search',size
    ct=str(d['headers'].get('content-type',''))
    return ('clip' if 'video' in ct else 'preview/photo '+('big' if size>300_000 else 'small')),size
ks=[kind(r) for r in rows]
n=Counter();call=defaultdict(float);gap=defaultdict(float);big=Counter();stamps=[]
detail=[]
for i,(r,(k,s)) in enumerate(zip(rows,ks)):
    a,b=p(r[3]),p(r[4]); nx=p(rows[i+1][3]) if i+1<len(rows) else p(st[2])
    n[k]+=1;call[k]+=(b-a).total_seconds();g=(nx-b).total_seconds();gap[k]+=g;big[k]+=s
    detail.append((k,round((b-a).total_seconds(),2),round(g,2),round(s/1e6,2),ks[i+1][0] if i+1<len(ks) else 'end',r[3][11:19]))
for k in n: print(f'{k:24} {n[k]:4}  call {call[k]:6.1f}  gap after {gap[k]:6.1f}  MB {big[k]/1e6:.1f}')
# most calls of pixabay within any 60 s
t=[p(r[3]).timestamp() for r,(k,_) in zip(rows,ks) if not k.startswith('model')]
print('most in 60 s',max(sum(1 for y in t if x<=y<x+60) for x in t))
print('gaps after small calls over 1 s:',[d for d in detail if d[0]!='clip' and not d[0].startswith('model') and d[2]>1])
for d in detail:
    if d[0]=='clip' : print(d)
