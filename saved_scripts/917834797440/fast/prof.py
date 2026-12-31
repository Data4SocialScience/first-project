"""prof.py <scratch> <look> <seconds>: where does drawing the captions spend its time?"""
import sys,json,time,collections,shutil
from pathlib import Path
from vp.domain.timeline import *
from vp.media.captions import group_caption_words
import vp.media.graphics as G
S=Path(sys.argv[1]); look=sys.argv[2]; L=float(sys.argv[3]); w,h=(1080,1920) if look=='pop_word' else (1920,1080)
W=[x for x in json.load(open(S/'arch/cp/job_8414348dd4c7.json',encoding='utf-8'))['word_timings'] if x['end_s']<L]
def timeline():
    caps=tuple(CaptionClip(clip_id=f'c{i}',track_id='C1',language='ur',direction='rtl',text=' '.join(x['word'] for x in c),words=tuple(CaptionWord(word=x['word'],start_s=x['start_s'],end_s=x['end_s']) for x in c),animation=look,font_asset_id='x',font_size_px=160,timeline_start_s=c[0]['start_s'],timeline_end_s=c[-1]['end_s']) for i,c in enumerate(group_caption_words(W,limit_s=L)))
    return Timeline(timeline_id='x',job_id='j',tenant_id='t',width=w,height=h,aspect_ratio='16:9' if w>h else '9:16',fps=30,duration_s=L,tracks=(Track(track_id='C1',kind='caption'),),video_clips=(),audio_clips=(),caption_clips=caps)
def states():
    st=[]; caps=timeline().caption_clips
    for c,f in zip(caps,[*caps[1:],None]):
        st+=G._caption_states(c,h>w)
        if f is None or f.timeline_start_s>c.timeline_end_s+.02: st.append((c.timeline_end_s,""))
    return st
if __name__=='__main__':
    T=collections.Counter(); N=collections.Counter()
    def wrap(name,label):
        f=getattr(G,name)
        def g(*a,**k):
            t=time.time()
            try: return f(*a,**k)
            finally: T[label]+=time.time()-t; N[label]+=1
        setattr(G,name,g)
    [wrap(a,b) for a,b in (('_run_browser','browser'),('run_ffmpeg','ffmpeg'),('_draw_sheet','sheet total'),('_cut_sheet','cut'),('encode_raw_frames','film')) if hasattr(G,a)]
    out=S/'fast'/(sys.argv[4] if len(sys.argv)>4 else f'work_{look}'); shutil.rmtree(out,ignore_errors=True); out.mkdir()
    t=time.time(); r=G.draw_text_layers(timeline(),width=w,height=h,fonts=Path('config/fonts'),work=out)
    print(look,len(W),'words',f'total {time.time()-t:.0f}s',{k:(N[k],round(v)) for k,v in T.items()},'film MB',round(r[0].path.stat().st_size/1e6))
