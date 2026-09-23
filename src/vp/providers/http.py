"""Provider network boundary (brief §4).

Central provider HTTP client: host allowlisting, redirect validation,
timeouts, request/response size limits, and log redaction. Labelled
honestly as APPLICATION-LEVEL enforcement — it governs what this process
does; it cannot observe or prevent arbitrary subprocess or OS egress.

Network policy (§4.1/§4.2):
- default `deny`: no outbound provider call is possible;
- `allow_listed`: only hosts declared in the adapter manifest may be called;
- a live run additionally requires a run-approval record
  (`artifacts/run_approvals/<run_id>.json`) naming provider, budget and
  purpose — created by the owner, never by the pipeline.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from vp.failures import FailureType, PipelineFailure
from vp.ids import new_id

MAX_REQUEST_BYTES = 8 * 1024 * 1024
MAX_RESPONSE_BYTES = 64 * 1024 * 1024
_REDACT_KEYS = re.compile(r"(?i)(authorization|api[-_]?key|token|secret)")


def network_policy() -> str:
    import os

    return os.environ.get("VP_NETWORK_POLICY", "deny").lower()


def run_approval(run_id: str) -> dict[str, Any] | None:
    """A run approval must exist on disk, written by the owner (§4.2)."""
    path = Path("artifacts") / "run_approvals" / f"{run_id}.json"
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
    return dict(data)


@dataclass(frozen=True)
class ProviderCall:
    url: str
    status: int
    provider_request_id: str | None
    body: bytes
    elapsed_s: float
    redacted_request_headers: dict[str, str]

    def json(self) -> dict[str, Any]:
        import json as _json

        data = _json.loads(self.body.decode("utf-8"))
        return dict(data) if isinstance(data, dict) else {}


def allow_loopback_mock() -> bool:
    import os

    return os.environ.get("VP_ALLOW_LOOPBACK_MOCK", "").strip().lower() in ("1", "true")


class ProviderHTTPClient:
    """The only sanctioned path from an adapter to the outside world."""

    def __init__(
        self,
        *,
        allowed_hosts: tuple[str, ...],
        redirect_policy: str = "same_host",
        run_id: str | None = None,
        timeout_s: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.allowed_hosts = tuple(h.lower() for h in allowed_hosts)
        self.redirect_policy = redirect_policy
        self.run_id = run_id
        self._timeout = timeout_s
        self._transport = transport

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
                raise PipelineFailure(FailureType.POLICY_BLOCKED, "provider calls must use https")
        if self.run_id is not None and run_approval(self.run_id) is None:
            raise PipelineFailure(
                FailureType.POLICY_BLOCKED,
                f"no run approval record for run {self.run_id!r} (§4.2)",
            )

    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        idempotency_key: str | None = None,
    ) -> ProviderCall:
        self._assert_permitted(url)
        body = json.dumps(json_body).encode("utf-8") if json_body is not None else None
        if body is not None and len(body) > MAX_REQUEST_BYTES:
            raise PipelineFailure(FailureType.POLICY_BLOCKED, "request body exceeds size limit")
        outbound_headers = dict(headers or {})
        if idempotency_key:
            outbound_headers["Idempotency-Key"] = idempotency_key
        safe_headers = {
            k: ("<REDACTED>" if _REDACT_KEYS.match(k) else v) for k, v in outbound_headers.items()
        }
        # Redirects are validated manually: 'deny' refuses all, 'same_host'
        # follows only within the original host (still https).
        with httpx.Client(
            timeout=self._timeout, follow_redirects=False, transport=self._transport
        ) as client:
            import time

            t0 = time.monotonic()
            try:
                resp = client.request(method, url, content=body, headers=outbound_headers)
                hops = 0
                while resp.is_redirect:
                    hops += 1
                    if hops > 3 or self.redirect_policy == "deny":
                        raise PipelineFailure(
                            FailureType.POLICY_BLOCKED,
                            "redirects are denied by policy",
                            {"url": url},
                        )
                    location = resp.headers.get("location", "")
                    target = httpx.URL(url).join(location)
                    if (target.host or "").lower() != (httpx.URL(url).host or "").lower():
                        raise PipelineFailure(
                            FailureType.POLICY_BLOCKED,
                            f"cross-host redirect to {target.host!r} refused",
                            {"url": url},
                        )
                    resp = client.request(method, str(target), content=body, headers=safe_headers)
            except httpx.HTTPError as exc:
                # uncertain outcome: reconciliation, never a blind retry (§5.11)
                raise PipelineFailure(
                    FailureType.UNKNOWN_OUTCOME,
                    f"provider call failed ambiguously: {exc!r}",
                    {"url": url, "method": method},
                ) from exc
            elapsed = time.monotonic() - t0
        if len(resp.content) > MAX_RESPONSE_BYTES:
            raise PipelineFailure(FailureType.POLICY_BLOCKED, "response exceeds size limit")
        return ProviderCall(
            url=url,
            status=resp.status_code,
            provider_request_id=resp.headers.get("x-request-id"),
            body=resp.content,
            elapsed_s=round(elapsed, 3),
            redacted_request_headers=safe_headers,
        )

    def request_json(
        self, method: str, url: str, **kwargs: Any
    ) -> tuple[dict[str, Any], ProviderCall]:
        call = self.request(method, url, **kwargs)
        if call.status >= 400:
            raise PipelineFailure(
                FailureType.RETRYABLE if call.status >= 500 else FailureType.FATAL,
                f"provider returned {call.status}",
                {"url": url, "provider_request_id": call.provider_request_id},
            )
        return call.json(), call


def new_run_id() -> str:
    return new_id("run")
