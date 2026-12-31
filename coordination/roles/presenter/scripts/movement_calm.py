"""Would a calm person be stopped by the rule for frozen pictures, and is a real freeze found?
movement_calm.py VIDEO [SECONDS]: run it from a temporary folder. It checks the recording, the calmest
20 s in weak quality, and the same 20 s with three pictures frozen for 0.4 s."""
import subprocess
import sys

sys.path.insert(0, 'E:/content-engine/work/avatar-engine/src')
import numpy as np
from presenter_jobs import movement as m

video, seconds = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 60


def show(name, change, times):
    print(f'{name:24} calmest change {change.min():.3f}, middle {np.median(change):.2f}; '
          f'repeats {len(m.repeats(change))} of {len(times)}; frozen at {m.standing_still(change, times)}')


change, times = m.small_pictures(video, seconds)
show('whole', change, times)
size = round(20 / float(np.median(np.diff(times))))
at = min(range(0, max(1, len(change) - size), 30), key=lambda i: np.percentile(change[i:i + size], 90))
raw = subprocess.run(['ffmpeg', '-v', 'error', '-ss', str(times[at]), '-t', '20', '-i', video, '-an', '-vf',
                      'scale=640:360,format=gray', '-fps_mode', 'passthrough', '-f', 'rawvideo', '-'],
                     capture_output=True, check=True).stdout
calm = np.frombuffer(raw, np.uint8).reshape(-1, 360, 640).copy()
frozen = calm.copy()
for start in (100, 250, 400):
    frozen[start:start + 12] = frozen[start - 1]
for name, pictures in (('calm', calm), ('frozen', frozen)):
    for rate in ('400k', '100k'):
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '640x360',
                        '-r', '30', '-i', '-', '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p',
                        '-b:v', rate, 'calm.mp4'], input=pictures.tobytes(), check=True)
        show(f'{name}, {rate}', *m.small_pictures('calm.mp4'))
