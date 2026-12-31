import sqlite3,sys,json,shutil
from pathlib import Path
from vp.media.ffmpeg import ffprobe,run_ffmpeg
S=Path(sys.argv[1]); O=Path('E:/content-engine/archive/vp_run/objects/tenant_default'); D=S/'clips'; D.mkdir(exist_ok=True)
c=sqlite3.connect(S/'arch/vp_dev.db'); best={}
for a,sz,p in c.execute("select artifact_id,size_bytes,params_json from artifacts where adapter_id='pixabay_stock' order by size_bytes"):
    best[json.loads(p)['provider_clip_id']]=(a,json.loads(p)['query'])
for a in ('art_b75d24b43ab3','art_0b73ccf89d0a'): shutil.copyfile(O/f'{a}.wav',D/f'{a}.wav')
rows=[]
for k,(a,q) in best.items():
    f=D/f'{k}.mp4'
    if not f.exists(): shutil.copyfile(O/f'{a}.mp4',f)
    p=ffprobe(f); rows.append(dict(id=k,q=q,w=p.width,h=p.height,d=round(p.duration_s,1)))
    t=S/'clips'/f'{k}.jpg'
    if not t.exists(): run_ffmpeg(['-ss',str(p.duration_s*.3),'-i',str(f),'-frames:v','1','-vf','scale=300:170:force_original_aspect_ratio=increase,crop=300:170',str(t)],timeout_s=60)
(D/'clips.json').write_text(json.dumps(rows))
for i,r in enumerate(rows): print(i,r['id'],r['w'],r['h'],r['d'],r['q'][:40])
lst=D/'t.txt'; lst.write_text(''.join(f"file '{r['id']}.jpg'\nduration 1\n" for r in rows))
run_ffmpeg(['-f','concat','-safe','0','-i',str(lst),'-vf','fps=1,tile=7x8:padding=4','-frames:v','1',str(S/'bench/clips.jpg')],timeout_s=60)
