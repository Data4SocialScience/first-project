import json,sys
from pathlib import Path
from presenter_jobs.hub import HuggingFace
from presenter_jobs.plan import PINS
from huggingface_hub.cli._cli_utils import parse_volumes
h=HuggingFace('razadeve','latentsync16-canary-storage')
for n in('tbdub','latentsync'):
    p=json.loads(Path('private/lips-test',f'plan-{n}.json').read_text()); l=p['limits']
    c=h.job_command(p['identity'],PINS['image'],l['minutes'],l['flavor'],['python','/job/bundle/worker.py','--root','/job','--order-sha256','0'*64])
    assert c[:2]==['jobs','run']; c=['jobs','run','--dry-run',*c[2:]]
    print(h._call(c)); print(parse_volumes([c[c.index('--volume')+1]]))
