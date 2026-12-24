"""Ledger state machine, caps, idempotency, kill switch, reconciliation (§5.11)."""

from __future__ import annotations

import pytest

from vp.db.models import Job, LedgerEntry
from vp.failures import FailureType, PipelineFailure
from vp.ids import new_id
from vp.ledger.service import InvalidTransition, LedgerService, LedgerState


@pytest.fixture()
def job_id(session, targets) -> str:
    job_id = new_id("job")
    session.add(Job(id=job_id, tenant_id="t1", format="long_form"))
    return job_id


@pytest.fixture()
def ledger(session, targets) -> LedgerService:
    return LedgerService(session, targets)


def _estimate(
    ledger: LedgerService,
    job_id: str,
    amount: int = 100,
    provider: str = "fake_pay",
    key: str | None = None,
):
    return ledger.estimate(
        tenant_id="t1",
        job_id=job_id,
        provider_id=provider,
        estimated_minor=amount,
        currency="USD",
        idempotency_key=key or new_id("idem"),
    )


def test_full_happy_path(ledger: LedgerService, job_id: str) -> None:
    e = _estimate(ledger, job_id)
    assert e.state == LedgerState.ESTIMATED.value
    e = ledger.reserve(e.id)
    assert e.state == LedgerState.RESERVED.value
    e = ledger.submit(e.id)
    assert e.state == LedgerState.SUBMITTED.value
    e = ledger.settle(e.id, actual_minor=90, evidence="provider usage report")
    assert e.state == LedgerState.SETTLED.value
    assert e.settled_minor == 90  # settle against provider-reported usage
    assert e.evidence


def test_idempotency_key_dedupes_estimate(ledger: LedgerService, job_id: str) -> None:
    key = new_id("idem")
    e1 = _estimate(ledger, job_id, key=key)
    e2 = _estimate(ledger, job_id, key=key)
    assert e1.id == e2.id  # same logical paid operation
    from vp.pipeline import _release_fixture_entry

    fixture = _estimate(ledger, job_id, amount=0, provider="fixture_stock", key="fixture-retry")
    _release_fixture_entry(ledger, fixture)
    _release_fixture_entry(ledger, fixture)
    assert fixture.state == LedgerState.RELEASED.value
    assert fixture.settled_minor == 0


def test_illegal_transitions_rejected(ledger: LedgerService, job_id: str) -> None:
    e = _estimate(ledger, job_id)
    with pytest.raises(InvalidTransition):
        ledger.settle(e.id, actual_minor=1, evidence="")  # ESTIMATED → SETTLED illegal
    ledger.set_kill_switch(False)
    e2 = ledger.release(e.id)
    with pytest.raises(InvalidTransition):
        ledger.submit(e2.id)  # RELEASED is terminal


def test_job_cap_enforced(ledger: LedgerService, job_id: str) -> None:
    # long_form cap = 300 minor ($3.00): 200 reserved, 101 more would exceed it.
    e1 = _estimate(ledger, job_id, amount=200)
    ledger.reserve(e1.id)
    e2 = _estimate(ledger, job_id, amount=101, key=new_id("idem"))
    with pytest.raises(PipelineFailure) as exc:
        ledger.reserve(e2.id)
    assert exc.value.failure_type is FailureType.BUDGET_BLOCKED


def test_job_cap_allows_exact_fit(ledger: LedgerService, job_id: str) -> None:
    e1 = _estimate(ledger, job_id, amount=200)
    ledger.reserve(e1.id)
    e2 = _estimate(ledger, job_id, amount=100, key=new_id("idem"))
    ledger.reserve(e2.id)  # 300 == cap is allowed; only exceeding blocks
    assert ledger.committed_for_job("t1", job_id) == 300


def test_job_cap_counts_credits_from_an_earlier_day(ledger: LedgerService, job_id: str) -> None:
    from datetime import timedelta

    older = ledger.estimate(
        tenant_id="t1",
        job_id=job_id,
        provider_id="openai",
        estimated_minor=40,
        currency="USD",
        idempotency_key=new_id("idem"),
        day=ledger._today() - timedelta(days=1),
    )
    ledger.reserve(older.id)
    assert ledger.committed_for_job("t1", job_id) == 40


def test_short_job_uses_short_cap(ledger: LedgerService, session, targets) -> None:
    short_job = new_id("job")
    session.add(Job(id=short_job, tenant_id="t1", format="shorts"))
    e = _estimate(ledger, short_job, amount=400)  # short cap = 300
    with pytest.raises(PipelineFailure, match="cap"):
        ledger.reserve(e.id)


def test_global_daily_cap_and_kill_switch_trigger(
    ledger: LedgerService, session, targets, job_id: str
) -> None:
    # Pre-existing committed spend near the $4.00 daily cap, under another job so
    # the per-job cap is not what trips first.
    other_job = new_id("job")
    session.add(Job(id=other_job, tenant_id="t1", format="shorts"))
    session.add(
        LedgerEntry(
            id=new_id("led"),
            tenant_id="t1",
            job_id=other_job,
            provider_id="other",
            idempotency_key=new_id("idem"),
            state="SETTLED",
            estimated_minor=0,
            reserved_minor=0,
            settled_minor=390,
            day=ledger._today(),
        )
    )
    session.flush()
    e = _estimate(ledger, job_id, amount=200)
    with pytest.raises(PipelineFailure, match="kill switch"):
        ledger.reserve(e.id)


def test_kill_switch_blocks_submit_not_reconcile(ledger: LedgerService, job_id: str) -> None:
    e = _estimate(ledger, job_id)
    e = ledger.reserve(e.id)
    ledger.set_kill_switch(True, reason="owner request")
    with pytest.raises(PipelineFailure, match="kill switch"):
        ledger.submit(e.id)
    # safe cancellation: the op never went out, so it releases (§5.11).
    # RECONCILING is only reachable from SUBMITTED — per the brief's diagram.
    e = ledger.release(e.id)
    assert e.state == LedgerState.RELEASED.value
    # reconciliation of an in-flight submission remains possible under kill switch
    e2 = _estimate(ledger, job_id, key=new_id("idem"))
    ledger.reserve(e2.id)
    ledger.set_kill_switch(False)
    e2 = ledger.submit(e2.id)
    ledger.set_kill_switch(True, reason="owner request")
    e2 = ledger.mark_unknown(e2.id, "response lost after submission")
    assert e2.state == LedgerState.RECONCILING.value
    e2 = ledger.reconcile(e2.id, LedgerState.SETTLED, actual_minor=100, evidence="provider lookup")
    assert e2.state == LedgerState.SETTLED.value


def test_unknown_outcome_reconciles_not_retries(ledger: LedgerService, job_id: str) -> None:
    e = _estimate(ledger, job_id)
    e = ledger.reserve(e.id)
    e = ledger.submit(e.id)
    e = ledger.mark_unknown(e.id)
    settled = ledger.reconcile(
        e.id, LedgerState.SETTLED, actual_minor=50, evidence="provider lookup"
    )
    assert settled.state == "SETTLED" and settled.settled_minor == 50
    # FAILED after submit records the charge possibility — never a silent release
    e2 = _estimate(ledger, job_id, key=new_id("idem"))
    e2 = ledger.reserve(e2.id)
    e2 = ledger.submit(e2.id)
    failed = ledger.fail(e2.id, "provider error after charge")
    assert failed.state == "FAILED"


def test_release_reserved_not_submitted_only(ledger: LedgerService, job_id: str) -> None:
    e = _estimate(ledger, job_id)
    e = ledger.reserve(e.id)
    assert ledger.release(e.id).state == "RELEASED"


def test_estimate_run_cost_dynamic_derivation() -> None:
    from vp.ledger.estimate import estimate_run_cost
    from vp.profiles.stack_profile import StackProfileDocument

    profile_doc = StackProfileDocument.model_validate(
        {
            "schema_version": "1",
            "name": "test_ext",
            "runnable": False,
            "bindings": {
                "research": {"adapter": "example_llm_research", "model": "gpt-4o"},
                "script_writing": {"adapter": "example_llm_script", "model": "gpt-4o"},
                "script_review": {"adapter": "example_llm_script_review", "model": "gpt-4o"},
                "shot_planning": {"adapter": "example_llm_shot_planner", "model": "gpt-4o-mini"},
                "metadata_thumbnail": {"adapter": "example_llm_metadata", "model": "gpt-4o-mini"},
                "voice": {"adapter": "example_elevenlabs_voice", "model": "eleven_v3"},
                "stock_broll": {"adapter": "example_stock_provider"},
                "video_generation": {"adapter": "example_video_gen"},
            },
        }
    )

    # Step 1: 150s, 0 AI video clips
    s1 = estimate_run_cost(profile_doc, duration_s=150, language="ur", ai_video_clips=0)
    assert s1.rate_card_total_usd <= 5.00, "Step 1 rate-card spend is under $5.00 cap"
    assert s1.monthly_commitment_usd == 5.00, "Monthly commitment is exactly $5.00 (ElevenLabs)"
    assert s1.marginal_cash_total_usd < 0.20, "Marginal cash spend is minimal PAYG OpenAI usage"
    assert s1.total_out_of_pocket_usd == 5.00 + s1.marginal_cash_total_usd

    # Step 2: 480s, 2 AI clips, tracking cumulative chars from Step 1
    s2 = estimate_run_cost(
        profile_doc,
        duration_s=480,
        language="ur",
        ai_video_clips=2,
        cumulative_chars_used_previously=2100,
    )
    assert s2.rate_card_total_usd <= 12.00, "Step 2 rate-card spend is under $12.00 cap"
    # Cumulative characters: 2,100 + 6,720 = 8,820 < 30,000 allowance -> $0 marginal ElevenLabs cost
    voice_call = next(c for c in s2.calls if "voice" in c.capability)
    assert voice_call.marginal_cash_usd == 0.00
    assert voice_call.subscription_covered is True


def test_a_refused_reservation_stays_estimated(ledger: LedgerService, job_id: str) -> None:
    # Over the $3.00 per-video cap: refused, and the entry is not left RESERVED,
    # so a later resume cannot send it as if the cap had allowed it.
    e = _estimate(ledger, job_id, amount=301)
    with pytest.raises(PipelineFailure, match="per-job cap"):
        ledger.reserve(e.id)
    assert e.state == LedgerState.ESTIMATED.value
    assert not e.reserved_minor
