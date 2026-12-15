"""Script prompts must require filmable lines (visible object, person, or action)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import ScriptWritingRequest
from vp.providers.ollama import OllamaCloudScript
from vp.script_styles import load_script_style_guide

CONFIG = Path(__file__).resolve().parents[1] / "config"
FILMABLE_PHRASE = "visible object, person, or action"
WORDS = (
    "A barista pours hot water over fresh coffee grounds in a glass cup. "
    "Steam rises while a hand grinder turns coffee beans into powder."
)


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
                "purpose": "Test script filmable lines",
                "approved_by": "owner",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )

    class FakeStageCtx:
        def __init__(self) -> None:
            self.run_id = run_id
            self.job_id = "job_test_filmable"
            self.tenant_id = "tenant_default"

    class FakeCtx:
        def __init__(self) -> None:
            self.extra = {"http_transport": transport, "run_id": run_id}
            self.job_id = "job_test_filmable"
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


def _script_reply(text: str = WORDS) -> dict[str, Any]:
    return {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": text,
                "target_duration_s": 10.0,
                "kind": "hook",
                "source_ids": [],
                "is_opinion": False,
            },
            {
                "segment_id": "seg_2",
                "text": text,
                "target_duration_s": 10.0,
                "kind": "narration",
                "source_ids": [],
                "is_opinion": False,
            },
        ]
    }


def _request_for(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    run_id: str,
    seen: list[dict[str, Any]],
    style: str,
    replies: list[dict[str, Any]],
    brief_extra: dict[str, Any] | None = None,
) -> Any:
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
        **(brief_extra or {}),
    }
    brief_ref = ctx.write_artifact(json.dumps(brief).encode("utf-8"))
    req = ScriptWritingRequest(
        tenant_id="tenant_default",
        job_id="job_test_filmable",
        brief_ref=brief_ref,
        params={
            "urdu_chars_per_second": 12.0,
            "spoken_duration_tolerance_pct": 0.15,
            "style_guide": guide.text,
            "script_prompt_version": guide.prompt_version,
            "script_style": style,
        },
    )
    return ctx, req


@pytest.mark.parametrize("style", ["news", "explainer", "marketing"])
def test_script_prompt_requires_filmable_lines_for_every_style(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, style: str
) -> None:
    seen: list[dict[str, Any]] = []
    ctx, req = _request_for(
        tmp_path,
        monkeypatch,
        run_id=f"run_filmable_{style}",
        seen=seen,
        style=style,
        replies=[_script_reply()],
    )

    OllamaCloudScript(ctx).execute(req)

    assert len(seen) == 1
    system = seen[0]["messages"][0]["content"]
    assert FILMABLE_PHRASE in system
    assert "stock footage could show" in system
    assert "do not change facts or claims" in system


def test_length_repair_prompt_keeps_filmable_line_rule(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[dict[str, Any]] = []
    ctx, req = _request_for(
        tmp_path,
        monkeypatch,
        run_id="run_filmable_repair",
        seen=seen,
        style="explainer",
        replies=[
            _script_reply("Coffee tastes better."),
            _script_reply("Coffee tastes better. " * 6),
        ],
    )

    OllamaCloudScript(ctx).execute(req)

    assert len(seen) == 2
    repair_system = seen[1]["messages"][0]["content"]
    repair_user = seen[1]["messages"][-1]["content"]
    assert "SCRIPT LENGTH REPAIR REQUIRED" in repair_user
    assert FILMABLE_PHRASE in repair_system
    assert FILMABLE_PHRASE in repair_user


def test_filmable_rule_has_no_copyable_example_and_limits_objects_to_sources() -> None:
    """Run job_a679473beabb copied the old example line into the script, adding an
    unsourced 'hand grinder' that the lengthen check rejected."""
    rule = OllamaCloudScript.FILMABLE_LINE_RULE
    assert "hand grinder" not in rule
    assert "only from the saved excerpts, the offer facts, or the current script" in rule
    assert "never introduce a new tool, product, person, or place" in rule
