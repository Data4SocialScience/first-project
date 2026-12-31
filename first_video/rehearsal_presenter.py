# ruff: noqa
"""Not committed. A whole free video with a speaking person, whose last word ends between two thousandths.

It borrows the project's own free studio (tests/test_presenter_in_a_video.py). The voice and the last
word end 0.000333 s later than a whole thousandth, as on 30 December, when the film was cut shorter.
"""
import json, os, shutil, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import pytest
from test_presenter_in_a_video import FakeEngine, _total, allowed, by_word, set_up, spend_file, studio
from vp.adapters.builtins import media_adapters
from vp.ledger import shared
from vp.media.ffmpeg import ffprobe


def test_presenter(studio, session, tmp_path, allowed, monkeypatch):
    plain = media_adapters._word_timings
    def finer(text, duration_s):
        words = plain(text, duration_s)
        words[-1]["end_s"] = round(words[-1]["end_s"] + 0.000333, 6)
        return words
    monkeypatch.setattr(media_adapters, "_word_timings", finer)
    pipe, start, _ = studio
    assert "ProgramData" not in str(shared.path())
    shared.init(by="Test Person")
    shared.approve_test_budget(amount_minor=300, by="Test Person", hours=2, presenter_minor=150)
    real = shared.register_test_run
    monkeypatch.setattr(shared, "register_test_run", lambda job_id: (spend_file(allowed, job_id), real(job_id))[1])
    report = start(set_up(tmp_path, **by_word()), test_run=True, target_duration_s=float(os.environ.get("VP_TARGET_S", "20")))
    timeline = json.loads(pipe.store.get_bytes(report.artifacts["timeline"]))
    last = max((c["timeline_end_s"] for c in timeline["caption_clips"]), default=None)
    print("FILM", timeline["duration_s"], "s, last caption ends", last, "s,", len(timeline["caption_clips"]), "captions, fps", timeline["fps"])
    print("PERSON jobs", len(FakeEngine.sent), "| made-up cents", _total())
    print("CHECKS", {k: [c for c in v.get("checks", []) if not c.get("passed")] for k, v in report.qc.items() if isinstance(v, dict)})
    print("STATUS", report.status, report.errors, report.outputs)
    kept = os.environ.get("VP_KEEP_IN")
    if kept:
        Path(kept).mkdir(parents=True, exist_ok=True)
        for name in ("master", "vertical", "proxy"):
            if report.outputs.get(name): shutil.copy(report.outputs[name], Path(kept) / f"presenter_{name}.mp4")
        for name, artifact in report.artifacts.items():  # plan, word times, timelines
            data = pipe.store.get_bytes(artifact) if isinstance(artifact, str) else b""
            if data[:1] == b"{": (Path(kept) / f"presenter_{name}.json").write_bytes(data)
    assert last is not None and round(last % 0.001, 6) not in (0.0, 0.001), "the voice did not end between two thousandths: this proves nothing"
    assert last <= timeline["duration_s"] + 1e-6, "the film is shorter than its last word"
    assert report.outputs["master"] and report.outputs["vertical"], report.errors
    print("LENGTHS", {k: ffprobe(Path(report.outputs[k])).duration_s for k in ("master", "vertical")})
    assert len(FakeEngine.sent) == 1
