"""readable.py <folder of the stills> [look ...]: how well the letters stand out from what lies directly around them, at phone size
(wide 800, upright 390 points wide). Contrast as in the web rules (4.5 is good for normal text, 3 for large). For every still:
the middle value and the weakest tenth of the letters. Also the words that are not spoken yet."""
import sys
from pathlib import Path
import cv2,numpy as np
D=Path(sys.argv[1]); LOOKS=sys.argv[2:] or ['today','air','glass','cream']
def lum(b): x=b[...,::-1].astype(np.float32)/255; x=np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4); return x@np.array([.2126,.7152,.0722],np.float32)
for kind,wide in (('wide',800),('tall',390)):
    names=[p.stem.split('_')[2] for p in sorted(D.glob(f'{LOOKS[0]}_{kind}_*_black.png'))]
    for n in names:
        row=[]
        for l in LOOKS:
            f=cv2.imread(str(D/f'{l}_{kind}_{n}.jpg')); B=cv2.imread(str(D/f'{l}_{kind}_{n}_black.png')).astype(np.float32); W=cv2.imread(str(D/f'{l}_{kind}_{n}_white.png')).astype(np.float32)
            a=1-(W-B).mean(-1)/255; col=B.max(-1)/np.maximum(a,.05)
            letter=((a>.55)&(col<75)&(a>np.median(a[a>.3])+.03)) if l=='cream' else ((a>.45)&(col>205))
            k=wide/f.shape[1]; small=lambda x:cv2.resize(x.astype(np.float32),None,fx=k,fy=k,interpolation=cv2.INTER_AREA)
            m=small(letter); y=small(lum(f)); near=(m<.08).astype(np.float32); K=(9,9)
            around=cv2.blur(y*near,K)/np.maximum(cv2.blur(near,K),1e-3); on=(m>.6)&(cv2.blur(near,K)>.1)
            if on.sum()<20: row.append(f'{l}: -'); continue
            p,q=y[on],around[on]; c=(np.maximum(p,q)+.05)/(np.minimum(p,q)+.05); row.append(f'{l} {np.median(c):4.1f}/{np.percentile(c,10):4.1f}')
        print(f'{kind:5}{n:8}','   '.join(row))
