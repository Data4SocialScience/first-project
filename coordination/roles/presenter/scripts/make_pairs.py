"""A and B without names, one pair per clip; same colour label, sound and encoding (free, this PC only)."""
import json, secrets, shutil
from pathlib import Path
from presenter_jobs import compare, footage
here = Path(__file__).parent
voice = 'E:/content-engine/runs/voice-trial-amjid/amjid.wav'
ids = {e: json.loads((here / f'plan-{e}.json').read_text(encoding='utf-8'))['identity'] for e in ('tbdub', 'latentsync')}
pieces = json.loads((here / 'pieces.json').read_text(encoding='utf-8'))
work = here / 'compare'; show = here / 'CHOOSE'; show.mkdir()
sheet = []
# Random, but never one model on the same letter in every pair (that happened on 30 December 2026).
while len(set(swaps := [secrets.randbelow(2) for _ in pieces])) < 2:
    pass
for number, (name, plain) in enumerate((('mehwish', 'woman'), ('zeeshan', 'man_moving_hands'), ('glasses', 'man_with_glasses')), 1):
    folder = work / name; folder.mkdir(parents=True)
    _, spoken, frames = pieces[name]
    footage.ffmpeg('-ss', spoken / 25, '-i', voice, '-t', frames / 25, folder / 'voice.wav')
    pair = []
    for engine, identity in ids.items():
        # The raw picture values are the same in both (measured); only the label differed.
        out = folder / f'{engine}.mp4'
        footage.ffmpeg('-i', here / 'state' / identity / 'results' / f'{name}.mp4', '-map', '0:v:0', '-c', 'copy', '-bsf:v',
                       'h264_metadata=video_full_range_flag=0:colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1', out)
        pair.append((engine, out))
    made = compare.blind_pair(*pair, folder / 'voice.wav', folder / 'pair', choose=lambda _: swaps[number - 1])
    for letter in 'AB':
        shutil.copyfile(made / f'{letter}.mp4', show / f'{number}_{plain}_{letter}.mp4')
    text = (made / 'SCORE_SHEET.md').read_text(encoding='utf-8')
    sheet.append(text.replace('# Score sheet', f'# Clip {number}: {plain}'))
(show / 'SCORE_SHEET.md').write_text('A and B change places at random from clip to clip.\n\n' + '\n\n'.join(sheet), encoding='utf-8')
print('done')
