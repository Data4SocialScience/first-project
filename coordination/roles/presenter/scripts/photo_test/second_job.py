"""Free: the price of the lips job. A slightly drifting photo stands in for the paid result."""
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

from presenter_jobs import plan

here = Path(__file__).parent
FRAMES = 514
folder = here / 'standin'
folder.mkdir(exist_ok=True)
picture = cv2.imdecode(np.fromfile(str(here / 'people/man-blue-suit/photo/photo/photo.png'), np.uint8), 1)
clip = folder / 'STAND-IN_no_new_movement.mp4'
pipe = subprocess.Popen(
    ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'bgr24', '-s', '1920x1080',
     '-r', '25', '-i', '-', '-c:v', 'libx264', '-crf', '14', '-pix_fmt', 'yuv420p', str(clip)],
    stdin=subprocess.PIPE)
for n in range(FRAMES):
    move = np.float32([[1, 0, 6 * np.sin(n / 20)], [0, 1, 4 * np.sin(n / 31)]])
    pipe.stdin.write(cv2.warpAffine(picture, move, (1920, 1080), borderMode=cv2.BORDER_REPLICATE).tobytes())
pipe.stdin.close()
assert pipe.wait() == 0
sys.path.insert(0, str(here))
import after_yes  # noqa: E402

after_yes.second_plan(clip, folder / 'lips', name='stand-in')
for engine in ('liveportrait', 'tbdub'):
    e, m = plan.expected_minutes(engine, FRAMES), plan.suggested_minutes(engine, FRAMES)
    print('PRICE', engine, 'expected', round(e, 1), 'min', round(e * 2.5 / 60 * 100), 'cents | limit', m,
          'min | highest', plan.highest_cost_cents(m, 2.5), 'cents')
