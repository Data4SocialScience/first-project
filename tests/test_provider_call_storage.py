"""A response that carries an access token must never be written under provider_calls/."""

from __future__ import annotations

import base64
import json
from pathlib import Path

import httpx
from tests.test_r5_06_real_settlement import MockTransport, _setup_ledger_env

from vp.db.session import session_scope
from vp.ledger.service import LedgerService
from vp.profiles.targets import ResolvedTargets
from vp.providers.http import ProviderHTTPClient


def _post_token(tmp_path: Path, monkeypatch, *, store_response: bool) -> list[str]:
    run_id = "run_token_store"
    engine, appr_dir = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"access_token": "tok-SECRET-123", "expires_in": 3600})

    with session_scope(engine) as session:
        ledger = LedgerService(session, ResolvedTargets(), job_id=run_id)
        client = ProviderHTTPClient(
            allowed_hosts=("api.openverse.org",),
            run_id=run_id,
            transport=MockTransport(handler),
            ledger=ledger,
        )
        client.request(
            "POST",
            "https://api.openverse.org/v1/auth_tokens/token/",
            body=b"grant_type=client_credentials",
            estimated_minor=0,
            provider_id="openverse",
            store_response=store_response,
        )
    folder = tmp_path / "provider_calls"
    if not folder.is_dir():
        return []
    # Bodies are stored base64-encoded; decode so the token search is real.
    return [
        base64.b64decode(json.loads(p.read_text())["body_b64"]).decode("utf-8", "replace")
        for p in folder.glob("*.json")
    ]


def test_token_response_is_not_written_to_disk(tmp_path: Path, monkeypatch) -> None:
    saved = _post_token(tmp_path, monkeypatch, store_response=False)
    assert not any("tok-SECRET-123" in text for text in saved)


def test_ordinary_responses_are_still_stored_for_resume(tmp_path: Path, monkeypatch) -> None:
    # Proves the test above exercises the real save path, not an empty folder by accident.
    saved = _post_token(tmp_path, monkeypatch, store_response=True)
    assert any("tok-SECRET-123" in text for text in saved)


def test_a_refused_paid_call_is_not_billed_stored_or_replayed(tmp_path: Path, monkeypatch) -> None:
    from sqlalchemy import select

    from vp.db.models import LedgerEntry

    run_id = "run_refusal"
    engine, appr_dir = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(1)
        if len(sent) == 1:
            return httpx.Response(
                402, json={"detail": {"code": "paid_plan_required"}}
            )
        return httpx.Response(200, content=b"audio")

    def call(session):
        ledger = LedgerService(session, ResolvedTargets(), job_id=run_id)
        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=MockTransport(handler),
            ledger=ledger,
        )
        return client.request(
            "POST",
            "https://api.elevenlabs.io/v1/text-to-speech/v",
            body=b'{"text":"hello"}',
            estimated_minor=20,
            provider_id="elevenlabs",
            idempotency_key="voice:chunk0",
        )

    with session_scope(engine) as session:
        assert call(session).status == 402
        entry = session.execute(select(LedgerEntry)).scalars().one()
        assert entry.state == "FAILED"
        assert "HTTP 402" in (entry.evidence or "")
        assert LedgerService(session, ResolvedTargets(), job_id=run_id).committed_for_job(
            entry.tenant_id, run_id
        ) == 0
    assert not list((tmp_path / "provider_calls").glob("*.json"))

    # A resume after topping up must really send again, not replay the refusal.
    with session_scope(engine) as session:
        assert call(session).status == 200
    assert len(sent) == 2
