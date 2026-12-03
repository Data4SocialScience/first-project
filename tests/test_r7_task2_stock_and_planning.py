"""Tests for NEXT_DEV_TASK_7 Item 2: Stock footage and shot planning.

Requirements:
- Search with short English visual queries taken from shot plan, following representation_rules.
- Zero hits crashes before money is spent (typed failure before paid ElevenLabs call).
- Use distinct clips per scene; on reuse, different in-point, never back-to-back.
- Report number of distinct clips in approval-2 bundle.
- Record each stock clip's real length from Pixabay StockCandidate.duration_s.
- Download Pixabay's medium rendition (1920x1080), not large.
- Validate shot plan against profile before approval 1 (disabled capabilities fail early).
- If shot planner reply cannot be parsed, fail with typed error (no silent fallback).
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from vp.adapters.context import AdapterRunContext, StageContext
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import (
    SceneShot,
    ShotPlanningRequest,
    StockCandidate,
    StockSearchRequest,
)
from vp.failures import FailureType, PipelineFailure
from vp.storage import ArtifactStore, FilesystemObjectStore


class _Session:
    def __init__(self) -> None:
        self._objs: dict[tuple[type, str], object] = {}

    def add(self, obj: object) -> None:
        key = getattr(obj, "artifact_id", None) or getattr(obj, "id", None)
        if key is not None:
            self._objs[(type(obj), str(key))] = obj

    def flush(self) -> None:
        pass

    def commit(self) -> None:
        pass

    def execute(self, stmt: object) -> object:
        from unittest.mock import MagicMock

        m = MagicMock()
        m.scalar_one_or_none.return_value = None
        return m

    def get(self, model: type, pk: str) -> object | None:
        return self._objs.get((model, pk))


def test_shot_planner_fails_typed_error_when_unparseable(tmp_path: Path, monkeypatch):
    """If the shot planner's reply cannot be parsed, fail with a typed error. Do not silently generate generic stock scenes."""
    monkeypatch.setenv("OLLAMA_API_KEY", "test_ollama_key_123")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / "job_shot1.json").write_text(
        json.dumps(
            {
                "provider": "ollama_cloud",
                "max_budget_minor": 10000,
                "currency": "USD",
                "purpose": "shot planning",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    def mock_bad_planner(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "message": {
                    "role": "assistant",
                    "content": "Here is my creative idea for the scenes...",
                }
            },
        )

    transport = httpx.MockTransport(mock_bad_planner)
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="tenant_t1",
        job_id="job_shot1",
        stage="shot_planning",
        store=store,
        profile_hashes={},
        run_id="job_shot1",
    )
    ctx = AdapterRunContext(
        stage_ctx=sctx,
        stage_run_id="run_shot1",
        extra={"run_id": "job_shot1", "http_transport": transport},
    )

    script_art = ctx.write_artifact(
        json.dumps({"segments": [{"segment_id": "s1", "text": "Oil markets spiked."}]}).encode(
            "utf-8"
        ),
        media_type="application/json",
        adapter_id="script",
        adapter_version="1.0.0",
    )
    brief_art = ctx.write_artifact(
        json.dumps({"topic": "Oil", "target_duration_s": 30}).encode("utf-8"),
        media_type="application/json",
        adapter_id="brief",
        adapter_version="1.0.0",
    )

    from vp.providers.ollama import OllamaCloudShotPlanner

    adapter = OllamaCloudShotPlanner(ctx=ctx)
    with pytest.raises(PipelineFailure) as exc_info:
        adapter.execute(
            ShotPlanningRequest(
                tenant_id="tenant_t1",
                job_id="job_shot1",
                script_ref=ArtifactRef.model_validate(script_art),
                brief_ref=ArtifactRef.model_validate(brief_art),
            )
        )
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED


def test_pixabay_prefers_medium_rendition(tmp_path: Path, monkeypatch):
    monkeypatch.setattr("vp.providers.pixabay.stock_video_has_motion", lambda data: True)
    monkeypatch.setattr("vp.providers.pixabay.stock_video_geometry_ok", lambda data, **kwargs: True)
    monkeypatch.setattr(
        "vp.providers.pixabay.stock_video_scene_cut_count", lambda data, **kwargs: 0
    )
    monkeypatch.setattr(
        "vp.providers.pixabay.stock_video_has_burned_text", lambda data, **kwargs: False
    )
    """Pixabay provider must download medium rendition (1920x1080) rather than large (often 4K)."""
    monkeypatch.setenv("PIXABAY_API_KEY", "test_pixabay_key")
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")

    appr_dir = tmp_path / "approvals"
    appr_dir.mkdir(parents=True, exist_ok=True)
    (appr_dir / "job_pix1.json").write_text(
        json.dumps(
            {
                "provider": "pixabay",
                "max_budget_minor": 10000,
                "currency": "USD",
                "purpose": "stock footage",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

    requested_urls = []

    def mock_pixabay(req: httpx.Request) -> httpx.Response:
        url_str = str(req.url)
        requested_urls.append(url_str)
        if "/videos/" in url_str and "q=" in url_str:
            return httpx.Response(
                200,
                json={
                    "hits": [
                        {
                            "id": 12345,
                            "duration": 18.5,
                            "pageURL": "https://pixabay.com/videos/oil-12345/",
                            "tags": "oil, tanker, ship",
                            "videos": {
                                "large": {"url": "https://pixabay.com/download/large_4k.mp4"},
                                "medium": {"url": "https://pixabay.com/download/medium_1080p.mp4"},
                                "small": {"url": "https://pixabay.com/download/small.mp4"},
                            },
                        }
                    ]
                },
            )
        if "download" in url_str:
            return httpx.Response(200, content=b"FAKE_MP4_CONTENT")
        return httpx.Response(404)

    transport = httpx.MockTransport(mock_pixabay)
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="tenant_t1",
        job_id="job_pix1",
        stage="stock",
        store=store,
        profile_hashes={},
        run_id="job_pix1",
    )
    from vp.providers.pixabay import _SEARCH_CACHE, FixtureScorer, PixabayStock

    ctx = AdapterRunContext(
        stage_ctx=sctx,
        stage_run_id="run_pix1",
        extra={
            "run_id": "job_pix1",
            "http_transport": transport,
            # Rendition preference is independent of OpenAI vision; force fixture scores.
            "stock_scorer": FixtureScorer({"12345": 9.0}),
        },
    )

    _SEARCH_CACHE.clear()
    adapter = PixabayStock(ctx=ctx)
    res = adapter.execute(
        StockSearchRequest(
            tenant_id="tenant_t1",
            job_id="job_pix1",
            queries=("oil tanker",),
            aspect_ratio="16:9",
            max_candidates=1,
        )
    )
    assert any("medium_1080p" in u for u in requested_urls)
    assert not any("large_4k" in u for u in requested_urls)
    candidates = res.get("candidates") or res.get("extra", {}).get("candidates")
    assert candidates[0].duration_s == 18.5


def test_timeline_compilation_uses_distinct_clips_with_different_inpoints(tmp_path: Path):
    """Timeline compilation must distribute distinct clips across scenes and vary in-points upon reuse."""
    store = ArtifactStore(_Session(), FilesystemObjectStore(tmp_path / "objects"))
    sctx = StageContext(
        tenant_id="tenant_t1",
        job_id="job_tl1",
        stage="edit",
        store=store,
        profile_hashes={},
        run_id="job_tl1",
    )
    ctx = AdapterRunContext(stage_ctx=sctx, stage_run_id="run_tl1")

    # Create 3 distinct stock clips
    clip_refs = []
    media_meta = {}
    for i in range(3):
        art = ctx.write_artifact(
            f"CLIP_DATA_{i}".encode(),
            media_type="video/mp4",
            adapter_id="stock",
            adapter_version="1.0.0",
        )
        clip_refs.append(art)
        media_meta[art["artifact_id"]] = {"duration_s": 15.0, "kind": "video"}

    from vp.adapters.builtins.edit_adapters import EditPlanCompiler
    from vp.contracts.capabilities import TimelineBuildingRequest

    # Create 6 scenes
    scenes = [
        {
            "scene_id": f"scene_{i}",
            "script_segment_ids": [f"seg_{i}"],
            "target_duration_s": 3.0,
            "source_policy": {"primary": "stock"},
        }
        for i in range(6)
    ]
    plan_art = ctx.write_artifact(
        json.dumps({"scenes": scenes, "audio": {}, "style_profile_name": "fast_explainer"}).encode(
            "utf-8"
        ),
        media_type="application/json",
        adapter_id="edit_planner",
        adapter_version="1.0.0",
    )

    narr_art = ctx.write_artifact(
        b"FAKE_WAV", media_type="audio/wav", adapter_id="voice", adapter_version="1.0.0"
    )
    assets = {
        "stock": clip_refs[0],
        "stock_clips": clip_refs,
        "narration": narr_art,
    }

    compiler = EditPlanCompiler(ctx=ctx)
    res = compiler.execute(
        TimelineBuildingRequest(
            tenant_id="tenant_t1",
            job_id="job_tl1",
            edit_plan_ref=ArtifactRef.model_validate(plan_art),
            style_profile_hash="fake_hash",
            params={
                "timeline_id": "tl_1",
                "job_id": "job_tl1",
                "tenant_id": "tenant_t1",
                "assets": assets,
                "media_meta": media_meta,
            },
        )
    )

    from vp.domain.timeline import Timeline

    tl_data = json.loads(ctx.read_bytes(res["artifacts"][0]["artifact_id"]).decode("utf-8"))
    tl = Timeline.model_validate(tl_data)
    v_clips = list(tl.video_clips)
    assert len(v_clips) == 6

    # Verify distinct clips used (should use all 3 clips)
    used_clip_aids = {c.artifact.artifact_id for c in v_clips}
    assert len(used_clip_aids) == 3

    # Verify never same clip back-to-back
    for i in range(1, len(v_clips)):
        assert v_clips[i].artifact.artifact_id != v_clips[i - 1].artifact.artifact_id

    # Verify that when a clip is reused, source_in_s is different
    first_seen = {}
    for c in v_clips:
        aid = c.artifact.artifact_id
        if aid in first_seen:
            assert c.source_in_s != first_seen[aid], (
                f"Reused clip {aid} should have distinct in-point"
            )
        else:
            first_seen[aid] = c.source_in_s


def test_zero_hits_fails_before_paid_voice_call_and_records_real_durations(tmp_path: Path):
    """Zero usable stock hits must fail with typed error BEFORE any paid voice call is made.
    When hits are found, real duration_s from StockCandidate must be recorded in media_meta.
    """
    from unittest.mock import MagicMock

    from vp.db.models import Job
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.profiles.style_profile import StyleProfile

    # Test 1: Zero hits raises PipelineFailure before voice call
    mock_session = _Session()
    obj_store = FilesystemObjectStore(tmp_path / "objects")
    store = ArtifactStore(mock_session, obj_store)
    paths = PipelinePaths(work_dir=tmp_path / "work", outputs_dir=tmp_path / "out")
    pipeline = OfflinePipeline(
        session=mock_session, registry=MagicMock(), objects=obj_store, paths=paths
    )

    job = Job(id="job_zero_hits", tenant_id="t1", state="running")
    mock_session.add(job)

    # Write dummy script and shots artifacts
    shots_data = {
        "scenes": [
            {"scene_id": "sc1", "visual_source": "stock", "visual_query": "oil refinery"},
            {"scene_id": "sc2", "visual_source": "stock", "visual_query": "crude oil tanker"},
        ]
    }
    s_art = store.put(
        tenant_id="t1",
        job_id="job_zero_hits",
        data=json.dumps(shots_data).encode("utf-8"),
        media_type="application/json",
    )
    shots_ref = ArtifactRef.model_validate(store.ref_dict(s_art.artifact_id))

    script_data = {"segments": [{"segment_id": "seg1", "text": "Oil prices jumped."}]}
    sc_art = store.put(
        tenant_id="t1",
        job_id="job_zero_hits",
        data=json.dumps(script_data).encode("utf-8"),
        media_type="application/json",
    )
    script_ref = ArtifactRef.model_validate(store.ref_dict(sc_art.artifact_id))

    voice_called = False
    stock_queries_captured = []

    def mock_run(ctx, request, result_type=None, **kwargs):
        nonlocal voice_called, stock_queries_captured
        stage = getattr(ctx, "stage", "")
        if stage == "stock":
            stock_queries_captured = list(getattr(request, "queries", ()))
            # Return zero hits / empty artifacts
            res = MagicMock()
            res.artifacts = []
            res.candidates = []
            return res
        if stage == "voice":
            voice_called = True
            raise AssertionError("Paid voice call MUST NOT be called when stock has zero hits!")
        res = MagicMock()
        res.artifacts = [shots_ref]
        return res

    pipeline._run = mock_run
    pipeline.resolved_bindings = {}
    pipeline.current_stack_profile = MagicMock(not_used=())

    from vp.pipeline import PipelineReport

    report = PipelineReport(job_id=job.id, status="running")
    style = StyleProfile(name="fast_explainer")
    targets = MagicMock(currency="USD")

    with pytest.raises(PipelineFailure) as exc_info:
        pipeline._run_step5_to_7(
            job=job,
            report=report,
            tenant_id="t1",
            profile_hashes={"style_profile": "hash1"},
            script_ref=script_ref,
            shots_ref=shots_ref,
            language="ur",
            fmt="long_form",
            style=style,
            targets=targets,
            brief={"topic": "Urdu Topic", "target_duration_s": 150},
            owner_inserts=[],
            t1=0.0,
        )

    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
    assert not voice_called, "Paid voice call occurred despite zero stock hits!"
    # Verify stock queries were the English visual queries from shot plan, not the Urdu topic
    assert "oil refinery" in stock_queries_captured
    assert "crude oil tanker" in stock_queries_captured
    assert "Urdu Topic" not in stock_queries_captured


def test_real_clip_durations_recorded_in_media_meta(tmp_path: Path):
    """Stock clips must record their real duration from StockCandidate.duration_s, not fake 150s."""
    from unittest.mock import MagicMock

    from vp.db.models import Job
    from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
    from vp.profiles.style_profile import StyleProfile

    mock_session = _Session()
    obj_store = FilesystemObjectStore(tmp_path / "objects")
    store = ArtifactStore(mock_session, obj_store)
    paths = PipelinePaths(work_dir=tmp_path / "work", outputs_dir=tmp_path / "out")
    pipeline = OfflinePipeline(
        session=mock_session, registry=MagicMock(), objects=obj_store, paths=paths
    )

    job = Job(id="job_real_dur", tenant_id="t1", state="running")
    mock_session.add(job)

    shots_data = {
        "scenes": [
            {"scene_id": "sc1", "visual_source": "stock", "visual_query": "oil refinery"},
        ]
    }
    s_art = store.put(
        tenant_id="t1",
        job_id="job_real_dur",
        data=json.dumps(shots_data).encode("utf-8"),
        media_type="application/json",
    )
    shots_ref = ArtifactRef.model_validate(store.ref_dict(s_art.artifact_id))

    script_data = {"segments": [{"segment_id": "seg1", "text": "Oil prices jumped."}]}
    sc_art = store.put(
        tenant_id="t1",
        job_id="job_real_dur",
        data=json.dumps(script_data).encode("utf-8"),
        media_type="application/json",
    )
    script_ref = ArtifactRef.model_validate(store.ref_dict(sc_art.artifact_id))

    stock_art = store.put(
        tenant_id="t1", job_id="job_real_dur", data=b"CLIP_BYTES", media_type="video/mp4"
    )
    stock_ref = ArtifactRef.model_validate(store.ref_dict(stock_art.artifact_id))

    voice_art = store.put(
        tenant_id="t1", job_id="job_real_dur", data=b"VOICE_BYTES", media_type="audio/wav"
    )
    voice_ref = ArtifactRef.model_validate(store.ref_dict(voice_art.artifact_id))
    timings_art = store.put(
        tenant_id="t1", job_id="job_real_dur", data=b"[]", media_type="application/json"
    )
    timings_ref = ArtifactRef.model_validate(store.ref_dict(timings_art.artifact_id))

    def mock_run(ctx, request, result_type=None, **kwargs):
        stage = getattr(ctx, "stage", "")
        if stage == "stock":
            res = MagicMock()
            res.artifacts = [stock_ref]
            cand = StockCandidate(
                clip=stock_ref,
                clip_ref=stock_ref,
                preview_ref=stock_ref,
                provider="pixabay",
                licence_type="Pixabay Content License",
                attribution_required=False,
                retrieval_date="2026-10-13T00:00:00Z",
                duration_s=17.25,
            )
            res.candidates = [cand]
            return res
        if stage == "voice":
            res = MagicMock()
            res.artifacts = [voice_ref, timings_ref]
            res.word_timings = ()
            res.measured_duration_s = 20.0
            return res
        if stage == "edit_planning":
            res = MagicMock()
            plan_art = store.put(
                tenant_id="t1",
                job_id="job_real_dur",
                data=json.dumps(
                    {
                        "scenes": [
                            {
                                "scene_id": "sc1",
                                "target_duration_s": 5.0,
                                "source_policy": {"primary": "stock"},
                            }
                        ],
                        "audio": {},
                    }
                ).encode("utf-8"),
                media_type="application/json",
            )
            res.artifacts = [ArtifactRef.model_validate(store.ref_dict(plan_art.artifact_id))]
            return res
        if stage == "timeline_building":
            # Inspect media_meta passed in params
            params = getattr(request, "params", {})
            mm = params.get("media_meta", {})
            assert stock_art.artifact_id in mm
            # MUST be 17.25 s, not fake 150.0 s!
            assert mm[stock_art.artifact_id]["duration_s"] == 17.25
            res = MagicMock()
            tl_data = {
                "timeline_id": "tl_test",
                "job_id": "job_real_dur",
                "tenant_id": "t1",
                "duration_s": 5.0,
                "tracks": [],
                "video_clips": [],
                "audio_clips": [],
            }
            tl_art = store.put(
                tenant_id="t1",
                job_id="job_real_dur",
                data=json.dumps(tl_data).encode("utf-8"),
                media_type="application/json",
            )
            res.artifacts = [ArtifactRef.model_validate(store.ref_dict(tl_art.artifact_id))]
            res.timeline_hash = "fake_tl_hash"
            return res
        res = MagicMock()
        res.artifacts = [stock_ref]
        return res

    pipeline._run = mock_run
    pipeline.resolved_bindings = {}
    pipeline.current_stack_profile = MagicMock(
        not_used=("avatar", "video_generation", "image_generation", "music", "sfx", "captions")
    )

    report = PipelineReport(job_id=job.id, status="running")
    style = StyleProfile(name="fast_explainer")
    targets = MagicMock(
        currency="USD",
        cost_cap_long_minor=10000,
        cost_cap_short_minor=10000,
        daily_spend_cap_minor=100000,
    )

    pipeline._run_step5_to_7(
        job=job,
        report=report,
        tenant_id="t1",
        profile_hashes={"style_profile": "hash1"},
        script_ref=script_ref,
        shots_ref=shots_ref,
        language="ur",
        fmt="long_form",
        style=style,
        targets=targets,
        brief={"topic": "Urdu Topic", "target_duration_s": 150},
        owner_inserts=[],
        t1=0.0,
    )


def test_disabled_capabilities_fail_before_approval1(tmp_path: Path):
    """If the shot plan asks for a disabled capability (e.g. AI video, avatar),
    the run must fail at shot planning before approval 1 and before any paid narration.
    """
    from unittest.mock import MagicMock

    from vp.db.models import Job
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.profiles.style_profile import StyleProfile

    mock_session = _Session()
    mock_session.add(Job(id="job_cap_fail", tenant_id="t1", state="draft"))
    obj_store = FilesystemObjectStore(tmp_path / "objects")
    paths = PipelinePaths(work_dir=tmp_path / "work", outputs_dir=tmp_path / "out")
    pipeline = OfflinePipeline(
        session=mock_session, registry=MagicMock(), objects=obj_store, paths=paths
    )

    # Mock stack profile with video_generation disabled
    from vp.profiles.stack_profile import StackProfileDocument

    mock_profile = StackProfileDocument(
        name="test_cap_fail_profile",
        production=False,
        runnable=True,
        not_used=("video_generation", "avatar"),
        bindings={},
    )
    pipeline.current_stack_profile = mock_profile
    pipeline.resolved_bindings = {
        "video_generation": {"not_used": True},
        "avatar": {"not_used": True},
    }

    # Shot planner returns scene asking for generated_video
    shots_art = pipeline.store.put(
        tenant_id="t1",
        job_id="job_cap_fail",
        data=json.dumps(
            {"scenes": [{"scene_id": "sc1", "visual_source": "generated_video"}]}
        ).encode("utf-8"),
        media_type="application/json",
    )

    def mock_run(ctx, request, result_type=None, **kwargs):
        stage = getattr(ctx, "stage", "")
        res = MagicMock()
        res.artifacts = [ArtifactRef.model_validate(pipeline.store.ref_dict(shots_art.artifact_id))]
        if stage == "brief":
            b_art = pipeline.store.put(
                tenant_id="t1", job_id="job_cap_fail", data=b"{}", media_type="application/json"
            )
            res.artifacts = [ArtifactRef.model_validate(pipeline.store.ref_dict(b_art.artifact_id))]
            return res
        if stage == "research":
            r_art = pipeline.store.put(
                tenant_id="t1", job_id="job_cap_fail", data=b"{}", media_type="application/json"
            )
            res.artifacts = [ArtifactRef.model_validate(pipeline.store.ref_dict(r_art.artifact_id))]
            return res
        if stage == "script_writing":
            sc_art = pipeline.store.put(
                tenant_id="t1",
                job_id="job_cap_fail",
                data=json.dumps({"segments": []}).encode("utf-8"),
                media_type="application/json",
            )
            res.artifacts = [
                ArtifactRef.model_validate(pipeline.store.ref_dict(sc_art.artifact_id))
            ]
            return res
        if stage == "evidence_review":
            res.claim_map = ()
            res.unresolved_risks = ()
            return res
        if stage == "shot_planning":
            res.scenes = [
                SceneShot(scene_id="sc1", visual_source="generated_video", reason="combat scene")
            ]
            return res
        return res

    pipeline._run = mock_run

    style = StyleProfile(name="fast_explainer")
    brief = {
        "topic": "Conflict in Middle East",
        "language": "ur",
        "format": "long_form",
        "synthetic_disclosure": True,
    }

    with pytest.raises(PipelineFailure) as exc_info:
        pipeline.run(
            brief=brief,
            owner_inserts=[],
            style=style,
            tenant_id="t1",
            existing_job_id="job_cap_fail",
            stack_profile=mock_profile,
        )

    assert exc_info.value.failure_type == FailureType.POLICY_BLOCKED
    assert "video_generation" in exc_info.value.message or "disabled" in exc_info.value.message


def test_distinct_clips_count_in_approval2_bundle(tmp_path: Path):
    """Approval 2 bundle must report distinct_clips_count computed from the timeline."""
    from unittest.mock import MagicMock

    from vp.db.models import Job
    from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
    from vp.profiles.style_profile import StyleProfile

    mock_session = _Session()
    obj_store = FilesystemObjectStore(tmp_path / "objects")
    store = ArtifactStore(mock_session, obj_store)
    paths = PipelinePaths(work_dir=tmp_path / "work", outputs_dir=tmp_path / "out")
    pipeline = OfflinePipeline(
        session=mock_session, registry=MagicMock(), objects=obj_store, paths=paths
    )

    job = Job(id="job_dcount", tenant_id="t1", state="running")
    mock_session.add(job)

    # 3 distinct clips in timeline
    tl_clips = [
        {
            "artifact": {
                "artifact_id": f"art_c{i}",
                "media_type": "video/mp4",
                "adapter_id": "stock",
                "adapter_version": "1.0",
                "size_bytes": 100,
                "sha256": "x",
                "schema_version": "1",
                "synthetic": False,
            },
            "timeline_start_s": i * 5.0,
            "timeline_duration_s": 5.0,
            "source_in_s": 0.0,
        }
        for i in range(3)
    ]
    tl_data = {
        "timeline_id": "tl_dcount",
        "job_id": "job_dcount",
        "tenant_id": "t1",
        "duration_s": 15.0,
        "tracks": [],
        "video_clips": tl_clips,
        "audio_clips": [],
    }
    tl_art = store.put(
        tenant_id="t1",
        job_id="job_dcount",
        data=json.dumps(tl_data).encode("utf-8"),
        media_type="application/json",
    )
    tl_ref = ArtifactRef.model_validate(store.ref_dict(tl_art.artifact_id))

    proxy_art = store.put(
        tenant_id="t1", job_id="job_dcount", data=b"PROXY_DATA", media_type="video/mp4"
    )

    # Mock QC steps
    def mock_render(ctx, tenant_id, job_id, tl_ref, preset, fmt):
        m = MagicMock()
        m.artifacts = [ArtifactRef.model_validate(store.ref_dict(proxy_art.artifact_id))]
        return m

    def mock_run(ctx, request, result_type=None, **kwargs):
        res = MagicMock()
        res.overall = "pass"
        chk = MagicMock(check="c1", passed=True, message="ok")
        res.checks = [chk]
        return res

    pipeline._render = mock_render
    pipeline._run = mock_run

    report = PipelineReport(job_id=job.id, status="running")
    style = StyleProfile(name="fast_explainer")
    targets = MagicMock(proxy_width=640, proxy_height=360, loudness_lufs=-14.0, true_peak_dbtp=-1.0)

    # Run step 8 with auto_approve=False to stop at approval 2 and check approval bundle
    pipeline._run_step8(
        job=job,
        report=report,
        tenant_id="t1",
        timeline_ref=tl_ref,
        tl_hash="hash_tl",
        fmt="long_form",
        language="ur",
        style=style,
        targets=targets,
        total_duration=15.0,
        assets={},
        owner_inserts=[],
        stock_res=MagicMock(candidates=[]),
        brief={"synthetic_disclosure": True},
        synthetic_components=[],
        profile_hashes={},
        auto_approve=False,
        approver="owner",
        checkpoint_data={},
    )

    ckpt = pipeline._load_checkpoint(job.id)
    assert "approval2_bundle" in ckpt
    assert "distinct_clips_count" in ckpt["approval2_bundle"]
    assert ckpt["approval2_bundle"]["distinct_clips_count"] == 3
