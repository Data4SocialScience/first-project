"""The owner's $5.00 stop (1 Jan 2027, before: $4.00), a $3.00 warning, no larger cap anywhere.

Raising a limit is an edit to config/targets.yaml. A brief, a prompt or a typed
cap can only stay under it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from vp.db.models import Job
from vp.failures import FailureType, PipelineFailure
from vp.ids import new_id
from vp.ledger.service import LedgerService
from vp.profiles.targets import (
    SPEND_CAP_FIELDS,
    TargetsDocument,
    load_targets_document,
    resolve_targets,
)
from vp.session_driver import _cap_limit_problem

ROOT = Path(__file__).resolve().parents[1]


def _shipped() -> TargetsDocument:
    return load_targets_document(ROOT / "config" / "targets.yaml")


@pytest.mark.parametrize("fmt", ["long_form", "shorts"])
def test_shipped_limits_are_the_owner_decision(fmt: str) -> None:
    t = resolve_targets(_shipped(), fmt=fmt)
    assert t.daily_spend_cap_minor == 500
    assert t.daily_spend_warn_minor == 300
    assert t.cost_cap_long_minor <= t.daily_spend_cap_minor
    assert t.cost_cap_short_minor <= t.daily_spend_cap_minor
    # December's most expensive job (Urdu presenter, $1.86) fits one video of
    # either format: the next goal is a vertical Urdu video with a presenter.
    assert t.cost_cap_long_minor >= 186
    assert t.cost_cap_short_minor >= 186


@pytest.mark.parametrize("field", SPEND_CAP_FIELDS)
def test_a_brief_cannot_raise_a_spend_limit(field: str) -> None:
    configured = getattr(resolve_targets(_shipped(), fmt="long_form"), field)
    with pytest.raises(ValueError, match="cannot raise"):
        resolve_targets(_shipped(), fmt="long_form", job_overrides={field: configured + 1})


def test_a_brief_cannot_raise_a_limit_with_a_non_integer() -> None:
    with pytest.raises(ValueError, match="whole number"):
        resolve_targets(
            _shipped(), fmt="long_form", job_overrides={"daily_spend_cap_minor": "99999"}
        )


def test_a_brief_may_lower_the_daily_cap_and_then_warns_at_the_stop() -> None:
    t = resolve_targets(
        _shipped(),
        fmt="long_form",
        job_overrides={"cost_cap_long_minor": 180, "daily_spend_cap_minor": 180},
    )
    assert t.daily_spend_cap_minor == 180
    assert t.daily_spend_warn_minor == 180
    assert t.cost_cap_short_minor == 180  # not set by the brief: pulled down to the new stop


def test_a_brief_cannot_set_a_per_video_cap_above_its_own_lower_daily_cap() -> None:
    with pytest.raises(ValueError, match="above"):
        resolve_targets(
            _shipped(),
            fmt="long_form",
            job_overrides={"daily_spend_cap_minor": 100, "cost_cap_long_minor": 200},
        )


@pytest.mark.parametrize(
    "defaults",
    [
        {"daily_spend_cap_minor": 400, "cost_cap_long_minor": 1500},
        {"daily_spend_cap_minor": 400, "cost_cap_short_minor": 401},
        {"daily_spend_cap_minor": 400, "daily_spend_warn_minor": 500},
    ],
)
def test_config_with_a_cap_above_the_daily_cap_is_rejected(defaults: dict[str, int]) -> None:
    doc = TargetsDocument(schema_version="1", defaults=defaults)
    with pytest.raises(ValueError, match="above"):
        resolve_targets(doc, fmt="long_form")


def test_a_tenant_or_format_layer_is_held_to_the_same_rule() -> None:
    doc = TargetsDocument(
        schema_version="1",
        defaults={"daily_spend_cap_minor": 400},
        per_format={"shorts": {"cost_cap_short_minor": 900}},
    )
    with pytest.raises(ValueError, match="above"):
        resolve_targets(doc, fmt="shorts")


def test_ledger_warns_once_past_three_dollars_and_stops_past_five(
    session, capsys: pytest.CaptureFixture[str]
) -> None:
    targets = resolve_targets(_shipped(), fmt="long_form")
    ledger = LedgerService(session, targets)
    jobs = [new_id("job") for _ in range(3)]
    for job in jobs:
        session.add(Job(id=job, tenant_id="t1", format="long_form"))
    session.flush()

    def spend(job: str, amount: int, provider: str) -> None:
        entry = ledger.estimate(
            tenant_id="t1",
            job_id=job,
            provider_id=provider,
            estimated_minor=amount,
            currency="USD",
            idempotency_key=new_id("idem"),
        )
        ledger.reserve(entry.id)

    spend(jobs[0], 290, "openai")
    assert "WARNING" not in capsys.readouterr().err
    spend(jobs[1], 20, "elevenlabs")  # 310 > 300: warn
    err = capsys.readouterr().err
    assert "WARNING: today's spend reaches $3.10 of the $5.00 daily cap" in err
    assert "$1.90 left today" in err
    spend(jobs[1], 10, "pixabay")  # still past the warning: said once is enough
    assert "WARNING" not in capsys.readouterr().err
    with pytest.raises(PipelineFailure, match="global daily spend cap") as exc:
        spend(jobs[2], 181, "hf_gpu")  # 320 + 181 > 500
    assert exc.value.failure_type is FailureType.BUDGET_BLOCKED
    assert ledger.kill_switch_enabled()


@pytest.mark.parametrize(
    ("cap", "fmt", "refused"),
    [
        (300, "long_form", False),
        (301, "long_form", True),
        (300, "shorts", False),
        (301, "shorts", True),
        (7500, "long_form", True),
    ],
)
def test_a_typed_cap_cannot_exceed_the_configured_limit(cap: int, fmt: str, refused: bool) -> None:
    problem = _cap_limit_problem(cap, fmt)
    assert (problem is not None) is refused
    if refused:
        assert "Only the owner can raise the limits" in problem


def test_a_broken_log_does_not_stop_a_reservation(session, monkeypatch) -> None:
    # In the full suite an earlier test closed the log file; the warning must
    # still not turn into a failed reservation.
    import vp.observability as observability

    class Broken:
        def warning(self, *args: object, **kwargs: object) -> None:
            raise ValueError("I/O operation on closed file.")

    monkeypatch.setattr(observability, "get_logger", lambda name: Broken())
    targets = resolve_targets(_shipped(), fmt="long_form")
    ledger = LedgerService(session, targets)
    job = new_id("job")
    session.add(Job(id=job, tenant_id="t1", format="long_form"))
    session.flush()
    entry = ledger.estimate(
        tenant_id="t1",
        job_id=job,
        provider_id="openai",
        estimated_minor=301,
        currency="USD",
        idempotency_key=new_id("idem"),
    )
    with pytest.raises(PipelineFailure, match="per-job cap"):  # over $3.00: still refused
        ledger.reserve(entry.id)
    small = ledger.estimate(
        tenant_id="t1",
        job_id=job,
        provider_id="openai",
        estimated_minor=299,
        currency="USD",
        idempotency_key=new_id("idem"),
    )
    assert ledger.reserve(small.id).state == "RESERVED"  # past the $3.00 warning
