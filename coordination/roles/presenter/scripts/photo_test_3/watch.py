"""Free, after the job: the film with the recording's own voice, for the owner to watch. Private test only."""
import subprocess
from pathlib import Path

import json
here = Path(__file__).resolve().parent
identity = json.loads((here / 'plan.json').read_text(encoding='utf-8'))['identity']
folder = here / 'state' / identity / 'results'
clip = next((p for p in (folder / 'photo.mp4', folder / 'photo-part.mp4') if p.exists()), here / 'movement-241.mp4')
SOUND = 'E:/content-engine/videos_for_test/zeeshan_aziz_32sec.mp4'
# The prepared recording left out 94 repeated pictures, so it runs faster than the voice: 32.93 s became 27.68 s.
FASTER, START = 32.933 / 27.68, 56 / 25
target = here / 'WATCH' / ('photo-man-new-model.mp4' if clip.parent == folder else 'rehearsal-movement-with-voice.mp4')
target.parent.mkdir(exist_ok=True)
subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-i', str(clip), '-ss', str(START * FASTER), '-i', SOUND,
                '-map', '0:v', '-map', '1:a', '-af', f'atempo={FASTER:.5f}', '-c:v', 'copy', '-c:a', 'aac', '-shortest',
                str(target)], check=True)
print(target)
