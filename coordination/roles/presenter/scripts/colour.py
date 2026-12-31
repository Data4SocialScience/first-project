import json, cv2, numpy as np
from pathlib import Path
L=Path(__file__).parent; ids={e:json.loads((L/f'plan-{e}.json').read_text(encoding='utf-8'))['identity'] for e in('tbdub','latentsync')}
S=Path('C:/Users/codex/AppData/Local/Temp/claude/s/727915682003/scratchpad')
for n in('mehwish','zeeshan','glasses'):
    box=json.loads((L/'state'/ids['tbdub']/'results'/f'{n}.json').read_text())['face_boxes']
    caps=[cv2.VideoCapture(str(L/f'input3/{n}.mp4'))]+[cv2.VideoCapture(str(L/'state'/ids[e]/'results'/f'{n}.mp4')) for e in ids]
    vals=[];rows=[]
    for i in range(121):
        fr=[c.read()[1] for c in caps]
        if i%20: continue
        x1,y1,x2,y2=map(int,box[i]);s=x2-x1
        f=[p.astype(np.float32) for p in fr]
        row=[]
        for (a,b,c,d) in ((.35,.65,.14,.2),(.28,.36,.5,.58),(.66,.74,.5,.58),(.4,.6,.62,.76),(.02,.1,.1,.4)):
            sl=np.s_[y1+int(c*s):y1+int(d*s),x1+int(a*s):x1+int(b*s)]
            o=f[0][sl].mean((0,1)); row.append([f[1][sl].mean((0,1))-o, f[2][sl].mean((0,1))-o])
        vals.append(row)
        if i==60: cv2.imwrite(str(S/f'full_{n}.jpg'),np.hstack([cv2.resize(p[y1:y2,x1:x2],(640,640)) for p in fr]),[1,95])
    m=np.mean(vals,0).round(1)
    for k,w in enumerate(('forehead','cheek left','cheek right','mouth','beside face')): print(n,w,'BGR change tbdub',m[k][0],'latentsync',m[k][1])
