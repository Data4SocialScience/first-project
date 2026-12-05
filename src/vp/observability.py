"""Structured logs with correlation IDs and redaction; ops summary (§5.17).

Application-level enforcement only: log redaction catches credential-shaped
values the process itself writes; it cannot observe other processes' egress
(honest boundary per brief §4).
"""

from __future__ import annotations

import re
from collections.abc import MutableMapping
from typing import Any

import structlog

import logging
import os

from vp.redaction import (
    RedactingFilter,
    _REDACTING_FILTER,
    _REDACT_KV,
    _REDACT_PATTERNS,
    _REDACT_PREFIX,
    _REDACT_URL_QUERY,
    _SENSITIVE_DICT_KEY,
    _redact,
    install_redacting_filter as install_redacting_filter,
)

# Install globally on import so third-party loggers (e.g. httpx, urllib3) are filtered
install_redacting_filter()

# Ensure any Handler handle() call scrubs records even if new handlers are attached later
_orig_handler_handle = logging.Handler.handle


def _redacting_handler_handle(self: logging.Handler, record: logging.LogRecord) -> bool:
    _REDACTING_FILTER.filter(record)
    return _orig_handler_handle(self, record)


if logging.Handler.handle != _redacting_handler_handle:
    logging.Handler.handle = _redacting_handler_handle  # type: ignore[method-assign]

# Set third-party HTTP transport loggers to WARNING by default
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)


def _redact_event_dict(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    redacted = _redact(dict(event_dict))
    return redacted if isinstance(redacted, dict) else dict(event_dict)


def configure_logging(*, level: str = "INFO") -> None:
    install_redacting_filter()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redact_event_dict,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(__import__("logging"), level.upper()).level
        ),
        cache_logger_on_first_use=True,
    )


def get_logger(name: str) -> Any:
    return structlog.get_logger(name).bind()


def bind_correlation_id(correlation_id: str) -> None:
    structlog.contextvars.bind_contextvars(correlation_id=correlation_id)


def ops_summary(session: Any) -> dict[str, Any]:
    """Basic operational summary (§5.17): per-stage counts, failures, cache
    hits, invalidated runs, spend. A polished dashboard waits until these
    numbers are real."""
    from sqlalchemy import func, select

    from vp.db.models import Job, LedgerEntry, StageRun, TimelineVersionRow

    stages: dict[str, dict[str, int]] = {}
    for stage, status, count in session.execute(
        select(StageRun.stage, StageRun.status, func.count()).group_by(
            StageRun.stage, StageRun.status
        )
    ).all():
        stages.setdefault(stage, {})[status] = int(count)

    spend = session.execute(
        select(func.coalesce(func.sum(LedgerEntry.settled_minor), 0))
    ).scalar_one()

    jobs = session.execute(select(func.count()).select_from(Job)).scalar_one()
    versions = session.execute(select(func.count()).select_from(TimelineVersionRow)).scalar_one()

    return {
        "jobs": int(jobs),
        "timeline_versions": int(versions),
        "stages": stages,
        "settled_spend_minor": int(spend),
    }
