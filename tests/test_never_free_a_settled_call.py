"""Only a call that never left can go back to a reservation (TASKS 1e).

`shared.update` took any state, "RESERVED" included, so any code could move a
SETTLED or RECONCILING row back to a live reservation -- and `vp spend release`
would then give away the money of a call that really went out and really was
charged. `mark_submitted` refuses that; `update` did not. The one honest use of
that move, a provider refusing a call after SUBMITTED was written for it, now
has `shared.not_sent`, which refuses every other case loudly.

Every test here fails on the code before this change, except the two noted as
guards on reasoning that was already right.
"""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any

import pytest

from vp.failures import PipelineFailure
from vp.ledger import shared

ROOT = Path(__file__).resolve().parents[1]
CAP = 400
HOLD = 163  # what a presenter job holds


def _row(entry_key: str) -> tuple[str, str, int]:
    with sqlite3.connect(shared.path()) as conn:
        day, state, amount = conn.execute(
            "SELECT day, state, amount_minor FROM spend WHERE entry_key = ?", (entry_key,)
        ).fetchone()
    return str(day), str(state), int(amount)


def _total() -> int:
    return int(shared.status(CAP, CAP)["total_minor"])


def _release_log() -> list[Any]:
    with sqlite3.connect(shared.path()) as conn:
        tables = conn.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'release_log'"
        ).fetchall()
        if not tables:
            return []
        return conn.execute("SELECT entry_key, released_by, reason FROM release_log").fetchall()


def _reserved(entry_key: str = "entry_one", amount: int = HOLD) -> None:
    shared.init(by="Test Person")
    shared.reserve(
        entry_key=entry_key,
        job_id="job_one",
        provider_id="hf_jobs",
        amount_minor=amount,
        daily_cap_minor=CAP,
    )


def _sent(entry_key: str = "entry_one", amount: int = HOLD) -> None:
    _reserved(entry_key, amount)
    shared.mark_submitted(entry_key, daily_cap_minor=CAP, sending_now=True)


# --- the money bug -----------------------------------------------------------


def test_a_settled_call_cannot_be_turned_back_into_a_reservation() -> None:
    """The whole point: its money was really charged, so it must never be freed."""
    _sent()
    shared.update("entry_one", "SETTLED", 150)

    with pytest.raises(ValueError, match="not_sent"):
        shared.update("entry_one", "RESERVED")

    assert _row("entry_one")[1] == "SETTLED"
    assert not shared.release("entry_one", by="Test Person", reason="try to free it")["released"]
    assert _total() == 150


def test_a_call_being_reconciled_cannot_be_turned_back_into_a_reservation() -> None:
    _sent()
    shared.update("entry_one", "RECONCILING")

    with pytest.raises(ValueError, match="not_sent"):
        shared.update("entry_one", "RESERVED")

    assert _row("entry_one")[1] == "RECONCILING"
    assert _total() == HOLD


def test_update_names_the_one_way_back() -> None:
    _sent()
    with pytest.raises(ValueError) as caught:
        shared.update("entry_one", "RESERVED")
    assert "not_sent" in str(caught.value)
    assert "nothing left this computer" in str(caught.value)


def test_no_file_writes_reserved_through_update() -> None:
    """A guard: the dangerous move is gone from the code, not just refused at run time."""
    offenders = []
    for python_file in sorted((ROOT / "src").rglob("*.py")):
        text = python_file.read_text(encoding="utf-8")
        for call in re.findall(r"update\(\s*[^()]*?\)", text, flags=re.S):
            if '"RESERVED"' in call or "'RESERVED'" in call:
                offenders.append(f"{python_file.relative_to(ROOT)}: {' '.join(call.split())}")
    assert offenders == []


# --- the honest case: nothing left this computer ------------------------------


def test_not_sent_puts_a_call_that_never_left_back_to_a_reservation() -> None:
    _sent()
    assert _row("entry_one")[1] == "SUBMITTED"

    shared.not_sent("entry_one", reason="engine refused: no GPU")

    assert _row("entry_one")[1] == "RESERVED"
    assert _total() == HOLD, "it still counts until somebody gives it back"
    given_back = shared.release("entry_one", by="Test Person", reason="not sent")
    assert given_back["released"] and _total() == 0


def test_not_sent_leaves_the_day_it_was_counted_on() -> None:
    """`mark_submitted` moved it onto today; it has to go on counting today."""
    _reserved()
    with sqlite3.connect(shared.path()) as conn:
        conn.execute("UPDATE spend SET day = '2001-01-01' WHERE entry_key = 'entry_one'")
    shared.mark_submitted("entry_one", daily_cap_minor=CAP, sending_now=True)
    assert _row("entry_one")[0] == shared.today()

    shared.not_sent("entry_one", reason="engine refused: no GPU")

    assert _row("entry_one")[0] == shared.today()
    assert _total() == HOLD


def test_not_sent_twice_changes_nothing() -> None:
    _sent()
    shared.not_sent("entry_one", reason="engine refused")
    shared.not_sent("entry_one", reason="engine refused")
    assert _row("entry_one")[1] == "RESERVED"
    assert _total() == HOLD


def test_not_sent_writes_no_line_in_the_release_log() -> None:
    """Its lines say who gave an amount back; nothing is given back here."""
    _sent()
    shared.not_sent("entry_one", reason="engine refused: no GPU")
    assert _release_log() == []

    shared.release("entry_one", by="Test Person", reason="not sent")
    assert [row[0] for row in _release_log()] == ["entry_one"]


def test_not_sent_needs_a_reason() -> None:
    _sent()
    with pytest.raises(ValueError, match="reason"):
        shared.not_sent("entry_one", reason="   ")
    assert _row("entry_one")[1] == "SUBMITTED"


# --- what it refuses ----------------------------------------------------------


@pytest.mark.parametrize("state", ["SETTLED", "RECONCILING", "FAILED"])
def test_not_sent_refuses_a_call_an_outcome_was_recorded_for(state: str) -> None:
    _sent()
    shared.update("entry_one", state)

    with pytest.raises(PipelineFailure, match=state) as caught:
        shared.not_sent("entry_one", reason="engine refused")

    assert "engine refused" in caught.value.message
    assert _row("entry_one")[1] == state


def test_not_sent_refuses_an_amount_already_given_back() -> None:
    """Counting it again without a cap check would oversell the day."""
    _sent()
    shared.not_sent("entry_one", reason="engine refused")
    shared.release("entry_one", by="Test Person", reason="not sent")

    with pytest.raises(PipelineFailure, match="RELEASED"):
        shared.not_sent("entry_one", reason="engine refused again")

    assert _row("entry_one")[1] == "RELEASED"
    assert _total() == 0


def test_not_sent_refuses_an_entry_the_record_does_not_hold() -> None:
    shared.init(by="Test Person")
    with pytest.raises(PipelineFailure, match="no reservation to put back"):
        shared.not_sent("entry_unknown", reason="engine refused")


def test_not_sent_fails_loudly_when_the_record_cannot_be_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A warning would hide a row that says sent for a call that never went out."""
    _sent()

    def locked() -> Any:
        raise sqlite3.OperationalError("database is locked")

    # A context, not `monkeypatch.undo()`: undo would also revert the temporary
    # record `tests/conftest.py` puts in place, and no test may touch the real one.
    with monkeypatch.context() as patch:
        patch.setattr(shared, "_connect", locked)
        with pytest.raises(PipelineFailure) as caught:
            shared.not_sent("entry_one", reason="engine refused: no GPU")

    message = caught.value.message
    assert "nothing was sent" in message
    assert "engine refused: no GPU" in message
    assert "counting today" in message
    assert "Start the job again" in message
    # It must not send the operator to `vp spend release`: the row still says
    # sent, so release refuses it. The message says so.
    assert "`vp spend release` refuses it" in message

    assert _row("entry_one")[1] == "SUBMITTED", "it still reads as sent, so it still counts"
    assert _total() == HOLD


# --- guards on reasoning that was already right -------------------------------


def test_update_still_refuses_submitted() -> None:
    _reserved()
    with pytest.raises(ValueError, match="mark_submitted"):
        shared.update("entry_one", "SUBMITTED")


def test_mark_submitted_still_sends_a_call_that_never_left() -> None:
    """`not_sent` puts a row back; the next attempt must be able to send it."""
    _sent()
    shared.not_sent("entry_one", reason="engine refused")
    assert shared.mark_submitted("entry_one", daily_cap_minor=CAP, sending_now=True) == HOLD
    assert _row("entry_one")[1] == "SUBMITTED"
