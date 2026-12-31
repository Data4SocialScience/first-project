"""Measure one page file: sound length, and the voice looked up in it. Prints only pair and side."""
import json,sys,tempfile
from pathlib import Path
from vp.domain.timeline import Timeline
from vp.media.ffmpeg import ffprobe
from vp.media.voice_check import voice_to_the_end
S=Path(sys.argv[1]); E=Path('E:/content-engine/coordination/roles/editing'); k=json.loads((E/'proof/blind_test_key_2026-12-27.json').read_text())
for i in sys.argv[2:]:
    for side in 'AB':
        f=E/'blind_test'/f'pair{i}_{side}.mp4'; p=ffprobe(f)
        tl=Timeline.model_validate_json((S/'blind'/f"p{i}_{k[f'pair{i}'][side]}.json").read_bytes())
        ok,msg=voice_to_the_end(f,p.duration_s,tl,{a.artifact.artifact_id:S/'blind'/f'p{i}.wav' for a in tl.audio_clips})
        print(f"{f.name}: picture {p.video_duration_s:.2f}s, sound {p.audio_duration_s:.2f}s | {'OK' if ok else 'STOP'} {msg}")
