"""looks.py <folder with wide.json tall.json clean_wide.mp4 clean_tall.mp4> <out folder> stills|film [look ...]
The same pictures, captions and texts of test video 2 in several looks. Free. Only the CSS of vp/media/graphics.py is changed here."""
import json,subprocess,sys,tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import vp.media.graphics as G
from vp.domain.timeline import Timeline
IN,OUT,DO=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]; OUT.mkdir(parents=True,exist_ok=True)
FONTS=Path('assets/fonts') if Path('assets/fonts').exists() else next(p.parent for p in Path('.').rglob('NotoNastaliqUrdu-VF.ttf') if '.venv' not in str(p))
import math
def ring(w,c,n=16): return ','.join(f'{w*math.cos(math.tau*k/n):.3f}em {w*math.sin(math.tau*k/n):.3f}em 0 {c}' for k in range(n))
SOFT_BOX='.row{border:0;border-radius:.0px}.line{background:#ffffffb0}.chapter{border-radius:26px}.chapter b{background:none}'
LOOKS={
 # as it is today: only to compare, not for the sheet
 'today':(None,''),
 # 1 the upright style in both formats: no box, a thinner grey line, a warm word
 'air':('pop_word',f"""
.cap .w{{text-shadow:{ring(.068,'#20252e')},0 0 .14em #1c2028,0 .03em .3em #1c2028b0}}
.pop_word .on{{color:#FFDF80}}.a,.list .head,.num{{color:#FFDF80}}
.row,.chapter{{background:#2f3644b8}}.band{{background:#2f3644dc}}.row,.band,.chapter{{border:0;border-radius:34px;box-shadow:0 6px 34px #1c202840}}
.row .w,.band .w,.chapter .w{{text-shadow:{ring(.03,'#2e333d')},0 .03em .16em #1c2028a0}}"""),
 # 2 a light box you can see through, round, no hard edge, in both formats
 'glass':('calm_plate',"""
.calm_plate{font-weight:700}
.calm_plate .fit{background:#2f364499;border-radius:.62em;padding:.1em .62em;box-shadow:0 0 .5em .12em #2f364440}
.calm_plate .w{text-shadow:0 0 .08em #1c2028,0 0 .16em #1c2028c0,0 .02em .26em #1c2028a0}
.calm_plate .on ~ .w{opacity:.8!important}
.a,.list .head,.num{color:#FFDF80}
.row,.chapter{background:#2f364499}.band{background:#2f3644d4}.row,.band,.chapter{border:0;border-radius:40px;box-shadow:0 0 34px 8px #2f364440}
.row .w,.band .w,.chapter .w{text-shadow:0 0 .08em #1c2028,0 0 .16em #1c2028c0,0 .02em .26em #1c2028a0}"""),
 # 3 a light warm card with dark letters, in both formats
 'cream':('calm_plate',"""
.calm_plate{font-weight:700;color:#2b3038}
.calm_plate .fit{background:#fff8ecd1;border-radius:.62em;padding:.1em .62em;box-shadow:0 .04em .5em #2f364433}
.calm_plate .w{text-shadow:none}.calm_plate .on{color:#0c6f73}
.calm_plate .on ~ .w{opacity:.62!important}
.row,.chapter{background:#fff8ecd9}.band{background:#fff8ecf2}.row,.band,.chapter{color:#2b3038;border:0;border-radius:40px;box-shadow:0 6px 34px #2f364433}
.row .w,.band .w,.chapter .w{text-shadow:none}.g .fit{text-shadow:none}.a{color:#0c6f73}"""),
}
CSS0=G._CSS
STILLS={'wide':[('opening',1.7),('dark',5.2),('list',22.8),('white',24.6),('busy',64.6)],'tall':[('dark',5.2),('list',22.8),('white',24.6),('busy',64.6)]}
FILM=(17.9,29.9)
def run(*a): subprocess.run(['ffmpeg','-v','error','-y',*map(str,a)],check=True)
def one(look,kind):
    t=json.loads((IN/f'{kind}.json').read_text(encoding='utf-8')); anim,_=LOOKS[look]
    want=[(a-.01,a+.01) for _,a in STILLS[kind]] if DO=='stills' else [FILM]
    hit=lambda c:any(c['timeline_start_s']<b and c['timeline_end_s']>a for a,b in want)
    t['caption_clips']=[{**c,**({'animation':anim} if anim else {})} for c in t['caption_clips'] if hit(c)]; t['graphics_clips']=[g for g in t['graphics_clips'] if hit(g)]
    for g in t['graphics_clips']: g['spec']['text']=g['spec']['text'].replace('*','').strip()
    w,h=(1920,1080) if kind=='wide' else (1080,1920); clean=IN/f'clean_{kind}.mp4'
    with tempfile.TemporaryDirectory(dir=OUT,ignore_cleanup_errors=True) as d:
        layers=G.draw_text_layers(Timeline.model_validate(t),width=w,height=h,fonts=FONTS,work=Path(d))
        def paint(extra,ins,out,at,tail,back=None):
            args=back or [*extra,'-i',clean]; chain,last=[],'0:v'; n=1
            for l in layers:
                if l.end_s<=at[0] or l.start_s>=at[1]: continue
                off=l.start_s-at[0]; args+=(['-itsoffset',f'{off:.4f}'] if off>=0 else ['-ss',f'{-off:.4f}'])+['-i',l.path]; chain.append(('' if off>=0 else f'[{n}:v]setpts=PTS-STARTPTS[t{n}];')+f"[{last}][{f'{n}:v' if off>=0 else f't{n}'}]overlay={l.x}:{l.y}:eof_action=pass[v{n}]"); last=f'v{n}'; n+=1
            chain.append(f'[{last}]{tail}[o]'); run(*args,'-filter_complex',';'.join(chain),'-map','[o]',*ins,out)
        if DO=='stills':
            for name,a in STILLS[kind]: paint(['-ss',a],['-frames:v',1,'-q:v',2,'-update',1],OUT/f'{look}_{kind}_{name}.jpg',(a,a+.05),'null')
            for name,a in STILLS[kind]:   # the text alone on black and on white: for readable.py
                for c in ('black','white'): paint([],['-frames:v',1,'-update',1],OUT/f'{look}_{kind}_{name}_{c}.png',(a,a+.05),'null',['-f','lavfi','-i',f'color={c}:s={w}x{h}:r=30:d=1'])
        else:
            a,b=FILM; paint(['-ss',a,'-t',b-a],['-map','0:a','-t',b-a,'-c:v','libx264','-crf',20,'-preset','medium','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k','-movflags','+faststart'],OUT/f'{look}_{kind}.mp4',(a,b),'scale=960:-2' if kind=='wide' else 'scale=540:-2')
    return f'{look} {kind}'
if __name__=='__main__':
    for look in sys.argv[4:] or LOOKS:   # one look at a time: the CSS belongs to the whole module
        G._CSS=CSS0+LOOKS[look][1]
        with ThreadPoolExecutor(2) as p: print(*p.map(lambda k:one(look,k),('wide','tall')),flush=True)
