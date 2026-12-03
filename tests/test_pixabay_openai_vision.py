"""OpenAI vision scoring for Pixabay select_clip under allow_listed."""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest

from vp.providers.pixabay import (
    VISION_MODEL,
    VISION_PROVIDER,
    FixtureScorer,
    VisionScorer,
    _image_data_url,
    _openai_message_content,
    _stock_scorer_for,
    build_stock_vision_http,
    build_stock_vision_prompt,
    effective_exclude_terms,
    extract_stock_vision_text,
    resolve_stock_vision_backend,
    what_i_see_violates_must_not,
)


@dataclass
class FakeCall:
    status: int
    body: bytes = b""
    headers: dict[str, str] = field(default_factory=dict)
    _json: dict[str, Any] = field(default_factory=dict)

    def json(self) -> dict[str, Any]:
        return self._json


@dataclass
class RecordingClient:
    calls: list[tuple[str, str, dict[str, Any] | None]] = field(default_factory=list)
    thumb: FakeCall = field(
        default_factory=lambda: FakeCall(
            status=200,
            body=b"\xff\xd8\xfffakejpeg",
            headers={"content-type": "image/jpeg"},
        )
    )
    vision: FakeCall = field(default_factory=lambda: FakeCall(status=200))

    def request(
        self,
        method: str,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        idempotency_key: str | None = None,
        estimated_minor: int = 0,
        provider_id: str = "",
    ) -> FakeCall:
        self.calls.append((method, url, json_body))
        if "pixabay" in url or url.endswith(".jpg"):
            return self.thumb
        content = json.dumps(
            {
                "scores": [
                    {
                        "id": "42",
                        "what_i_see": "a green leaf with water droplets",
                        "footage_type": "live_action",
                        "color_mode": "color",
                        "score": 8.5,
                        "matches_topic": True,
                        "must_show_found": [
                            {
                                "item": "green leaf",
                                "found": True,
                                "evidence": "leaf with droplets",
                            }
                        ],
                        "has_overlay_or_watermark": False,
                        "incidental_text": False,
                        "reason": "clear leaf",
                    }
                ]
            }
        )
        self.vision = FakeCall(
            status=200,
            _json={
                "choices": [{"message": {"role": "assistant", "content": content}}],
                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
            },
        )
        return self.vision


def test_build_stock_vision_prompt_includes_full_intent() -> None:
    prompt = build_stock_vision_prompt(
        clip_id="384054",
        terms=["oil", "tanker"],
        scene={
            "main_subject": "oil tanker",
            "context": "large cargo ship carrying crude oil at sea",
            "sentence": "An oil tanker crosses the strait.",
            "must_show": ["ship at sea", "tanker vessel"],
            "must_not_show": ["truck", "accident", "road"],
        },
    )
    assert "shot_description: large cargo ship carrying crude oil at sea" in prompt
    assert "script_line: An oil tanker crosses the strait." in prompt
    assert "must_show" in prompt and "ship at sea" in prompt
    assert "must_not_show" in prompt and "truck" in prompt
    assert "must_show_found" in prompt
    assert "has_overlay_or_watermark" in prompt
    assert "incidental_text" in prompt
    assert "what_i_see" in prompt
    assert "exactly matches" in prompt
    assert "do not default to 10" in prompt


def test_effective_exclude_merges_must_not_show() -> None:
    merged = effective_exclude_terms(
        {"exclude_terms": ["lipstick"], "must_not_show": ["truck", "lipstick"]}
    )
    assert merged == ["lipstick", "truck"]


def test_what_i_see_must_not_word_boundary_and_negation() -> None:
    assert what_i_see_violates_must_not("road fuel truck and crash debris", ["truck", "accident"])
    assert not what_i_see_violates_must_not(
        "Snow-covered mountain peaks with clear sky. No forests, cities, or studio elements visible.",
        ["forest only", "city skyline"],
    )
    assert not what_i_see_violates_must_not(
        "cargo ship at sea; no truck or road in frame",
        ["truck", "road"],
    )
    assert what_i_see_violates_must_not("dense forest canopy over a trail", ["forest"])


def test_image_data_url_defaults_and_normalizes_mime() -> None:
    raw = b"abc"
    assert _image_data_url(raw).startswith("data:image/jpeg;base64,")
    assert _image_data_url(raw, {"content-type": "image/png"}) == (
        f"data:image/png;base64,{base64.b64encode(raw).decode('ascii')}"
    )
    assert _image_data_url(raw, {"Content-Type": "image/jpg; charset=binary"}).startswith(
        "data:image/jpeg;base64,"
    )


def test_openai_message_content_reads_chat_completions() -> None:
    payload = {
        "choices": [{"message": {"content": '{"scores":[{"id":"1","score":7}]}'}}],
    }
    assert '"score":7' in _openai_message_content(payload)
    assert _openai_message_content({}) == ""


def test_vision_scorer_posts_openai_chat_completions(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-vision")
    thumb_client = RecordingClient()
    vision_client = RecordingClient()
    scorer = VisionScorer(
        client=thumb_client,
        vision_client=vision_client,
        base_url="https://api.openai.com/v1",
        secret_env="OPENAI_API_KEY",
        model=VISION_MODEL,
        provider_id=VISION_PROVIDER,
    )
    score = scorer.score(
        "https://cdn.pixabay.com/thumb.jpg",
        ["green", "leaf"],
        clip_id="42",
        tags="leaf,plant",
    )
    assert score == 8.5
    assert vision_client.calls, "expected a vision POST"
    method, url, body = vision_client.calls[0]
    assert method == "POST"
    assert url.endswith("/chat/completions")
    assert body is not None
    assert body["model"] == "gpt-4o"
    assert body["response_format"] == {"type": "json_object"}
    content = body["messages"][0]["content"]
    assert content[0]["type"] == "text"
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"].startswith("data:image/jpeg;base64,")
    # Cache hit must not re-call OpenAI.
    assert scorer.score("https://cdn.pixabay.com/thumb.jpg", ["green", "leaf"], clip_id="42") == 8.5
    assert len(vision_client.calls) == 1


def test_stock_scorer_for_deny_uses_fixture(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")
    ctx = SimpleNamespace(extra={}, job_id="j1")
    scorer = _stock_scorer_for(ctx, RecordingClient())  # type: ignore[arg-type]
    assert isinstance(scorer, FixtureScorer)


def test_stock_scorer_for_allow_listed_uses_openai(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-vision")
    ctx = SimpleNamespace(extra={}, job_id="j1")
    scorer = _stock_scorer_for(ctx, RecordingClient())  # type: ignore[arg-type]
    assert isinstance(scorer, VisionScorer)
    assert scorer.provider_id == "openai"
    assert scorer.model == "gpt-4o"
    assert "openai.com" in scorer.base_url


def test_vision_scorer_judge_parses_topic_and_logo(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-vision")
    thumb_client = RecordingClient()
    vision_client = RecordingClient()
    scorer = VisionScorer(
        client=thumb_client,
        vision_client=vision_client,
        base_url="https://api.openai.com/v1",
        secret_env="OPENAI_API_KEY",
    )
    judgement = scorer.judge(
        "https://cdn.pixabay.com/thumb.jpg",
        ["green", "leaf"],
        clip_id="42",
        scene={
            "main_subject": "green leaf",
            "sentence": "A green leaf catches the morning light.",
            "context": "close botanical detail of a green leaf",
            "must_show": ["green leaf"],
            "must_not_show": ["lipstick", "makeup"],
        },
    )
    assert judgement is not None
    assert judgement.score == 8.5
    assert judgement.matches_topic is True
    assert judgement.has_overlay_or_watermark is False
    assert judgement.incidental_text is False
    assert "leaf" in judgement.what_i_see.lower()
    body = vision_client.calls[0][2]
    assert body is not None
    assert body.get("temperature") == 0.0
    prompt = body["messages"][0]["content"][0]["text"]
    assert "what_i_see" in prompt
    assert "must_show_found" in prompt
    assert "has_overlay_or_watermark" in prompt
    assert "incidental_text" in prompt
    assert "must_show" in prompt
    assert "script_line" in prompt
    assert "exactly matches" in prompt
    assert "footage_type" in prompt
    assert "color_mode" in prompt
    assert judgement.footage_type == "live_action"
    assert judgement.color_mode == "color"


def test_vision_scorer_429_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    from vp.failures import FailureType, PipelineFailure

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-vision")
    sleeps: list[float] = []
    monkeypatch.setattr("vp.providers.pixabay.time.sleep", lambda s: sleeps.append(float(s)))

    @dataclass
    class RateLimitClient:
        calls: int = 0

        def request(self, method: str, url: str, **kwargs: Any) -> FakeCall:
            self.calls += 1
            if "pixabay" in url or url.endswith(".jpg"):
                return FakeCall(
                    status=200,
                    body=b"\xff\xd8\xfffakejpeg",
                    headers={"content-type": "image/jpeg"},
                )
            return FakeCall(status=429)

    client = RateLimitClient()
    scorer = VisionScorer(
        client=client,
        vision_client=client,
        base_url="https://api.openai.com/v1",
        secret_env="OPENAI_API_KEY",
    )
    with pytest.raises(PipelineFailure) as exc:
        scorer.judge("https://cdn.pixabay.com/thumb.jpg", ["leaf"], clip_id="1")
    assert exc.value.failure_type == FailureType.RATE_LIMITED
    assert len(sleeps) == 2
    assert sleeps == [0.5, 1.0]


def test_parse_stock_picture_judgements_fail_closed() -> None:
    from vp.providers.pixabay import parse_stock_picture_judgements

    ok = parse_stock_picture_judgements(
        json.dumps(
            {
                "scores": [
                    {
                        "id": "1",
                        "what_i_see": "an oil tanker ship at sea",
                        "footage_type": "live_action",
                        "color_mode": "color",
                        "score": 7,
                        "matches_topic": True,
                        "must_show_found": [
                            {"item": "ship at sea", "found": True, "evidence": "tanker hull"}
                        ],
                        "has_overlay_or_watermark": False,
                        "incidental_text": False,
                        "reason": "ok",
                    }
                ]
            }
        ),
        ["1"],
    )
    assert ok["1"].score == 7.0
    assert "tanker" in ok["1"].what_i_see
    assert ok["1"].footage_type == "live_action"
    assert ok["1"].must_show_found[0].found is True
    bare = parse_stock_picture_judgements(
        json.dumps(
            [
                {
                    "id": "9",
                    "what_i_see": "a green mountain valley",
                    "footage_type": "live_action",
                    "color_mode": "color",
                    "score": 8,
                    "matches_topic": True,
                    "has_overlay_or_watermark": False,
                    "incidental_text": False,
                    "reason": "valley",
                }
            ]
        ),
        ["9"],
    )
    assert bare["9"].score == 8.0
    # Legacy has_text_or_logo still parses as overlay.
    legacy = parse_stock_picture_judgements(
        json.dumps(
            {
                "scores": [
                    {
                        "id": "2",
                        "what_i_see": "ship",
                        "footage_type": "live_action",
                        "color_mode": "color",
                        "score": 7,
                        "matches_topic": True,
                        "has_text_or_logo": True,
                        "reason": "logo",
                    }
                ]
            }
        ),
        ["2"],
    )
    assert legacy["2"].has_overlay_or_watermark is True
    with pytest.raises(ValueError):
        parse_stock_picture_judgements(
            json.dumps({"scores": [{"id": "1", "score": 7, "matches_topic": True}]}),
            ["1"],
        )
    with pytest.raises(ValueError):
        parse_stock_picture_judgements(
            json.dumps(
                {
                    "scores": [
                        {
                            "id": "1",
                            "what_i_see": "ship",
                            "score": 7,
                            "matches_topic": True,
                            "has_overlay_or_watermark": False,
                        }
                    ]
                }
            ),
            ["1"],
        )


def test_gemini_backend_swaps_request_shape(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_STOCK_VISION_PROVIDER", "gemini")
    monkeypatch.delenv("VP_STOCK_VISION_MODEL", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    provider, base, secret, model = resolve_stock_vision_backend()
    assert provider == "gemini"
    assert secret == "GEMINI_API_KEY"
    assert model == "gemini-3-flash-preview"
    assert "generativelanguage.googleapis.com" in base
    url, body, headers = build_stock_vision_http(
        provider=provider,
        base_url=base,
        model=model,
        secret_env=secret,
        prompt="judge this frame",
        image_bytes=b"\xff\xd8jpeg",
        mime="image/jpeg",
    )
    assert url.endswith("/models/gemini-3-flash-preview:generateContent")
    assert "key=" not in url
    assert headers["x-goog-api-key"] == "gemini-test-key"
    assert body["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/jpeg"
    text = extract_stock_vision_text(
        "gemini",
        {"candidates": [{"content": {"parts": [{"text": '{"scores":[]}'}]}}]},
    )
    assert "scores" in text
    assert extract_stock_vision_text("gemini", {}) == ""


def test_stock_scorer_for_allow_listed_can_use_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_STOCK_VISION_PROVIDER", "gemini")
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    ctx = SimpleNamespace(extra={}, job_id="j1")
    scorer = _stock_scorer_for(ctx, RecordingClient())  # type: ignore[arg-type]
    assert isinstance(scorer, VisionScorer)
    assert scorer.provider_id == "gemini"
    assert scorer.model == "gemini-3-flash-preview"
    assert scorer.secret_env == "GEMINI_API_KEY"


def test_vision_scorer_parses_gemini_candidates(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "gemini-test-key")
    content = json.dumps(
        {
            "scores": [
                {
                    "id": "42",
                    "what_i_see": "a green leaf with water droplets",
                    "footage_type": "live_action",
                    "color_mode": "color",
                    "score": 9,
                    "matches_topic": True,
                    "has_overlay_or_watermark": False,
                    "incidental_text": False,
                    "reason": "leaf",
                }
            ]
        }
    )

    class GeminiClient(RecordingClient):
        def request(self, method: str, url: str, **kwargs: Any) -> FakeCall:
            self.calls.append((method, url, kwargs.get("json_body")))
            if "pixabay" in url or url.endswith(".jpg"):
                return self.thumb
            return FakeCall(
                status=200,
                _json={"candidates": [{"content": {"parts": [{"text": content}]}}]},
            )

    vision = GeminiClient()
    scorer = VisionScorer(
        client=GeminiClient(),
        vision_client=vision,
        base_url="https://generativelanguage.googleapis.com/v1beta",
        secret_env="GEMINI_API_KEY",
        model="gemini-3-flash-preview",
        provider_id="gemini",
    )
    assert scorer.score("https://cdn.pixabay.com/thumb.jpg", ["green", "leaf"], clip_id="42") == 9.0
    assert ":generateContent" in vision.calls[0][1]


def test_unknown_vision_provider_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    from vp.failures import FailureType, PipelineFailure

    monkeypatch.setenv("VP_STOCK_VISION_PROVIDER", "claude")
    with pytest.raises(PipelineFailure) as exc:
        resolve_stock_vision_backend()
    assert exc.value.failure_type == FailureType.POLICY_BLOCKED


def test_stock_ocr_disabled_or_missing_tesseract(monkeypatch: pytest.MonkeyPatch) -> None:
    from vp.providers.pixabay import stock_video_has_burned_text

    monkeypatch.setenv("VP_STOCK_OCR", "0")
    assert stock_video_has_burned_text(b"not-a-real-mp4") is False
    monkeypatch.setenv("VP_STOCK_OCR", "1")
    monkeypatch.setattr("vp.providers.pixabay._tesseract_bin", lambda: None)
    assert stock_video_has_burned_text(b"not-a-real-mp4") is False
