"""Credit-bearing calls are reserved at a worst case and recorded on settlement."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from vp.failures import FailureType, PipelineFailure
from vp.ledger.estimate import (
    OPENAI_WEB_SEARCH_CALL_MINOR,
    UnknownPrice,
    gemini_reserve_minor,
    openai_reserve_minor,
)
from vp.providers.http import ProviderHTTPClient, extract_actual_usage_cost


def test_openai_search_reserves_more_than_a_chat_call() -> None:
    chat = openai_reserve_minor(model="gpt-4o", input_chars=400, search_calls=0)
    searched = openai_reserve_minor(model="gpt-4o", input_chars=400, search_calls=2)
    assert chat > 5
    assert searched - chat >= 2 * OPENAI_WEB_SEARCH_CALL_MINOR


def test_a_model_without_a_price_entry_is_not_priced() -> None:
    with pytest.raises(UnknownPrice):
        openai_reserve_minor(model="gpt-5-unknown", input_chars=20, search_calls=0)
    with pytest.raises(UnknownPrice):
        gemini_reserve_minor(model="gemini-unknown", input_chars=20, search_calls=0)


def test_openai_search_settlement_records_token_and_tool_credits() -> None:
    body = json.dumps({"model": "gpt-4o", "tools": [{"type": "web_search"}]}).encode()
    payload = {
        "model": "gpt-4o",
        "usage": {"input_tokens": 100, "output_tokens": 40},
        "output": [{"type": "web_search_call"}, {"type": "message"}],
    }
    response = httpx.Response(
        200,
        json=payload,
        request=httpx.Request("POST", "https://api.openai.com/v1/responses", content=body),
    )
    minor, evidence = extract_actual_usage_cost(
        response,
        body,
        SimpleNamespace(reserved_minor=30, estimated_minor=30, provider_id="openai"),
    )
    assert minor >= OPENAI_WEB_SEARCH_CALL_MINOR
    assert "credits:" in evidence
    assert "prompt_tokens=100" in evidence
    assert "completion_tokens=40" in evidence
    assert "search_calls=1" in evidence


def test_gemini_without_usage_keeps_the_reserve() -> None:
    response = httpx.Response(
        200,
        json={"candidates": [{"content": {"parts": [{"text": "ok"}]}}]},
        request=httpx.Request(
            "POST",
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        ),
    )
    minor, evidence = extract_actual_usage_cost(
        response,
        b'{"tools":[{"google_search":{}}]}',
        SimpleNamespace(reserved_minor=12, estimated_minor=12, provider_id="gemini"),
    )
    assert minor == 12
    assert "credits kept at reserve" in evidence
    assert "search_calls=1" in evidence


def test_gemini_usage_is_recorded_above_zero() -> None:
    response = httpx.Response(
        200,
        json={
            "usageMetadata": {
                "promptTokenCount": 2000,
                "candidatesTokenCount": 800,
                "thoughtsTokenCount": 100,
            }
        },
        request=httpx.Request(
            "POST",
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        ),
    )
    minor, evidence = extract_actual_usage_cost(
        response,
        b"{}",
        SimpleNamespace(reserved_minor=4, estimated_minor=4, provider_id="gemini"),
    )
    assert minor > 0
    assert "prompt_tokens=2000" in evidence
    assert "completion_tokens=900" in evidence
    assert "credits:" in evidence


def test_paid_call_without_expires_at_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    approvals = tmp_path / "approvals"
    approvals.mkdir()
    (approvals / "run_credit.json").write_text(
        json.dumps(
            {
                "provider": "openai",
                "max_budget_minor": 500,
                "currency": "USD",
                "purpose": "credit test",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    client = ProviderHTTPClient(
        allowed_hosts=("api.openai.com",),
        run_id="run_credit",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True})),
    )
    with pytest.raises(PipelineFailure, match="no expires_at") as exc:
        client.request(
            "POST",
            "https://api.openai.com/v1/chat/completions",
            json_body={"model": "gpt-4o"},
            estimated_minor=5,
        )
    assert exc.value.failure_type is FailureType.POLICY_BLOCKED


def test_offline_marker_does_not_authorize_a_paid_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work = tmp_path / "job"
    work.mkdir()
    (work / "offline.txt").write_text("offline\n", encoding="utf-8")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(work))
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    client = ProviderHTTPClient(
        allowed_hosts=("api.openai.com",),
        run_id="run_credit",
        transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"ok": True})),
    )
    with pytest.raises(PipelineFailure, match="no run approval"):
        client.request(
            "POST",
            "https://api.openai.com/v1/chat/completions",
            estimated_minor=5,
        )
