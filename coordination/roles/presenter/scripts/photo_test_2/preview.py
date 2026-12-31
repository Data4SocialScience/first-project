"""Free trial on this PC: the worker's own LivePortrait code with this photo, a few pictures only."""
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2

here, engine, old = Path(__file__).resolve().parent, Path(sys.argv[1]), Path(sys.argv[2])
sys.path.insert(0, str(engine / 'src'))
from presenter_jobs import worker  # noqa: E402

if __name__ == '__main__':
    out = Path(sys.argv[3]).resolve()
    shutil.rmtree(out, ignore_errors=True)
    (out / 'bundle').mkdir(parents=True)
    shutil.copy(engine / 'src/presenter_jobs/faces.py', out / 'bundle/faces.py')
    shutil.copy(old / 'src/face_landmarker.task', out / 'bundle/face_landmarker.task')
    source = out / 'source'
    worker.unpack(old / 'src/liveportrait.tar.gz', source)
    # The first picture must stay first: every movement is measured against it.
    wanted = [0, 60, 150, 240, 330, 420, 500]
    reader, n = cv2.VideoCapture(str(here.parent / 'photo-test/people/man-blue-suit/photo/movement/base.mp4')), 0
    while True:
        ok, frame = reader.read()
        if not ok:
            break
        if n in wanted:
            cv2.imwrite(str(out / f'in_{wanted.index(n):02d}.png'), frame)
        n += 1
    movement = out / 'movement.mp4'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-framerate', '25', '-i', str(out / 'in_%02d.png'),
                    '-pix_fmt', 'yuv420p', '-crf', '8', str(movement)], check=True)
    t = time.time()
    model = worker.LivePortrait(source, old / 'models', {'driving_multiplier': float(sys.argv[5])}, out / 'bundle', cpu=True)
    print('loaded', round(time.time() - t), 's', flush=True)
    folder, t = out / 'item', time.time()
    folder.mkdir()
    made, _ = model({'id': 'A'}, {'photo': here / sys.argv[4] / 'photo.png',
                                  'motion': movement}, folder)
    print('made', worker.count_frames(made), round(time.time() - t), 's')
    shutil.copy(made, here / (sys.argv[4] + '_7_pictures.mp4'))
