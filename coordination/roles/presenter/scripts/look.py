"""look.py ENGINE NAME: is the result shifted in time, how much did light change, and where (free)."""
import json, sys
from pathlib import Path
import cv2, numpy as np
L = Path(__file__).parent; engine, name = sys.argv[1:3]
idt = json.loads((L/f'plan-{engine}.json').read_text(encoding='utf-8'))['identity']
R = L/'state'/idt/'results'; TB = json.loads((L/'plan-tbdub.json').read_text(encoding='utf-8'))['identity']; boxes = json.loads((L/'state'/TB/'results'/f'{name}.json').read_text())['face_boxes']  # LatentSync records none
a, b = cv2.VideoCapture(str(L/f'input3/{name}.mp4')), cv2.VideoCapture(str(R/f'{name}.mp4'))
one, two = [], []
N = 200
for i in range(N):
    ok, x = a.read(); ok2, y = b.read()
    if not (ok and ok2): break
    one.append(x); two.append(y)
g = lambda p: cv2.cvtColor(p, cv2.COLOR_BGR2GRAY).astype(np.float32)
def eyes(p, i):
    x1, y1, x2, y2 = map(int, boxes[i]); s = x2-x1
    return g(p)[y1+int(.2*s):y1+int(.42*s), x1+int(.2*s):x2-int(.2*s)]
def body(p, i):
    y2 = int(boxes[i][3]); return g(p)[min(y2+10, 1000):]
for word, part in (('eyes', eyes), ('body', body)):
    out = {}
    for d in range(-4, 5):
        out[d] = round(float(np.mean([np.abs(part(two[i], i)-part(one[i+d], i)).mean() for i in range(8, len(one)-8, 7)])), 2)
    print(engine, name, word, 'difference by shift:', out)
x1, y1, x2, y2 = map(int, boxes[50]); d = two[50].astype(np.float32)-one[50].astype(np.float32); s = x2-x1
print('colour change B,G,R: just inside the top edge', d[y1+6:y1+30, x1+20:x2-20].mean((0,1)).round(1), 'left edge', d[y1+20:y2-20, x1+6:x1+30].mean((0,1)).round(1), 'just outside', d[max(y1-30,0):y1-6, x1:x2].mean((0,1)).round(1))
