"""P2 remediation tests (F11, F20, F15, F17, F16, F18, F19, F21, F22-F27).
Rule 1: Failing test first.
Rule 3: Never fix by weakening.
"""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from vp.remote_gpu.service import create_pod_app


def test_f11_remote_gpu_path_traversal_and_token_security(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """F11: Remote GPU pod service must:
    1. Reject job IDs and artifact names that escape the work directory (path traversal).
    2. Refuse to use an insecure committed default token 'mock-gpu-token'.
    3. Measure real GPU compute seconds rather than computing 0.45 * duration.
    """
    # 1. Reject committed default token
    monkeypatch.delenv("VP_REMOTE_GPU_TOKEN", raising=False)
    with pytest.raises(ValueError, match=r"auth_token or VP_REMOTE_GPU_TOKEN must be configured"):
        create_pod_app(auth_token=None, storage_root=tmp_path / "pod_jobs")

    # Setup pod app with explicit token and safe storage root
    work_dir = tmp_path / "pod_jobs"
    pod_app = create_pod_app(auth_token="secure-test-token-123", storage_root=work_dir)

    with TestClient(pod_app) as client:
        headers = {"Authorization": "Bearer secure-test-token-123"}

        # 2. Path traversal rejection on submit
        res_post = client.post(
            "/jobs",
            headers=headers,
            json={
                "job_id": "..",
                "model_id": "open-footage-v1",
                "model_revision": "rev_footage_20260901",
                "capability": "video_gen",
                "payload": {"duration_s": 5.0},
            },
        )
        assert res_post.status_code == 400, (
            f"Expected 400 Bad Request on job_id '..', got {res_post.status_code}: {res_post.text}"
        )
        assert (
            "path traversal" in res_post.text.lower() or "invalid job_id" in res_post.text.lower()
        )

        # Path traversal on artifact get
        res_get = client.get("/jobs/%2E%2E/artifacts/victim.txt", headers=headers)
        assert res_get.status_code == 400, (
            f"Expected 400 Bad Request on path traversal get, got {res_get.status_code}: {res_get.text}"
        )

        # Path traversal on delete
        res_del = client.delete("/jobs/%2E%2E", headers=headers)
        assert res_del.status_code == 400, (
            f"Expected 400 Bad Request on path traversal delete, got {res_del.status_code}: {res_del.text}"
        )

        # 3. Measured GPU-seconds (not 0.45 * duration_s)
        # For duration 10.0s, old code gave exactly 4.500s. Measured time must be recorded from actual execution.
        res_valid = client.post(
            "/jobs",
            headers=headers,
            json={
                "job_id": "valid_job_1",
                "model_id": "open-footage-v1",
                "model_revision": "rev_footage_20260901",
                "capability": "video_gen",
                "payload": {"duration_s": 10.0},
            },
        )
        assert res_valid.status_code == 202
        status_res = client.get("/jobs/valid_job_1", headers=headers)
        assert status_res.status_code == 200
        gpu_secs = status_res.json()["gpu_seconds"]
        assert isinstance(gpu_secs, (int, float)), f"Expected numeric gpu_seconds, got {gpu_secs}"
        assert gpu_secs > 0.0, f"Expected positive measured GPU seconds, got {gpu_secs}"
        assert gpu_secs != 4.5, f"GPU seconds was hardcoded to 0.45 * duration: {gpu_secs}"


def test_f20_render_timeout_scales_with_duration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """F20: FFmpegRenderer must scale timeout with timeline duration rather than hardcoding 300.0s."""
    from vp.adapters.builtins.render_adapters import FFmpegRenderer
    from vp.adapters.context import AdapterRunContext, StageContext
    from vp.contracts.capabilities import RenderRequest
    from vp.domain.timeline import Timeline
    from vp.storage import ArtifactStore, FilesystemObjectStore

    # Mock execute_plan to capture timeout_s
    captured_timeout: list[float] = []

    def mock_execute_plan(plan, timeout_s=300.0):
        captured_timeout.append(timeout_s)
        Path(plan.args[-1]).write_bytes(b"dummy_rendered_bytes")

    monkeypatch.setattr("vp.adapters.builtins.render_adapters.execute_plan", mock_execute_plan)
    monkeypatch.setattr(
        "vp.adapters.builtins.render_adapters.probe_or_raise",
        lambda p: type("Probe", (), {"width": 1920, "height": 1080, "duration_s": 480.0})(),
    )

    # Create dummy 480s (8 min) timeline
    tl = Timeline.model_validate(
        {
            "timeline_id": "tl_480",
            "job_id": "job_480",
            "tenant_id": "t",
            "version": 1,
            "fps": 30,
            "width": 1920,
            "height": 1080,
            "aspect_ratio": "16:9",
            "audio_sample_rate": 48000,
            "tracks": [],
            "video_clips": [],
            "audio_clips": [],
            "caption_clips": [],
            "transitions": [],
            "duration_s": 480.0,
        }
    )

    from vp.db.session import make_engine, session_scope

    db_path = tmp_path / "test.db"
    engine = make_engine(f"sqlite:///{db_path}")
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    from vp.cli import ROOT

    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
    alembic_command.upgrade(cfg, "head")

    try:
        with session_scope(engine) as session:
            store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objects"))
            tl_art = store.put(
                tenant_id="t",
                job_id="job_480",
                data=tl.model_dump_json().encode(),
                media_type="application/json",
            )
            req = RenderRequest(
                tenant_id="t",
                job_id="job_480",
                timeline_ref=store.ref_dict(tl_art.artifact_id),
                preset="master",
                format="long_form",
            )
            ctx = AdapterRunContext(
                stage_ctx=StageContext("t", "job_480", "render", store, {}), stage_run_id="run_rend"
            )
            renderer = FFmpegRenderer(ctx=ctx)
            renderer.execute(req)

            assert len(captured_timeout) == 1
            # Exact formula min(5400.0, max(600.0, duration * 4.0)): 480s * 4 = 1920.0s
            assert captured_timeout[0] == 1920.0, (
                f"Expected 1920.0s timeout for 480s render, got {captured_timeout[0]}"
            )
    finally:
        engine.dispose()


def test_f15_logging_redaction_and_headers() -> None:
    """F15: Log redaction must not raise re.error, must redact credentials in strings and dicts,
    and HTTP header redaction must catch xi-api-key, x-api-key, and x-goog-api-key."""
    from vp.observability import _redact
    from vp.providers.http import _REDACT_KEYS

    # 1. Must not raise re.error: invalid group reference
    plain = "This is ordinary log text."
    assert _redact(plain) == plain

    # 2. Credential redaction in text
    prefix = "sk-" + "ant-"
    secret_text = f"Bearer {prefix}api03-1234567890abcdef"
    redacted = _redact(secret_text)
    assert prefix not in redacted
    assert "<REDACTED>" in redacted

    # 3. Header redaction regex must match provider key headers
    assert _REDACT_KEYS.search("xi-api-key"), "xi-api-key was not matched by _REDACT_KEYS"
    assert _REDACT_KEYS.search("x-api-key"), "x-api-key was not matched by _REDACT_KEYS"
    assert _REDACT_KEYS.search("x-goog-api-key"), "x-goog-api-key was not matched by _REDACT_KEYS"
    assert _REDACT_KEYS.search("Authorization"), "Authorization was not matched by _REDACT_KEYS"


def test_f17_ledger_daily_cap_trips_kill_switch_and_no_double_counting(tmp_path: Path) -> None:
    """F17: When daily spend cap is breached, kill switch must be ENABLED in the DB.
    Settled spend must not be double counted."""
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    from vp.cli import ROOT
    from vp.db.models import Job, LedgerEntry
    from vp.db.session import make_engine, session_scope
    from vp.failures import PipelineFailure
    from vp.ledger.service import LedgerService
    from vp.profiles.targets import load_targets_document, resolve_targets

    db_path = tmp_path / "test.db"
    url = f"sqlite:///{db_path}"
    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    alembic_command.upgrade(cfg, "head")

    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            targets = resolve_targets(
                load_targets_document(ROOT / "config" / "targets.yaml"), fmt="long_form"
            )
            led = LedgerService(session, targets)

            # 1. No double counting: reserve 500 -> submit -> settle 500
            session.add(Job(id="job_p1", tenant_id="t_def", format="long_form"))
            session.flush()
            e = led.estimate(
                tenant_id="t_def",
                job_id="job_p1",
                provider_id="prov",
                estimated_minor=500,
                currency="USD",
                idempotency_key="key1",
            )
            led.reserve(e.id)
            led.submit(e.id)
            led.settle(e.id, actual_minor=500, evidence="test")
            session.flush()

            # Must equal 500, NOT 1000
            committed = led.committed_for_job("t_def", "job_p1")
            assert committed == 500, f"Settled spend was double counted: {committed} != 500"

            # 2. Daily cap breach must actually trip the kill switch
            session.add(Job(id="job_other", tenant_id="t_def", format="long_form"))
            session.add(Job(id="job_daily", tenant_id="t_def", format="long_form"))
            # Pre-load near daily cap (7500 minor across jobs)
            session.add(
                LedgerEntry(
                    id="led_near_cap",
                    tenant_id="t_def",
                    job_id="job_other",
                    provider_id="other",
                    idempotency_key="pre",
                    state="SETTLED",
                    estimated_minor=0,
                    reserved_minor=0,
                    settled_minor=7450,
                    day=led._today(),
                )
            )
            session.flush()

            e_breach = led.estimate(
                tenant_id="t_def",
                job_id="job_daily",
                provider_id="prov",
                estimated_minor=100,
                currency="USD",
                idempotency_key="key_breach",
            )
            with pytest.raises(PipelineFailure, match=r"global daily spend cap exceeded"):
                led.reserve(e_breach.id)

            # Assert kill switch is TRIPPED in DB
            assert led.kill_switch_enabled() is True, (
                "Kill switch was not enabled after daily cap breach!"
            )
    finally:
        engine.dispose()


def test_f16_avatar_benchmark_narration_audio_and_status(tmp_path: Path) -> None:
    """F16: Avatar benchmark must generate valid audio (not 1KB of zeros) and status must not be hardcoded PASS."""
    from vp.adapters.registry import AdapterRegistry
    from vp.benchmark.avatar import run_benchmark
    from vp.storage import FilesystemObjectStore

    class MockFailingAvatar:
        @classmethod
        def manifest(cls):
            from vp.adapters.manifest import AdapterManifest, LicenceInfo
            from vp.contracts.base import Capability

            return AdapterManifest(
                adapter_id="failing_avatar",
                version="1.0.0",
                capability=Capability.AVATAR,
                supported_contract_versions=("1",),
                deterministic=True,
                licences=LicenceInfo(code="Apache-2.0", commercial_use_status="cleared"),
            )

        def __init__(self, ctx=None):
            self.ctx = ctx

        def execute(self, req):
            # Returns empty/invalid video
            return {"video": {"artifact_id": "", "size_bytes": 0}, "status": "FAIL"}

    # 1. Narration audio must be real 48kHz mono 16-bit PCM WAV, not 1KB of zeros
    from vp.benchmark.avatar import generate_narration_audio

    wav_bytes = generate_narration_audio(1.0)
    assert wav_bytes.startswith(b"RIFF"), "Generated audio missing RIFF header"
    assert b"WAVEfmt " in wav_bytes, "Generated audio missing WAVEfmt chunk"
    assert len(wav_bytes) >= 44 + 48000 * 2, (
        f"Audio byte length {len(wav_bytes)} too short for 1s 48kHz 16-bit mono"
    )

    # 2. Status discrimination: failing adapter yields FAIL
    reg = AdapterRegistry()
    reg.register(MockFailingAvatar.manifest(), MockFailingAvatar)

    store = FilesystemObjectStore(tmp_path / "objs")
    res = run_benchmark(
        reg,
        store,
        adapter_ids=["failing_avatar"],
        take_durations=[1],
        aspect_ratios=["16:9"],
        output_dir=tmp_path / "avatar_bench",
        db_path=tmp_path / "b.db",
    )

    take = res["takes"][0]
    assert take["status"] == "FAIL", f"Benchmark hardcoded status PASS on failure: {take}"


def test_f18_review_edits_invalidate_approvals_and_support_treatments(tmp_path: Path) -> None:
    """F18: Applying a review edit must invalidate prior approvals, and allow anchor/treatment edits."""
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    from vp.cli import ROOT
    from vp.db.models import Approval, Job, TimelineVersionRow
    from vp.db.session import make_engine, session_scope
    from vp.domain.timeline import Timeline
    from vp.review import EditRequest, apply_edit

    db_path = tmp_path / "test.db"
    url = f"sqlite:///{db_path}"
    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    alembic_command.upgrade(cfg, "head")

    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            job_id = "job_rev_test"
            session.add(Job(id=job_id, tenant_id="t", state="waiting_approval_2"))
            tl = Timeline.model_validate(
                {
                    "timeline_id": "tl_1",
                    "job_id": job_id,
                    "tenant_id": "t",
                    "version": 1,
                    "fps": 30,
                    "width": 1920,
                    "height": 1080,
                    "aspect_ratio": "16:9",
                    "audio_sample_rate": 48000,
                    "tracks": [{"track_id": "V1", "kind": "video"}],
                    "video_clips": [
                        {
                            "clip_id": "c1",
                            "track_id": "V1",
                            "insert_id": "ins_1",
                            "artifact": {
                                "artifact_id": "a1",
                                "tenant_id": "t",
                                "object_key": "k",
                                "sha256": "0" * 64,
                                "media_type": "video/mp4",
                                "schema_version": "1",
                                "size_bytes": 1,
                                "synthetic": True,
                            },
                            "source_in_s": 0.0,
                            "source_out_s": 5.0,
                            "timeline_start_s": 0.0,
                            "crop_fit": {"mode": "cover", "rect": None},
                            "kind": "video",
                            "is_pinned_insert": True,
                        }
                    ],
                    "audio_clips": [],
                    "caption_clips": [],
                    "transitions": [],
                    "duration_s": 5.0,
                    "pinned_inserts": [
                        {
                            "insert_id": "ins_1",
                            "anchor": {"kind": "script_segment", "segment_id": "seg_1"},
                            "treatment": {"placement": "full_frame"},
                            "media": {
                                "artifact_id": "a1",
                                "tenant_id": "t",
                                "object_key": "k",
                                "sha256": "0" * 64,
                                "media_type": "video/mp4",
                                "schema_version": "1",
                                "size_bytes": 1,
                                "synthetic": True,
                            },
                            "realized_clip_id": "c1",
                        }
                    ],
                }
            )
            session.add(
                TimelineVersionRow(
                    id="tlv_1",
                    tenant_id="t",
                    job_id=job_id,
                    version=1,
                    timeline_hash="hash1",
                    content_json=tl.model_dump(mode="json"),
                )
            )
            appr = Approval(
                id="appr_1",
                tenant_id="t",
                job_id=job_id,
                kind="approval1",
                decision="approved",
                decided_by="owner",
            )
            session.add(appr)
            session.flush()

            # Apply edit to update treatment for pinned insert
            req = EditRequest(
                clip_id="c1", op="treatment", new_treatment={"placement": "pip", "fit": "blur_fill"}
            )
            outcome = apply_edit(session, job_id=job_id, req=req)

            assert outcome.version_row.version == 2
            # Approval must now be invalidated/superseded
            session.expire_all()
            reloaded_appr = session.get(Approval, "appr_1")
            assert reloaded_appr.decision in ("superseded", "invalidated"), (
                f"Approval was not invalidated: {reloaded_appr.decision}"
            )
    finally:
        engine.dispose()


def test_f19_vertical_reframing_preserves_blur_fill() -> None:
    """F19: FakeReframing must preserve declared 'blur_fill' crop_fit on inserts rather than overwriting with 'reframe'."""
    from vp.adapters.builtins.edit_adapters import FakeReframing
    from vp.adapters.context import AdapterRunContext, StageContext
    from vp.contracts.capabilities import ReframingRequest, ReframingResult
    from vp.domain.timeline import Timeline
    from vp.storage import ArtifactStore, FilesystemObjectStore

    tl = Timeline.model_validate(
        {
            "timeline_id": "tl_1",
            "job_id": "job_1",
            "tenant_id": "t",
            "version": 1,
            "fps": 30,
            "width": 1920,
            "height": 1080,
            "aspect_ratio": "16:9",
            "audio_sample_rate": 48000,
            "tracks": [{"track_id": "V1", "kind": "video"}],
            "video_clips": [
                {
                    "clip_id": "c1",
                    "track_id": "V1",
                    "artifact": {
                        "artifact_id": "a1",
                        "tenant_id": "t",
                        "object_key": "k",
                        "sha256": "0" * 64,
                        "media_type": "video/mp4",
                        "schema_version": "1",
                        "size_bytes": 1,
                        "synthetic": True,
                    },
                    "source_in_s": 0.0,
                    "source_out_s": 5.0,
                    "timeline_start_s": 0.0,
                    "crop_fit": {"mode": "blur_fill", "rect": None},
                    "kind": "still",
                }
            ],
            "audio_clips": [],
            "caption_clips": [],
            "transitions": [],
            "duration_s": 5.0,
        }
    )

    with tempfile.TemporaryDirectory() as td:
        from vp.db.session import make_engine, session_scope
        from vp.ledger.service import LedgerService

        db_path = (Path(td) / "test.db").as_posix()
        engine = make_engine(f"sqlite:///{db_path}")
        from alembic import command as alembic_command
        from alembic.config import Config as AlembicConfig

        from vp.cli import ROOT

        cfg = AlembicConfig(str(ROOT / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path}")
        alembic_command.upgrade(cfg, "head")

        try:
            with session_scope(engine) as session:
                store = ArtifactStore(session, FilesystemObjectStore(Path(td) / "objs"))
                art = store.put(
                    tenant_id="t",
                    job_id="job_1",
                    data=tl.model_dump_json().encode(),
                    media_type="application/json",
                )
                req = ReframingRequest(
                    tenant_id="t",
                    job_id="job_1",
                    timeline_ref=store.ref_dict(art.artifact_id),
                    target_aspect="9:16",
                )
                ctx = AdapterRunContext(
                    stage_ctx=StageContext("t", "job_1", "reframe", store, {}),
                    stage_run_id="run_ref",
                )
                reframe = FakeReframing(ctx=ctx)
                raw = reframe.execute(req)
                res = ReframingResult.model_validate(raw)

                # Check resulting timeline
                derived_art = res.artifacts[0]
                derived_tl = Timeline.model_validate_json(store.get_bytes(derived_art.artifact_id))
                c = derived_tl.video_clips[0]
                assert c.crop_fit.mode == "blur_fill", (
                    f"blur_fill was overwritten by reframe: {c.crop_fit.mode}"
                )
        finally:
            engine.dispose()
            LedgerService.clear_registry()


def test_f21_stock_query_url_encoding(monkeypatch: pytest.MonkeyPatch) -> None:
    """F21: Stock adapter query must be URL-encoded so '&' and '#' are not mangled."""
    import httpx

    from vp.adapters.context import AdapterRunContext
    from vp.adapters.external import ExampleStockProvider
    from vp.contracts.capabilities import StockSearchRequest
    from vp.ledger.service import LedgerService

    LedgerService.clear_registry()

    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    monkeypatch.setenv("VP_ALLOW_LOOPBACK_MOCK", "1")
    monkeypatch.setattr(
        "vp.providers.http.run_approval",
        lambda r: {
            "provider": "example.api.local",
            "max_budget_minor": 1000,
            "currency": "USD",
            "purpose": "test stock",
            "approved_by": "test",
        },
    )

    seen_urls: list[str] = []

    def mock_transport(req: httpx.Request) -> httpx.Response:
        seen_urls.append(str(req.url))
        return httpx.Response(200, json={"results": []})

    ctx = AdapterRunContext(
        stage_ctx=type(
            "Ctx", (), {"run_id": "r1", "job_id": "j1", "tenant_id": "t", "artifact_store": None}
        )(),
        stage_run_id="run_stock",
        extra={"http_transport": httpx.MockTransport(mock_transport), "run_id": "r1"},
    )
    stock = ExampleStockProvider(ctx=ctx)
    stock.execute(
        StockSearchRequest(
            tenant_id="t",
            job_id="j1",
            queries=("Karachi & harbour #sunset",),
            aspect_ratio="16:9",
            max_candidates=1,
        )
    )

    assert len(seen_urls) >= 1
    # 1. Check that query parameters are URL-encoded ('%26' and '%23')
    url = seen_urls[0]
    assert "%26" in url or "Karachi+%26" in url, (
        f"Ampersand was not URL-encoded in stock query: {url}"
    )
    assert "%23" in url or "%23sunset" in url, (
        f"Hash symbol was not URL-encoded in stock query: {url}"
    )

    # 2. Reject clip with missing / 'unknown' licence and 403 HTML error bodies (§5.7, F21)
    def mock_bad_transport(req: httpx.Request) -> httpx.Response:
        if "search" in str(req.url):
            return httpx.Response(
                200,
                json={
                    "results": [
                        {"id": "s_bad_lic", "download_path": "/dl/bad", "licence_type": "unknown"},
                        {"id": "s_403", "download_path": "/dl/403", "licence_type": "CC0"},
                    ]
                },
            )
        if "/dl/bad" in str(req.url):
            return httpx.Response(200, content=b"\x00" * 64)
        if "/dl/403" in str(req.url):
            return httpx.Response(403, text="<html>Forbidden</html>")
        return httpx.Response(404)

    ctx_bad = AdapterRunContext(
        stage_ctx=type(
            "Ctx", (), {"run_id": "r1", "job_id": "j1", "tenant_id": "t", "artifact_store": None}
        )(),
        stage_run_id="run_stock",
        extra={"http_transport": httpx.MockTransport(mock_bad_transport), "run_id": "r1"},
    )
    res_bad = ExampleStockProvider(ctx=ctx_bad).execute(
        StockSearchRequest(
            tenant_id="t", job_id="j1", queries=("test",), aspect_ratio="16:9", max_candidates=2
        )
    )
    # Must reject both: no unknown licence candidates, no 403 HTML artifacts
    assert len(res_bad["candidates"]) == 0, (
        f"Unlicensed or error candidates were accepted: {res_bad['candidates']}"
    )
    assert len(res_bad["artifacts"]) == 0, (
        f"403 error page was stored as artifact: {res_bad['artifacts']}"
    )


def test_f24_cross_job_cache_hits() -> None:
    """F24: content_view must exclude job_id and run_id so identical requests across different jobs share cache keys."""
    from vp.contracts.capabilities import ResearchRequest
    from vp.hashing import canonical_hash
    from vp.stages import content_view

    req1 = ResearchRequest(tenant_id="t", job_id="job_alpha", topic="History of Print")
    req2 = ResearchRequest(tenant_id="t", job_id="job_beta", topic="History of Print")

    view1 = content_view(req1.model_dump(mode="json"))
    view2 = content_view(req2.model_dump(mode="json"))

    assert "job_id" not in view1, f"job_id was not stripped by content_view: {view1}"
    assert canonical_hash(view1) == canonical_hash(view2), (
        "Cross-job cache keys differ due to unstripped job metadata"
    )


def test_f26_recursive_deletion_traversal(tmp_path: Path) -> None:
    """F26: descendants_exclusively_owned must recursively traverse multi-level exclusive child trees."""
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    from vp.cli import ROOT
    from vp.db.models import LineageEdgeRow
    from vp.db.session import make_engine, session_scope
    from vp.storage import ArtifactStore, FilesystemObjectStore

    db_path = tmp_path / "test.db"
    url = f"sqlite:///{db_path}"
    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    alembic_command.upgrade(cfg, "head")

    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            # Tree: A -> B -> C (all exclusively owned)
            session.add(LineageEdgeRow(parent_id="A", child_id="B"))
            session.add(LineageEdgeRow(parent_id="B", child_id="C"))
            session.flush()

            store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objs"))
            desc = store.descendants_exclusively_owned("A")
            assert set(desc) == {"B", "C"}, f"Grandchild C was not recursively traversed: {desc}"

            # Shared parent: D -> C (C is now also a child of D, so C is NO LONGER exclusively owned by A)
            session.add(LineageEdgeRow(parent_id="D", child_id="C"))
            session.flush()

            desc_shared = store.descendants_exclusively_owned("A")
            assert set(desc_shared) == {"B"}, (
                f"C is shared with D; expected only {{'B'}}, got {desc_shared}"
            )
    finally:
        engine.dispose()


def test_f27_build_brief_is_verbatim() -> None:
    """F27: docs/00-build-brief.md must match parent BUILD_BRIEF_video_pipeline.md verbatim."""
    import hashlib

    from vp.cli import ROOT

    brief_path = ROOT / "docs" / "00-build-brief.md"
    assert brief_path.exists(), "docs/00-build-brief.md does not exist"
    b1 = brief_path.read_text(encoding="utf-8")

    # Assert line 16 has the original verbatim path from BUILD_BRIEF_video_pipeline.md
    lines = b1.splitlines()
    assert lines[15] == r"C:\Users\L14\Documents\Codex\video_pipeline", (
        f"Line 16 of docs/00-build-brief.md was modified: {lines[15]}"
    )

    # Check against parent file if present
    parent_brief = ROOT.parent / "BUILD_BRIEF_video_pipeline.md"
    if not parent_brief.exists():
        workspace_parent = Path(
            r"C:\Users\L14\Documents\content-engine-full-pipeline\BUILD_BRIEF_video_pipeline.md"
        )
        if workspace_parent.exists():
            parent_brief = workspace_parent

    if parent_brief.exists():
        b2 = parent_brief.read_text(encoding="utf-8")
        assert b1 == b2, (
            "docs/00-build-brief.md does not match parent BUILD_BRIEF_video_pipeline.md verbatim"
        )

    # Verbatim SHA256 digest
    digest = hashlib.sha256(b1.encode("utf-8")).hexdigest()
    assert digest == "c1379a5cb99a68c924bb262569680ee809b294cbb86f62114d8a204706e9164a"


def test_f22_owner_media_leaves_machine(
    monkeypatch: pytest.MonkeyPatch, session: Any, tmp_path: Path
) -> None:
    """F22: Manifests must declare owner_media_leaves_machine=True for hosted/external avatar services,
    and StageRunner / PolicyQC must enforce tenant policy against unauthorized owner media egress.
    """
    from vp.adapters.avatar_template import AvatarAdapterTemplate, MockExternalAvatarAdapter
    from vp.adapters.context import StageContext
    from vp.adapters.registry import AdapterRegistry
    from vp.contracts.base import ArtifactRef, Capability
    from vp.contracts.capabilities import AvatarRequest, AvatarResult, Lang, QCRequest
    from vp.failures import FailureType, PipelineFailure
    from vp.stages import StageRunner
    from vp.storage import ArtifactStore, FilesystemObjectStore

    # 1. Template and external avatar manifest declare owner_media_leaves_machine = True
    assert AvatarAdapterTemplate.manifest().network.owner_media_leaves_machine is True, (
        "AvatarAdapterTemplate manifest must declare owner_media_leaves_machine=True"
    )
    assert MockExternalAvatarAdapter.manifest().network.owner_media_leaves_machine is True, (
        "MockExternalAvatarAdapter manifest must declare owner_media_leaves_machine=True"
    )

    # 2. StageRunner policy gate blocks execution when owner media egress is forbidden
    monkeypatch.delenv("VP_ALLOW_OWNER_MEDIA_EGRESS", raising=False)
    registry = AdapterRegistry()
    registry.discover_entry_points()

    store = ArtifactStore(session, FilesystemObjectStore(tmp_path / "objs"))
    runner = StageRunner(store=store, registry=registry)

    sctx = StageContext(
        tenant_id="tenant_test",
        job_id="job_avatar_egress",
        stage="avatar",
        store=store,
        profile_hashes={},
    )
    req = AvatarRequest(
        tenant_id="tenant_test",
        job_id="job_avatar_egress",
        narration_ref=ArtifactRef(
            artifact_id="art_audio",
            tenant_id="tenant_test",
            object_key="audio.wav",
            sha256="0" * 64,
            media_type="audio/wav",
        ),
        timing_map_ref=ArtifactRef(
            artifact_id="art_timing",
            tenant_id="tenant_test",
            object_key="timing.json",
            sha256="0" * 64,
            media_type="application/json",
        ),
        language=Lang.URDU,
        duration_s=2.0,
        aspect_ratio="16:9",
        continuity_group="cg_scene_1",
    )

    # Must raise PipelineFailure(POLICY_BLOCKED)
    with pytest.raises(PipelineFailure) as exc_info:
        runner.execute(
            sctx, adapter_id="mock_external_avatar", request=req, result_type=AvatarResult
        )
    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "owner_media_leaves_machine=True" in str(exc_info.value)

    # 3. PolicyQC enforcement
    from vp.adapters.builtins.render_adapters import PolicyChecker
    from vp.adapters.context import AdapterRunContext

    qc_ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_qc_1")
    qc = PolicyChecker(ctx=qc_ctx)
    qc_req = QCRequest(
        capability=Capability.POLICY_QC,
        tenant_id="tenant_test",
        job_id="job_avatar_egress",
        subject_ref=ArtifactRef(
            artifact_id="dummy",
            tenant_id="tenant_test",
            object_key="dummy.mp4",
            sha256="0" * 64,
            media_type="video/mp4",
        ),
        checks=(),
        params={
            "owner_media_leaves_machine": True,
            "components": [{"kind": "audio", "commercial_use_cleared": True, "consent": "granted"}],
            "synthetic_components": [],
            "disclosure_acknowledged": True,
        },
    )
    res_fail = qc.execute(qc_req)
    assert res_fail["overall"] == "fail"
    egress_checks = [c for c in res_fail["checks"] if c["check"] == "owner_media_egress_authorized"]
    assert len(egress_checks) == 1
    assert egress_checks[0]["passed"] is False

    # Allow egress via env var
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "true")
    res_pass = qc.execute(qc_req)
    assert res_pass["overall"] == "pass"


def test_f23_quarantine_cli_and_status_alignment() -> None:
    """F23: Check CLI vp quarantine list, remove concurrency locks, update adapter count to 38,
    and verify honest status matrix declarations.
    """
    from typer.testing import CliRunner

    from vp.cli import ROOT, app

    # 1. Test CLI quarantine list
    runner = CliRunner()
    res = runner.invoke(app, ["quarantine", "list"])
    assert res.exit_code == 0
    assert "no quarantined jobs or artifacts" in res.stdout or "job_id=" in res.stdout

    # 2. Verify STATUS.md
    status_text = (ROOT / "STATUS.md").read_text(encoding="utf-8")
    assert "concurrency locks" not in status_text, (
        "STATUS.md still claims non-existent concurrency locks"
    )
    assert "38 adapters (30 builtin + 8 external/mock)" in status_text, (
        "STATUS.md does not accurately reflect 38 registered adapters"
    )
    assert "33 adapters" not in status_text, "STATUS.md still contains outdated 33 adapters count"
    assert "vp quarantine list" in status_text, (
        "STATUS.md does not document the vp quarantine list command"
    )
    assert "fake_evidence_review runs in pipeline" in status_text, (
        "STATUS.md does not clarify that fake_evidence_review runs in pipeline"
    )
    assert "proxy resolution 540x960" in status_text, (
        "STATUS.md does not clarify that golden 9:16 is proxy resolution"
    )


def test_f25_migration_explicit_ddl(tmp_path: Path) -> None:
    """F25: Migration 0001 must explicitly create tables without result_json, and 0002 must add it."""
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig
    from sqlalchemy import inspect

    from vp.cli import ROOT
    from vp.db.session import make_engine

    db_path = tmp_path / "migration_test.db"
    url = f"sqlite:///{db_path}"
    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)

    # 1. Upgrade to 0001
    alembic_command.upgrade(cfg, "0001")
    engine = make_engine(url)
    try:
        insp = inspect(engine)
        cols_0001 = {c["name"] for c in insp.get_columns("cache_entries")}
        assert "result_json" not in cols_0001, "Revision 0001 should not have result_json column"

        # 2. Upgrade to 0002 (head)
        alembic_command.upgrade(cfg, "head")
        insp = inspect(engine)
        cols_0002 = {c["name"] for c in insp.get_columns("cache_entries")}
        assert "result_json" in cols_0002, "Revision 0002 must add result_json column"

        # 3. Downgrade to 0001
        alembic_command.downgrade(cfg, "0001")
        insp = inspect(engine)
        cols_downgrade = {c["name"] for c in insp.get_columns("cache_entries")}
        assert "result_json" not in cols_downgrade, "Downgrade to 0001 must drop result_json column"

        # 4. Downgrade to base
        alembic_command.downgrade(cfg, "base")
        insp = inspect(engine)
        assert "cache_entries" not in insp.get_table_names(), (
            "Downgrade to base must drop all tables"
        )
    finally:
        engine.dispose()
