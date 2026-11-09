"""Logging filter for redacting secrets and sensitive parameters (§NF05).

Pure standard-library implementation so that importing at package root
does not pull in heavyweight or non-deterministic libraries.
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any

_REDACT_KV = re.compile(r"(?i)(\b(?:key|api[_-]?key|token|secret|password)\b)(\s*[=:]\s*)(\S+)")
_REDACT_URL_QUERY = re.compile(r"(?i)([?&](?:key|api[_-]?key|token|secret)=)[^&\s\"'\`)]*")
_REDACT_PREFIX = re.compile(r"(sk-ant-|sk-|ghp_|xox[bpars]-|AKIA)[A-Za-z0-9_-]{8,}")
_REDACT_PATTERNS = [_REDACT_KV, _REDACT_URL_QUERY, _REDACT_PREFIX]

_SENSITIVE_DICT_KEY = re.compile(
    r"(?i)^(key|api[_-]?key|token|secret|password|authorization|xi-api-key)$"
)


def _redact(value: Any) -> Any:
    if isinstance(value, str):
        out = value
        out = _REDACT_URL_QUERY.sub(r"\1<REDACTED>", out)
        out = _REDACT_KV.sub(r"\1\2<REDACTED>", out)
        out = _REDACT_PREFIX.sub(r"<REDACTED>", out)
        try:
            from vp.providers.secrets import ALLOWED_SECRET_ENV_VARS

            for var in ALLOWED_SECRET_ENV_VARS:
                secret_val = os.environ.get(var)
                if secret_val and secret_val.strip() and len(secret_val.strip()) >= 4:
                    out = out.replace(secret_val.strip(), "<REDACTED>")
        except Exception:
            pass
        return out
    if isinstance(value, dict):
        res = {}
        for k, v in value.items():
            if isinstance(k, str) and _SENSITIVE_DICT_KEY.search(k):
                res[k] = "<REDACTED>"
            else:
                res[k] = _redact(v)
        return res
    if isinstance(value, (list, tuple)):
        return [_redact(v) for v in value]
    return value


class RedactingFilter(logging.Filter):
    """Logging filter that scrubs secret values and secret query parameters
    from every record's formatted message and arguments (§NF05)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            formatted = record.getMessage()
            record.msg = _redact(formatted)
            record.args = ()
        except Exception:
            if isinstance(record.msg, str):
                record.msg = _redact(record.msg)
            if record.args:
                if isinstance(record.args, tuple):
                    record.args = tuple(
                        _redact(str(a)) if not isinstance(a, (int, float, bool)) else a
                        for a in record.args
                    )
                elif isinstance(record.args, dict):
                    record.args = {
                        k: _redact(str(v)) if not isinstance(v, (int, float, bool)) else v
                        for k, v in record.args.items()
                    }
        return True


_REDACTING_FILTER = RedactingFilter()


def install_redacting_filter() -> RedactingFilter:
    """Install RedactingFilter across all stdlib loggers and handlers."""
    root = logging.getLogger()
    if _REDACTING_FILTER not in root.filters:
        root.addFilter(_REDACTING_FILTER)
    for h in root.handlers:
        if _REDACTING_FILTER not in h.filters:
            h.addFilter(_REDACTING_FILTER)

    for name in logging.root.manager.loggerDict:
        logger = logging.getLogger(name)
        if _REDACTING_FILTER not in logger.filters:
            logger.addFilter(_REDACTING_FILTER)
        for h in logger.handlers:
            if _REDACTING_FILTER not in h.filters:
                h.addFilter(_REDACTING_FILTER)

    orig_add_handler = logging.Logger.addHandler

    def _safe_add_handler(self: logging.Logger, hdlr: logging.Handler) -> None:
        if _REDACTING_FILTER not in hdlr.filters:
            hdlr.addFilter(_REDACTING_FILTER)
        orig_add_handler(self, hdlr)

    logging.Logger.addHandler = _safe_add_handler  # type: ignore[assignment]
    return _REDACTING_FILTER
