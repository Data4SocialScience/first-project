import sys,json,subprocess,ctypes,time,threading
from ctypes import wintypes as w
from pathlib import Path
from vp.media.ffmpeg import ffmpeg_bin
S=Path(sys.argv[1]); CL=[r for r in json.load(open(S/'clips/clips.json',encoding='utf-8')) if r['d']>=7]
class PMC(ctypes.Structure): _fields_=[('cb',w.DWORD),('f',w.DWORD)]+[(n,ctypes.c_size_t) for n in ('peak_ws','ws','a','b','c','d','pagefile','peak_pagefile')]
def run(n,opt,extra='',W=960,H=540):
    g=[]
    for i in range(n):
        p=str(S/'clips'/f"{CL[i%len(CL)]['id']}.mp4").replace('\\','/').replace(':','\\:')
        g.append(f"movie=filename='{p}'{opt},trim=duration=4,setpts=PTS-STARTPTS+{i*4}/TB,fps=30,setsar=1,scale={W}:{H},format=yuv420p{extra}[v{i}]")
    g.append(f"color=c=black:s={W}x{H}:r=30:d={n*4}[b0]")
    for i in range(n): g.append(f"[b{i}][v{i}]overlay=enable='between(t,{i*4},{i*4+4})'[b{i+1}]")
    f=S/'long'/'g.txt'; f.write_text(';\n'.join(g).replace(f'[b{n}]','[out0]'),encoding='utf-8')
    p=subprocess.Popen([ffmpeg_bin(),'-hide_banner','-loglevel','error','-f','lavfi','-graph_file',str(f),'-i','x','-c:v','libx264','-preset','veryfast','-crf','28','-f','null','-'])
    t=time.time(); pk=0; c=PMC(); c.cb=ctypes.sizeof(c)
    while p.poll() is None:
        ctypes.windll.kernel32.K32GetProcessMemoryInfo(w.HANDLE(int(p._handle)),ctypes.byref(c),c.cb); pk=c.peak_pagefile/2**30
        if pk>6.5: p.kill(); print('  killed at 6.5 GB')
        time.sleep(.2)
    print(f'{n} clips {opt or "as now":14} {pk:.2f} GB {time.time()-t:.0f} s',flush=True)
for a in sys.argv[2:]: n,o=a.split(',',1); run(int(n),o)
