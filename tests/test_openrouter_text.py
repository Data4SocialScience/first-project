"""The text steps through OpenRouter: counted, a fixed maker, no fallback. No network."""

from __future__ import annotations

import json
import re
from pathlib import Path

import httpx
import pytest

from m1_helpers import make_ctx
from vp.contracts.capabilities import ResearchRequest
from vp.failures import FailureType, PipelineFailure
from vp.ledger.estimate import OPENROUTER_RATES, openrouter_minor, openrouter_reserve_minor
from vp.profiles.stack_profile import load_stack_profile
from vp.providers.m1_backend import chat_completion, resolve_m1_provider, text_client
from vp.providers.ollama import OllamaCloudResearch

LUNA = "openai/gpt-6-luna"
PROFILE = Path(__file__).parents[1] / "config" / "profiles" / "openai_elevenlabs_pixabay.yaml"


@pytest.fixture(autouse=True)
def openrouter_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.setenv("VP_M1_MODEL", LUNA)
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-test")


def _reply(**changes) -> dict:
    return {
        "model": f"{LUNA}-20260922",
        "choices": [{"message": {"content": '{"ok": true}'}}],
        "usage": {"prompt_tokens": 900, "completion_tokens": 100, "cost": 0.021},
    } | changes


def _ask(tmp_path: Path, monkeypatch, respond, run_id: str = "run_or"):
    sent: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return respond(request)

    ctx = make_ctx(tmp_path, run_id, httpx.MockTransport(handler), monkeypatch)
    client, base_url, key = text_client(ctx, resolve_m1_provider())

    def ask() -> str:
        text, _ = chat_completion(
            client, base_url, key, "system", "user", LUNA, "key-1",
            provider="openrouter", json_mode=True,
        )  # fmt: skip
        return text

    def spent() -> int:
        saved = json.loads((tmp_path / "approvals" / f"{run_id}.json").read_text())
        return saved.get("spent_minor", 0)

    return ask, spent, sent


def test_one_call_has_a_fixed_maker_and_books_the_reported_cost(tmp_path, monkeypatch) -> None:
    ask, spent, sent = _ask(tmp_path, monkeypatch, lambda _: httpx.Response(200, json=_reply()))
    assert ask() == '{"ok": true}'
    body = json.loads(sent[0].content)
    assert str(sent[0].url) == "https://openrouter.ai/api/v1/chat/completions"
    assert sent[0].headers["authorization"] == "Bearer or-test"
    assert body["model"] == LUNA
    assert body["provider"] == {
        "only": ["openai"],
        "allow_fallbacks": False,
        "data_collection": "deny",
        "require_parameters": True,
        "max_price": {"prompt": 0.10, "completion": 0.50},
    }
    assert spent() == 3  # 2.1 cents and the 5.5% fee, rounded up


def test_without_a_reported_cost_the_whole_reserve_stays(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("vp.providers.openrouter.openrouter_reserve_minor", lambda **_: 7)
    reply = _reply(usage={"prompt_tokens": 900, "completion_tokens": 100})
    ask, spent, _ = _ask(tmp_path, monkeypatch, lambda _: httpx.Response(200, json=reply))
    ask()
    assert spent() == 7


@pytest.mark.parametrize(
    ("status", "reply", "failure"),
    [
        (200, _reply(model="openai/gpt-6-luna-pro"), FailureType.FATAL),
        (200, _reply(choices=[{"error": {"message": "cut"}}]), FailureType.FATAL),
        (502, {"error": {"message": "late"}}, FailureType.UNKNOWN_OUTCOME),
        (402, {"error": {"message": "no credit"}}, FailureType.FATAL),
    ],
)
def test_a_bad_answer_stops_after_one_call(tmp_path, monkeypatch, status, reply, failure) -> None:
    ask, _, sent = _ask(tmp_path, monkeypatch, lambda _: httpx.Response(status, json=reply))
    with pytest.raises(PipelineFailure) as exc:
        ask()
    assert exc.value.failure_type is failure
    assert len(sent) == 1


@pytest.mark.parametrize("model", ["", "openai/gpt-7-unknown"])
def test_a_model_without_a_price_is_never_sent(tmp_path, monkeypatch, model) -> None:
    ask, _, sent = _ask(tmp_path, monkeypatch, lambda _: httpx.Response(200, json=_reply()))
    monkeypatch.setenv("VP_M1_MODEL", model or "gemma4:31b")
    with pytest.raises(PipelineFailure, match="no price entry"):
        ask()
    assert sent == []


def test_openrouter_is_never_picked_by_its_key_alone(monkeypatch) -> None:
    monkeypatch.delenv("VP_M1_PROVIDER")
    for name in ("OLLAMA_API_KEY", "GEMINI_API_KEY", "OPENAI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    assert resolve_m1_provider() == "ollama"
    monkeypatch.setenv("VP_M1_PROVIDER", "openrouter")
    monkeypatch.delenv("OPENROUTER_API_KEY")
    with pytest.raises(PipelineFailure, match="OPENROUTER_API_KEY"):
        resolve_m1_provider()


def test_research_searches_a_fixed_number_of_times_and_reads_the_pages(
    tmp_path, monkeypatch
) -> None:
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            if request.url.host == "broken.example.org":
                return httpx.Response(500)  # a page that fails is skipped, not a lost paid call
            said = "Port output rose 4% in May, the ministry said on Monday, and the figure was the highest since the count began. "
            page = f"<html><body><article><p>{said * 4}</p></article></body></html>"
            return httpx.Response(200, headers={"content-type": "text/html"}, text=page)
        assert request.url.path == "/api/v1/responses"
        bodies.append(json.loads(request.content))
        cited = [
            {"type": "url_citation", "url": url, "title": "T", "start_index": 0, "end_index": 4}
            for url in ("https://broken.example.org/a", "https://news.example.com/b")
        ]
        content = [{"type": "output_text", "text": "Port news", "annotations": cited}]
        return httpx.Response(
            200,
            json={
                "model": LUNA,
                "error": None,
                "output": [{"type": "message", "content": content}],
                "usage": {"input_tokens": 5000, "output_tokens": 300, "cost": 0.02},
            },
        )

    ctx = make_ctx(tmp_path, "run_or_search", httpx.MockTransport(handler), monkeypatch)
    result = OllamaCloudResearch(ctx).execute(
        ResearchRequest(
            tenant_id="tenant_default",
            job_id="job_m1_styles",
            topic="Port output",
            queries=("Port output",),
            format_policy={"script_style": "news", "language": "en", "audience_region": "Pakistan"},
        )
    )
    assert [s.url for s in result["sources"]] == ["https://news.example.com/b"]
    tool = bodies[0]["tools"][0]
    asked = len(re.findall(r"^- ", bodies[0]["input"], re.M))
    assert tool["type"] == "openrouter:web_search"
    assert tool["parameters"]["engine"] == "exa"
    assert tool["parameters"]["max_uses"] == bodies[0]["max_tool_calls"] == asked


def test_the_reserve_covers_the_most_a_call_can_cost() -> None:
    for model, rate in OPENROUTER_RATES.items():
        # All input at the price of writing to the maker's cache, 25% above the normal one.
        plain = 5_000 * 1.25 * rate["input_per_million"] + 12_288 * rate["output_per_million"]
        reserve = openrouter_reserve_minor(model=model, input_chars=10_000, searches=0)
        assert reserve == openrouter_minor(plain / 1e6)
        # Three searches: four turns, and the results are read again in every later turn.
        looped = (4 * 5_000 + 2_500 * 6) * 1.25 * rate["input_per_million"]
        looped += 4 * 3_000 * rate["output_per_million"]
        reserve = openrouter_reserve_minor(model=model, input_chars=10_000, searches=3)
        assert reserve == openrouter_minor(looped / 1e6 + 3 * 0.007)
    # A long request, where the 25% is more than the rounding hides: 25 + 12.3 cents + fee.
    long = openrouter_reserve_minor(model="openai/gpt-6.2-sol", input_chars=200_000, searches=0)
    assert long == 40


def test_one_line_in_the_profile_sets_the_model_of_every_text_step(tmp_path) -> None:
    doc = load_stack_profile(PROFILE)
    assert doc.text_provider == "openrouter"
    assert doc.text_model in OPENROUTER_RATES
    line = f"text_model: &text_model {doc.text_model}"
    text = PROFILE.read_text(encoding="utf-8")
    assert text.count(line) == 1
    changed = tmp_path / "profile.yaml"
    changed.write_text(
        text.replace(line, "text_model: &text_model openai/gpt-6.2-sol"), encoding="utf-8"
    )
    after = load_stack_profile(changed)
    steps = [b.model for b in after.bindings.values() if b.adapter.startswith("ollama_cloud")]
    assert len(steps) == 6
    assert {after.text_model, *steps} == {"openai/gpt-6.2-sol"}
