"""Picture questions cost a quarter of a cent: added up exactly, rounded up once. No network."""

from __future__ import annotations

import math
import random
import sqlite3
from types import SimpleNamespace

import httpx
import pytest

from test_picture_questions import JOB, _reply, desk  # noqa: F401
from vp.ledger import added_up, shared
from vp.ledger.estimate import OPENROUTER_CREDIT_FEE, openrouter_units
from vp.providers import openrouter


def _cost(dollars: float) -> httpx.Response:
    return _reply(usage={"cost": dollars})


def _in_the_record() -> dict[str, tuple[str, int]]:
    with sqlite3.connect(shared.path()) as conn:
        rows = conn.execute("SELECT entry_key, state, amount_minor FROM spend").fetchall()
    return {key: (state, amount) for key, state, amount in rows}


def _booked(desk) -> int:  # noqa: F811
    return sum(e.settled_minor for e in desk.entries())


def test_never_below_the_real_cost_and_never_a_whole_cent_above(desk) -> None:  # noqa: F811
    luck = random.Random(29)
    real = 0.0
    for number in range(40):
        dollars = luck.choice([0.0001, 0.0016, 0.0025, 0.0049, 0.0093])
        real += dollars * OPENROUTER_CREDIT_FEE * 100
        desk.replies.append(_cost(dollars))
        assert desk.ask(f"question {number}")[0] == 200
        assert real - 1e-6 <= _booked(desk) < real + 1
        # The record of the whole computer says the same, call by call.
        record = _in_the_record()
        for entry in desk.entries():
            assert record[entry.id] == ("SETTLED", entry.settled_minor)


def test_the_day_that_stopped_the_video(desk) -> None:  # noqa: F811
    for number in range(24):
        desk.replies.append(_cost(0.0025))
        desk.ask(f"question {number}")
    assert _booked(desk) == math.ceil(24 * 0.25 * OPENROUTER_CREDIT_FEE) == 7


def test_each_call_is_still_reserved_at_its_highest_cost(desk, monkeypatch) -> None:  # noqa: F811
    asked: dict[str, int] = {}
    reserve = shared.reserve
    monkeypatch.setattr(
        shared,
        "reserve",
        lambda **kw: asked.update({kw["entry_key"]: kw["amount_minor"]}) or reserve(**kw),
    )
    for number in range(3):
        desk.replies.append(_cost(0.0002))
        desk.ask(f"question {number}")
    assert all(asked[entry.id] >= 1 for entry in desk.entries()) and len(desk.entries()) == 3


def test_an_unclear_call_and_one_without_a_cost_keep_their_reserve(desk) -> None:  # noqa: F811
    desk.replies.append(_cost(0.0025))
    desk.ask("first")
    desk.replies.append(httpx.ReadTimeout("lost"))
    desk.ask("lost")
    desk.replies.append(_reply(usage={}))
    desk.ask("no cost")
    desk.replies.append(_cost(0.0025))
    desk.ask("last")
    first, lost, unknown, last = desk.entries()
    assert (first.settled_minor, last.settled_minor) == (1, 0)
    assert lost.state == "RECONCILING" and lost.reserved_minor >= 1
    assert _in_the_record()[lost.id][1] == lost.reserved_minor
    assert unknown.state == "SETTLED" and unknown.settled_minor >= 1


def test_a_refused_call_costs_nothing_and_adds_nothing(desk) -> None:  # noqa: F811
    desk.replies.append(httpx.Response(402, json={"error": {"message": "no credit"}}))
    assert desk.ask("refused")[0] == 402
    desk.replies.append(_cost(0.0025))
    desk.ask("answered")
    assert [e.state for e in desk.entries()] == ["FAILED", "SETTLED"]
    assert _booked(desk) == 1


def test_what_was_booked_in_whole_cents_stays(desk, session) -> None:  # noqa: F811
    for number in range(3):
        desk.replies.append(_cost(0.0025))
        desk.ask(f"old {number}")
    for entry in desk.entries():  # as version 7e5db23 left them
        entry.settled_minor, entry.evidence = 1, "cost from header x-cost-minor=1"
    session.commit()
    desk.replies.append(_cost(0.0025))
    desk.ask("new")
    assert [e.settled_minor for e in desk.entries()] == [1, 1, 1, 1]  # the old cents pay nothing


def test_a_new_utc_day_begins_a_new_sum(desk, monkeypatch) -> None:  # noqa: F811
    desk.replies += [_cost(0.0025), _cost(0.0025), _cost(0.0025)]
    desk.ask("evening")
    desk.ask("evening again")
    from datetime import UTC, datetime, timedelta

    class Tomorrow(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime.now(UTC) + timedelta(days=1)

    monkeypatch.setattr(openrouter, "datetime", Tomorrow)
    desk.ask("next day")
    assert [e.settled_minor for e in desk.entries()] == [1, 0, 1]


def test_a_call_cut_off_before_its_booking_is_made_up_for(desk, session) -> None:  # noqa: F811
    desk.replies += [_cost(0.0025)] * 3
    desk.ask("cut off")
    cut = desk.entries()[0]
    cut.state, cut.settled_minor, cut.evidence, cut.reserved_minor = "SUBMITTED", 0, "", 1
    session.commit()
    desk.ask("second")
    desk.ask("third")
    assert sum(e.settled_minor for e in desk.entries()[1:]) == 2  # its reserve, and their half cent


def test_a_header_from_outside_never_makes_a_call_cheaper(desk) -> None:  # noqa: F811
    forged = {added_up.UNITS_HEADER: "1", added_up.DAY_HEADER: "2026-12-29", "x-cost-minor": "0"}
    for cost in ({"cost": 0.0093}, {}):
        reply = _reply(usage=cost)
        reply.headers.update(forged)
        desk.replies.append(reply)
        desk.ask(f"question {cost}")
    assert all(e.settled_minor >= 1 for e in desk.entries())


def test_every_other_call_stays_in_whole_cents() -> None:
    headers = {
        added_up.UNITS_HEADER: str(openrouter_units(0.0001)),
        added_up.DAY_HEADER: "2026-12-29",
    }
    for provider, key in (("openrouter", "script:1"), ("elevenlabs", "picture-x"), ("openai", "a")):
        entry = SimpleNamespace(provider_id=provider, idempotency_key=key)
        assert added_up.book(None, entry, headers, 3, "why") == (3, "why")


@pytest.mark.parametrize("units", ["", "-5", "0.5", "many"])
def test_an_unreadable_exact_cost_is_a_whole_cent(units: str) -> None:
    entry = SimpleNamespace(provider_id="openrouter", idempotency_key="picture-judge:1")
    headers = {added_up.UNITS_HEADER: units, added_up.DAY_HEADER: "2026-12-29"}
    assert added_up.book(None, entry, headers, 1, "why") == (1, "why")
