"""Structured logs with correlation IDs and redaction; ops summary (§5.17).

Application-level enforcement only: log redaction catches credential-shaped
values the process itself writes; it cannot observe other processes' egress
(honest boundary per brief §4).
"""

from __future__ import annotations

import re
from collections.abc import MutableMapping
import contextlib
from pathlib import Path
import sys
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


_active_log_file: Path | None = None
_active_log_handle: Any = None


def active_log_file() -> Path | None:
    return _active_log_file


def _render_console_line(
    logger: Any, method_name: str, event_dict: MutableMapping[str, Any]
) -> str:
    level = str(event_dict.get("level", method_name)).lower()
    event = str(event_dict.get("event", ""))
    parts = [f"{level}: {event}"]
    for key, value in event_dict.items():
        if key in {"event", "level", "timestamp", "stack"}:
            continue
        text = " ".join(str(value).splitlines())
        parts.append(f"{key}={text}")
    return " ".join(parts)


class _LazyLogFile:
    """Opens the log file on the first line, so a command rejected before it
    logs anything leaves no work folder behind."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._handle: Any = None

    def write(self, text: str) -> int:
        if self._handle is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._handle = self.path.open("a", encoding="utf-8")
        return int(self._handle.write(text))

    def flush(self) -> None:
        if self._handle is not None:
            self._handle.flush()

    def close(self) -> None:
        if self._handle is not None:
            self._handle.close()
            self._handle = None


def configure_logging(
    *,
    level: str = "INFO",
    log_file: str | Path | None = None,
    console_warnings_only: bool = False,
) -> None:
    global _active_log_file, _active_log_handle
    install_redacting_filter()
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    if _active_log_handle is not None:
        with contextlib.suppress(OSError):
            _active_log_handle.close()
        _active_log_handle = None
    _active_log_file = None
    configured_level = getattr(logging, level.upper(), logging.INFO)
    if not isinstance(configured_level, int):
        configured_level = logging.getLevelName(configured_level)
    logger_factory: Any = None
    if log_file is not None:
        path = Path(log_file)
        handle = _LazyLogFile(path)
        _active_log_file = path
        _active_log_handle = handle
        logger_factory = structlog.PrintLoggerFactory(file=handle)
        min_level = logging.NOTSET
        renderer: Any = structlog.processors.JSONRenderer()
    elif console_warnings_only:
        logger_factory = structlog.PrintLoggerFactory(file=sys.stderr)
        min_level = max(logging.WARNING, configured_level)
        renderer = _render_console_line
    else:
        min_level = configured_level
        renderer = structlog.processors.JSONRenderer()
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redact_event_dict,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(min_level),
        logger_factory=logger_factory,
        cache_logger_on_first_use=False,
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
