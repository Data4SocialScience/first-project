"""Secret resolution and redaction for external providers (§4, NF05, Task 5).

Secrets come ONLY from environment variables read at call time:
- OLLAMA_API_KEY
- ELEVENLABS_API_KEY
- PIXABAY_API_KEY
- PEXELS_API_KEY
- COVERR_API_KEY
- OPENAI_API_KEY
- OPENROUTER_API_KEY
- GEMINI_API_KEY
- HF_TOKEN
- OPENVERSE_CLIENT_ID
- OPENVERSE_CLIENT_SECRET

Profiles and manifests name the variable, never the value.
No secret in any file, config, log line, trace, artifact, ledger row,
exception message, test snapshot, or command-line argument.
"""

from __future__ import annotations

import os
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from vp.failures import FailureType, PipelineFailure

ALLOWED_SECRET_ENV_VARS: frozenset[str] = frozenset(
    {
        "OLLAMA_API_KEY",
        "ELEVENLABS_API_KEY",
        "PIXABAY_API_KEY",
        "PEXELS_API_KEY",
        "COVERR_API_KEY",
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
        "GEMINI_API_KEY",
        "HF_TOKEN",
        "OPENVERSE_CLIENT_ID",
        "OPENVERSE_CLIENT_SECRET",
        "YOUTUBE_CLIENT_ID",
        "YOUTUBE_CLIENT_SECRET",
        "YOUTUBE_REFRESH_TOKEN",
    }
)

_SENSITIVE_PARAM_PATTERN = re.compile(
    r"(?i)^(key|api[-_]?key|token|secret|auth|authorization|access[-_]?token)$"
)
_SENSITIVE_HEADER_PATTERN = re.compile(
    r"(?i).*(authorization|api[-_]?key|token|secret|xi-api-key|x-goog-api-key).*"
)


def resolve_secret(env_var_name: str) -> str:
    """Read secret at call time from the specified environment variable.

    Fails closed if the variable is unset or empty, naming the variable
    but never displaying any value.
    """
    if not env_var_name:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "secret environment variable name cannot be empty",
        )
    val = os.environ.get(env_var_name)
    if not val or not val.strip():
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            f"required secret environment variable {env_var_name!r} is missing or empty",
            {"missing_secret_env": env_var_name},
        )
    return val.strip()


def redact_url(url: str) -> str:
    """Redact sensitive query parameters (e.g. ?key=..., &api_key=...) from a URL.

    Ensures URLs in logs, traces, exception messages, and metadata never leak secrets.
    """
    if not url:
        return ""
    try:
        parts = urlsplit(url)
        if not parts.query:
            return url
        params = parse_qsl(parts.query, keep_blank_values=True)
        redacted_params: list[tuple[str, str]] = []
        modified = False
        for k, v in params:
            if _SENSITIVE_PARAM_PATTERN.search(k):
                redacted_params.append((k, "<REDACTED>"))
                modified = True
            else:
                redacted_params.append((k, v))
        if not modified:
            return url
        new_query = urlencode(redacted_params)
        return urlunsplit((parts.scheme, parts.netloc, parts.path, new_query, parts.fragment))
    except Exception:
        return re.sub(
            r"((?:[?&])(?:key|api[-_]?key|token|secret)=)[^&]*",
            r"\1<REDACTED>",
            url,
            flags=re.IGNORECASE,
        )


def redact_headers(headers: dict[str, str] | None) -> dict[str, str]:
    """Redact sensitive headers (Authorization, xi-api-key, etc.)."""
    if not headers:
        return {}
    res: dict[str, str] = {}
    for k, v in headers.items():
        if _SENSITIVE_HEADER_PATTERN.search(k):
            res[k] = "<REDACTED>"
        else:
            res[k] = v
    return res


def redact_text(text: str, secrets: list[str] | set[str] | tuple[str, ...] | None = None) -> str:
    """Redact occurrences of known secret values from arbitrary text."""
    if not text:
        return ""
    res = text
    # Also strip any inline URL query string secrets in text
    res = re.sub(
        r"((?:[?&])(?:key|api[-_]?key|token|secret)=)[^&\s\"'\`)]*",
        r"\1<REDACTED>",
        res,
        flags=re.IGNORECASE,
    )
    if secrets:
        for sec in secrets:
            if sec and len(sec.strip()) >= 4:
                res = res.replace(sec, "<REDACTED>")
    return res
