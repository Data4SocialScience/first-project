"""Free, this PC only: 20.56 s of Zeeshan's checked recording that begin calm, with a closed mouth."""
import json
from pathlib import Path

from presenter_jobs import footage

here = Path(__file__).parent
FRAMES = 514  # as long as Amjid's recording
folder = here.parent / 'speaking-video/people/zeeshan'
base = json.loads((folder / 'presenter.json').read_text(encoding='utf-8'))['base']
# Every movement is measured against the first picture, so it must be the usual pose: here the head
# is straight (0.6 degrees; the middle of the recording is 0.2) and the mouth closed. Picture 128 was
# tilted by 8 degrees, and the man in the photo leaned to the other side all the time.
START = 56
target = here / 'input/movement-zeeshan.mp4'
footage.cut_picture(base, START, FRAMES, target)
print('written', target)
