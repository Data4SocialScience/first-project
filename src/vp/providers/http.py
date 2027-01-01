"""Provider network boundary (brief §4).

Central provider HTTP client: host allowlisting, redirect validation,
timeouts, request/response size limits, and log redaction. Labelled
honestly as APPLICATION-LEVEL enforcement — it governs what this process
does; it cannot observe or prevent arbitrary subprocess or OS egress.

Network policy (§4.1/§4.2):
- default `deny`: no outbound provider call is possible;
- `allow_listed`: only hosts declared in the adapter manifest may be called,
  except a cited-page read, which may GET a public https page the search tool
  already returned;
- a live run additionally requires a run-approval record
  (`artifacts/run_approvals/<run_id>.json`) naming provider, budget and
  purpose — created by the owner, never by the pipeline.
"""

from __future__ import annotations

import base64
import contextlib
import hashlib
import ipaddress
import json
import logging
import math
import socket
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

# Explicitly ensure httpx and httpcore loggers are set to WARNING (§NF05)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

from vp.observability import install_redacting_filter

install_redacting_filter()

from vp.failures import FailureType, PipelineFailure
from vp.failures import NOT_SENT  # noqa: E402
from vp.ids import new_id
from vp.ledger import added_up, booking  # noqa: E402
from vp.ledger.estimate import (  # noqa: E402
    OPENAI_WEB_SEARCH_CALL_MINOR,
    UnknownPrice,
    elevenlabs_minor,
    gemini_settled_minor,
    openai_token_minor,
)
from vp.providers.secrets import (
    _SENSITIVE_HEADER_PATTERN as _REDACT_KEYS,
    redact_headers,
    redact_text,
    redact_url,
)

MAX_REQUEST_BYTES = 8 * 1024 * 1024
MAX_RESPONSE_BYTES = 64 * 1024 * 1024

_STORED_CALL_RESULTS: dict[tuple[str, str], ProviderCall] = {}
_SUBMITTED_CALLS: set[tuple[str, str]] = set()

# Evidence prefix written only by `vp ledger settle --pay-again`: the operator
# accepts paying once more for a call that was charged but whose answer was lost.
PAY_AGAIN_MARK = "OPERATOR PAY-AGAIN"


def attempt_stem(base_idem: str) -> str:
    """Prefix for retry and attempt keys, unique per call and short enough to store.

    Keys are stored in 80 characters. A long call key (for example `openverse:`
    plus a full hash) is shortened to 48 characters plus a hash of the whole key,
    so two different calls never share a stem and a retry is always found again.
    """
    if len(base_idem) <= 65:
        return base_idem
    return f"{base_idem[:48]}~{hashlib.sha256(base_idem.encode('utf-8')).hexdigest()[:16]}"


def configured_daily_cap_minor() -> int:
    """The daily cap from config/targets.yaml (the lower of the two formats)."""
    from vp.profiles.targets import load_targets_document, resolve_targets

    doc = load_targets_document(Path(__file__).resolve().parents[3] / "config" / "targets.yaml")
    return min(
        resolve_targets(doc, fmt=fmt).daily_spend_cap_minor for fmt in ("long_form", "shorts")
    )


def _settle_hint(job_id: str | None) -> str:
    job_id = job_id or "<job>"
    return (
        f"Check the provider's dashboard, then run `vp ledger unknown {job_id}` and "
        f"`vp ledger settle {job_id} <entry> --charged-cents N | --not-charged "
        "--by <name> --evidence <what you saw>`."
    )


_BLOCKED_HOST_SUFFIXES = (".local", ".localhost", ".internal", ".localdomain")


def _ip_literal(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    try:
        return ipaddress.ip_address(host.strip("[]"))
    except ValueError:
        return None


def assert_cited_page_url(url: str, *, resolve: bool) -> None:
    """A cited page is one public https URL. Private, loopback, and link-local targets are refused."""
    parsed = httpx.URL(url)
    if (
        parsed.username
        or parsed.password
        or parsed.scheme != "https"
        or parsed.port not in (None, 443)
    ):
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "a cited page must be https on port 443 with no credentials",
            {"url": redact_url(url)},
        )
    host = (parsed.host or "").lower().rstrip(".")
    if (
        not host
        or host in {"localhost", "localhost.localdomain"}
        or host.endswith(_BLOCKED_HOST_SUFFIXES)
    ):
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "cited page host is not a public site",
            {"host": host},
        )
    literal = _ip_literal(host)
    if literal is not None:
        if not literal.is_global:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "cited page address is not public",
                {"host": host},
            )
        return
    if not resolve:
        return
    try:
        infos = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "cited page host could not be resolved",
            {"host": host},
        ) from exc
    if not infos:
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            "cited page host could not be resolved",
            {"host": host},
        )
    for info in infos:
        address = str(info[4][0])
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "cited page host resolved to an unreadable address",
                {"host": host},
            ) from exc
        if not ip.is_global:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "cited page host resolved to a non-public address",
                {"host": host},
            )


def network_policy() -> str:
    import os

    return os.environ.get("VP_NETWORK_POLICY", "deny").lower()


def allow_owner_media_egress(ctx: Any | None = None) -> bool:
    """Check whether owner media (face/voice) egress is permitted by policy (§4.1, §5.4)."""
    import os

    val = os.environ.get("VP_ALLOW_OWNER_MEDIA_EGRESS", "").strip().lower()
    if val in ("1", "true", "yes"):
        return True
    if val in ("0", "false", "no"):
        return False
    if ctx is not None:
        if getattr(ctx, "allow_owner_media_egress", None) is not None:
            return bool(ctx.allow_owner_media_egress)
        extra = getattr(ctx, "extra", {}) or {}
        if extra.get("allow_owner_media_egress") is not None:
            return bool(extra.get("allow_owner_media_egress"))
    return False


def run_approval(run_id: str, *, for_run: str | None = None) -> dict[str, Any] | None:
    """A run approval must exist on disk outside artifacts/, written by the owner (§4.2, Review Addition 3)."""
    import os

    env_dir = os.environ.get("VP_RUN_APPROVALS_DIR")
    base_dir = Path(env_dir) if env_dir else Path("run_approvals")

    # Security: approvals must never be stored inside artifacts/ (§4.2, F03)
    if "artifacts" in base_dir.parts:
        return None
    with contextlib.suppress(Exception):
        if "artifacts" in base_dir.resolve().parts:
            return None

    path = base_dir / f"{run_id}.json"
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(data, dict):
        return None
    required = {"provider", "max_budget_minor", "currency", "purpose", "approved_by"}
    if not required <= set(data):
        return None
    budget = data.get("max_budget_minor")
    if not isinstance(budget, int) or budget <= 0:
        return None

    # Check finished state (finished run cannot be reused or replayed)
    if data.get("finished", False):
        return None

    # Check expiration (Review Addition 3)
    expires_at_raw = data.get("expires_at")
    if expires_at_raw:
        try:
            from datetime import datetime

            expires_at = datetime.fromisoformat(str(expires_at_raw))
            if expires_at.tzinfo is None:
                expires_at = expires_at.replace(tzinfo=UTC)
            now = datetime.now(UTC)
            if now > expires_at:
                return None  # expired
        except Exception:
            return None  # unparseable expiration format fails closed

    # Check consumed state:
    # An approval is single-use per run: once consumed by run X, it authorises all calls within run X,
    # but cannot be reused by any other run Y.
    if data.get("consumed", False):
        target_run = for_run or run_id
        consumed_by = data.get("consumed_by_run")
        if not consumed_by or consumed_by != target_run:
            return None

    return dict(data)


def consume_run_approval(run_id: str, *, by_run_id: str | None = None) -> None:
    """Mark a run approval record as consumed (§4.2, Review Addition 3, NF01)."""
    import os
    from datetime import datetime

    env_dir = os.environ.get("VP_RUN_APPROVALS_DIR")
    base_dir = Path(env_dir) if env_dir else Path("run_approvals")
    path = base_dir / f"{run_id}.json"
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data["consumed"] = True
            data["consumed_at"] = datetime.now(UTC).isoformat()
            if by_run_id:
                data["consumed_by_run"] = by_run_id
            else:
                # Direct retirement without run binding (e.g. administrative consumption)
                data["finished"] = True
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def finish_run_approval(run_id: str) -> None:
    """Mark a run approval record as finished so it cannot be replayed (§4.2, NF01)."""
    import os
    from datetime import datetime

    env_dir = os.environ.get("VP_RUN_APPROVALS_DIR")
    base_dir = Path(env_dir) if env_dir else Path("run_approvals")
    path = base_dir / f"{run_id}.json"
    if not path.exists():
        return
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data["finished"] = True
            data["finished_at"] = datetime.now(UTC).isoformat()
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


@dataclass(frozen=True)
class ProviderCall:
    url: str
    status: int
    provider_request_id: str | None
    body: bytes
    elapsed_s: float
    redacted_request_headers: dict[str, str]
    headers: dict[str, str] = field(default_factory=dict)

    def json(self) -> dict[str, Any]:
        import json as _json

        data = _json.loads(self.body.decode("utf-8"))
        return dict(data) if isinstance(data, dict) else {}


def _stored_call_path(ledger: Any, tenant_id: str, idempotency_key: str) -> Path | None:
    """A settled response lives beside the job database so a new process can reuse it."""
    try:
        bind = ledger.session.get_bind()
        url = getattr(bind, "url", None)
        database = getattr(url, "database", None) if url is not None else None
        if not database or database == ":memory:":
            return None
        folder = Path(database).parent / "provider_calls"
        folder.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(f"{tenant_id}\n{idempotency_key}".encode()).hexdigest()
        return folder / f"{digest}.json"
    except Exception:
        return None


def load_stored_call(ledger: Any, tenant_id: str, idempotency_key: str) -> ProviderCall | None:
    """Return a settled response from this process, or from the job database's folder."""
    found = _STORED_CALL_RESULTS.get((tenant_id, idempotency_key))
    if found is not None:
        return found
    path = _stored_call_path(ledger, tenant_id, idempotency_key)
    if path is None or not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        call = ProviderCall(
            url=str(raw.get("url") or ""),
            status=int(raw["status"]),
            provider_request_id=raw.get("provider_request_id") or None,
            body=base64.b64decode(raw["body_b64"]),
            elapsed_s=float(raw.get("elapsed_s") or 0),
            redacted_request_headers={},
            headers={str(key): str(value) for key, value in (raw.get("headers") or {}).items()},
        )
    except (OSError, json.JSONDecodeError, KeyError, ValueError, TypeError):
        return None
    _STORED_CALL_RESULTS[(tenant_id, idempotency_key)] = call
    return call


def save_stored_call(ledger: Any, tenant_id: str, idempotency_key: str, call: ProviderCall) -> None:
    """Keep a settled response for a later resume. A write failure still returns the call."""
    path = _stored_call_path(ledger, tenant_id, idempotency_key)
    if path is None:
        return
    payload = {
        "url": call.url,
        "status": call.status,
        "provider_request_id": call.provider_request_id,
        "elapsed_s": call.elapsed_s,
        "headers": redact_headers(call.headers),
        "body_b64": base64.b64encode(call.body).decode("ascii"),
    }
    with contextlib.suppress(OSError):
        path.write_text(json.dumps(payload), encoding="utf-8")


def allow_loopback_mock() -> bool:
    import os

    return os.environ.get("VP_ALLOW_LOOPBACK_MOCK", "").strip().lower() in ("1", "true")


def paid_expiry_error(approval: dict[str, Any] | None) -> str:
    """A credit-bearing call needs a still-valid expires_at on the spend file."""
    if not isinstance(approval, dict):
        return "paid call refused: the spend file is missing"
    raw = approval.get("expires_at")
    if not raw:
        return "paid call refused: the spend file has no expires_at"
    try:
        expires = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return "paid call refused: the spend file expires_at is not a timestamp"
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=UTC)
    if datetime.now(UTC) > expires:
        return "paid call refused: the spend file has expired"
    return ""


def web_search_calls(payload: dict[str, Any] | None, request_body: bytes | None) -> int:
    """Search-tool calls that are billed on top of tokens."""
    found = 0
    if isinstance(payload, dict):
        for item in payload.get("output") or []:
            if isinstance(item, dict) and item.get("type") == "web_search_call":
                found += 1
    if found:
        return found
    if request_body and b"web_search" in request_body:
        return 1
    return 0


def _gemini_model_name(url: str, payload: dict[str, Any] | None) -> str:
    if isinstance(payload, dict) and payload.get("model"):
        return str(payload["model"])
    marker = "/models/"
    if marker in url:
        return url.split(marker, 1)[1].split(":", 1)[0].split("?", 1)[0]
    return ""


def _character_credit(chars: int, source: str) -> tuple[int, str]:
    """Cents for characters the provider says it billed.

    The price comes from the rate card (`vp.ledger.estimate`), not from a copy
    here. The copy this replaced also rounded to the nearest cent, so a minute of
    Urdu — about 950 characters, worth 28.5 cents — was booked at 28. A booked
    price must never be below what is really paid.
    """
    return (
        elevenlabs_minor(chars),
        f"elevenlabs characters billed: characters={chars} credits={chars} ({source})",
    )


def extract_actual_usage_cost(
    resp: httpx.Response,
    request_body: bytes | None,
    ledger_entry: Any,
) -> tuple[int, str]:
    """Extract actual usage and cost from provider response body/headers (Review Addition 2)."""
    url_str = str(resp.url).lower()
    provider_id_str = str(getattr(ledger_entry, "provider_id", "")).lower() if ledger_entry else ""
    if provider_id_str == "cited_page":
        return 0, "cited page read; no provider charge"

    # 1. Direct explicit cost headers (for testing or billing gateways)
    for h in ("x-cost-minor", "x-usage-minor", "x-billing-minor"):
        val = resp.headers.get(h)
        if val is not None:
            with contextlib.suppress(ValueError):
                return int(val), f"cost from header {h}={val}"

    # Try parsing response JSON if applicable
    json_data: dict[str, Any] | None = None
    if resp.headers.get("content-type", "").startswith("application/json") or (
        resp.content and resp.content[:1] in (b"{", b"[")
    ):
        with contextlib.suppress(Exception):
            parsed = json.loads(resp.content.decode("utf-8"))
            if isinstance(parsed, dict):
                json_data = parsed

    # 2. Ollama Cloud free included usage (§5, NEXT_DEV_TASK_5.md)
    if "ollama.com" in url_str or "ollama" in provider_id_str:
        return 0, "included usage (from ollama cloud free tier)"

    # 3. Pixabay free API usage (NEXT_DEV_TASK_5.md)
    if "pixabay.com" in url_str or "pixabay" in provider_id_str:
        return 0, "included usage (from pixabay api free tier)"

    # Gemini bills tokens, and Google Search queries after the free monthly allowance.
    if "generativelanguage.googleapis.com" in url_str:
        usage = json_data.get("usageMetadata") if isinstance(json_data, dict) else None
        prompt_tokens = 0
        completion_tokens = 0
        if isinstance(usage, dict):
            prompt_tokens = int(usage.get("promptTokenCount") or 0)
            completion_tokens = int(usage.get("candidatesTokenCount") or 0) + int(
                usage.get("thoughtsTokenCount") or 0
            )
        model = _gemini_model_name(url_str, json_data)
        searches = 1 if request_body and b"google_search" in request_body else 0
        held = int(
            getattr(ledger_entry, "reserved_minor", 0)
            or getattr(ledger_entry, "estimated_minor", 0)
            or 0
        )
        if prompt_tokens + completion_tokens == 0:
            return (
                max(held, 1),
                "credits kept at reserve: Gemini response had no usageMetadata "
                f"model={model or 'unset'} search_calls={searches}",
            )
        try:
            actual_minor = gemini_settled_minor(model, prompt_tokens, completion_tokens, searches)
        except UnknownPrice:
            return (
                max(held, 1),
                f"credits kept at reserve: no price entry for Gemini model {model or 'unset'}",
            )
        return (
            actual_minor,
            "credits: "
            f"prompt_tokens={prompt_tokens} completion_tokens={completion_tokens} "
            f"search_calls={searches} model={model} (from response body usageMetadata)",
        )

    # 4. YouTube Data API zero cost in ledger (NEXT_DEV_TASK_9.md §3)
    if "googleapis.com" in url_str or "youtube" in provider_id_str:
        return 0, "included usage (from youtube data api quota)"

    # 4. OpenAI-compatible usage reporting (§5.11, Requirement 6)
    if json_data and "usage" in json_data and isinstance(json_data["usage"], dict):
        usage = json_data["usage"]
        prompt_tokens = int(usage.get("prompt_tokens") or usage.get("input_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or usage.get("output_tokens") or 0)
        model = str(json_data.get("model") or "")
        if not model and request_body:
            with contextlib.suppress(Exception):
                req_json = json.loads(request_body.decode("utf-8"))
                if isinstance(req_json, dict):
                    model = str(req_json.get("model") or "")
        searches = web_search_calls(json_data, request_body)
        held = int(
            getattr(ledger_entry, "reserved_minor", 0)
            or getattr(ledger_entry, "estimated_minor", 0)
            or 0
        )
        try:
            actual_minor = openai_token_minor(model or "gpt-4o", prompt_tokens, completion_tokens)
        except UnknownPrice:
            return (
                max(held, 1),
                "credits kept at reserve: "
                f"no price entry for OpenAI model {model or 'unset'} "
                f"prompt_tokens={prompt_tokens} completion_tokens={completion_tokens} "
                f"search_calls={searches}",
            )
        actual_minor += searches * OPENAI_WEB_SEARCH_CALL_MINOR
        if prompt_tokens + completion_tokens + searches > 0:
            actual_minor = max(actual_minor, 1)
        return (
            actual_minor,
            "openai token usage: "
            f"prompt_tokens={prompt_tokens}, completion_tokens={completion_tokens}, "
            f"credits: prompt_tokens={prompt_tokens} completion_tokens={completion_tokens} "
            f"search_calls={searches} model={model or 'gpt-4o'} "
            "(from response body 'usage')",
        )

    # 5. ElevenLabs usage reporting (Requirement 6: characters billed)
    for h in ("character-cost", "x-character-cost", "xi-character-cost"):
        char_cost_header = resp.headers.get(h)
        if char_cost_header is not None:
            with contextlib.suppress(ValueError):
                chars = int(char_cost_header)
                return _character_credit(chars, f"from header '{h}'")

    if json_data:
        if "character_cost" in json_data:
            with contextlib.suppress(ValueError, TypeError):
                chars = int(json_data["character_cost"])
                return _character_credit(chars, "from response body 'character_cost'")
        alignment = json_data.get("alignment")
        if (
            isinstance(alignment, dict)
            and "characters" in alignment
            and isinstance(alignment["characters"], list)
        ):
            chars = len(alignment["characters"])
            return _character_credit(chars, "from response body alignment.characters")

    if ("/text-to-speech/" in url_str or "/tts" in url_str) and request_body:
        with contextlib.suppress(Exception):
            req_json = json.loads(request_body.decode("utf-8"))
            if isinstance(req_json, dict) and "text" in req_json:
                chars = len(req_json["text"])
                return _character_credit(chars, "from request payload text")

    # 4. GPU seconds / predict_time (Modal, Replicate, RunPod)
    if json_data:
        gpu_seconds = None
        if "gpu_seconds" in json_data:
            with contextlib.suppress(ValueError, TypeError):
                gpu_seconds = float(json_data["gpu_seconds"])
        elif (
            "metrics" in json_data
            and isinstance(json_data["metrics"], dict)
            and "predict_time" in json_data["metrics"]
        ):
            with contextlib.suppress(ValueError, TypeError):
                gpu_seconds = float(json_data["metrics"]["predict_time"])
        if gpu_seconds is not None:
            # Cents a GPU second. This price belongs in the rate card beside the
            # others (`src/vp/ledger/estimate.py`); it is still here because that
            # file is not this role's turn today. Rounded up, never down: it had
            # the same fault as the characters above, so 80 seconds of GPU (4.44
            # cents) was booked at 4.
            cents_a_gpu_second = 0.0555
            actual_minor = max(1, math.ceil(gpu_seconds * cents_a_gpu_second - 1e-9))
            return actual_minor, f"gpu compute: gpu_seconds={gpu_seconds}"

    # 5. Fallback to estimate if provider does not report usage
    provider_req_id = resp.headers.get("x-request-id") or ""
    return (
        ledger_entry.reserved_minor,
        "fallback_to_estimate (no usage reported): "
        f"status={resp.status_code}, req_id={provider_req_id} credits kept at reserve",
    )


class ProviderHTTPClient:
    """The only sanctioned path from an adapter to the outside world."""

    def __init__(
        self,
        *,
        allowed_hosts: tuple[str, ...],
        redirect_policy: str = "same_host",
        run_id: str | None = None,
        approval_id: str | None = None,
        timeout_s: float = 60.0,
        transport: httpx.BaseTransport | None = None,
        ledger: Any | None = None,
        tenant_id: str = "tenant_default",
        job_id: str | None = None,
    ) -> None:
        self.allowed_hosts = tuple(h.lower() for h in allowed_hosts)
        self.redirect_policy = redirect_policy
        self.run_id = run_id
        self.approval_id = approval_id or run_id
        self._timeout = timeout_s
        self._transport = transport
        self._page_read = False
        self._ledger = ledger
        self.tenant_id = tenant_id
        self.job_id = job_id or run_id

    def _get_ledger(self) -> Any:
        if self._ledger is not None:
            return self._ledger
        try:
            from vp.ledger.service import LedgerService

            job_key = self.run_id or self.job_id
            if job_key:
                job_ledger = LedgerService.for_job(job_key)
                if job_ledger is not None:
                    self._ledger = job_ledger
                    return job_ledger

            active = LedgerService.get_active()
            if active is not None:
                self._ledger = active
                return active
        except Exception:
            pass
        return None

    def get_cumulative_spend(self) -> int:
        ledger = self._get_ledger()
        if ledger and self.run_id:
            job_key = self.job_id or self.run_id
            return int(ledger.committed_for_job(self.tenant_id, job_key))
        return 0

    def _assert_permitted(self, url: str) -> None:
        policy = network_policy()
        if policy == "deny":
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "network policy is 'deny': provider calls are disabled by default (§4)",
                {"url_host": httpx.URL(url).host},
            )
        if policy != "allow_listed":
            raise PipelineFailure(FailureType.POLICY_BLOCKED, f"unknown network policy {policy!r}")
        if self._page_read:
            assert_cited_page_url(url, resolve=self._transport is None)
        else:
            host = (httpx.URL(url).host or "").lower()
            if host in ("127.0.0.1", "localhost"):
                if not allow_loopback_mock():
                    raise PipelineFailure(
                        FailureType.POLICY_BLOCKED,
                        "loopback addresses (127.0.0.1, localhost) are prohibited to prevent SSRF against local services (§4.6)",
                        {"host": host},
                    )
            elif host not in self.allowed_hosts:
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    f"host {host!r} is not on the adapter allowlist",
                    {"allowed": list(self.allowed_hosts)},
                )
            if httpx.URL(url).scheme != "https" and self._transport is None:
                if host in ("127.0.0.1", "localhost") and allow_loopback_mock():
                    pass  # test-only loopback mock server may use http
                else:
                    raise PipelineFailure(
                        FailureType.POLICY_BLOCKED, "provider calls must use https"
                    )

        # Refuse to send when run_id is missing (§4.2, F02)
        if not self.run_id:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "run_id is required for provider calls (§4.2)",
            )

        # Enforce kill switch immediately before sending (§5.11, F02)
        ledger = self._get_ledger()
        if ledger and ledger.kill_switch_enabled():
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "kill switch active: new paid submissions are blocked "
                "(or the shared spend record is unavailable; see `vp spend status`)",
                {"run_id": self.run_id},
            )

        # Enforce valid run approval record (§4.2, NF01)
        target_approval_id = getattr(self, "approval_id", None) or self.run_id
        import os

        env_dir = os.environ.get("VP_RUN_APPROVALS_DIR")
        base_dir = Path(env_dir) if env_dir else Path("run_approvals")

        # Security: approvals must never be stored inside artifacts/ (§4.2, F03)
        if "artifacts" in base_dir.parts:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                "approval directory cannot be inside artifacts/ (§4.2, F03)",
            )
        with contextlib.suppress(Exception):
            if "artifacts" in base_dir.resolve().parts:
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    "approval directory cannot be inside artifacts/ (§4.2, F03)",
                )

        p = base_dir / f"{target_approval_id}.json"
        try:
            appr_obj = run_approval(target_approval_id, for_run=self.run_id)
        except TypeError:
            appr_obj = run_approval(target_approval_id)
        if not p.exists():
            if appr_obj is not None:
                self._bound_approval = appr_obj
                budget = appr_obj.get("max_budget_minor")
                if not isinstance(budget, int) or budget <= 0:
                    raise PipelineFailure(
                        FailureType.POLICY_BLOCKED,
                        f"run approval for run {self.run_id!r} has invalid budget: {budget!r}",
                    )
                return
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"no run approval record for run {self.run_id!r} (§4.2)",
            )
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"unparseable run approval record for run {self.run_id!r} (§4.2): {e}",
            )
        if not isinstance(d, dict):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"invalid run approval format for run {self.run_id!r} (§4.2)",
            )

        # 1. Expiration check
        exp = d.get("expires_at")
        if exp:
            from datetime import datetime

            exp_dt = datetime.fromisoformat(str(exp))
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=UTC)
            if datetime.now(UTC) > exp_dt:
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    f"run approval for run {self.run_id!r} has expired (§4.2, NF01)",
                )

        # 2. Finished check (replay protection)
        if d.get("finished", False):
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"run approval for run {self.run_id!r} has already finished and cannot be replayed (§4.2, NF01)",
            )

        # Check DB job state if job exists and is finished
        try:
            from vp.db.models import Job

            ledger = self._get_ledger()
            if ledger and hasattr(ledger, "session"):
                job_row = ledger.session.get(Job, self.run_id)
                if job_row and job_row.state in (
                    "completed",
                    "delivered_dry_run",
                    "qc_rejected",
                    "failed",
                    "cancelled",
                ):
                    raise PipelineFailure(
                        FailureType.POLICY_BLOCKED,
                        f"run approval for run {self.run_id!r} belongs to a finished job (state {job_row.state!r}) and cannot be replayed (§4.2, NF01)",
                    )
        except PipelineFailure:
            raise
        except Exception:
            pass

        # 3. Consumption / Run-binding check
        if d.get("consumed", False):
            consumed_by = d.get("consumed_by_run")
            if not consumed_by or consumed_by != self.run_id:
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    f"run approval {target_approval_id!r} has already been consumed by run {consumed_by!r} and cannot be used by run {self.run_id!r} (§4.2, NF01)",
                )
        else:
            # First use by this run: consume it now for this run
            consume_run_approval(target_approval_id, by_run_id=self.run_id)
            d["consumed"] = True
            d["consumed_by_run"] = self.run_id

        self._bound_approval = d

        budget = d.get("max_budget_minor")
        if not isinstance(budget, int) or budget <= 0:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"run approval for run {self.run_id!r} has invalid budget: {budget!r}",
            )

    def _record_spend(self, amount_minor: int) -> None:
        target_approval_id = getattr(self, "approval_id", None) or self.run_id
        if not target_approval_id:
            return
        import os

        env_dir = os.environ.get("VP_RUN_APPROVALS_DIR")
        base_dir = Path(env_dir) if env_dir else Path("run_approvals")
        p = base_dir / f"{target_approval_id}.json"
        if p.exists():
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
                data["spent_minor"] = data.get("spent_minor", 0) + amount_minor
                p.write_text(json.dumps(data, indent=2), encoding="utf-8")
                if hasattr(self, "_bound_approval") and isinstance(self._bound_approval, dict):
                    self._bound_approval["spent_minor"] = data["spent_minor"]
            except Exception:
                pass

    @booking.one_at_a_time
    def read_public_page(self, url: str, *, idempotency_key: str) -> ProviderCall:
        """GET one public https page. The adapter allowlist does not apply to this call."""
        previous_read = self._page_read
        previous_timeout = self._timeout
        self._page_read = True
        self._timeout = min(self._timeout, 20.0)
        try:
            return self.request(
                "GET",
                url,
                headers={
                    "Accept": "text/html,application/xhtml+xml,text/plain;q=0.8,*/*;q=0.5",
                    "Accept-Language": "en",
                    "User-Agent": (
                        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                        "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                    ),
                },
                idempotency_key=idempotency_key,
                estimated_minor=0,
                provider_id="cited_page",
            )
        finally:
            self._page_read = previous_read
            self._timeout = previous_timeout

    @booking.one_at_a_time
    def request(
        self,
        method: str,
        url: str,
        *,
        body: bytes | None = None,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        idempotency_key: str | None = None,
        estimated_minor: int = 1,
        provider_id: str | None = None,
        store_response: bool = True,
    ) -> ProviderCall:
        """`store_response=False` keeps the response body off disk (e.g. a
        response that carries an access token); it is never saved under
        provider_calls/ for resume."""
        self._assert_permitted(url)
        if body is None and json_body is not None:
            body = json.dumps(json_body).encode("utf-8")
        if (
            body is not None
            and len(body) > MAX_REQUEST_BYTES
            and not (
                "upload/youtube" in url or "uploadType=resumable" in url or "upload_id=" in url
            )
        ):
            raise PipelineFailure(FailureType.POLICY_BLOCKED, "request body exceeds size limit")

        # Reserve before sending in ledger and enforce approval budget amount (§4.2, §5.11, F02, Task 11 Item 2)
        base_idem = idempotency_key or f"{self.run_id}:{new_id('call')}"
        effective_idem = base_idem

        ledger = self._get_ledger()
        ledger_entry = None
        shared_key: str | None = None
        target_approval_id = getattr(self, "approval_id", None) or self.run_id
        approval = getattr(self, "_bound_approval", None)
        approval_key = target_approval_id if isinstance(target_approval_id, str) else None
        if not approval and approval_key is not None:
            try:
                approval = run_approval(approval_key, for_run=self.run_id)
            except TypeError:
                approval = run_approval(approval_key)
        max_budget_minor = approval.get("max_budget_minor", 0) if approval else 0
        job_id = self.job_id or self.run_id
        if estimated_minor > 0:
            expiry_error = paid_expiry_error(approval if isinstance(approval, dict) else None)
            if expiry_error:
                raise PipelineFailure(FailureType.POLICY_BLOCKED, expiry_error)

        if ledger and self.run_id:
            from vp.db.models import LedgerEntry
            from sqlalchemy import select

            # Check for existing ledger entries for this idempotency key
            existing_entries = (
                ledger.session.execute(
                    select(LedgerEntry)
                    .where(
                        LedgerEntry.tenant_id == self.tenant_id,
                        (LedgerEntry.idempotency_key == base_idem)
                        | (LedgerEntry.idempotency_key.like(f"{base_idem}:%"))
                        | (LedgerEntry.idempotency_key.like(f"{attempt_stem(base_idem)}:%"))
                        # Attempts recorded before attempt_stem cut the key at 65.
                        | (LedgerEntry.idempotency_key.like(f"{base_idem[:65]}:%")),
                    )
                    .order_by(LedgerEntry.created_at.desc(), LedgerEntry.id.desc())
                )
                .scalars()
                .all()
            )
            latest_entry = existing_entries[0] if existing_entries else None
            stem = attempt_stem(base_idem)
            is_paid = estimated_minor > 0 or (
                latest_entry is not None
                and (latest_entry.estimated_minor > 0 or latest_entry.settled_minor > 0)
            )

            if latest_entry is not None:
                if is_paid:
                    state = latest_entry.state.upper()
                    if state == "SETTLED":
                        # previous attempt SETTLED: do not send. Reuse stored result if one exists; otherwise fail with typed error
                        stored = load_stored_call(ledger, self.tenant_id, base_idem)
                        if stored is not None and stored.status < 400:
                            return stored
                        if stored is not None:
                            # A refusal stored before refusals were marked FAILED:
                            # it was never billed, so send a fresh attempt.
                            effective_idem = f"{stem}:retry_{len(existing_entries)}"
                        elif str(latest_entry.evidence or "").startswith(PAY_AGAIN_MARK):
                            # The operator recorded the charge and chose to pay once more.
                            effective_idem = f"{stem}:retry_{len(existing_entries)}"
                        else:
                            raise PipelineFailure(
                                FailureType.FATAL,
                                f"Idempotency key {base_idem!r} has already SETTLED in ledger entry {latest_entry.id!r}, but no stored result is available to reuse. "
                                f"It is not sent again. To pay for one new attempt, run `vp ledger settle {job_id} {latest_entry.id} --pay-again --by <name> --evidence <why>`.",
                                {
                                    "idempotency_key": base_idem,
                                    "ledger_entry_id": latest_entry.id,
                                    "state": state,
                                },
                            )
                    elif state in ("RECONCILING", "UNKNOWN"):
                        # previous attempt RECONCILING or UNKNOWN: do not send. Fail with UNKNOWN_OUTCOME until reconciled
                        raise PipelineFailure(
                            FailureType.UNKNOWN_OUTCOME,
                            f"Previous attempt for idempotency key {base_idem!r} is in state {state}; refusing to resend until outcome is reconciled. "
                            + _settle_hint(job_id),
                            {
                                "idempotency_key": base_idem,
                                "ledger_entry_id": latest_entry.id,
                                "state": state,
                            },
                        )
                    elif state == "SUBMITTED":
                        # previous attempt SUBMITTED: it was sent and its answer was never
                        # recorded, in this process or an earlier one that stopped. The
                        # provider may have charged for it, so it is never sent again
                        # automatically. One sent by an earlier process is marked
                        # RECONCILING so the operator sees it in `vp ledger unknown`.
                        if (self.tenant_id, base_idem) not in _SUBMITTED_CALLS:
                            ledger.mark_unknown(
                                latest_entry.id,
                                "SUBMITTED by an earlier process that never recorded the answer; "
                                "the provider may have charged",
                            )
                            try:
                                ledger.session.commit()
                            except Exception:
                                ledger.session.flush()
                        raise PipelineFailure(
                            FailureType.UNKNOWN_OUTCOME,
                            f"Previous attempt for idempotency key {base_idem!r} was sent and its outcome is unknown; refusing to resend until outcome is reconciled. "
                            + _settle_hint(job_id),
                            {
                                "idempotency_key": base_idem,
                                "ledger_entry_id": latest_entry.id,
                                "state": state,
                            },
                        )
                    elif state in ("FAILED", "RELEASED"):
                        # previous attempt FAILED or RELEASED: a new attempt is allowed, as a new ledger entry, counted against budget
                        effective_idem = f"{stem}:retry_{len(existing_entries)}"
                    else:
                        effective_idem = base_idem
                else:
                    # Free calls (Ollama included usage) may be re-sent. Each sent request must still have its own ledger record
                    effective_idem = f"{stem}:att_{len(existing_entries)}"
            else:
                effective_idem = base_idem

            committed = ledger.committed_for_job(self.tenant_id, job_id)
            if committed + estimated_minor > max_budget_minor:
                raise PipelineFailure(
                    FailureType.BUDGET_BLOCKED,
                    f"run budget exceeded: committed {committed} + {estimated_minor} > {max_budget_minor} minor (§4.2)",
                    {
                        "job_id": job_id,
                        "committed": committed,
                        "max_budget_minor": max_budget_minor,
                    },
                )

            # Ensure placeholder Job exists if needed for FK safety
            try:
                from vp.db.models import Job

                if hasattr(ledger, "session") and not ledger.session.get(Job, job_id):
                    ledger.session.add(
                        Job(
                            id=job_id,
                            tenant_id=self.tenant_id,
                            title=f"Run {job_id}",
                            state="running",
                            format="long_form",
                            language="en",
                            stack_profile="external",
                            style_profile="default",
                            resolved_targets_hash="",
                            stack_profile_hash="",
                            style_profile_hash="",
                        )
                    )
                    ledger.session.flush()
            except Exception:
                pass

            effective_provider = provider_id or (httpx.URL(url).host or "provider")
            currency = approval.get("currency", "USD") if approval else "USD"
            from vp.stages import current_text_stage

            ledger_entry = ledger.estimate(
                tenant_id=self.tenant_id,
                job_id=job_id,
                provider_id=effective_provider,
                estimated_minor=estimated_minor,
                currency=currency,
                idempotency_key=effective_idem,
                stage=current_text_stage.get(),
            )
            # A call is only sent by the attempt that has just recorded it as
            # SUBMITTED. An entry that was already SUBMITTED (an earlier attempt
            # that never recorded its answer) is an unknown outcome, never a send.
            submitted_now = False
            if ledger_entry.state == "ESTIMATED":
                ledger.reserve(ledger_entry.id)
            if ledger_entry.state == "RESERVED":
                # Reserved but never sent (for example the kill switch stopped it):
                # it still passes the kill switch check before it goes out.
                ledger.submit(ledger_entry.id)
                submitted_now = True
            if not submitted_now:
                if ledger_entry.state == "SUBMITTED":
                    ledger.mark_unknown(
                        ledger_entry.id,
                        "SUBMITTED by an earlier attempt that never recorded the answer; "
                        "the provider may have charged",
                    )
                    with contextlib.suppress(Exception):
                        ledger.session.commit()
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    f"ledger entry {ledger_entry.id!r} for {effective_idem!r} is "
                    f"{ledger_entry.state}; a call is only sent by the attempt that records it. "
                    + _settle_hint(job_id),
                    {"ledger_entry_id": ledger_entry.id, "state": ledger_entry.state},
                )
            try:
                ledger.session.commit()
            except Exception as exc:
                # Without a saved SUBMITTED record a crash would leave no trace of a
                # paid call, so it is not sent.
                with contextlib.suppress(Exception):
                    ledger.session.rollback()
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    "the paid call's SUBMITTED record could not be saved, so it was not sent: "
                    + redact_text(repr(exc)),
                    {"ledger_entry_id": ledger_entry.id},
                ) from exc
        else:
            # Enforce cumulative spend tracked on approval record
            current_spent = approval.get("spent_minor", 0) if approval else 0
            if current_spent + estimated_minor > max_budget_minor:
                raise PipelineFailure(
                    FailureType.BUDGET_BLOCKED,
                    f"run budget exceeded: spent {current_spent} + {estimated_minor} > {max_budget_minor} minor (§4.2)",
                    {
                        "job_id": job_id,
                        "spent": current_spent,
                        "max_budget_minor": max_budget_minor,
                    },
                )
            if estimated_minor > 0:
                # No job ledger here, but a paid call still counts against today's
                # total for every session, and the kill switch still applies.
                from vp.ledger import shared

                if shared.kill_switch_enabled():
                    raise PipelineFailure(
                        FailureType.POLICY_BLOCKED,
                        "kill switch active: new paid submissions are blocked "
                        "(or the shared spend record is unavailable; see `vp spend status`)",
                        {"run_id": self.run_id},
                    )
                shared_key = f"noledger:{self.tenant_id}:{effective_idem}:{new_id('call')}"
                shared.reserve(
                    entry_key=shared_key,
                    job_id=str(job_id or ""),
                    provider_id=provider_id or (httpx.URL(url).host or "provider"),
                    amount_minor=estimated_minor,
                    daily_cap_minor=configured_daily_cap_minor(),
                )
                # The shared record is written before the call goes out, and a
                # failure stops it: a row left at RESERVED reads as "never sent"
                # and `vp spend release` would give its money back afterwards.
                shared.mark_submitted(shared_key, daily_cap_minor=configured_daily_cap_minor())

        if base_idem:
            _SUBMITTED_CALLS.add((self.tenant_id, base_idem))
        if effective_idem:
            _SUBMITTED_CALLS.add((self.tenant_id, effective_idem))

        outbound_headers = dict(headers or {})
        if idempotency_key:
            outbound_headers["Idempotency-Key"] = idempotency_key
        safe_headers = redact_headers(outbound_headers)
        # Others may book while this call is on its way. Not without a ledger entry for its
        # reserve, and not while a page is read: that changes the checks of this client.
        sending: contextlib.AbstractContextManager[None] = contextlib.nullcontext()
        if ledger_entry is not None and not self._page_read:
            sending = booking.on_its_way(ledger_entry.id)
        # Redirects are validated manually: 'deny' refuses all, 'same_host'
        # follows only within the original host (still https).
        with httpx.Client(
            timeout=self._timeout, follow_redirects=False, transport=self._transport
        ) as client:
            import time

            t0 = time.monotonic()
            answered = False
            try:
                with sending:
                    resp = client.request(method, url, content=body, headers=outbound_headers)
                    answered = True
                    hops = 0
                    while (
                        resp.is_redirect
                        and resp.headers.get("location")
                        and not (resp.status_code == 308 and "range" in resp.headers)
                    ):
                        hops += 1
                        if hops > 3 or self.redirect_policy == "deny":
                            raise PipelineFailure(
                                FailureType.POLICY_BLOCKED,
                                "redirects are denied by policy",
                                {"url": redact_url(url)},
                            )
                        location = resp.headers.get("location", "")
                        target = httpx.URL(url).join(location)
                        target_host = (target.host or "").lower()
                        if self._page_read:
                            assert_cited_page_url(str(target), resolve=self._transport is None)
                        else:
                            if target.scheme != "https" and not (
                                target_host in ("127.0.0.1", "localhost") and allow_loopback_mock()
                            ):
                                raise PipelineFailure(
                                    FailureType.POLICY_BLOCKED,
                                    "redirects must use https",
                                    {"url": redact_url(url), "target": redact_url(str(target))},
                                )
                            if target_host not in self.allowed_hosts:
                                raise PipelineFailure(
                                    FailureType.POLICY_BLOCKED,
                                    f"redirect to non-allowlisted host {target.host!r} refused",
                                    {"url": redact_url(url), "target": redact_url(str(target))},
                                )
                        resp = client.request(
                            method, str(target), content=body, headers=outbound_headers
                        )
                    elapsed = time.monotonic() - t0  # without waiting for the others
            except httpx.HTTPError as exc:
                exc_msg = redact_text(repr(exc))
                if not answered and isinstance(exc, (httpx.ConnectError, httpx.ConnectTimeout)):
                    # No connection, so the request never left this computer: nothing can have
                    # been charged, and a later attempt may send it.
                    if shared_key:
                        from vp.ledger import shared

                        shared.update(shared_key, "FAILED")
                    if ledger and ledger_entry and ledger_entry.state == "SUBMITTED":
                        ledger.fail(ledger_entry.id, reason=f"never sent: {exc_msg}")
                        with contextlib.suppress(Exception):
                            ledger.session.commit()
                    raise PipelineFailure(
                        FailureType.UNKNOWN_OUTCOME,
                        f"no connection to the provider: {exc_msg}",
                        {"url": redact_url(url), "method": method, NOT_SENT: True},
                    ) from exc
                if shared_key:
                    from vp.ledger import shared

                    shared.update(shared_key, "RECONCILING")
                if ledger and ledger_entry:
                    ledger.mark_unknown(ledger_entry.id, detail=exc_msg)
                    with contextlib.suppress(Exception):
                        ledger.session.commit()
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    f"provider call failed ambiguously: {exc_msg}",
                    {"url": redact_url(url), "method": method},
                ) from exc

        if len(resp.content) > MAX_RESPONSE_BYTES:
            if ledger and ledger_entry:
                ledger.fail(ledger_entry.id, reason="response exceeds size limit")
                with contextlib.suppress(Exception):
                    ledger.session.commit()
            raise PipelineFailure(FailureType.POLICY_BLOCKED, "response exceeds size limit")

        provider_req_id = resp.headers.get("x-request-id")

        # Settle against reported usage (§5.11, F02, Review Addition 2)
        cost_minor = estimated_minor
        rejected = resp.status_code >= 400
        if ledger and ledger_entry and ledger_entry.state == "SUBMITTED" and rejected:
            # The provider refused the request (402 plan required, 401, 422...):
            # nothing was billed. FAILED, not SETTLED, so a later attempt may
            # resend it instead of replaying the refusal forever.
            ledger.fail(
                ledger_entry.id,
                reason=f"provider rejected request: HTTP {resp.status_code}; not billed",
            )
            cost_minor = 0
            try:
                ledger.session.commit()
            except Exception:
                ledger.session.flush()
        elif ledger and ledger_entry and ledger_entry.state == "SUBMITTED":
            actual_minor, evidence = extract_actual_usage_cost(resp, body, ledger_entry)
            actual_minor, evidence = added_up.book(
                ledger.session, ledger_entry, resp.headers, actual_minor, evidence
            )
            ledger.settle(
                ledger_entry.id,
                actual_minor=actual_minor,
                evidence=evidence,
            )
            cost_minor = actual_minor
            try:
                ledger.session.commit()
            except Exception:
                ledger.session.flush()
        elif "x-cost-minor" in resp.headers:
            with contextlib.suppress(ValueError):
                cost_minor = int(resp.headers["x-cost-minor"])
        if shared_key:
            from vp.ledger import shared

            if rejected:
                shared.update(shared_key, "FAILED")
            else:
                shared.update(shared_key, "SETTLED", cost_minor)

        self._record_spend(cost_minor)

        call_res = ProviderCall(
            url=redact_url(url),
            status=resp.status_code,
            provider_request_id=provider_req_id,
            body=resp.content,
            elapsed_s=round(elapsed, 3),
            redacted_request_headers=safe_headers,
            headers=dict(resp.headers),
        )
        if base_idem and not rejected:
            _STORED_CALL_RESULTS[(self.tenant_id, base_idem)] = call_res
        if effective_idem and not rejected:
            _STORED_CALL_RESULTS[(self.tenant_id, effective_idem)] = call_res
        if (
            ledger
            and ledger_entry is not None
            and str(getattr(ledger_entry, "state", "")).upper() == "SETTLED"
            and base_idem
            and store_response
        ):
            save_stored_call(ledger, self.tenant_id, base_idem, call_res)
        return call_res

    def request_json(
        self, method: str, url: str, **kwargs: Any
    ) -> tuple[dict[str, Any], ProviderCall]:
        call = self.request(method, url, **kwargs)
        if call.status == 429:
            raise PipelineFailure(
                FailureType.RATE_LIMITED,
                "provider rate limit exceeded (HTTP 429)",
                {"url": redact_url(url), "provider_request_id": call.provider_request_id},
            )
        if call.status >= 400:
            raise PipelineFailure(
                FailureType.RETRYABLE if call.status >= 500 else FailureType.FATAL,
                f"provider returned {call.status}",
                {"url": redact_url(url), "provider_request_id": call.provider_request_id},
            )
        return call.json(), call


def new_run_id() -> str:
    return new_id("run")
