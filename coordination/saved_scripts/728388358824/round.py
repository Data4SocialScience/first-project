import json,sys
from pathlib import Path
from presenter_jobs.hub import HuggingFace
from presenter_jobs.plan import check_plan
from lipsync.records import sha256
S=Path(sys.argv[1]); h=HuggingFace('razadeve','latentsync16-canary-storage')
a=S/'free check.txt'; a.write_text('Upload test without any media. Safe to delete.\n',encoding='utf-8'); b=S/'free-check-back.txt'; b.unlink(missing_ok=True)
r='runs/free-check-2026-12-28/bundle/free-check.txt'
h.upload(a,r); print('back',h.download(r,b),'same',sha256(a)==sha256(b))
for n in('tbdub','latentsync'):
    p=json.loads(Path('private/lips-test',f'plan-{n}.json').read_text()); check_plan(p); print(n,'plan still fits',p['limits'])
