"""How much faster is the work on the PC for the clips of video 1, two or three at a time?
Free: uses the clips that the run saved. Reads a COPY of jobs.db. Same functions as the real step."""
import sqlite3,sys,json,hashlib,base64,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from vp.providers import pixabay
c=sqlite3.connect(sys.argv[1]); folder=Path(sys.argv[2])
a,b=next(r for r in c.execute("select started_at,ended_at from stage_runs where stage='stock' and ended_at is not null order by started_at desc") if r)
rows=c.execute("select idempotency_key from ledger_entries where provider_id='pixabay' and created_at>=? and created_at<=? order by created_at",(a,b)).fetchall()
clips=[]
for (k,) in rows:
    f=folder/(hashlib.sha256(f"tenant_default\n{k}".encode()).hexdigest()+'.json')
    if f.stat().st_size<800_000: continue
    d=json.loads(f.read_text(encoding='utf-8'))
    if 'video' in str(d['headers'].get('content-type')): clips.append(base64.b64decode(d['body_b64']))
clips=clips[:12]
print(len(clips),'clips',round(sum(map(len,clips))/1e6),'MB',flush=True)
want=None
for name,work in (('motion check',pixabay.stock_video_has_motion),('pictures out of a clip',lambda d:pixabay._shown_frames(d,'video',7.0,0.0,'16:9'))):
    want=None
    for n in (1,2,3,4):
        t=time.monotonic()
        with ThreadPoolExecutor(n) as pool: got=list(pool.map(work,clips))
        t=time.monotonic()-t
        want=want if want is not None else got
        print(name,n,'at a time',round(t,1),'s, same result:',got==want,flush=True)
