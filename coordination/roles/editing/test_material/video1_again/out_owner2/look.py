import json,subprocess,sys
from pathlib import Path
name=sys.argv[1]; film={'wide':('wide_master.mp4','master',(384,216)),'tall':('tall_master.mp4','vertical',(216,384))}[name]
old=f"E:/content-engine/runs/test-video-1/20261229-012433/outputs/job_bb62dca1bbe0_{film[1]}.mp4"; w,h=film[2]
t=json.loads(Path(name+'.json').read_text(encoding='utf-8')); c=sorted(t['video_clips'],key=lambda c:c['timeline_start_s'])
mids=[c0['timeline_start_s']+(c0['source_out_s']-c0['source_in_s'])*.5 for c0 in c]; per=6 if name=='wide' else 9
for part in range(0,18,per):
    ts=mids[part:part+per]; cmd=['ffmpeg','-v','error','-y']
    for f in (old,film[0]):
        for x in ts: cmd+=['-ss',f'{x:.2f}','-i',f]
    n=len(ts); fl=''.join(f"[{i}:v]trim=end_frame=1,scale={w}:{h},setsar=1[v{i}];" for i in range(2*n))
    fl+=''.join(f'[v{i}]' for i in range(n))+f'hstack={n}[a];'+''.join(f'[v{i+n}]' for i in range(n))+f'hstack={n}[b];[a][b]vstack[o]'
    subprocess.run(cmd+['-filter_complex',fl,'-map','[o]','-frames:v','1',f'look/{name}{part//per}.jpg'],check=True)
    print(part//per,[round(x,1) for x in ts])
