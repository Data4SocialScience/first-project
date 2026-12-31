r"""Free: does the script of a finished video sound like the sample the owner chose? Counted, not judged.

  python like_sample.py SAMPLE_scripts.json NAME JOB_FOLDER      NAME such as friend_cheap; JOB_FOLDER holds objects\tenant_default

Run with the .venv of work\script and PYTHONPATH=src. The limits were written on 31 December 2026, before the first sample.
"""
import json, sys
from pathlib import Path
from vp.scripting.spoken import spoken_counts

sample = json.loads(Path(sys.argv[1]).read_text(encoding='utf-8'))[sys.argv[2]]
files = [json.loads(f.read_bytes()) for f in sorted((Path(sys.argv[3]) / 'objects/tenant_default').glob('art_*.bin'), key=lambda f: f.stat().st_mtime_ns) if f.read_bytes()[:1] == b'{']
video = [d for d in files if isinstance(d, dict) and d.get('segments') and 'spoken_counts' in d][-1]
a, b = (spoken_counts([s['text'] for s in d['segments']], 'ur') for d in (sample, video))
share = lambda c: c['sentences_to_viewer'] / max(c['sentences'], 1)
checks = [
    ('style of speaking', sample['speaking_style'], video.get('speaking_style', 'teacher'), sample['speaking_style'] == video.get('speaking_style', 'teacher')),
    ('words a sentence (at most 3 more)', a['words_per_sentence'], b['words_per_sentence'], b['words_per_sentence'] <= a['words_per_sentence'] + 3),
    ('longest sentence (at most 24)', a['longest_sentence'], b['longest_sentence'], b['longest_sentence'] <= 24),
    ('sentences to the viewer (at least half the share)', f'{share(a):.0%}', f'{share(b):.0%}', share(b) >= share(a) / 2),
    ('sentences that hide who acts (at most 1)', a['sentences_is_being_done'], b['sentences_is_being_done'], b['sentences_is_being_done'] <= 1),
    ('sentences still marked (none)', len(sample['for_readers']), len(video.get('for_readers', [])), not video.get('for_readers')),
]
for name, x, y, ok in checks: print('OK ' if ok else 'NO ', f'{name}: sample {x}, video {y}')
raise SystemExit(0 if all(c[3] for c in checks) else 1)
