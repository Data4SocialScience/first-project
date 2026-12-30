"""After Approval 1: English timing, OpenAI stock vision, and the ledger total."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vp.ledger.service import LedgerState, job_spend_usd
from vp.profiles.targets import load_targets_document, resolve_targets
from vp.providers.ollama import chars_per_second_for, spoken_char_budget
from vp.providers.pixabay import stock_vision_text

ROOT_TARGETS = __import__("pathlib").Path(__file__).resolve().parents[1] / "config" / "targets.yaml"


class _Targets:
    urdu_chars_per_second = 12.0
    english_chars_per_second = 16.0


def test_english_script_budget_is_longer_than_the_urdu_rate() -> None:
    assert chars_per_second_for(_Targets(), "en") == 16.0
    assert chars_per_second_for(_Targets(), "ur") == 12.0
    _, _, english_max = spoken_char_budget(90.0, 16.0, 0.15)
    _, _, urdu_max = spoken_char_budget(90.0, 12.0, 0.15)
    assert english_max > urdu_max


def test_targets_keep_separate_english_and_urdu_rates() -> None:
    resolved = resolve_targets(load_targets_document(ROOT_TARGETS), fmt="long_form")
    assert resolved.urdu_chars_per_second == 13.5
    assert resolved.english_chars_per_second == 16.0


def test_approval_spend_reads_settled_or_reserved_cents() -> None:
    rows = [
        SimpleNamespace(state=LedgerState.SETTLED.value, settled_minor=25, estimated_minor=100),
        SimpleNamespace(state=LedgerState.RESERVED.value, settled_minor=0, estimated_minor=40),
        SimpleNamespace(state=LedgerState.RELEASED.value, settled_minor=0, estimated_minor=80),
    ]
    assert job_spend_usd(rows) == 0.65  # type: ignore[arg-type]


class _Call:
    def __init__(self, body: dict[str, object]) -> None:
        self.status = 200
        self._body = body

    def json(self) -> dict[str, object]:
        return self._body


class _Client:
    def __init__(self, **kwargs: object) -> None:
        self.kwargs = kwargs

    def request(self, method: str, url: str, **kwargs: object) -> _Call:
        del method
        captured["url"] = url
        captured["body"] = kwargs.get("json_body")
        captured["provider_id"] = kwargs.get("provider_id")
        return _Call({"choices": [{"message": {"content": '{"score": 9}'}}]})


captured: dict[str, object] = {}


def test_openai_stock_vision_does_not_call_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    captured.clear()
    monkeypatch.setenv("VP_M1_PROVIDER", "openai")
    monkeypatch.setenv("VP_M1_MODEL", "gpt-4o")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr("vp.providers.pixabay.ProviderHTTPClient", _Client)
    ctx = SimpleNamespace(extra={}, job_id="job_test")
    status, text = stock_vision_text(
        ctx,  # type: ignore[arg-type]
        prompt="Does this show tea?",
        images=["abc"],
        idempotency_key="vision-test",
    )
    assert status == 200
    assert text == '{"score": 9}'
    assert "api.openai.com" in str(captured["url"])
    assert "ollama.com" not in str(captured["url"])
    body = captured["body"]
    assert isinstance(body, dict)
    assert body["model"] == "gpt-4o"
    parts = body["messages"][0]["content"]
    assert parts[1]["type"] == "image_url"
    assert captured["provider_id"] == "openai"


def test_stock_vision_stays_on_ollama_when_the_text_provider_is_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured.clear()
    monkeypatch.delenv("VP_M1_PROVIDER", raising=False)
    monkeypatch.setenv("OLLAMA_API_KEY", "ollama-test")
    monkeypatch.setattr("vp.providers.pixabay.ProviderHTTPClient", _Client)
    ctx = SimpleNamespace(extra={}, job_id="job_test")
    status, _text = stock_vision_text(
        ctx,  # type: ignore[arg-type]
        prompt="Does this show tea?",
        images=["abc"],
        idempotency_key="vision-ollama",
    )
    assert status == 200
    assert "ollama.com/api/chat" in str(captured["url"])
    assert captured["provider_id"] == "ollama_cloud"
