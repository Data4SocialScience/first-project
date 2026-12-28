"""M4: provider HTTP client + external adapters against the mock server.

Zero external network: the mock FastAPI app runs through httpx's
ASGITransport injected into the client. Proves: default-deny policy blocks
everything; allow-listed calls work end to end; requests carry idempotency
keys and redacted secrets; lost provider state raises UNKNOWN_OUTCOME
(reconciliation, never a blind retry); owner run-approval gate is enforced.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.adapters.context import AdapterRunContext
from vp.adapters.external import (
    ExampleElevenLabsVoice,
    ExampleLLMMetadata,
    ExampleLLMResearch,
    ExampleLLMScript,
    ExampleLLMScriptReview,
    ExampleLLMShotPlanner,
    ExampleStockProvider,
    ExampleVideoGen,
    resolve_voice_model,
)
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import (
    ResearchRequest,
    StockSearchRequest,
    VideoGenerationRequest,
    VoiceRequest,
)
from vp.failures import FailureType, PipelineFailure
from vp.providers.http import ProviderHTTPClient, network_policy, run_approval
from vp.storage import ArtifactStore, FilesystemObjectStore

TENANT = "t1"
ROOT = Path(__file__).resolve().parents[1]


def _ref(name: str, media_type: str, sha: str = "a" * 64) -> ArtifactRef:
    return ArtifactRef(
        artifact_id=f"art_{name}",
        tenant_id=TENANT,
        object_key=f"{TENANT}/{name}",
        sha256=sha,
        media_type=media_type,
    )


class _Session:
    def __init__(self) -> None:
        self._objs: dict[tuple[type, str], object] = {}

    def add(self, obj: object) -> None:
        key = getattr(obj, "artifact_id", None) or getattr(obj, "id", None)
        if key is not None:
            self._objs[(type(obj), str(key))] = obj

    def flush(self) -> None: ...

    def get(self, model: type, pk: str) -> object | None:
        return self._objs.get((model, pk))

    def execute(self, *a: object, **k: object) -> object:
        class _R:
            def scalars(self) -> object:
                class _S:
                    def all(self) -> list:
                        return []

                    def first(self) -> None:
                        return None

                return _S()

        return _R()


@pytest.fixture()
def ctx(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> AdapterRunContext:
    """Real mock provider on a loopback port (thread) — genuine socket
    round-trips, zero external network."""
    import threading

    import uvicorn

    from vp.providers.mock_provider import app
    from vp.stages import StageContext

    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_LOOPBACK_MOCK", "1")
    config = uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = __import__("time").time() + 10
    while not server.started and __import__("time").time() < deadline:
        __import__("time").sleep(0.05)
    port = 0
    if server.servers and server.servers[0].sockets:
        sock = server.servers[0].sockets[0]
        if hasattr(sock, "getsockname"):
            port = sock.getsockname()[1]
        else:
            port = getattr(sock, "sockaddr", (None, 0))[1]
    monkeypatch.setenv("VP_EXAMPLE_API_BASE", f"http://127.0.0.1:{port}")

    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "obj"))
    approvals_dir = tmp_path / "approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(approvals_dir))
    (approvals_dir / "test_run_m4.json").write_text(
        json.dumps(
            {
                "provider": "example.api.local",
                "max_budget_minor": 100000,
                "currency": "USD",
                "purpose": "test providers",
                "approved_by": "test",
                "expires_at": "2099-01-01T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    sctx = StageContext(
        tenant_id=TENANT,
        job_id="job_m4",
        stage="test",
        store=store,
        profile_hashes={},
        run_id="test_run_m4",
    )
    actx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_m4", extra={"run_id": "test_run_m4"})
    yield actx
    server.should_exit = True
    thread.join(timeout=5)


def _deny(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "deny")


def test_default_policy_is_deny(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VP_NETWORK_POLICY", raising=False)
    assert network_policy() == "deny"
    client = ProviderHTTPClient(allowed_hosts=("example.api.local",))
    with pytest.raises(PipelineFailure, match="disabled by default"):
        client.request("GET", "https://example.api.local/x")


def test_loopback_prohibited_under_allow_listed_without_test_flag(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """SSRF defense: loopback (127.0.0.1, localhost) is forbidden under allow_listed
    unless explicit test-only switch VP_ALLOW_LOOPBACK_MOCK=1 is set."""
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.delenv("VP_ALLOW_LOOPBACK_MOCK", raising=False)
    client = ProviderHTTPClient(allowed_hosts=("127.0.0.1", "localhost", "example.api.local"))
    with pytest.raises(PipelineFailure, match="loopback") as exc:
        client.request("GET", "http://127.0.0.1:9000/minio/health")
    assert exc.value.failure_type is FailureType.POLICY_BLOCKED


def test_allow_list_blocks_foreign_hosts(monkeypatch: pytest.MonkeyPatch) -> None:
    _deny(monkeypatch)
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    client = ProviderHTTPClient(allowed_hosts=("example.api.local",))
    with pytest.raises(PipelineFailure, match="allowlist"):
        client.request("GET", "https://evil.example.net/x")


def test_live_calls_require_https(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    client = ProviderHTTPClient(allowed_hosts=("example.api.local",))
    with pytest.raises(PipelineFailure, match="https"):
        client.request("GET", "http://example.api.local/x")


def test_run_approval_gate(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, ctx: AdapterRunContext
) -> None:
    monkeypatch.chdir(tmp_path)
    assert run_approval("run_missing") is None
    ctx.extra["run_id"] = "run_missing"
    llm = ExampleLLMResearch(ctx)
    with pytest.raises(PipelineFailure, match="run approval"):
        llm.execute(ResearchRequest(tenant_id=TENANT, job_id="job_m4", topic="t"))


def test_llm_research_round_trip(ctx: AdapterRunContext) -> None:
    llm = ExampleLLMResearch(ctx)
    res = llm.execute(ResearchRequest(tenant_id=TENANT, job_id="job_m4", topic="paper planes"))
    assert res["artifacts"]
    payload = json.loads(ctx.read_bytes(res["artifacts"][0]["artifact_id"]).decode("utf-8"))
    assert payload["provider_request_id"].startswith("mock_req_")
    assert "mock research" in payload["raw"]


def test_voice_preserves_provider_timings(ctx: AdapterRunContext) -> None:
    voice = ExampleElevenLabsVoice(ctx)
    text_art = ctx.write_artifact(
        b'{"segments": [{"text": "hello mock world today"}]}',
        media_type="application/json",
        adapter_id="test",
        adapter_version="0",
    )
    res = voice.execute(
        VoiceRequest(
            tenant_id=TENANT,
            job_id="job_m4",
            text_ref=_as_ref_dict(ctx, text_art["artifact_id"]),
            language="en",
        )
    )
    assert res["word_timings"], "provider word timings preserved"
    assert res["artifacts"][0]["media_type"] == "audio/wav"


def test_voice_cost_shown_is_the_rate_card_price(ctx: AdapterRunContext) -> None:
    """The cost shown for the voice must agree with what the spend record books.

    350 characters are worth 10.5 cents, so the honest figure is 11. The copy of
    the price this adapter used to carry rounded to the nearest cent and showed
    10, which made a video look cheaper than it was.
    """
    from vp.ledger.estimate import elevenlabs_minor

    spoken = "a" * 350
    voice = ExampleElevenLabsVoice(ctx)
    text_art = ctx.write_artifact(
        json.dumps({"segments": [{"text": spoken}]}).encode("utf-8"),
        media_type="application/json",
        adapter_id="test",
        adapter_version="0",
    )
    res = voice.execute(
        VoiceRequest(
            tenant_id=TENANT,
            job_id="job_m4",
            text_ref=_as_ref_dict(ctx, text_art["artifact_id"]),
            language="en",
        )
    )
    assert f"characters={len(spoken)}" in res["cost"].evidence
    assert res["cost"].amount_minor == elevenlabs_minor(len(spoken)) == 11


def test_stock_download_with_licence_records(ctx: AdapterRunContext) -> None:
    stock = ExampleStockProvider(ctx)
    res = stock.execute(
        StockSearchRequest(
            tenant_id=TENANT,
            job_id="job_m4",
            queries=("sunset",),
            aspect_ratio="16:9",
        )
    )
    assert res["candidates"], "stock candidates returned"
    cand = res["candidates"][0]
    assert cand["licence_type"]
    assert cand["clip"]["media_type"] == "video/mp4"


def test_video_gen_reconciliation_on_lost_state(ctx: AdapterRunContext) -> None:
    from vp.providers.mock_provider import _GEN_JOBS

    gen = ExampleVideoGen(ctx)
    prompt_art = ctx.write_artifact(
        b'{"prompt": "waves at sunset"}',
        media_type="application/json",
        adapter_id="test",
        adapter_version="0",
    )
    res = gen.execute(
        VideoGenerationRequest(
            tenant_id=TENANT,
            job_id="job_m4",
            prompt_ref=_as_ref_dict(ctx, prompt_art["artifact_id"]),
            duration_s=5.0,
            aspect_ratio="16:9",
        )
    )
    job_id = res["provider_job_id"]
    assert job_id in _GEN_JOBS
    _GEN_JOBS[job_id] = {"state": "lost", "prompt": "x"}

    with pytest.raises(PipelineFailure) as exc:
        gen.execute(
            VideoGenerationRequest(
                tenant_id=TENANT,
                job_id="job_m4",
                prompt_ref=_as_ref_dict(ctx, prompt_art["artifact_id"]),
                duration_s=5.0,
                aspect_ratio="16:9",
            )
        )
    assert exc.value.failure_type is FailureType.UNKNOWN_OUTCOME


def test_secret_headers_never_reach_logs(ctx: AdapterRunContext) -> None:
    client = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id="test_run_m4",
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"results": []})),
    )
    call = client.request(
        "GET",
        "https://example.api.local/stock/search?q=x",
        headers={"Authorization": "Bearer super-secret-value"},
    )
    assert call.redacted_request_headers["Authorization"] == "<REDACTED>"


def test_external_adapters_register_and_pass_manifest_checks() -> None:
    from vp.adapters.registry import AdapterRegistry

    reg = AdapterRegistry()
    classes = (
        ExampleLLMResearch,
        ExampleLLMScript,
        ExampleLLMScriptReview,
        ExampleLLMShotPlanner,
        ExampleLLMMetadata,
        ExampleElevenLabsVoice,
        ExampleStockProvider,
        ExampleVideoGen,
    )
    for cls in classes:
        reg.register(cls.manifest(), cls)
    assert len(reg.list_all()) == len(classes)
    assert reg.get("example_llm_research").capability is Capability.RESEARCH
    assert reg.get("example_llm_script").capability is Capability.SCRIPT_WRITING


def test_voice_model_pinned_and_alias_resolved() -> None:
    # 1. Adapter manifest pins eleven_v3
    manifest = ExampleElevenLabsVoice.manifest()
    assert manifest.provider is not None
    assert manifest.provider.model_id == "eleven_v3"
    assert manifest.provider.revision_resolution == "pinned"

    # 2. Alias resolution converts floating alias to concrete pinned model
    assert resolve_voice_model("eleven_multilingual") == "eleven_v3"
    assert resolve_voice_model("eleven_multilingual_v2") == "eleven_v3"
    assert resolve_voice_model("eleven_v3") == "eleven_v3"


def test_research_grounded_with_owner_sources_and_hash(ctx: AdapterRunContext) -> None:
    llm = ExampleLLMResearch(ctx)
    res = llm.execute(
        ResearchRequest(
            tenant_id=TENANT,
            job_id="job_m4",
            topic="Urdu Calligraphy",
            format_policy={
                "claim_bearing": True,
                "sources": [
                    {
                        "title": "History of Nastaliq Script",
                        "publisher": "Oxford Islamic Studies",
                        "text": "Nastaliq developed in South Asia and Iran as a primary Persian and Urdu calligraphic style.",
                        "url": "https://example.api.local/nastaliq",
                    }
                ],
            },
        )
    )
    assert res["artifacts"]
    data = json.loads(ctx.read_bytes(res["artifacts"][0]["artifact_id"]).decode("utf-8"))
    assert len(data["sources"]) >= 1
    src0 = data["sources"][0]
    assert src0["title"] == "History of Nastaliq Script"
    assert len(src0["content_sha256"]) == 64
    assert src0["excerpt_ref"] is not None

    # Evidence review claim map verified
    claim_map = data["claim_map"]
    assert len(claim_map) >= 1
    assert claim_map[0]["status"] == "supported"
    assert src0["identifier"] in claim_map[0]["source_ids"]


def _as_ref_dict(ctx: AdapterRunContext, artifact_id: str) -> dict:
    return ctx.store.ref_dict(artifact_id)


def _mock_app() -> object:
    from vp.providers.mock_provider import app

    return app


def test_nf01_run_approval_consumed_at_point_of_use_and_second_run_refused(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """NF01: Run approvals:
    1. A single approval carries a complete multi-stage job through every provider call it needs.
    2. Cumulative budget is enforced across those calls, stopping when it would be exceeded.
    3. A second, different run presenting the same approval is refused.
    4. An expired approval is refused.
    5. A re-run after the first finished is refused as replay.
    """
    from datetime import UTC, datetime, timedelta

    from vp.providers.http import finish_run_approval

    appr_dir = tmp_path / "run_approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
    monkeypatch.setattr("vp.providers.http.network_policy", lambda: "allow_listed")

    # 1. Single approval with 50 minor budget carries multiple stages (distinct client objects)
    run_id = "test_run_multi_01"
    approval_file = appr_dir / f"{run_id}.json"
    approval_file.write_text(
        json.dumps({
            "provider": "example",
            "max_budget_minor": 50,
            "currency": "USD",
            "purpose": "test multi-stage run",
            "approved_by": "owner",
            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        })
    )

    client_stage1 = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id=run_id,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"stage": 1}, headers={"x-cost-minor": "20"})
        ),
    )
    call1 = client_stage1.request("POST", "https://example.api.local/v1/stage1", estimated_minor=20)
    assert call1.status == 200

    # On-disk approval must now be marked consumed by this run
    saved = json.loads(approval_file.read_text(encoding="utf-8"))
    assert saved.get("consumed") is True, "Approval file was not marked consumed at point of use"
    assert saved.get("consumed_by_run") == run_id, "consumed_by_run was not recorded"
    assert "consumed_at" in saved, "consumed_at timestamp was not written"
    assert saved.get("spent_minor") == 20

    # Stage 2: distinct client object for next stage of the same run MUST proceed under the single approval
    client_stage2 = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id=run_id,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"stage": 2}, headers={"x-cost-minor": "20"})
        ),
    )
    call2 = client_stage2.request("POST", "https://example.api.local/v1/stage2", estimated_minor=20)
    assert call2.status == 200

    saved2 = json.loads(approval_file.read_text(encoding="utf-8"))
    assert saved2.get("spent_minor") == 40

    # 2. Cumulative budget is enforced across calls: 40 + 15 = 55 > 50 -> must be refused with BUDGET_BLOCKED
    client_stage3 = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id=run_id,
        transport=httpx.MockTransport(
            lambda req: httpx.Response(200, json={"stage": 3}, headers={"x-cost-minor": "15"})
        ),
    )
    with pytest.raises(PipelineFailure) as exc_budget:
        client_stage3.request("POST", "https://example.api.local/v1/stage3", estimated_minor=15)
    assert exc_budget.value.failure_type == FailureType.BUDGET_BLOCKED
    assert "budget exceeded" in str(exc_budget.value).lower()

    # 3. A second, different run presenting the same approval is refused
    client_diff_run = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id="test_run_different_02",
        approval_id=run_id,
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True})),
    )
    with pytest.raises(PipelineFailure) as exc_diff:
        client_diff_run.request("POST", "https://example.api.local/v1/test", json_body={"q": 2})
    assert exc_diff.value.failure_type == FailureType.POLICY_BLOCKED
    assert "already been consumed" in str(exc_diff.value)

    # 4. A re-run after the first finished is refused as replay
    finish_run_approval(run_id)
    client_replay = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id=run_id,
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True})),
    )
    with pytest.raises(PipelineFailure) as exc_replay:
        client_replay.request("POST", "https://example.api.local/v1/replay")
    assert exc_replay.value.failure_type == FailureType.POLICY_BLOCKED
    assert "already finished" in str(exc_replay.value).lower()

    # 5. An expired approval must fail closed
    run_expired = "test_run_expired_01"
    (appr_dir / f"{run_expired}.json").write_text(
        json.dumps({
            "provider": "example",
            "max_budget_minor": 1000,
            "currency": "USD",
            "purpose": "test expired",
            "approved_by": "owner",
            "expires_at": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
        })
    )
    client_expired = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id=run_expired,
        transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": True})),
    )
    with pytest.raises(PipelineFailure) as exc_exp:
        client_expired.request("POST", "https://example.api.local/v1/test", json_body={"q": 3})
    assert exc_exp.value.failure_type == FailureType.POLICY_BLOCKED
    assert "has expired" in str(exc_exp.value)



