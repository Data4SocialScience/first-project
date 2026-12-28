"""Tests for Requirement 6: Real settlement from provider usage reports (NEXT_DEV_TASK_5.md).

- OpenAI token usage from response body 'usage'
- ElevenLabs characters billed from headers / body / alignment
- Ollama Cloud zero-cost included usage
- Pixabay zero-cost included usage
- Every ledger record records where the figure came from
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.db.models import LedgerEntry
from vp.db.session import make_engine, session_scope
from vp.failures import FailureType
from vp.ledger.service import LedgerService, LedgerState
from vp.profiles.targets import ResolvedTargets
from vp.providers.http import ProviderHTTPClient, extract_actual_usage_cost


class MockTransport(httpx.BaseTransport):
    def __init__(self, handler) -> None:
        self.handler = handler

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        return self.handler(request)


def _setup_ledger_env(tmp_path: Path, run_id: str = "run_settle_test", budget_minor: int = 5000):
    db_file = tmp_path / "ledger.db"
    engine = make_engine(f"sqlite:///{db_file}")
    from alembic import command
    from alembic.config import Config

    alembic_ini = Path(__file__).resolve().parents[1] / "alembic.ini"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file}")
    command.upgrade(cfg, "head")

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / f"{run_id}.json").write_text(
        json.dumps({
            "provider": "test",
            "max_budget_minor": budget_minor,
            "currency": "USD",
            "purpose": "settlement tests",
            "approved_by": "test",
            "expires_at": "2099-01-01T00:00:00Z",
        }),
        encoding="utf-8",
    )
    return engine, appr_dir


def test_openai_token_usage_settlement(monkeypatch, tmp_path: Path) -> None:
    """OpenAI token usage from response body settlements and reports exact source."""
    run_id = "run_openai_settle"
    engine, appr_dir = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    resp_payload = {
        "id": "chatcmpl-123",
        "model": "gpt-4o",
        "choices": [{"message": {"role": "assistant", "content": "script draft"}}],
        "usage": {
            "prompt_tokens": 2000,
            "completion_tokens": 1000,
            "total_tokens": 3000,
        },
    }

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=resp_payload,
            headers={"content-type": "application/json", "x-request-id": "req_oa_1"},
        )

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        client = ProviderHTTPClient(
            allowed_hosts=("api.openai.com",),
            run_id=run_id,
            transport=MockTransport(handler),
            ledger=ledger,
        )

        call = client.request(
            "POST",
            "https://api.openai.com/v1/chat/completions",
            json_body={"model": "gpt-4o", "messages": []},
            estimated_minor=20,
            provider_id="openai",
        )
        assert call.status == 200

        entry = session.query(LedgerEntry).filter_by(job_id=run_id).one()
        assert entry.state == LedgerState.SETTLED.value
        assert entry.reserved_minor == 0
        assert entry.settled_minor > 0
        assert "prompt_tokens=2000" in entry.evidence
        assert "completion_tokens=1000" in entry.evidence
        assert "from response body 'usage'" in entry.evidence


def test_elevenlabs_characters_billed_from_response_body(monkeypatch, tmp_path: Path) -> None:
    """ElevenLabs characters billed from response body settlement with provenance."""
    run_id = "run_el_body_settle"
    engine, appr_dir = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    resp_payload = {
        "audio_base64": "AAAA",
        "character_cost": 350,
    }

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=resp_payload,
            headers={"content-type": "application/json", "x-request-id": "req_el_1"},
        )

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=MockTransport(handler),
            ledger=ledger,
        )

        call = client.request(
            "POST",
            "https://api.elevenlabs.io/v1/text-to-speech/voice123/with-timestamps",
            json_body={"text": "hello"},
            estimated_minor=50,
            provider_id="elevenlabs",
        )
        assert call.status == 200

        entry = session.query(LedgerEntry).filter_by(job_id=run_id).one()
        assert entry.state == LedgerState.SETTLED.value
        assert entry.reserved_minor == 0
        # 350 * 0.03 cents = 10.5 cents -> Python round-half-to-even = 10 minor
        # 11, not 10: 350 characters are worth 10.5 cents and a booked price is
        # never below what is really paid (tests/test_booked_price_never_low.py).
        assert entry.settled_minor == 11
        assert "characters=350" in entry.evidence
        assert "from response body 'character_cost'" in entry.evidence


def test_elevenlabs_characters_billed_from_alignment(monkeypatch, tmp_path: Path) -> None:
    """ElevenLabs character count derived from alignment characters array in with-timestamps."""
    run_id = "run_el_align_settle"
    engine, appr_dir = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    chars = list("یہ ایک اردو جملہ ہے")
    resp_payload = {
        "audio_base64": "AAAA",
        "alignment": {
            "characters": chars,
            "character_start_times_seconds": [0.0] * len(chars),
            "character_end_times_seconds": [0.1] * len(chars),
        },
    }

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=resp_payload,
            headers={"content-type": "application/json", "x-request-id": "req_el_2"},
        )

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=MockTransport(handler),
            ledger=ledger,
        )

        call = client.request(
            "POST",
            "https://api.elevenlabs.io/v1/text-to-speech/voice123/with-timestamps",
            json_body={"text": "urdu text"},
            estimated_minor=50,
            provider_id="elevenlabs",
        )
        assert call.status == 200

        entry = session.query(LedgerEntry).filter_by(job_id=run_id).one()
        assert entry.state == LedgerState.SETTLED.value
        assert entry.reserved_minor == 0
        assert f"characters={len(chars)}" in entry.evidence
        assert "from response body alignment.characters" in entry.evidence


def test_elevenlabs_characters_billed_from_header(monkeypatch, tmp_path: Path) -> None:
    """ElevenLabs character-cost header settles with explicit header provenance."""
    run_id = "run_el_hdr_settle"
    engine, appr_dir = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            content=b"raw audio data",
            headers={
                "content-type": "audio/mpeg",
                "character-cost": "500",
                "x-request-id": "req_el_3",
            },
        )

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=MockTransport(handler),
            ledger=ledger,
        )

        call = client.request(
            "POST",
            "https://api.elevenlabs.io/v1/text-to-speech/voice123",
            json_body={"text": "abc"},
            estimated_minor=50,
            provider_id="elevenlabs",
        )
        assert call.status == 200

        entry = session.query(LedgerEntry).filter_by(job_id=run_id).one()
        assert entry.state == LedgerState.SETTLED.value
        assert entry.reserved_minor == 0
        # 500 * 0.03 cents = 15 minor
        assert entry.settled_minor == 15
        assert "characters=500" in entry.evidence
        assert "from header 'character-cost'" in entry.evidence


def test_ollama_cloud_included_usage_settles_at_zero(monkeypatch, tmp_path: Path) -> None:
    """Ollama Cloud calls settle at zero cost with provenance 'included usage'."""
    run_id = "run_ollama_settle"
    engine, appr_dir = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "ollama response"}},
            headers={"content-type": "application/json", "x-request-id": "req_ol_1"},
        )

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        client = ProviderHTTPClient(
            allowed_hosts=("ollama.com",),
            run_id=run_id,
            transport=MockTransport(handler),
            ledger=ledger,
        )

        call = client.request(
            "POST",
            "https://ollama.com/api/chat",
            json_body={"model": "gemma4:31b"},
            estimated_minor=0,
            provider_id="ollama_cloud",
        )
        assert call.status == 200

        entry = session.query(LedgerEntry).filter_by(job_id=run_id).one()
        assert entry.state == LedgerState.SETTLED.value
        assert entry.reserved_minor == 0
        assert entry.settled_minor == 0
        assert "included usage" in entry.evidence
        assert "ollama cloud free tier" in entry.evidence


def test_pixabay_free_tier_settles_at_zero(monkeypatch, tmp_path: Path) -> None:
    """Pixabay stock searches settle at zero cost with free tier evidence."""
    run_id = "run_pixabay_settle"
    engine, appr_dir = _setup_ledger_env(tmp_path, run_id=run_id)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"total": 1, "hits": []},
            headers={"content-type": "application/json"},
        )

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        client = ProviderHTTPClient(
            allowed_hosts=("pixabay.com",),
            run_id=run_id,
            transport=MockTransport(handler),
            ledger=ledger,
        )

        call = client.request(
            "GET",
            "https://pixabay.com/api/videos/?key=fake_key&q=oil",
            estimated_minor=0,
            provider_id="pixabay",
        )
        assert call.status == 200

        entry = session.query(LedgerEntry).filter_by(job_id=run_id).one()
        assert entry.state == LedgerState.SETTLED.value
        assert entry.reserved_minor == 0
        assert entry.settled_minor == 0
        assert "included usage" in entry.evidence
        assert "pixabay api free tier" in entry.evidence
