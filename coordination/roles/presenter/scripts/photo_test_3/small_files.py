"""Only the small pinned files (settings, word list): no model weights."""
import hashlib,json,struct,sys,urllib.request as u
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
pins=json.loads(Path('E:/content-engine/work/avatar-engine/src/presenter_jobs/pins.json').read_text(encoding='utf-8'))
out=Path(__file__).parent/'real'
def one(m):
    url=f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{m['file']}"
    if m['file'].endswith('.safetensors'):  # only the table of contents at the start
        n=struct.unpack('<Q',u.urlopen(u.Request(url,headers={'Range':'bytes=0-7'}),timeout=60).read(8))[0]
        raw=u.urlopen(u.Request(url,headers={'Range':f'bytes=8-{7+n}'}),timeout=60).read(n)
        t=out/(m['to']+'.header.json')
    else:
        raw=u.urlopen(url,timeout=90).read(); assert hashlib.sha256(raw).hexdigest()==m['sha256'],m['file']; t=out/m['to']
    t.parent.mkdir(parents=True,exist_ok=True); t.write_bytes(raw); return m['to'],len(raw)
with ThreadPoolExecutor(5) as p:
    for r in p.map(one,pins['engines']['wan-animate-2']['models']): print(*r)
