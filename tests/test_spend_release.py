"""A refused reservation stops using up the day (evaluator finding 1, 26 Dec 2026).

`LedgerService.reserve` writes the shared reservation before `submit` checks the
kill switch. Before this change a presenter attempt the switch refused left its
$1.63 counted against the $4.00 for the rest of the UTC day, and nothing could
give it back: `vp ledger` only offered `unknown` and `settle`, which act on a
call that was sent. Every test here fails on that code.
"""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from vp.db.base import Base
from vp.db.models import Job
from vp.db.session import make_engine, session_scope
from vp.failures import PipelineFailure
from vp.ids import new_id
from vp.ledger import shared
from vp.ledger.service import LedgerService
from vp.profiles.targets import load_targets_document, resolve_targets

ROOT = Path(__file__).resolve().parents[1]
PRESENTER_HOLD = 163  # what a presenter job holds: (35 + 4) minutes at $2.50 an hour


def _targets():
    return resolve_targets(load_targets_document(ROOT / "config" / "targets.yaml"), fmt="long_form")


def _cli(*args: str):
    from vp.cli import app

    return CliRunner().invoke(app, list(args), catch_exceptions=False)


@pytest.fixture
def ledger(tmp_path: Path):
    """One session: its own job database, one job, the real targets."""
    engine = make_engine(f"sqlite:///{(tmp_path / 'session.db').as_posix()}")
    Base.metadata.create_all(engine)
    try:
        with session_scope(engine) as session:
            session.add(Job(id="job_one", tenant_id="tenant_default", format="long_form"))
            session.flush()
            yield LedgerService(session, _targets())
    finally:
        LedgerService.clear_registry()
        engine.dispose()


def _reserved(ledger: LedgerService, amount: int = PRESENTER_HOLD, provider: str = "hf_jobs"):
    entry = ledger.estimate(
        tenant_id="tenant_default",
        job_id="job_one",
        provider_id=provider,
        estimated_minor=amount,
        currency="USD",
        idempotency_key=new_id("idem"),
    )
    return ledger.reserve(entry.id)


def test_a_refused_reservation_goes_back_to_the_day(ledger: LedgerService) -> None:
    entry = _reserved(ledger)
    assert shared.status(400, 300)["total_minor"] == PRESENTER_HOLD

    shared.set_kill_switch(True, reason="owner stop", by="Raza")
    with pytest.raises(PipelineFailure, match="kill switch"):
        ledger.submit(entry.id)

    state = shared.status(400, 300)
    assert state["total_minor"] == 0, "the refused attempt still uses up the day"
    assert state["left_minor"] == 400
    # The attempt itself is untouched, so it can still be sent later, once.
    assert entry.state == "RESERVED"


def test_the_same_attempt_can_still_be_sent_once_the_switch_is_off(ledger: LedgerService) -> None:
    entry = _reserved(ledger)
    shared.set_kill_switch(True, reason="owner stop", by="Raza")
    with pytest.raises(PipelineFailure, match="kill switch"):
        ledger.submit(entry.id)
    assert shared.status(400, 300)["total_minor"] == 0

    shared.set_kill_switch(False, reason="checked", by="Raza")
    ledger.submit(entry.id)
    assert entry.state == "SUBMITTED"
    # Counted again before anything was sent: a sent call is never free.
    assert shared.status(400, 300)["total_minor"] == PRESENTER_HOLD


def test_counting_a_given_back_reservation_again_cannot_pass_the_cap(
    ledger: LedgerService,
) -> None:
    """The owner turns the switch off on a day that has since filled up."""
    entry = _reserved(ledger, amount=163)
    shared.set_kill_switch(True, reason="owner stop", by="Raza")
    with pytest.raises(PipelineFailure, match="kill switch"):
        ledger.submit(entry.id)
    # Another session spends almost the whole day while this one waits.
    shared.reserve(
        entry_key="other_session",
        job_id="job_two",
        provider_id="openai",
        amount_minor=390,
        daily_cap_minor=400,
    )
    shared.set_kill_switch(False, reason="owner override", by="Raza")

    with pytest.raises(PipelineFailure, match="global daily spend cap"):
        ledger.submit(entry.id)
    assert shared.status(400, 300)["total_minor"] == 390  # never 553
    assert entry.state == "RESERVED"


def test_a_sent_reservation_is_never_given_back(ledger: LedgerService) -> None:
    entry = _reserved(ledger)
    ledger.submit(entry.id)
    assert entry.state == "SUBMITTED"

    # The ledger leaves it alone: the provider may already have charged.
    ledger.give_back_unsent(entry.id, "someone tried")
    assert entry.state == "SUBMITTED"
    assert shared.status(400, 300)["total_minor"] == PRESENTER_HOLD

    # So does the owner's command, and it says what to use instead.
    result = _cli("spend", "release", entry.id, "--by", "Raza", "--reason", "looked unused")
    assert result.exit_code == 1
    assert "SUBMITTED" in result.output and "vp ledger settle" in result.output
    assert shared.status(400, 300)["total_minor"] == PRESENTER_HOLD


def test_giving_back_twice_does_not_make_the_day_cheaper(ledger: LedgerService) -> None:
    entry = _reserved(ledger)
    shared.reserve(
        entry_key="another",
        job_id="job_two",
        provider_id="openai",
        amount_minor=50,
        daily_cap_minor=400,
    )
    first = shared.release(entry.id, by="Raza", reason="the session stopped")
    assert first["released"] and first["total_minor"] == 50

    second = shared.release(entry.id, by="Raza", reason="trying again")
    assert not second["released"] and second["state"] == "RELEASED"
    assert shared.status(400, 300)["total_minor"] == 50, "a second release took money off twice"


def test_the_day_keeps_counting_when_the_record_cannot_be_written(
    ledger: LedgerService, monkeypatch, capsys
) -> None:
    """A record that cannot be written keeps the reservation counted, and says so."""
    entry = _reserved(ledger)
    shared.set_kill_switch(True, reason="owner stop", by="Raza")

    def refuse(*_args, **_kwargs):
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(shared, "release", refuse)
    with pytest.raises(PipelineFailure, match="kill switch"):
        ledger.submit(entry.id)

    assert shared.status(400, 300)["total_minor"] == PRESENTER_HOLD
    assert "was not given back" in capsys.readouterr().err


def test_the_owner_gives_back_a_reservation_a_stopped_session_left() -> None:
    """A session that died between reserving and sending leaves money counted."""
    shared.reserve(
        entry_key="led_stuck",
        job_id="job_gone",
        provider_id="elevenlabs",
        amount_minor=120,
        daily_cap_minor=400,
    )
    listed = _cli("spend", "status")
    assert listed.exit_code == 0
    assert "Reserved, never sent: 1" in listed.output
    assert "led_stuck" in listed.output and "$1.20" in listed.output

    done = _cli("spend", "release", "led_stuck", "--by", "Raza", "--reason", "the session died")
    assert done.exit_code == 0, done.output
    assert "goes back to" in done.output
    assert shared.status(400, 300)["total_minor"] == 0
    assert _cli("spend", "status").output.count("Reserved, never sent") == 0


def test_a_release_says_who_did_it_and_why() -> None:
    shared.reserve(
        entry_key="led_stuck",
        job_id="job_gone",
        provider_id="elevenlabs",
        amount_minor=120,
        daily_cap_minor=400,
    )
    shared.release("led_stuck", by="Raza", reason="the computer was restarted")
    with sqlite3.connect(shared.path()) as conn:
        rows = conn.execute(
            "SELECT entry_key, amount_minor, released_by, reason FROM release_log"
        ).fetchall()
    assert rows == [("led_stuck", 120, "Raza", "the computer was restarted")]


def test_a_release_needs_a_name_and_a_reason() -> None:
    shared.reserve(
        entry_key="led_stuck",
        job_id="job_gone",
        provider_id="elevenlabs",
        amount_minor=120,
        daily_cap_minor=400,
    )
    assert _cli("spend", "release", "led_stuck").exit_code == 1
    assert _cli("spend", "release", "led_stuck", "--by", "Raza").exit_code == 1
    with pytest.raises(ValueError):
        shared.release("led_stuck", by="", reason="why")
    assert shared.status(400, 300)["total_minor"] == 120


def test_an_entry_the_record_does_not_hold_is_not_released() -> None:
    result = _cli("spend", "release", "led_nothing", "--by", "Raza", "--reason", "guessing")
    assert result.exit_code == 1
    assert "no entry led_nothing" in result.output


def test_a_record_written_before_the_release_log_still_gives_money_back(
    monkeypatch, tmp_path: Path
) -> None:
    """An older record has no release_log table; the release makes it and carries on."""
    older = tmp_path / "older.db"
    with sqlite3.connect(older) as conn:
        conn.executescript(shared._SCHEMA)
        conn.execute("INSERT OR IGNORE INTO meta VALUES (1, '2026-12-01', 'Raza')")
        conn.execute("INSERT OR IGNORE INTO kill_switch VALUES (1, 0, '', 'Raza', '2026-12-01')")
    monkeypatch.setattr(shared, "SPEND_DB_PATH", older)
    shared.reserve(
        entry_key="led_old",
        job_id="job_old",
        provider_id="openai",
        amount_minor=90,
        daily_cap_minor=400,
    )
    assert shared.release("led_old", by="Raza", reason="never sent")["released"]
    assert shared.status(400, 300)["total_minor"] == 0


# --- the shared record decides whether a call was sent ----------------------
# Found by the coordinator on ad9117d: `submit` wrote SUBMITTED with the lenient
# `shared.update`, which only warns when the record cannot be written. The call
# then went out while the shared row stayed RESERVED, so `vp spend status` listed
# it as never sent and `vp spend release` gave its $1.63 back for a call that had
# been sent. These two fail on that commit.


def _shared_state(entry_key: str) -> str | None:
    with sqlite3.connect(shared.path()) as conn:
        row = conn.execute("SELECT state FROM spend WHERE entry_key = ?", (entry_key,)).fetchone()
    return None if row is None else str(row[0])


def test_a_call_is_not_sent_when_the_record_cannot_say_it_was_sent(
    ledger: LedgerService, monkeypatch
) -> None:
    entry = _reserved(ledger)
    real = shared._connect
    seen = {"n": 0}

    def locked_on_the_third_look(*args, **kwargs):
        # the kill-switch check and the counting pass; writing SUBMITTED hits a lock
        seen["n"] += 1
        if seen["n"] == 3:
            raise sqlite3.OperationalError("database is locked")
        return real(*args, **kwargs)

    monkeypatch.setattr(shared, "_connect", locked_on_the_third_look)
    with pytest.raises(PipelineFailure, match="locked or unwritable"):
        ledger.submit(entry.id)
    monkeypatch.setattr(shared, "_connect", real)

    # Nothing was sent: the caller only sends after submit returns.
    assert entry.state == "RESERVED"
    assert _shared_state(entry.id) == "RESERVED"
    # So giving it back is now honest, and the day really is free again.
    given = _cli("spend", "release", entry.id, "--by", "Raza", "--reason", "never sent")
    assert given.exit_code == 0, given.output
    assert shared.status(400, 300)["total_minor"] == 0


def test_the_record_is_never_told_a_call_was_sent_by_the_lenient_path(
    ledger: LedgerService,
) -> None:
    """`update` only warns on failure, so it must never be used to write SUBMITTED."""
    entry = _reserved(ledger)
    with pytest.raises(ValueError, match="mark_submitted"):
        shared.update(entry.id, "SUBMITTED")
    assert _shared_state(entry.id) == "RESERVED"


# --- money counts on the day it is sent -------------------------------------
# Also found by the coordinator, and older than this branch: the day on a row was
# the day it was reserved, so a presenter job that waited overnight for the kill
# switch or an approval was sent without counting against the day it went out.


def _reserved_yesterday(entry_key: str, amount: int) -> str:
    yesterday = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    with sqlite3.connect(shared.path()) as conn:
        conn.execute("UPDATE spend SET day = ? WHERE entry_key = ?", (yesterday, entry_key))
    return yesterday


def test_a_reservation_from_an_earlier_day_counts_on_the_day_it_is_sent(
    ledger: LedgerService,
) -> None:
    entry = _reserved(ledger)
    _reserved_yesterday(entry.id, PRESENTER_HOLD)
    assert shared.status(400, 300)["total_minor"] == 0  # yesterday's, not today's

    # $1.00 already gone today: $1.63 more fits, and it has to show up today.
    shared.reserve(
        entry_key="today_other",
        job_id="job_two",
        provider_id="openai",
        amount_minor=100,
        daily_cap_minor=400,
    )
    ledger.submit(entry.id)
    assert entry.state == "SUBMITTED"
    assert shared.status(400, 300)["total_minor"] == 100 + PRESENTER_HOLD


def test_an_earlier_day_reservation_cannot_pass_todays_limit(ledger: LedgerService) -> None:
    entry = _reserved(ledger)
    _reserved_yesterday(entry.id, PRESENTER_HOLD)
    shared.reserve(
        entry_key="today_other",
        job_id="job_two",
        provider_id="openai",
        amount_minor=390,
        daily_cap_minor=400,
    )
    with pytest.raises(PipelineFailure, match="global daily spend cap"):
        ledger.submit(entry.id)
    # $5.53 must not go out on a day the record shows as $3.90.
    assert shared.status(400, 300)["total_minor"] == 390
    assert entry.state == "RESERVED"
    assert shared.kill_switch_enabled()


def test_the_owner_sees_a_reservation_left_from_an_earlier_day(ledger: LedgerService) -> None:
    entry = _reserved(ledger)
    yesterday = _reserved_yesterday(entry.id, PRESENTER_HOLD)
    shown = _cli("spend", "status")
    assert shown.exit_code == 0
    assert "From an earlier day, never sent: 1" in shown.output
    assert entry.id in shown.output and yesterday in shown.output
    assert "$1.63" in shown.output


# --- a call sent now always counts today ------------------------------------
# TASKS 1d, found by the coordinator on bcdccdc: if the computer stops after the
# shared record says SUBMITTED but before the job database is saved, and the job
# is resumed on the next UTC day, the money stayed on the earlier day — today
# showed $3.90 while $1.63 more went out. These fail on main 6a35346.


def _row(entry_key: str) -> tuple[str, str]:
    with sqlite3.connect(shared.path()) as conn:
        day, state = conn.execute(
            "SELECT day, state FROM spend WHERE entry_key = ?", (entry_key,)
        ).fetchone()
    return str(day), str(state)


def _stopped_after_writing_sent(ledger: LedgerService) -> Any:
    """A reservation the record calls sent, which the job database never saved."""
    entry = _reserved(ledger)
    shared.mark_submitted(entry.id, daily_cap_minor=400)  # the computer stops here
    assert entry.state == "RESERVED"  # the job database never heard about it
    _reserved_yesterday(entry.id, PRESENTER_HOLD)
    return entry


def test_a_call_resumed_after_a_crash_counts_on_the_day_it_is_sent(
    ledger: LedgerService,
) -> None:
    entry = _stopped_after_writing_sent(ledger)
    assert shared.status(400, 300)["total_minor"] == 0  # yesterday's, not today's
    shared.reserve(
        entry_key="today_other",
        job_id="job_two",
        provider_id="openai",
        amount_minor=100,
        daily_cap_minor=400,
    )

    ledger.submit(entry.id)

    assert entry.state == "SUBMITTED"
    assert shared.status(400, 300)["total_minor"] == 100 + PRESENTER_HOLD
    assert _row(entry.id) == (shared.today(), "SUBMITTED")


def test_a_call_resumed_after_a_crash_cannot_pass_todays_limit(ledger: LedgerService) -> None:
    entry = _stopped_after_writing_sent(ledger)
    shared.reserve(
        entry_key="today_other",
        job_id="job_two",
        provider_id="openai",
        amount_minor=390,
        daily_cap_minor=400,
    )

    with pytest.raises(PipelineFailure, match="global daily spend cap"):
        ledger.submit(entry.id)

    # $5.53 must not go out on a day the record shows as $3.90.
    assert shared.status(400, 300)["total_minor"] == 390
    assert entry.state == "RESERVED"
    assert shared.kill_switch_enabled()
    # Nothing was ever sent for it, so the owner can see it and give it back.
    yesterday = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    assert _row(entry.id) == (yesterday, "RESERVED")
    shown = _cli("spend", "status")
    assert "From an earlier day, never sent: 1" in shown.output and entry.id in shown.output
    assert shared.release(entry.id, by="Raza", reason="the computer stopped")["released"]


def test_a_recorded_outcome_is_never_moved_to_another_day(ledger: LedgerService) -> None:
    """RECONCILING and SETTLED mean a call went out: its money stays on its own day."""
    yesterday = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()
    for state in ("RECONCILING", "SETTLED"):
        entry = _reserved(ledger, amount=80)  # small: two of them share one job's $3.00
        shared.update(entry.id, state)
        with sqlite3.connect(shared.path()) as conn:
            conn.execute("UPDATE spend SET day = ? WHERE entry_key = ?", (yesterday, entry.id))
        before = shared.status(400, 300)["total_minor"]

        moved = shared.mark_submitted(entry.id, daily_cap_minor=400, sending_now=True)

        assert _row(entry.id) == (yesterday, state), state
        assert moved == before == shared.status(400, 300)["total_minor"], state


def test_without_sending_now_a_row_already_sent_is_left_alone(ledger: LedgerService) -> None:
    entry = _stopped_after_writing_sent(ledger)
    yesterday = (datetime.now(UTC) - timedelta(days=1)).date().isoformat()

    shared.mark_submitted(entry.id, daily_cap_minor=400)

    assert _row(entry.id) == (yesterday, "SUBMITTED")
    assert shared.status(400, 300)["total_minor"] == 0
