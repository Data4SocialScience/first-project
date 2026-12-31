"""One line per video: booked and really charged cents, time, and the runs that stopped.

The owner sets client prices by it, so a stopped run must not vanish, a rehearsal's made-up
prices must not enter, and an unknown charge must be shown as unknown.
"""

from __future__ import annotations

import base64
import csv
import hashlib
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from vp.cli import app
from vp.db.base import Base
from vp.db.models import Job, LedgerEntry, StageRun
from vp.db.session import make_engine, session_scope
from vp.ledger import cost_table, made_pictures, shared

START = datetime(2026, 12, 28, 18, 0)


def _run(
    folder: Path,
    job: str,
    state: str,
    steps: list[tuple[str, str, int]],
    calls: list[tuple[str, int, int, float | None]],
    start_of_key: str = "",
) -> None:
    """A run's folder. Steps: name, status, seconds, one after the other. Calls: step, minute it
    was made, booked cents, charged cents or None when the answer names no price."""
    answers = folder / "provider_calls"
    answers.mkdir(parents=True)
    engine = make_engine(f"sqlite:///{(folder / 'jobs.db').as_posix()}")
    Base.metadata.create_all(engine)
    common: dict[str, Any] = {"tenant_id": "tenant_default", "job_id": job}
    try:
        with session_scope(engine) as session:
            session.add(
                Job(
                    id=job,
                    tenant_id="tenant_default",
                    title="مصنوعی ذہانت",
                    state=state,
                    format="long_form",
                    language="ur",
                    created_at=START,
                )
            )
            session.flush()
            at = START
            for number, (stage, status, seconds) in enumerate(steps):
                end = at + timedelta(seconds=seconds)
                error = {"message": "no picture fits"} if status == "failed" else None
                session.add(
                    StageRun(
                        id=f"run_{job}_{number}",
                        stage=stage,
                        status=status,
                        attempt=1,
                        inputs_hash="",
                        started_at=at,
                        ended_at=end,
                        error_json=error,
                        **common,
                    )
                )
                at = end
            for number, (stage, minute, booked, charged) in enumerate(calls):
                key = f"{start_of_key}{job}-call-{number}"
                session.add(
                    LedgerEntry(
                        id=f"led_{job}_{number}",
                        provider_id="openrouter",
                        idempotency_key=key,
                        state="SETTLED",
                        currency="USD",
                        estimated_minor=booked,
                        reserved_minor=0,
                        settled_minor=booked,
                        evidence="characters=133 credits=133",
                        stage=stage,
                        day=START.date(),
                        created_at=START + timedelta(minutes=minute),
                        **common,
                    )
                )
                if booked:
                    shared.reserve(
                        entry_key=key,
                        job_id=job,
                        provider_id="openrouter",
                        amount_minor=booked,
                        daily_cap_minor=400,
                    )
                if charged is not None:
                    body = json.dumps({"usage": {"cost": charged / 100}}).encode()
                    name = hashlib.sha256(f"tenant_default\n{key}".encode()).hexdigest()
                    (answers / f"{name}.json").write_text(
                        json.dumps({"body_b64": base64.b64encode(body).decode()})
                    )
    finally:
        engine.dispose()


@pytest.fixture
def runs(tmp_path: Path) -> Path:
    shared.init(by="Test Person")
    root = tmp_path / "runs"
    _run(
        root / "video-1" / "first", "job_stopped", "failed",
        [("research", "succeeded", 30), ("script_review", "succeeded", 5)],
        [("research", 0, 7, 5.5)],
    )  # fmt: skip
    _run(
        root / "video-1" / "second", "job_done", "delivered_dry_run",
        [("stock", "failed", 60), ("research", "cached", 0), ("stock", "succeeded", 120)],
        [("stock", 0, 4, 1.25), ("stock", 2, 2, 0.5), ("voice", 3, 10, None)],
    )  # fmt: skip
    return root


def _table(runs: Path) -> list[dict[str, str]]:
    videos, problems = cost_table.read_videos(runs)
    assert problems == []
    cost_table.write_csv(videos, runs.parent / "table.csv")
    with (runs.parent / "table.csv").open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def test_a_stopped_run_is_in_the_line_of_its_video(runs: Path) -> None:
    (line,) = _table(runs)
    assert (line["Video"], line["Topic"], line["Result"]) == ("video-1", "مصنوعی ذہانت", "finished")
    assert (line["Runs"], line["Stopped runs"]) == ("2", "1")
    assert (line["Booked cents"], line["Booked cents in stopped runs"]) == ("23", "7")
    assert line["Which runs stopped"] == "job_stopped (7 cents, after script_review)"


def test_booked_and_charged_stand_beside_each_other(runs: Path) -> None:
    (line,) = _table(runs)
    assert (line["Clips: booked cents"], line["Clips: charged cents"]) == ("6", "1.75")
    assert line["Charged cents (known)"] == "7.25"
    assert (line["Voice: booked cents"], line["Voice: charged cents"]) == ("10", "unknown")
    assert line["Booked cents with unknown charge"] == "10"


def test_made_pictures_and_the_new_way_of_writing_have_their_own_lines(runs: Path) -> None:
    _run(
        runs / "video-2", "job_two", "delivered_dry_run",
        [("script_plan", "succeeded", 5), ("script_stage", "succeeded", 9), ("stock", "succeeded", 60)],
        [("stock", 1, 2, 1.48)], made_pictures.KEY,
    )  # fmt: skip
    _, line = _table(runs)
    assert (line["Made pictures: booked cents"], line["Made pictures: charged cents"]) == (
        "2",
        "1.48",
    )
    assert (line["Clips: booked cents"], line["Booked cents"]) == ("0", "2")
    assert (line["Script: times done"], line["Other: times done"]) == ("2", "0")
    video = cost_table.read_videos(runs)[0][1]
    assert "Made pictures" in cost_table.as_text(video)


def test_time_and_steps_that_failed(runs: Path) -> None:
    (line,) = _table(runs)
    assert (line["Clips: seconds"], line["Clips: times done"]) == ("180", "2")
    assert (line["Clips: times failed"], line["Booked cents in failed steps"]) == ("1", "4")
    assert line["Steps done again"] == "1"
    assert line["Research and facts: times done"] == "1", "a step from the cache did no work"


def test_a_video_that_never_finished_has_its_line_and_a_rehearsal_has_none(runs: Path) -> None:
    _run(runs / "video-2", "job_two", "failed", [("stock", "failed", 9)], [("stock", 0, 3, 1.0)])
    _run(runs / "video-1" / "rehearsal-1", "job_play", "failed", [], [])
    first, second = _table(runs)
    assert first["Runs"] == "2"
    assert (second["Result"], second["Booked cents"]) == ("not finished", "3")
    assert "at stock: no picture fits" in second["Which runs stopped"]


def test_the_command_says_when_its_figures_are_not_those_of_the_spend_record(runs: Path) -> None:
    before = (runs / "video-1" / "second" / "jobs.db").read_bytes()
    out = runs.parent / "costs.csv"
    fine = CliRunner().invoke(app, ["spend", "videos", str(runs), "--out", str(out)])
    assert fine.exit_code == 0, fine.output
    assert "booked 23 cents; charged 7.2 cents, and 10 booked cents" in fine.output
    assert out.is_file()
    assert (runs / "video-1" / "second" / "jobs.db").read_bytes() == before

    shared.reserve(
        entry_key="more", job_id="job_done", provider_id="openrouter",
        amount_minor=5, daily_cap_minor=400,
    )  # fmt: skip
    (runs / "video-3").mkdir()
    (runs / "video-3" / "jobs.db").write_text("this is no database, and nobody may miss it")
    wrong = CliRunner().invoke(app, ["spend", "videos", str(runs)])
    assert wrong.exit_code == 1
    assert "job_done: its folder has 16 cents, the spend record 21" in wrong.output
    assert "video-3" in wrong.output and "video-1: finished" in wrong.output
