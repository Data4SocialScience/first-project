"""The new presenter engine behind the pipeline's money and permission rules (offline)."""

from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from vp.adapters import lipsync_jobs
from vp.adapters.lipsync_jobs import Engine, PaidPresenterJob
from vp.failures import FailureType, PipelineFailure
from vp.ledger import shared

IDENTITY = "a" * 64
APPROVAL = f"presenter_{IDENTITY[:24]}"


class FakeEngine(Engine):
    """Keeps the same marks on disk as the real engine."""

    def __init__(self, state: Path) -> None:
        self.folder = state / IDENTITY
        self.calls: list[str] = []
        self.sent = 0
        self.trouble = ""
        self.cost = 100
        self.on_jobs_page: list[str] = []

    def check(self) -> None:
        self.calls.append("check")

    @contextmanager
    def way_closed(self, *args: str | Path) -> Iterator[dict[str, Any]]:
        marks = [n for n in ("invoked.json", "job.json") if (self.folder / n).exists()]
        if not marks and not self.on_jobs_page:
            (self.folder / "uploads.json").unlink(missing_ok=True)
        yield {"ok": True, "marks": marks, "found": self.on_jobs_page}

    def run(self, *args: str | Path, timeout: float = 0) -> dict[str, Any]:
        command = str(args[0])
        self.calls.append(command)
        self.folder.mkdir(parents=True, exist_ok=True)
        mark = self.folder / "invoked.json"
        if command == "consent":
            if "--consent" not in args:
                return {"ok": False, "unknown_outcome": False, "error": "NO_RECORDED_PERMISSION"}
            return {"ok": True, "highest_cost_cents": self.cost}
        if command == "prepare":
            (self.folder / "uploads.json").write_text("{}")
        if command == "submit" and not mark.exists():
            if not (self.folder / "uploads.json").exists():
                return {"ok": False, "unknown_outcome": False, "error": "PREPARE_FIRST"}
            # The money must be on the shared record before anything is sent.
            assert shared.status(400, 300)["total_minor"] >= self.cost
            if self.trouble == "power cut before":
                raise KeyboardInterrupt
            if self.trouble == "not sent":
                return {"ok": False, "unknown_outcome": False, "error": "hf missing"}
            mark.write_text("{}")
            self.sent += 1
            if self.trouble == "power cut":
                raise KeyboardInterrupt
            if self.trouble == "lost":
                return {"ok": False, "unknown_outcome": True, "error": "timeout"}
        if command == "status":
            (self.folder / "finished.json").write_text("{}")
        return {"ok": True, "job_id": "b" * 24}


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "1")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(tmp_path / "approvals"))
    (tmp_path / "approvals").mkdir()
    (tmp_path / "plan.json").write_text(
        json.dumps({"identity": IDENTITY, "limits": {"flavor": "a100-large"}})
    )
    engine = FakeEngine(tmp_path / "state")

    def job(consents: tuple[str, ...] = ("consent.json",)) -> PaidPresenterJob:
        return PaidPresenterJob(
            engine,
            tmp_path / "plan.json",
            account="tester",
            bucket="private",
            state=tmp_path / "state",
            consents=list(consents),
            purpose="lips-test",
        )

    def approve(**changes: Any) -> None:
        record = {
            "provider": "huggingface_jobs",
            "currency": "USD",
            "max_budget_minor": 100,
            "maximum_paid_jobs": 1,
            "package_identity": IDENTITY,
            "purpose": "test",
            "approved_by": "Test Person",
            "expires_at": (datetime.now(UTC) + timedelta(hours=3)).isoformat(),
            **changes,
        }
        (tmp_path / "approvals" / f"{APPROVAL}.json").write_text(json.dumps(record))

    return engine, job, approve


def _total() -> int:
    return int(shared.status(400, 300)["total_minor"])


def test_a_job_is_counted_sent_once_and_settled(world: Any) -> None:
    engine, job, approve = world
    approve()
    assert job().start()["job_id"] == "b" * 24
    assert _total() == 100
    assert job().start()["recovered"] is True
    assert (engine.sent, _total()) == (1, 100)
    with pytest.raises(PipelineFailure, match="not certainly ended"):
        job().settle(charged_cents=34, by="Test Person", evidence="billing page")
    job().status()
    job().settle(charged_cents=34, by="Test Person", evidence="billing page: $0.34")
    assert _total() == 34
    with pytest.raises(PipelineFailure, match="no open amount"):
        job().settle(charged_cents=0, by="Test Person", evidence="again")


def _chat_yes(**changes: Any) -> dict[str, Any]:
    """What the approval of a private test says instead of a name."""
    yes = {
        "words": "Run the test: the photo, at most $1.90.",
        "said_at": datetime.now(UTC).isoformat(),
        "recorded_by": "Presenter lead",
        "amount_minor": 190,
    }
    return {"approved_by": shared.CHAT_YES_APPROVER, "chat_yes": yes | changes}


def test_a_private_test_starts_on_the_owners_sentence_without_a_name(world: Any) -> None:
    engine, job, approve = world
    approve(**_chat_yes())
    job().start()
    assert engine.sent == 1 and _total() == 100
    permit = json.loads((job().folder / "pipeline_permit.json").read_text())
    assert permit["approved_by"] == "the owner, in the chat"
    assert permit["chat_yes"]["words"] == "Run the test: the photo, at most $1.90."


@pytest.mark.parametrize(
    "changes",
    [
        {"words": "The photo, at most $1.90."},
        {"words": "Run the test."},
        {"words": "Run the test, at most $1.80."},  # another amount than the record says
        {"words": "Run the test, at most $1.90 or $3.00."},
        {"words": "Run the test, at most $0.90.", "amount_minor": 90},  # the job may cost 100
        {"amount_minor": "190"},
        {"said_at": "2026-12-01T10:00:00+05:00"},
        {"said_at": "today"},
        {"recorded_by": " "},
    ],
)
def test_a_sentence_that_does_not_cover_the_job_sends_nothing(world: Any, changes: Any) -> None:
    engine, job, approve = world
    approve(**_chat_yes(**changes))
    with pytest.raises(PipelineFailure):
        job().start()
    approve(**_chat_yes() | {"chat_yes": None})
    with pytest.raises(PipelineFailure, match="chat_yes"):
        job().start()
    assert "prepare" not in engine.calls and engine.sent == 0 and _total() == 0


@pytest.mark.parametrize("purpose", ["own-videos", "test-video", ""])
def test_a_sentence_without_a_name_starts_only_a_private_test(world: Any, purpose: str) -> None:
    engine, job, approve = world
    approve(**_chat_yes())
    other = job()
    other.purpose = purpose
    with pytest.raises(PipelineFailure, match="only a private test"):
        other.start()
    assert engine.sent == 0 and _total() == 0


def test_one_sentence_never_covers_more_than_its_amount(world: Any) -> None:
    engine, job, approve = world
    yes = _chat_yes()
    first = job().state / ("d" * 64)
    first.mkdir(parents=True)
    permit = {"identity": "d" * 64, "max_cents": 91, "chat_yes": yes["chat_yes"]}
    (first / "pipeline_permit.json").write_text(json.dumps(permit))
    approve(**yes)
    with pytest.raises(PipelineFailure, match="91 are used already"):
        job().start()
    assert engine.sent == 0 and _total() == 0
    (first / "pipeline_permit.json").write_text(json.dumps(permit | {"max_cents": 90}))
    job().start()
    assert engine.sent == 1


@pytest.mark.parametrize(
    "changes",
    [
        {"max_budget_minor": 99},
        {"max_budget_minor": 300},  # the owner approves exactly this amount
        {"package_identity": "c" * 64},
        {"maximum_paid_jobs": 2},
        {"maximum_paid_jobs": True},
        {"provider": "*"},
        {"expires_at": None},
        {"expires_at": "2026-12-01T00:00:00+00:00"},
        {"approved_by": "owner"},
        {"approved_by": " "},
        {"consumed": True, "consumed_by_run": "another"},
    ],
)
def test_nothing_leaves_without_the_owners_exact_approval(world: Any, changes: Any) -> None:
    engine, job, approve = world
    approve(**changes)
    with pytest.raises(PipelineFailure):
        job().start()
    assert "prepare" not in engine.calls and engine.sent == 0 and _total() == 0


@pytest.mark.parametrize("missing", ["consent", "network", "egress", "kill", "record"])
def test_nothing_leaves_when_one_switch_says_no(
    world: Any, missing: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, job, approve = world
    approve()
    consents = ("consent.json",)
    if missing == "consent":
        consents = ()
    elif missing == "network":
        monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    elif missing == "egress":
        monkeypatch.delenv("VP_ALLOW_OWNER_MEDIA_EGRESS")
    elif missing == "kill":
        shared.set_kill_switch(True, reason="test", by="Test Person")
    else:
        shared.path().unlink()
    with pytest.raises(PipelineFailure):
        job(consents).start()
    assert "prepare" not in engine.calls and engine.sent == 0


def test_too_little_left_today_does_not_stop_the_others(world: Any) -> None:
    engine, job, approve = world
    approve()
    shared.reserve(
        entry_key="x", job_id="x", provider_id="x", amount_minor=350, daily_cap_minor=400
    )
    with pytest.raises(PipelineFailure, match="50 cents left") as stop:
        job().start()
    assert stop.value.failure_type is FailureType.BUDGET_BLOCKED
    assert not shared.kill_switch_enabled() and "prepare" not in engine.calls


def test_lost_answer_keeps_the_money_counted_and_never_sends_again(world: Any) -> None:
    engine, job, approve = world
    approve()
    engine.trouble = "lost"
    with pytest.raises(PipelineFailure) as stop:
        job().start()
    assert stop.value.failure_type is FailureType.UNKNOWN_OUTCOME
    assert (engine.sent, _total()) == (1, 100)
    job().start()
    assert (engine.sent, _total()) == (1, 100)


def test_power_cut_right_after_sending(world: Any) -> None:
    engine, job, approve = world
    approve()
    engine.trouble = "power cut"
    with pytest.raises(KeyboardInterrupt):
        job().start()
    assert job().start()["recovered"] is True
    assert (engine.sent, _total()) == (1, 100)


def test_not_sent_starts_again_and_counts_on_the_day_it_is_sent(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, job, approve = world
    approve()
    engine.trouble = "not sent"
    with pytest.raises(PipelineFailure, match="not sent"):
        job().start()
    assert _total() == 100
    engine.trouble = ""
    monkeypatch.setattr(shared, "today", lambda: "2099-01-01")
    assert _total() == 0
    job().start()
    assert (engine.sent, _total()) == (1, 100)


def test_a_locked_record_at_a_refusal_stops_loudly_and_sends_once_afterwards(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`not_sent` raises rather than warns: the row still says sent, so it must be heard.

    Asked for by the Presenter lead when agreeing TASKS 1e.
    """
    engine, job, approve = world
    approve()
    engine.trouble = "not sent"
    real_not_sent = shared.not_sent

    def locked() -> Any:
        raise sqlite3.OperationalError("database is locked")

    def not_sent_while_locked(*args: Any, **kwargs: Any) -> None:
        with monkeypatch.context() as patch:
            patch.setattr(shared, "_connect", locked)
            real_not_sent(*args, **kwargs)

    monkeypatch.setattr(shared, "not_sent", not_sent_while_locked)
    with pytest.raises(PipelineFailure, match="nothing was sent") as caught:
        job().start()
    assert caught.value.failure_type is FailureType.BUDGET_BLOCKED
    assert "hf missing" in caught.value.message  # the engine's own error survives
    assert (engine.sent, _total()) == (0, 100), "nothing sent, and it still counts"

    monkeypatch.setattr(shared, "not_sent", real_not_sent)
    engine.trouble = ""
    job().start()
    assert (engine.sent, _total()) == (1, 100), "sent once, counted once"


def test_power_cut_just_before_sending_counts_on_the_real_day(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, job, approve = world
    approve()
    engine.trouble = "power cut before"
    with pytest.raises(KeyboardInterrupt):
        job().start()
    engine.trouble = ""
    monkeypatch.setattr(shared, "today", lambda: "2099-01-01")
    job().start()
    assert (engine.sent, _total()) == (1, 100)


def test_a_locked_record_never_lets_a_job_out_uncounted(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """`shared.update` only warns when the record is locked, so sending must not lean on it."""
    engine, job, approve = world
    approve()
    engine.trouble = "power cut before"  # leaves a row that says sent, on the old day
    with pytest.raises(KeyboardInterrupt):
        job().start()
    engine.trouble = ""
    monkeypatch.setattr(shared, "today", lambda: "2099-01-01")
    real_update = shared.update

    def locked() -> Any:
        raise sqlite3.OperationalError("database is locked")

    def update_while_locked(*args: Any, **kwargs: Any) -> None:
        with monkeypatch.context() as patch:
            patch.setattr(shared, "_connect", locked)
            real_update(*args, **kwargs)

    monkeypatch.setattr(shared, "update", update_while_locked)
    job().start()
    assert (engine.sent, _total()) == (1, 100)


def test_an_unsent_job_is_given_back_and_counted_again_when_it_starts(world: Any) -> None:
    engine, job, approve = world
    approve()
    engine.trouble = "not sent"
    with pytest.raises(PipelineFailure):
        job().start()
    with pytest.raises(PipelineFailure, match="never sent"):
        job().settle(charged_cents=0, by="Test Person", evidence="never sent")
    assert shared.release(job().key, by="Test Person", reason="hf missing")["released"]
    assert _total() == 0
    engine.trouble = ""
    job().start()
    assert (engine.sent, _total()) == (1, 100)
    assert not shared.release(job().key, by="Test Person", reason="too late")["released"]


def _stop_just_before_sending(world: Any) -> Any:
    """The record says sent, but nothing left: `release` and `settle` both refuse."""
    engine, job, approve = world
    approve()
    engine.trouble = "power cut before"
    with pytest.raises(KeyboardInterrupt):
        job().start()
    engine.trouble = ""
    assert not shared.release(job().key, by="Test Person", reason="stopped")["released"]
    return engine, job


def test_a_job_stopped_just_before_sending_can_be_given_back(world: Any) -> None:
    engine, job = _stop_just_before_sending(world)
    answer = job().not_sent()
    assert f"vp spend release {job().key}" in answer["give_back"]
    assert _total() == 100, "only `vp spend release` gives the money back"
    job().not_sent()  # twice changes nothing
    # An engine process left over from the stopped start cannot send any more.
    assert engine.run("submit")["error"] == "PREPARE_FIRST"
    assert shared.release(job().key, by="Test Person", reason="stopped")["released"]
    assert (engine.sent, _total()) == (0, 0)
    with pytest.raises(PipelineFailure, match="RELEASED"):
        job().not_sent()
    job().start()  # and it can still be made later, once
    assert (engine.sent, _total()) == (1, 100)


@pytest.mark.parametrize("trace", ["invoked.json", "jobs page"])
def test_a_job_that_may_have_been_sent_keeps_its_money_counted(world: Any, trace: str) -> None:
    engine, job = _stop_just_before_sending(world)
    if trace == "jobs page":
        engine.on_jobs_page = ["b" * 24]
    else:
        (engine.folder / trace).write_text("{}")
    with pytest.raises(PipelineFailure, match="may have been sent") as stop:
        job().not_sent()
    assert stop.value.failure_type is FailureType.UNKNOWN_OUTCOME
    assert not shared.release(job().key, by="Test Person", reason="x")["released"]
    assert _total() == 100


def test_not_sent_needs_the_folder_the_job_was_started_from(world: Any) -> None:
    engine, job, _ = world
    with pytest.raises(PipelineFailure, match="never started from"):
        job().not_sent()
    assert engine.calls == []


STUB_RECORDS = """
import contextlib, pathlib
class Store:
    def __init__(self, root, identity):
        self.root = pathlib.Path(root) / identity
    @contextlib.contextmanager
    def lock(self):
        held = self.root / "held"
        held.write_text("")
        try:
            yield
        finally:
            held.unlink()
"""
STUB_HUB = """
import json, os
class HuggingFace:
    def __init__(self, account, bucket):
        assert (account, bucket) == ("tester", "private")
    def check(self, flavor):
        assert flavor == "a100-large" and "HF_TOKEN" not in os.environ
        if os.environ["PAGE"] == "down":
            raise RuntimeError("no answer from Hugging Face")
    def find(self, identity):
        return json.loads(os.environ["PAGE"])
"""


@pytest.mark.parametrize("case", ["never sent", "mark", "jobs page", "page down"])
def test_the_engine_looks_and_closes_the_way_under_its_own_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    source = tmp_path / "src"
    for package, name, text in (
        ("lipsync", "records", STUB_RECORDS),
        ("presenter_jobs", "hub", STUB_HUB),
    ):
        (source / package).mkdir(parents=True)
        (source / package / "__init__.py").write_text("")
        (source / package / f"{name}.py").write_text(text)
    folder = tmp_path / "state" / IDENTITY
    folder.mkdir(parents=True)
    (folder / "uploads.json").write_text("{}")
    if case == "mark":
        (folder / "invoked.json").write_text("{}")
    page = {"jobs page": '["job"]', "page down": "down"}.get(case, "[]")
    monkeypatch.setenv("PAGE", page)
    monkeypatch.setenv("HF_TOKEN", "x")
    monkeypatch.setenv("PYTHONPATH", str(source))
    look = Engine(tmp_path, sys.executable).way_closed(
        tmp_path / "state", IDENTITY, "tester", "private", "a100-large"
    )
    if case == "page down":
        with pytest.raises(PipelineFailure, match="Nothing is changed"), look:
            pass
    else:
        with look as seen:
            assert (folder / "held").exists(), "the lock is held while the record is corrected"
        assert seen["marks"] == (["invoked.json"] if case == "mark" else [])
        assert seen["found"] == (["job"] if case == "jobs page" else [])
    assert not (folder / "held").exists()
    assert (folder / "uploads.json").exists() is (case != "never sent")


def test_nothing_is_sent_when_the_record_cannot_be_written(
    world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    engine, job, approve = world
    approve()

    def broken(*_: Any, **__: Any) -> int:
        raise PipelineFailure(FailureType.BUDGET_BLOCKED, "record locked")

    monkeypatch.setattr(shared, "mark_submitted", broken)
    with pytest.raises(PipelineFailure, match="record locked"):
        job().start()
    assert engine.sent == 0


def _git(folder: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def test_only_the_pinned_unchanged_engine_may_send(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "engine"
    package = root / "src" / "presenter_jobs"
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "x")
    pin = tmp_path / "pin.json"
    pin.write_text(
        json.dumps(
            {"trees": {"src/presenter_jobs": _git(root, "rev-parse", "HEAD:src/presenter_jobs")}}
        )
    )
    monkeypatch.setattr(lipsync_jobs, "PIN_FILE", pin)
    engine = Engine(root, sys.executable)
    monkeypatch.setenv("PYTHONPATH", str(root / "src"))
    engine.check()
    (package / "__init__.py").write_text("changed = 1")
    with pytest.raises(PipelineFailure, match="pinned"):
        engine.check()
    _git(root, "commit", "-qam", "y")
    with pytest.raises(PipelineFailure, match="pinned"):
        engine.check()


def test_engine_gets_no_keys_and_silence_is_an_unknown_outcome(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    def run(command: list[str], **options: Any) -> Any:
        seen.update(options["env"])
        return subprocess.CompletedProcess(command, 1, "", "")

    monkeypatch.setenv("OPENAI_API_KEY", "x")
    monkeypatch.setenv("HF_TOKEN", "x")
    monkeypatch.setattr(lipsync_jobs.subprocess, "run", run)
    answer = Engine(tmp_path, "python").run("submit")
    assert answer["unknown_outcome"] is True
    assert not {"OPENAI_API_KEY", "HF_TOKEN"} & set(seen)


def test_the_proven_route_keeps_its_own_pin() -> None:
    config = lipsync_jobs.PIN_FILE.parent
    old = json.loads((config / "lipsync_engine.json").read_text())
    assert old["commit"] == "f6773290bc5ca61ecb08b1c770333c41e4057a40"
    new = json.loads((config / "presenter_engine.json").read_text())
    assert set(new["trees"]) == {"src/presenter_jobs", "src/lipsync"}
