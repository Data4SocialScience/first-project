"""Script visuals: per-line stock search hints that never enter narration."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ScriptWritingRequest
from vp.providers.ollama import OllamaCloudScript, clean_visuals
from vp.script_styles import load_script_style_guide

CONFIG = Path(__file__).resolve().parents[1] / "config"
WORDS = (
    "A barista pours hot water over fresh coffee grounds in a glass cup. "
    "Steam rises while a hand grinder turns coffee beans into powder."
)
LONG_VISUALS = [
    "one two three",
    "four five six",
    "seven eight nine",
    "ten eleven twelve",
    "thirteen fourteen fifteen",
    "sixteen seventeen eighteen",
]


def _make_ctx(
    tmp_path: Path,
    run_id: str,
    transport: httpx.BaseTransport,
    monkeypatch: pytest.MonkeyPatch,
) -> Any:
    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    monkeypatch.setenv("OLLAMA_API_KEY", "mock_ollama_key")
    (appr_dir / f"{run_id}.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 1000,
                "currency": "USD",
                "purpose": "Test script visuals",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    class FakeStageCtx:
        def __init__(self) -> None:
            self.run_id = run_id
            self.job_id = "job_test_visuals"
            self.tenant_id = "tenant_default"

    class FakeCtx:
        def __init__(self) -> None:
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = "job_test_visuals"
            self.tenant_id = "tenant_default"
            self.stage_ctx = FakeStageCtx()
            self.artifacts: dict[str, bytes] = {}

        def read_bytes(self, aid: str) -> bytes:
            return self.artifacts.get(aid, b"{}")

        def write_artifact(
            self,
            data: bytes,
            media_type=None,
            parent_ids=(),
            adapter_id=None,
            adapter_version=None,
            exact_params=None,
        ) -> ArtifactRef:
            aid = f"art_{len(self.artifacts) + 1}"
            self.artifacts[aid] = data
            return ArtifactRef(
                artifact_id=aid,
                tenant_id=self.tenant_id,
                object_key=f"tenant_default/{aid}.json",
                sha256="fake_sha",
                media_type=media_type or "application/json",
                schema_version="1",
                size_bytes=len(data),
                synthetic=True,
            )

    return FakeCtx()


def _script_reply(
    text: str = WORDS,
    visuals: Any = None,
    *,
    include_visuals: bool = True,
) -> dict[str, Any]:
    def segment(segment_id: str, kind: str) -> dict[str, Any]:
        seg: dict[str, Any] = {
            "segment_id": segment_id,
            "text": text,
            "target_duration_s": 10.0,
            "kind": kind,
            "source_ids": [],
            "is_opinion": False,
        }
        if include_visuals:
            seg["visuals"] = visuals
        return seg

    return {"segments": [segment("seg_1", "hook"), segment("seg_2", "narration")]}


def _run_script(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    run_id: str,
    seen: list[dict[str, Any]],
    replies: list[dict[str, Any]],
    style: str = "explainer",
) -> tuple[Any, Any]:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        seen.append(body)
        reply = replies[min(len(seen) - 1, len(replies) - 1)]
        return httpx.Response(200, json={"message": {"content": json.dumps(reply)}})

    ctx = _make_ctx(tmp_path, run_id, httpx.MockTransport(handler), monkeypatch)
    guide = load_script_style_guide(CONFIG, style, "en")
    brief: dict[str, Any] = {
        "topic": "Better coffee at home",
        "language": "en",
        "target_duration_s": 20,
        "script_style": style,
        "strict_checks": False,
    }
    brief_ref = ctx.write_artifact(json.dumps(brief).encode("utf-8"))
    req = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id="job_test_visuals",
        brief_ref=brief_ref,
        params={
            "urdu_chars_per_second": 12.0,
            "spoken_duration_tolerance_pct": 0.15,
            "style_guide": guide.text,
            "script_prompt_version": guide.prompt_version,
            "script_style": style,
        },
    )
    result = OllamaCloudScript(ctx).execute(req)
    return ctx, result


def test_clean_visuals_normalizes_and_limits_entries() -> None:
    assert clean_visuals(None) == ()
    assert clean_visuals("kitchen") == ()
    assert clean_visuals({"visuals": ["kitchen"]}) == ()
    assert clean_visuals([1, None, {"x": "y"}]) == ()
    assert clean_visuals([]) == ()

    raw = [
        "  RED   Cup  ",
        "red cup",
        "",
        "   ",
        "one two three four",
        "one two three four five",
        "Glass jar",
        42,
        "glass   jar",
    ]
    assert clean_visuals(raw) == ("red cup", "glass jar")


def test_clean_visuals_dedupes_in_order_and_caps_at_six() -> None:
    raw = [f"subject {index}" for index in range(8)]
    raw.insert(3, "subject 0")
    assert clean_visuals(raw) == tuple(f"subject {index}" for index in range(6))


def test_prompts_require_visuals_without_topic_specific_examples(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[dict[str, Any]] = []
    _, _ = _run_script(
        tmp_path,
        monkeypatch,
        run_id="run_visuals_prompt",
        seen=seen,
        replies=[_script_reply(visuals=["kitchen counter", "glass jar"])],
    )

    assert len(seen) == 1
    system = seen[0]["messages"][0]["content"]
    user = seen[0]["messages"][-1]["content"]
    assert OllamaCloudScript.VISUALS_RULE in system
    assert OllamaCloudScript.VISUALS_EXAMPLE in system
    assert "visuals" in user

    instruction = (OllamaCloudScript.VISUALS_RULE + " " + OllamaCloudScript.VISUALS_EXAMPLE).lower()
    for topic_word in ("coffee", "herb", "basil", "oil tanker", "hand grinder"):
        assert topic_word not in instruction


def test_visuals_are_parsed_and_missing_visuals_become_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[dict[str, Any]] = []
    _, result = _run_script(
        tmp_path,
        monkeypatch,
        run_id="run_visuals_parse",
        seen=seen,
        replies=[
            _script_reply(visuals=["  Kitchen   Counter ", "glass jar", "glass jar", "x y z a b"])
        ],
    )
    assert [seg.visuals for seg in result["segments"]] == [
        ("kitchen counter", "glass jar"),
        ("kitchen counter", "glass jar"),
    ]

    seen_invalid: list[dict[str, Any]] = []
    _, invalid_result = _run_script(
        tmp_path,
        monkeypatch,
        run_id="run_visuals_invalid",
        seen=seen_invalid,
        replies=[_script_reply(visuals="not a list")],
    )
    assert [seg.visuals for seg in invalid_result["segments"]] == [(), ()]

    seen_missing: list[dict[str, Any]] = []
    _, missing_result = _run_script(
        tmp_path,
        monkeypatch,
        run_id="run_visuals_missing",
        seen=seen_missing,
        replies=[_script_reply(include_visuals=False)],
    )
    assert [seg.visuals for seg in missing_result["segments"]] == [(), ()]


def test_length_repair_prompt_requires_visuals_and_keeps_previous_visuals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old_visuals = ["kitchen counter", "glass jar"]
    seen: list[dict[str, Any]] = []
    _, result = _run_script(
        tmp_path,
        monkeypatch,
        run_id="run_visuals_repair",
        seen=seen,
        replies=[
            _script_reply("Coffee tastes better.", visuals=old_visuals),
            _script_reply("Coffee tastes better. " * 6, include_visuals=False),
        ],
    )

    assert len(seen) == 2
    repair_system = seen[1]["messages"][0]["content"]
    repair_user = seen[1]["messages"][-1]["content"]
    assert "SCRIPT LENGTH REPAIR REQUIRED" in repair_user
    assert OllamaCloudScript.VISUALS_RULE in repair_system
    assert OllamaCloudScript.VISUALS_EXAMPLE in repair_system
    assert OllamaCloudScript.VISUALS_RULE in repair_user
    assert OllamaCloudScript.VISUALS_EXAMPLE in repair_user
    assert [seg.visuals for seg in result["segments"]] == [
        tuple(old_visuals),
        tuple(old_visuals),
    ]


def test_long_visuals_do_not_change_spoken_text_or_char_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen_empty: list[dict[str, Any]] = []
    ctx_empty, result_empty = _run_script(
        tmp_path,
        monkeypatch,
        run_id="run_visuals_short",
        seen=seen_empty,
        replies=[_script_reply(include_visuals=False)],
    )

    seen_long: list[dict[str, Any]] = []
    ctx_long, result_long = _run_script(
        tmp_path,
        monkeypatch,
        run_id="run_visuals_long",
        seen=seen_long,
        replies=[_script_reply(visuals=LONG_VISUALS)],
    )

    empty_segments = result_empty["segments"]
    long_segments = result_long["segments"]
    assert [seg.text for seg in long_segments] == [seg.text for seg in empty_segments]
    assert sum(len(seg.text) for seg in long_segments) == sum(
        len(seg.text) for seg in empty_segments
    )
    assert all(seg.visuals == tuple(LONG_VISUALS) for seg in long_segments)
    assert long_segments[0].visuals[0] not in long_segments[0].text

    empty_artifact = json.loads(ctx_empty.read_bytes("art_2").decode("utf-8"))
    long_artifact = json.loads(ctx_long.read_bytes("art_2").decode("utf-8"))
    assert [s["text"] for s in long_artifact["segments"]] == [
        s["text"] for s in empty_artifact["segments"]
    ]
