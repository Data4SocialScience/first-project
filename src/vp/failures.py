"""Typed failures and retry derivation (brief §5.2).

Workflows and adapters raise/return typed failures; retry behaviour derives
from the failure type plus adapter policy. Unknown paid-call outcomes are
never blindly retried — they enter reconciliation (brief §5.11).
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class FailureType(StrEnum):
    RETRYABLE = "RETRYABLE"
    RATE_LIMITED = "RATE_LIMITED"
    USER_INPUT = "USER_INPUT"
    POLICY_BLOCKED = "POLICY_BLOCKED"
    BUDGET_BLOCKED = "BUDGET_BLOCKED"
    NOT_SUPPORTED = "NOT_SUPPORTED"
    INTEGRITY_FAILED = "INTEGRITY_FAILED"
    FATAL = "FATAL"
    UNKNOWN_OUTCOME = "UNKNOWN_OUTCOME"


# In the detail of a failure: the request never left this computer, so nothing was charged.
NOT_SENT = "not_sent"


class PipelineFailure(Exception):
    """Typed, serializable failure crossing workflow/activity boundaries."""

    def __init__(
        self, failure_type: FailureType, message: str, detail: dict[str, Any] | None = None
    ):
        super().__init__(message)
        self.failure_type = failure_type
        self.message = message
        self.detail = detail or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "failure_type": str(self.failure_type),
            "message": self.message,
            "detail": self.detail,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> PipelineFailure:
        return cls(FailureType(data["failure_type"]), data["message"], data.get("detail"))


class RetryPolicy(BaseModel):
    """Derived retry behaviour. `max_attempts` counts total tries."""

    max_attempts: int = 1
    initial_backoff_s: float = 1.0
    backoff_coefficient: float = 2.0
    max_backoff_s: float = 60.0
    reconcile_before_retry: bool = False

    model_config = {"frozen": True}


_NO_RETRY: dict[FailureType, RetryPolicy] = {
    t: RetryPolicy(max_attempts=1)
    for t in (
        FailureType.USER_INPUT,
        FailureType.POLICY_BLOCKED,
        FailureType.BUDGET_BLOCKED,
        FailureType.NOT_SUPPORTED,
        FailureType.INTEGRITY_FAILED,
        FailureType.FATAL,
        FailureType.UNKNOWN_OUTCOME,
    )
}
_NO_RETRY[FailureType.UNKNOWN_OUTCOME] = RetryPolicy(max_attempts=1, reconcile_before_retry=True)


def default_retry_policy(failure_type: FailureType) -> RetryPolicy:
    """Defaults per failure type. Quality failures (INTEGRITY_FAILED) are not
    transport retries — bounded repair/fallback policy owns them (brief §5.12)."""
    if failure_type is FailureType.RETRYABLE:
        return RetryPolicy(max_attempts=3)
    if failure_type is FailureType.RATE_LIMITED:
        return RetryPolicy(max_attempts=4, initial_backoff_s=5.0, max_backoff_s=120.0)
    return _NO_RETRY[failure_type].model_copy()


class AdapterRetryOverrides(BaseModel):
    """Adapter-policy overrides; can only tighten, never exceed, the defaults."""

    max_attempts: int | None = Field(default=None, ge=1, le=10)

    model_config = {"frozen": True}


def effective_retry_policy(
    failure_type: FailureType, overrides: AdapterRetryOverrides | None = None
) -> RetryPolicy:
    policy = default_retry_policy(failure_type)
    if overrides and overrides.max_attempts is not None and policy.max_attempts > 1:
        policy = policy.model_copy(
            update={"max_attempts": min(policy.max_attempts, overrides.max_attempts)}
        )
    return policy
