import json,sys,traceback
from pathlib import Path
from presenter_jobs.hub import HuggingFace
h=HuggingFace('razadeve','latentsync16-canary-storage')
def t(name,f):
    try: print('OK ',name,'->',f())
    except Exception as e: print('BAD',name,'->',type(e).__name__,str(e)[:600])
rows=h._json(['jobs','hardware']); print('hardware rows',len(rows),'keys',list(rows[0]))
for r in rows: print('  ',{k:r[k] for k in list(r)[:8]})
plans=[json.loads(Path('private/lips-test',f'plan-{n}.json').read_text()) for n in('tbdub','latentsync')]
for p in plans: print({k:v for k,v in p.items() if k not in('appearances','files','items','engine_files')} if len(str(p))<3000 else list(p))
fl=None
for p in plans:
    s=json.dumps(p); 
    fl=p.get('flavor') or p.get('limits',{}).get('flavor'); print('flavor',fl)
t('check',lambda:h.check(fl))
for p in plans: t('find '+p['identity'][:12],lambda:h.find(p['identity']))
t('download missing',lambda:h.download('runs/does-not-exist/nothing.json',Path(sys.argv[1])/'nothing.json'))
jobs=h._json(['jobs','list','--all','--namespace','razadeve','--limit','0']); print('jobs',len(jobs), 'keys',list(jobs[0]) if jobs else None)
print([ (j.get('id'),str(j.get('status'))[:60]) for j in jobs[:4]])
if jobs: t('state of an old job',lambda:h.state(jobs[0].get('id',jobs[0].get('job_id'))))
