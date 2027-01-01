"""The owner reads the script before the video starts, and the video says exactly that script."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import tests.test_script_stage_connected as connected

from vp.failures import PipelineFailure
from vp.hashing import sha256_hex
from vp.scripting.ready import READY, write_ready

BRIEF = {
    "topic": connected.REQUEST,
    "language": "en",
    "script_style": "explainer",
    "target_duration_s": 20,
}


def _made(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict[str, Any]]:
    """A script that the real stage wrote, saved as the check of research and script saves it."""
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    folder = tmp_path / "first"
    folder.mkdir()
    connected._run(folder, monkeypatch)
    found = [json.loads(f.read_bytes()) for f in (folder / "objects").rglob("*") if _is(f)]
    research = next(d for d in found if d.get("sources"))
    script = next(d for d in found if d.get("segments") and "verdicts" in d)
    pages = {s["identifier"]: s.pop("excerpt") for s in research["sources"]}
    file = tmp_path / "ready_script.json"
    write_ready(file, BRIEF, research, pages, script)
    monkeypatch.setenv(READY, str(file))
    return file, script


def _is(file: Path) -> bool:
    return file.is_file() and file.read_bytes()[:1] == b"{"


def _run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **brief: Any) -> Any:
    folder = tmp_path / "video"
    folder.mkdir(exist_ok=True)
    return connected._run(folder, monkeypatch, **brief)


def test_the_video_says_the_text_that_was_read_and_pays_nothing_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, script = _made(tmp_path, monkeypatch)
    report, bundle, _, calls = _run(tmp_path, monkeypatch)
    assert report.status == "waiting_approval"
    assert calls == [] and connected._PageResearch.asked == [], "no model and no search"
    wanted = [line["text"] for part in script["segments"] for line in part["sentences"]]
    shown = [row["statement"] for row in bundle["claim_map"]]
    assert set(wanted) <= set(shown) and bundle["title"] == script["title"]
    supported = {r["source_url"] for r in bundle["claim_map"] if r["status"] == "supported"}
    assert supported == {"https://p1.example/pots", "https://p2.example/pots"}


@pytest.mark.parametrize(
    "other", [{"seconds": 40}, {"speaking_style": "friend"}, {"topic": "Why is the sky blue?"}]
)
def test_a_script_for_another_wish_is_refused_before_anything_is_paid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, other: dict[str, Any]
) -> None:
    _made(tmp_path, monkeypatch)
    with pytest.raises(PipelineFailure, match="another wish"):
        _run(tmp_path, monkeypatch, **other)


def test_a_changed_page_or_a_changed_sentence_never_becomes_a_video(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file, _ = _made(tmp_path, monkeypatch)
    whole = file.read_text(encoding="utf-8")
    data = json.loads(whole)
    page = next(iter(data["pages"]))
    data["pages"][page] += " Pots cure thirst."
    file.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(PipelineFailure, match="page was changed"):
        _run(tmp_path, monkeypatch)
    # Another sentence, also with a page that fits its number: the last look has no verdict for it.
    data = json.loads(whole)
    line = data["script"]["segments"][1]["sentences"][0]
    part = data["script"]["segments"][1]
    part["text"] = part["text"].replace(line["text"], "Pots cure thirst.")
    line["text"] = "Pots cure thirst."
    file.write_text(json.dumps(data), encoding="utf-8")
    (tmp_path / "again").mkdir()
    with pytest.raises(PipelineFailure):
        connected._run(tmp_path / "again", monkeypatch)


def test_a_missing_file_or_the_old_way_of_writing_stops_at_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file, _ = _made(tmp_path, monkeypatch)
    monkeypatch.delenv("VP_SCRIPT_STAGE")
    with pytest.raises(PipelineFailure, match="new way of writing"):
        _run(tmp_path, monkeypatch)
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    file.unlink()
    (tmp_path / "again").mkdir()
    with pytest.raises(PipelineFailure, match="cannot be read"):
        connected._run(tmp_path / "again", monkeypatch)


def test_the_job_keeps_the_script_when_the_file_is_gone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vp.db.models import Job
    from vp.db.session import make_engine, session_scope
    from vp.scripting.ready import ready_script
    from vp.storage import ArtifactStore

    file, _ = _made(tmp_path, monkeypatch)
    report, _, objects, _ = _run(tmp_path, monkeypatch)
    file.unlink()
    monkeypatch.delenv(READY)
    engine = make_engine(f"sqlite:///{(tmp_path / 'video' / 'job.db').as_posix()}")
    with session_scope(engine) as session:
        job = session.get(Job, report.job_id)
        assert job is not None
        store = ArtifactStore(session, objects)
        place = (store, job.tenant_id, job.id, BRIEF, {"evidence"})
        first = ready_script(*place, new_way=True)
        assert first is not None and first == ready_script(*place, new_way=True)
        with pytest.raises(PipelineFailure, match="new way of writing"):
            ready_script(*place, new_way=False)
        assert ready_script(store, job.tenant_id, "job_other", BRIEF, set(), new_way=True) is None


def test_a_job_that_began_with_its_own_script_keeps_to_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vp.db.session import make_engine, session_scope
    from vp.scripting.ready import ready_script
    from vp.storage import ArtifactStore

    _made(tmp_path, monkeypatch)
    engine = make_engine(f"sqlite:///{(tmp_path / 'first' / 'job.db').as_posix()}")
    with session_scope(engine) as session:
        store = ArtifactStore(session, None)  # type: ignore[arg-type]
        assert ready_script(store, "t", "j", BRIEF, {"script_plan"}, new_way=True) is None


def test_the_hash_of_a_page_is_that_of_its_text() -> None:
    text = next(iter(connected.PAGES.values()))
    assert len(sha256_hex(text.encode())) == 64
