"""Tests for Task 11 Item 2: Paid request repeat prevention and ledger accounting.

Requirements:
- previous attempt SETTLED: do not send. Reuse stored result if one exists; otherwise fail with a typed error.
- previous attempt SUBMITTED, RECONCILING or UNKNOWN: do not send. Fail with UNKNOWN_OUTCOME until reconciled.
- previous attempt FAILED or RELEASED: a new attempt is allowed, as a new ledger entry, counted against budget.
- free calls (Ollama included usage) may be re-sent; each sent request must have its own ledger record.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.db.models import LedgerEntry
from vp.db.session import make_engine, session_scope
from vp.failures import FailureType, PipelineFailure
from vp.ledger.service import LedgerService
from vp.profiles.targets import ResolvedTargets
from vp.providers.http import _STORED_CALL_RESULTS, ProviderHTTPClient


class MockTransport(httpx.BaseTransport):
    def __init__(self, handler) -> None:
        self.handler = handler
        self.call_count = 0

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        self.call_count += 1
        return self.handler(request)


def _setup_env(tmp_path: Path, run_id: str, budget_minor: int = 1000):
    db_file = tmp_path / f"{run_id}.db"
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
        json.dumps(
            {
                "provider": "test",
                "max_budget_minor": budget_minor,
                "currency": "USD",
                "purpose": "repeat prevention tests",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    return engine, appr_dir


def test_repeated_elevenlabs_chunk_after_settled_is_not_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A repeated ElevenLabs chunk after SETTLED is not sent to the provider."""
    run_id = "run_el_repeat_settled"
    engine, appr_dir = _setup_env(tmp_path, run_id, budget_minor=1000)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"audio_base64": "AAAA", "alignment": {"characters": ["a"] * 50}},
            headers={"content-type": "application/json", "x-cost-minor": "50"},
        )

    transport = MockTransport(handler)

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=transport,
            ledger=ledger,
        )

        url = "https://api.elevenlabs.io/v1/text-to-speech/voice1/with-timestamps"
        idem_key = "el_tts:sample_hash_c0"

        # First attempt: sends request, settles
        call1 = client.request(
            "POST", url, json_body={"text": "hello"}, idempotency_key=idem_key, estimated_minor=50
        )
        assert transport.call_count == 1
        assert call1.status == 200

        # Second attempt with same idempotency_key: must NOT send HTTP request
        call2 = client.request(
            "POST", url, json_body={"text": "hello"}, idempotency_key=idem_key, estimated_minor=50
        )
        assert transport.call_count == 1  # Still 1, NOT sent again!
        assert call2.status == 200


def test_repeat_after_unknown_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A repeat after UNKNOWN / RECONCILING is refused with UNKNOWN_OUTCOME."""
    run_id = "run_el_repeat_unknown"
    engine, appr_dir = _setup_env(tmp_path, run_id, budget_minor=1000)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    transport = MockTransport(lambda req: httpx.Response(200, json={}))

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        # Pre-seed a ledger entry in UNKNOWN / RECONCILING state
        entry = ledger.estimate(
            tenant_id="tenant_default",
            job_id=run_id,
            provider_id="api.elevenlabs.io",
            estimated_minor=50,
            currency="USD",
            idempotency_key="el_tts:unknown_c0",
        )
        ledger.reserve(entry.id)
        ledger.submit(entry.id)
        ledger.mark_unknown(entry.id, detail="Network timeout during initial call")
        session.commit()

        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=transport,
            ledger=ledger,
        )

        url = "https://api.elevenlabs.io/v1/text-to-speech/voice1/with-timestamps"
        with pytest.raises(PipelineFailure) as exc_info:
            client.request(
                "POST",
                url,
                json_body={"text": "hello"},
                idempotency_key="el_tts:unknown_c0",
                estimated_minor=50,
            )

        assert exc_info.value.failure_type == FailureType.UNKNOWN_OUTCOME
        assert transport.call_count == 0  # Request was never sent


def test_retry_after_failed_creates_new_entry_and_counts_against_budget(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A retry after FAILED creates a new entry and counts against the budget."""
    run_id = "run_el_retry_failed"
    engine, appr_dir = _setup_env(tmp_path, run_id, budget_minor=90)  # budget = 90 minor
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"audio_base64": "AAAA"},
            headers={"content-type": "application/json", "x-cost-minor": "50"},
        )

    transport = MockTransport(handler)

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        # Pre-seed a ledger entry that FAILED
        entry1 = ledger.estimate(
            tenant_id="tenant_default",
            job_id=run_id,
            provider_id="api.elevenlabs.io",
            estimated_minor=50,
            currency="USD",
            idempotency_key="el_tts:failed_c0",
        )
        ledger.reserve(entry1.id)
        ledger.submit(entry1.id)
        ledger.fail(entry1.id, reason="Provider 500 error on first try")
        session.commit()

        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=transport,
            ledger=ledger,
        )

        url = "https://api.elevenlabs.io/v1/text-to-speech/voice1/with-timestamps"

        # Retry with the same base idempotency key: should be permitted as a NEW ledger entry
        call = client.request(
            "POST",
            url,
            json_body={"text": "hello"},
            idempotency_key="el_tts:failed_c0",
            estimated_minor=50,
        )
        assert call.status == 200
        assert transport.call_count == 1

        # Check that there are now TWO ledger entries
        entries = session.query(LedgerEntry).filter(LedgerEntry.job_id == run_id).all()
        assert len(entries) == 2
        entry_states = {e.state for e in entries}
        assert "FAILED" in entry_states
        assert "SETTLED" in entry_states

        # Trying another 50-minor call should exceed the 90-minor budget (since settled is 50, 50+50 > 90)
        with pytest.raises(PipelineFailure) as exc_info:
            client.request(
                "POST",
                url,
                json_body={"text": "hello2"},
                idempotency_key="el_tts:next_c1",
                estimated_minor=50,
            )
        assert exc_info.value.failure_type == FailureType.BUDGET_BLOCKED


def test_resumed_free_ollama_script_stage_makes_fresh_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A resumed free Ollama script stage makes a fresh call, with each sent request having its own ledger record."""
    run_id = "run_ollama_resume_free"
    engine, appr_dir = _setup_env(tmp_path, run_id, budget_minor=1000)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    call_replies = [
        {"message": {"role": "assistant", "content": "reply 1"}},
        {"message": {"role": "assistant", "content": "reply 2"}},
    ]

    def handler(req: httpx.Request) -> httpx.Response:
        idx = transport.call_count - 1
        reply = call_replies[idx] if idx < len(call_replies) else call_replies[-1]
        return httpx.Response(200, json=reply, headers={"content-type": "application/json"})

    transport = MockTransport(handler)

    with session_scope(engine) as session:
        targets = ResolvedTargets()
        ledger = LedgerService(session, targets, job_id=run_id)

        client = ProviderHTTPClient(
            allowed_hosts=("ollama.com",),
            run_id=run_id,
            transport=transport,
            ledger=ledger,
        )

        url = "https://ollama.com/api/chat"
        idem_key = "ollama_script:sample_prompt_hash"

        # First attempt: free call (estimated_minor=0)
        call1 = client.request(
            "POST", url, json_body={"model": "gemma4"}, idempotency_key=idem_key, estimated_minor=0
        )
        assert transport.call_count == 1
        assert call1.json()["message"]["content"] == "reply 1"

        # Resume attempt with same idempotency_key: makes a fresh call!
        call2 = client.request(
            "POST", url, json_body={"model": "gemma4"}, idempotency_key=idem_key, estimated_minor=0
        )
        assert transport.call_count == 2
        assert call2.json()["message"]["content"] == "reply 2"

        # Each sent request has its own ledger record
        entries = session.query(LedgerEntry).filter(LedgerEntry.job_id == run_id).all()
        assert len(entries) == 2


def test_settled_call_is_reused_after_the_process_forgets_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A later process reuses the saved response and does not send the paid call again."""
    run_id = "run_el_resume_disk"
    engine, appr_dir = _setup_env(tmp_path, run_id, budget_minor=1000)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={"audio_base64": "AAAA"},
            headers={"content-type": "application/json", "x-cost-minor": "50"},
        )

    transport = MockTransport(handler)
    url = "https://api.elevenlabs.io/v1/text-to-speech/voice1/with-timestamps"
    idem_key = "el_tts:resume_disk"

    with session_scope(engine) as session:
        ledger = LedgerService(session, ResolvedTargets(), job_id=run_id)
        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=transport,
            ledger=ledger,
        )
        call1 = client.request(
            "POST", url, json_body={"text": "hello"}, idempotency_key=idem_key, estimated_minor=50
        )
        assert call1.status == 200
        session.commit()

    _STORED_CALL_RESULTS.clear()

    with session_scope(engine) as session:
        ledger = LedgerService(session, ResolvedTargets(), job_id=run_id)
        client = ProviderHTTPClient(
            allowed_hosts=("api.elevenlabs.io",),
            run_id=run_id,
            transport=transport,
            ledger=ledger,
        )
        call2 = client.request(
            "POST", url, json_body={"text": "hello"}, idempotency_key=idem_key, estimated_minor=50
        )
        assert call2.json() == {"audio_base64": "AAAA"}

    assert transport.call_count == 1
    spent = json.loads((appr_dir / f"{run_id}.json").read_text(encoding="utf-8"))
    assert spent["spent_minor"] == 50
