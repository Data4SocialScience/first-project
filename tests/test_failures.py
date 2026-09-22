"""Typed failures and retry derivation (brief §5.2)."""

from __future__ import annotations

import pytest

from vp.failures import (
    AdapterRetryOverrides,
    FailureType,
    PipelineFailure,
    default_retry_policy,
    effective_retry_policy,
)


def test_all_nine_typed_failures_exist() -> None:
    assert {t.value for t in FailureType} == {
        "RETRYABLE",
        "RATE_LIMITED",
        "USER_INPUT",
        "POLICY_BLOCKED",
        "BUDGET_BLOCKED",
        "NOT_SUPPORTED",
        "INTEGRITY_FAILED",
        "FATAL",
        "UNKNOWN_OUTCOME",
    }


@pytest.mark.parametrize(
    "ft,attempts",
    [
        (FailureType.RETRYABLE, 3),
        (FailureType.RATE_LIMITED, 4),
        (FailureType.USER_INPUT, 1),
        (FailureType.POLICY_BLOCKED, 1),
        (FailureType.BUDGET_BLOCKED, 1),
        (FailureType.NOT_SUPPORTED, 1),
        (FailureType.INTEGRITY_FAILED, 1),  # quality failure ≠ transport retry
        (FailureType.FATAL, 1),
        (FailureType.UNKNOWN_OUTCOME, 1),
    ],
)
def test_retry_derivation(ft: FailureType, attempts: int) -> None:
    assert default_retry_policy(ft).max_attempts == attempts


def test_unknown_outcome_requires_reconciliation() -> None:
    policy = default_retry_policy(FailureType.UNKNOWN_OUTCOME)
    assert policy.reconcile_before_retry is True


def test_overrides_only_tighten() -> None:
    tight = effective_retry_policy(FailureType.RETRYABLE, AdapterRetryOverrides(max_attempts=2))
    assert tight.max_attempts == 2
    no_retry_types = effective_retry_policy(
        FailureType.USER_INPUT, AdapterRetryOverrides(max_attempts=9)
    )
    assert no_retry_types.max_attempts == 1  # cannot loosen


def test_failure_serialization_round_trip() -> None:
    f = PipelineFailure(FailureType.BUDGET_BLOCKED, "cap hit", {"cap": 1})
    clone = PipelineFailure.from_dict(f.to_dict())
    assert clone.failure_type is FailureType.BUDGET_BLOCKED
    assert clone.detail == {"cap": 1}
