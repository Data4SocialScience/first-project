"""Free: look at a moved clip before the lips are paid. look_moved.py VIDEO SHEETS_FOLDER
Prints length, dark line, lean, head turns, eyes, stand-still, jumps; writes whole.jpg and faces.jpg."""
import sys
from pathlib import Path

import cv2
import numpy as np
from presenter_jobs.__main__ import face_model
from presenter_jobs.faces import FaceFinder

video, out = sys.argv[1], Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
cap, n = cv2.VideoCapture(video), 0
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
shown = set(np.linspace(0, total - 1, 12).astype(int))
rows, whole, faces, lost, still, jumps, dark, last, spot = [], [], [], [], 0, [], [], None, None
with FaceFinder(face_model(Path.home() / '.presenter_jobs/cache')) as finder:
    while True:
        ok, x = cap.read()
        if not ok:
            break
        g = cv2.cvtColor(x, cv2.COLOR_BGR2GRAY).astype(np.int16)
        # a dark line: an outer row or column much darker than the picture six pixels further in
        dark.append(max(float(np.percentile(b - a, 90)) for a, b in (
            (g[0], g[6]), (g[-1], g[-7]), (g[:, 0], g[:, 6]), (g[:, -1], g[:, -7]))))
        small = cv2.resize(x, (480, 270), interpolation=cv2.INTER_AREA).astype(np.int16)
        if last is not None:
            step = float(np.abs(small - last).mean())
            jumps.append(step)
            still += step < 0.02
        last = small
        if n % 4 == 0 or n in shown:
            a = finder.find(cv2.cvtColor(x, cv2.COLOR_BGR2RGB))
            if a is None:
                lost.append(n)
            else:
                p = a.points
                d = p[454] - p[234]
                rows.append((n, np.degrees(np.arctan2(d[1], d[0])), 2 * (p[1][0] - p[234][0]) / d[0] - 1,
                             np.linalg.norm(p[159] - p[145]) / np.linalg.norm(p[10] - p[152])))
                if spot is None:
                    c, r = p[1], int(np.linalg.norm(p[10] - p[152]))
                    spot = [max(0, int(c[1]) - r), int(c[1]) + r, max(0, int(c[0]) - r), int(c[0]) + r]
        if n in shown:
            tile = cv2.resize(x, (640, 360), interpolation=cv2.INTER_AREA)
            cv2.putText(tile, str(n), (8, 28), 0, 0.8, (0, 0, 255), 2)
            whole.append(tile)
            if spot:
                faces.append(cv2.resize(x[spot[0]:spot[1], spot[2]:spot[3]], (480, 480)))
        n += 1
for name, tiles in (('whole', whole), ('faces', faces)):
    tiles += [np.zeros_like(tiles[0])] * (-len(tiles) % 3)
    cv2.imwrite(str(out / f'{name}.jpg'), np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, len(tiles), 3)]))
R, J = np.array(rows, float), np.array(jumps or [0.0])
print('pictures', n, '| no face in', lost)
print('darkest edge line', round(max(dark), 1), '(old line: far above 30) at picture', int(np.argmax(dark)))
print('lean: middle', round(np.median(R[:, 1]), 1), 'range', np.round(np.percentile(R[:, 1], [2, 98]), 1), 'degrees')
print('turn range', np.round(np.percentile(R[:, 2], [2, 98]), 2), '| eyes closed in', round(100 * np.mean(R[:, 3] < 0.025)), '%')
print('pictures that stand still', still, '| biggest step', round(J.max(), 2), 'at', int(J.argmax()) + 1,
      '| usual step', round(float(np.median(J)), 2))
