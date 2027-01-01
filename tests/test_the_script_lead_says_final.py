"""In a test video the Script lead's "final" is enough for sentences marked for their sound only.

The owner, 1 January 2027: "Once a lead finalizes a response, there's no need to reassess it." Before,
such a video stood still at approval 1 and the owner was asked once more about a text already settled.
"""

# ruff: noqa: RUF001

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import tests.test_script_stage_connected as connected
from tests.test_one_thread import JUMP
from tests.test_one_thread import _write as _threaded
from tests.test_text_for_the_ear import LONG, _seen_late, _stop_at_the_voice, _urdu, _VoiceNext
from tests.test_text_for_the_ear import _with_long as _long
from typer.testing import CliRunner

from vp.approvals import (
    LEAD_FINAL,
    ApprovalError,
    create_approval,
    decide,
    describe,
    latest,
    owner_approved,
    require_owner_approvals_for_publish,
)
from vp.cli import app
from vp.db.models import Approval
from vp.db.session import make_engine, session_scope
from vp.failures import PipelineFailure
from vp.ledger import shared
from vp.scripting.ready import LEAD, READY, final_in, say_final, write_ready

WISH = {"language": "ur", "seconds": 60}


@pytest.fixture
def ready(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A script that the real stage wrote, with one sentence that is too long to say."""
    monkeypatch.setenv("VP_SCRIPT_STAGE", "new")
    folder = tmp_path / "first"
    folder.mkdir()
    connected._run(folder, monkeypatch, reply=_long, **WISH)
    files = [f for f in (folder / "objects").rglob("*") if f.is_file()]
    found = [json.loads(f.read_bytes()) for f in files if f.read_bytes()[:1] == b"{"]
    research = next(d for d in found if d.get("sources"))
    script = next(d for d in found if d.get("segments") and "verdicts" in d)
    assert [m["text"] for m in script["for_readers"]] == [LONG]
    pages = {s["identifier"]: s.pop("excerpt") for s in research["sources"]}
    brief = {
        "topic": connected.REQUEST,
        "language": "ur",
        "script_style": "explainer",
        "target_duration_s": 60,
    }
    file = tmp_path / "ready_script.json"
    write_ready(file, brief, research, pages, script)
    monkeypatch.setenv(READY, str(file))
    _stop_at_the_voice(monkeypatch)
    return file


def _video(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, approve: bool = True) -> Any:
    folder = tmp_path / "video"
    folder.mkdir()
    return connected._run(folder, monkeypatch, approve=approve, **WISH)[0]


def _approval(tmp_path: Path, look: Callable[[Any, Approval], Any]) -> Any:
    engine = make_engine(f"sqlite:///{(tmp_path / 'video' / 'job.db').as_posix()}")
    with session_scope(engine) as session:
        row = session.query(Approval).one()
        found = look(session, row)
    engine.dispose()
    return found


def _change(file: Path, how: Callable[[dict[str, Any]], Any]) -> None:
    data = json.loads(file.read_text(encoding="utf-8"))
    how(data)
    file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def test_with_the_final_a_marked_text_goes_on_and_the_record_says_who_decided(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    say_final(ready, LEAD)
    with pytest.raises(_VoiceNext):
        _video(tmp_path, monkeypatch)

    def look(session: Any, row: Approval) -> None:
        assert (row.kind, row.decision) == ("approval1", "approved")
        assert (row.decided_by, row.approver_role) == ("Script lead", LEAD_FINAL)
        assert "called exactly this text final" in row.notes and "style only" in row.notes
        assert "not the owner's" in describe(row)
        assert not owner_approved(session, row.job_id)
        with pytest.raises(ApprovalError, match="must be the owner's"):
            require_owner_approvals_for_publish(session, row.job_id)

    _approval(tmp_path, look)


def _another_reason(data: dict[str, Any]) -> None:
    data["script"]["for_readers"][0]["reason"] = "nobody says this"


def _another_opening(data: dict[str, Any]) -> None:
    data["script"]["opening_text"] = ""


def _somebody_else(data: dict[str, Any]) -> None:
    data["final"]["by"] = "Platform lead"


def _no_final(data: dict[str, Any]) -> None:
    del data["final"]


@pytest.mark.parametrize(
    ("change", "why"),
    [
        (_no_final, ""),
        (_another_reason, "changed after it"),
        (_another_opening, "changed after it"),
        (_somebody_else, "does not say that the Script lead gave it"),
    ],
)
def test_without_a_final_for_exactly_this_text_it_waits_as_before(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, change: Any, why: str
) -> None:
    say_final(ready, LEAD)
    _change(ready, change)
    report = _video(tmp_path, monkeypatch)
    assert report.status == "waiting_approval"
    assert _approval(tmp_path, lambda _, row: row.decision) == "pending"
    told = [w for w in report.warnings if "final does not count" in w]
    assert [why in w for w in told] == ([True] if why else [])


@pytest.mark.parametrize("known", [True, False])
def test_a_mark_about_more_than_the_style_waits_whoever_called_the_text_final(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, known: bool
) -> None:
    def change(data: dict[str, Any]) -> None:
        if known:
            late = {"item_id": "s03", "text": "x", "reason": "the fact check refused this"}
            data["script"]["for_readers"].append(late)
        else:
            del data["script"]["style_only"]  # a file from before this change

    _change(ready, change)
    say_final(ready, LEAD)
    report = _video(tmp_path, monkeypatch)
    assert report.status == "waiting_approval"
    assert any("not every mark is about the style only" in w for w in report.warnings)


def test_a_sentence_without_a_source_still_stops_the_run(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def lie(data: dict[str, Any]) -> None:
        part = data["script"]["segments"][1]
        line = part["sentences"][0]
        part["text"] = part["text"].replace(line["text"], "Pots cure thirst.")
        line["text"] = "Pots cure thirst."

    _change(ready, lie)
    say_final(ready, LEAD)
    with pytest.raises(PipelineFailure):
        _video(tmp_path, monkeypatch)


def test_a_video_for_a_client_waits_for_a_person(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    say_final(ready, LEAD)
    assert _video(tmp_path, monkeypatch, approve=False).status == "waiting_approval"
    assert _approval(tmp_path, lambda _, row: row.decision) == "pending"


def test_a_real_video_cannot_be_passed_off_as_a_test(
    ready: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    say_final(ready, LEAD)
    monkeypatch.setattr(shared, "is_test_run", lambda _job: False)
    monkeypatch.setattr("vp.providers.http.network_policy", lambda: "allow_listed")
    with pytest.raises(Exception, match="network policy is 'allow_listed'"):
        _video(tmp_path, monkeypatch)


@pytest.mark.parametrize(("kind", "decision"), [("approval2", "approved"), ("approval1", "no")])
def test_the_final_counts_for_the_script_and_nothing_else(
    tmp_path: Path, kind: str, decision: str
) -> None:
    from vp.db.base import Base

    engine = make_engine(f"sqlite:///{(tmp_path / 'one.db').as_posix()}")
    Base.metadata.create_all(engine)
    with session_scope(engine) as session:
        row = create_approval(session, tenant_id="t", job_id="j", kind=kind, bundle={"a": 1})
        with pytest.raises(ApprovalError, match="at approval 1 only"):
            decide(
                session,
                approval_id=row.id,
                decision=decision,
                decided_by=LEAD,
                approver_role=LEAD_FINAL,
            )
        kept = latest(session, job_id="j", kind=kind)
        assert kept is not None and kept.decision == "pending"
        session.rollback()
    engine.dispose()


def test_only_marks_about_the_sound_count_as_style() -> None:
    sound, _, _ = _urdu({"id": "s02", "text": f"{LONG} جی ہاں۔"})
    assert sound.style_only == ("s02",) == tuple(m.item_id for m in sound.for_readers)
    late, _, _ = _seen_late({"items": []})  # one too long, one that the last fact check refused
    assert {m.item_id for m in late.for_readers} == {"s02", "s03"} and late.style_only == ("s02",)
    lost, _, _ = _threaded(JUMP)
    assert [m.item_id for m in lost.for_readers] == ["s03"] and lost.style_only == ()


def test_the_command_shows_the_marks_and_only_the_script_lead_can_say_final(ready: Path) -> None:
    run = CliRunner()
    before = ready.read_bytes()
    shown = run.invoke(app, ["script-final", str(ready)])
    assert shown.exit_code == 0 and "[style only]" in shown.output and "NOT FINAL" in shown.output
    with pytest.raises(PipelineFailure, match="only the Script lead"):
        say_final(ready, "Platform lead")
    assert run.invoke(app, ["script-final", str(ready), "--by", "the owner"]).exit_code != 0
    assert ready.read_bytes() == before, "nothing was written"
    said = run.invoke(app, ["script-final", str(ready), "--by", "Script lead"])
    assert said.exit_code == 0 and "FINAL: the Script lead called exactly this text" in said.output
    script, final = final_in(ready)
    assert final is not None and not final.problem
    assert script == json.loads(before)["script"], "the text itself stays as it was"
    _change(ready, _another_reason)
    assert "DOES NOT COUNT" in run.invoke(app, ["script-final", str(ready)]).output
