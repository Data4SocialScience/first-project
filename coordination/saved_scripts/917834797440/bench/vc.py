"""real voices, several mixes; the tail kept or removed"""
import sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import vp.media.voice_check as v
from vp.media.ffmpeg import run_ffmpeg
S=Path(sys.argv[1]); W=S/'vt'
SAFE="acompressor=threshold=-18dB:ratio=3:attack=5:release=100,loudnorm=I=-14:TP=-1:LRA=11,aresample=48000"
MUS="sine=f=110:d={d},volume=8dB[a];sine=f=220:d={d}[b];sine=f=277:d={d}[c];sine=f=330:d={d}[e];anoisesrc=d={d}:c=pink:a=0.25[n];[a][b][c][e][n]amix=5:normalize=0,tremolo=f=2:d=0.6"
def one(job):
    name,wav,d,cut,music=job; out=W/f'{name}_{cut}_{music}.m4a'
    f=f"[0:a]atrim=0:{d-cut},apad=whole_dur={d}[v]"
    if music is None: f+=f";[v]{SAFE}[o]"
    else: f+=f";{MUS.format(d=d)},volume={music}dB[m];[v][m]amix=2:normalize=0:duration=longest,{SAFE}[o]"
    run_ffmpeg(['-i',str(wav),'-filter_complex',f,'-map','[o]','-t',str(d),'-c:a','aac','-b:a','192k',str(out)],timeout_s=60)
    a=v._samples(wav,Path(mk(name,cut,music))); b=v._samples(out,Path(mk(name,cut,music))); e=v._audible_end(a); g=max(0,e-4000)
    return f"{name} removed {cut:>4}s music {music}: {v._likeness(a[g:e],b,g):.2f}"
def mk(*a):
    p=W/('_'.join(map(str,a))); p.mkdir(exist_ok=True); return p
jobs=[(n,S/'blind'/f'{n}.wav',d,c,m) for n,d in (('p1',33.62),('p2',31.995),('p3',24.52)) for c in (0,1.0,2.5,10) for m in (None,-20,-8,0)]
with ThreadPoolExecutor(3) as x:
    for r in x.map(one,jobs): print(r)
