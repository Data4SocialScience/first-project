"""long.py <scratch> <out>: draw 165 s of 9:16 captions; time and highest memory of this program and everything it starts."""
import sys,json,time,threading,ctypes,shutil
from ctypes import wintypes as W
from pathlib import Path
S=Path(sys.argv[1]); out=S/'fast'/sys.argv[2]
from vp.domain.timeline import *
from vp.media.captions import group_caption_words
import vp.media.graphics as G
k=ctypes.WinDLL('kernel32'); ps=ctypes.WinDLL('psapi'); k.OpenProcess.restype=W.HANDLE; k.CreateToolhelp32Snapshot.restype=W.HANDLE
class PE(ctypes.Structure): _fields_=[('s',W.DWORD),('u',W.DWORD),('pid',W.DWORD),('h',ctypes.c_void_p),('m',W.DWORD),('t',W.DWORD),('pp',W.DWORD),('b',W.LONG),('f',W.DWORD),('n',ctypes.c_char*260)]
class MC(ctypes.Structure): _fields_=[('cb',W.DWORD),('pf',W.DWORD)]+[(x,ctypes.c_size_t) for x in 'pws ws a b c d pu ppu priv'.split()]
def tree():
    h=k.CreateToolhelp32Snapshot(2,0); e=PE(); e.s=ctypes.sizeof(PE); L=[]
    ok=k.Process32First(W.HANDLE(h),ctypes.byref(e))
    while ok: L.append((e.pid,e.pp)); ok=k.Process32Next(W.HANDLE(h),ctypes.byref(e))
    k.CloseHandle(W.HANDLE(h)); mine={k.GetCurrentProcessId()}
    for _ in range(6): mine|={p for p,q in L if q in mine}
    return mine
def mem(pid):
    h=k.OpenProcess(0x1000|0x10,False,pid)
    if not h: return 0
    c=MC(); c.cb=ctypes.sizeof(MC); ps.GetProcessMemoryInfo(W.HANDLE(h),ctypes.byref(c),c.cb); k.CloseHandle(W.HANDLE(h)); return c.priv
peak=[0,0]; stop=False
def watch():
    me=k.GetCurrentProcessId()
    while not stop:
        t=tree(); peak[0]=max(peak[0],sum(map(mem,t))); peak[1]=max(peak[1],mem(me)); time.sleep(.25)
w=[];o=0.0
for f in ('job_8414348dd4c7','job_ac61b1a9ff8d'):
    ws=json.load(open(S/f'arch/cp/{f}.json',encoding='utf-8'))['word_timings']; w+=[{**x,'start_s':x['start_s']+o,'end_s':x['end_s']+o} for x in ws]; o=w[-1]['end_s']+.3
from vp.contracts.base import ArtifactRef
caps=tuple(CaptionClip(clip_id=f'c{i}',track_id='C1',language='ur',direction='rtl',text=' '.join(x['word'] for x in c),words=tuple(CaptionWord(word=x['word'],start_s=x['start_s'],end_s=x['end_s']) for x in c),animation='pop_word',font_asset_id='x',font_size_px=160,timeline_start_s=c[0]['start_s'],timeline_end_s=c[-1]['end_s']) for i,c in enumerate(group_caption_words(w,limit_s=o)))
tl=Timeline(timeline_id='x',job_id='j',tenant_id='t',width=1080,height=1920,aspect_ratio='9:16',fps=30,duration_s=o,tracks=(Track(track_id='C1',kind='caption'),),video_clips=(),audio_clips=(),caption_clips=caps)
shutil.rmtree(out,ignore_errors=True); out.mkdir(); th=threading.Thread(target=watch); th.start(); a=time.time()
import collections; T=collections.Counter()
def wrap(n):
    f=getattr(G,n)
    def g(*x,**y):
        t=time.time()
        try: return f(*x,**y)
        finally: T[n]+=time.time()-t
    setattr(G,n,g)
[wrap(n) for n in ('_run_browser','_draw_sheet','_cut_sheet','encode_raw_frames','run_ffmpeg') if hasattr(G,n)]
try: L=G.draw_text_layers(tl,width=1080,height=1920,fonts=Path('config/fonts'),work=out)
finally: stop=True; th.join()
c=MC(); c.cb=ctypes.sizeof(MC); h=k.OpenProcess(0x1000|0x10,False,k.GetCurrentProcessId()); ps.GetProcessMemoryInfo(W.HANDLE(h),ctypes.byref(c),c.cb); print({n:round(v) for n,v in T.items()},'own peak',round(c.ppu/2**30,2),'GB'); print(sys.argv[2],f'{o:.0f}s, {len(w)} words: {time.time()-a:.0f}s, highest memory all {peak[0]/2**30:.2f} GB, own program {peak[1]/2**30:.2f} GB',flush=True)
