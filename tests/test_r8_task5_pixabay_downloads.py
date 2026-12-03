"""Tests for Task 8 Item 5: Pixabay duplicate check and download cap.

Requirements:
1. Prove with a test that the same Pixabay clip returned by two queries is downloaded once.
   (The duplicate check at src/vp/providers/pixabay.py:152 previously read c.clip.exact_params,
   which ArtifactRef does not carry).
2. Cap downloads at 12 per video (src/vp/pipeline.py:582).
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from vp.adapters.manifest import AdapterManifest
from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import StockSearchRequest
from vp.providers.pixabay import PixabayStock


def test_pixabay_duplicate_clip_across_queries_downloaded_once(monkeypatch) -> None:
    monkeypatch.setattr("vp.providers.pixabay.stock_video_has_motion", lambda data: True)
    monkeypatch.setattr("vp.providers.pixabay.stock_video_geometry_ok", lambda data, **kwargs: True)
    monkeypatch.setattr(
        "vp.providers.pixabay.stock_video_scene_cut_count", lambda data, **kwargs: 0
    )
    monkeypatch.setattr(
        "vp.providers.pixabay.stock_video_has_burned_text", lambda data, **kwargs: False
    )
    """When two different queries return the same Pixabay clip (same item ID),

    it must be downloaded only once.
    """
    monkeypatch.setenv("PIXABAY_API_KEY", "fake_key")
    adapter = PixabayStock()

    download_urls_called: list[str] = []

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        def request_json(self, method, url, estimated_minor=0, provider_id=None):
            # Query 1 returns item 12345
            if "query_one" in url:
                return {
                    "hits": [
                        {
                            "id": 12345,
                            "pageURL": "https://pixabay.com/videos/id-12345/",
                            "duration": 12.0,
                            "tags": "query, one, stock",
                            "videos": {
                                "medium": {"url": "https://cdn.pixabay.com/video/12345.mp4"}
                            },
                        }
                    ]
                }, type("Call", (), {"provider_request_id": "r1"})()
            # Query 2 returns same item 12345, plus a second item 67890
            elif "query_two" in url:
                return {
                    "hits": [
                        {
                            "id": 12345,
                            "pageURL": "https://pixabay.com/videos/id-12345/",
                            "duration": 12.0,
                            "tags": "query, one, stock",
                            "videos": {
                                "medium": {"url": "https://cdn.pixabay.com/video/12345.mp4"}
                            },
                        },
                        {
                            "id": 67890,
                            "pageURL": "https://pixabay.com/videos/id-67890/",
                            "duration": 15.0,
                            "tags": "query, two, stock",
                            "videos": {
                                "medium": {"url": "https://cdn.pixabay.com/video/67890.mp4"}
                            },
                        },
                    ]
                }, type("Call", (), {"provider_request_id": "r2"})()
            return {"hits": []}, type("Call", (), {"provider_request_id": "r0"})()

        def request(self, method, url, estimated_minor=0, provider_id=None):
            download_urls_called.append(url)
            return type("Resp", (), {"status": 200, "body": b"fake_mp4_bytes"})()

    written_artifacts = []

    class FakeCtx:
        extra = {}
        job_id = "job_1"
        tenant_id = "t1"
        stage_ctx = type("SC", (), {"run_id": "r_1"})()

        def write_artifact(
            self, data, media_type=None, adapter_id=None, adapter_version=None, exact_params=None
        ):
            art = ArtifactRef(
                artifact_id=f"art_{len(written_artifacts) + 1}",
                tenant_id="t1",
                object_key=f"t1/art_{len(written_artifacts) + 1}.mp4",
                sha256=f"hash_{len(written_artifacts) + 1}",
                media_type=media_type or "video/mp4",
                schema_version="1",
                size_bytes=len(data),
                synthetic=True,
            )
            written_artifacts.append((art, exact_params))
            return art

    adapter.ctx = FakeCtx()

    import vp.providers.pixabay as pix_mod

    monkeypatch.setattr(pix_mod, "ProviderHTTPClient", FakeClient)
    orig_cache = dict(pix_mod._SEARCH_CACHE)
    pix_mod._SEARCH_CACHE.clear()

    try:
        req = StockSearchRequest(
            tenant_id="t1",
            job_id="job_1",
            queries=("query_one", "query_two"),
            aspect_ratio="16:9",
            max_candidates=10,
        )
        res = adapter.execute(req)

        # 12345 must only be downloaded ONCE
        dls_12345 = [u for u in download_urls_called if "12345" in u]
        assert len(dls_12345) == 1, (
            f"Expected 1 download for clip 12345, got {len(dls_12345)}: {download_urls_called}"
        )

        # 67890 must be downloaded ONCE
        dls_67890 = [u for u in download_urls_called if "67890" in u]
        assert len(dls_67890) == 1

        # Total downloads must be 2, not 3
        assert len(download_urls_called) == 2
    finally:
        pix_mod._SEARCH_CACHE.clear()
        pix_mod._SEARCH_CACHE.update(orig_cache)


def test_pipeline_caps_stock_downloads_at_12(tmp_path: Path) -> None:
    """When a video has 50 scenes, stock search max_candidates must be capped at 12."""
    from vp.db.session import make_engine, session_scope
    from vp.db.models import Base, Job
    from vp.ids import new_id
    from vp.adapters.registry import AdapterRegistry
    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
    from vp.storage import ArtifactStore, FilesystemObjectStore
    from vp.profiles.style_profile import load_style_profile

    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "test.db"
    db_url = f"sqlite:///{db_path.resolve()}"

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    captured_requests = []

    registry = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        registry.register(cls.manifest(), cls)

    job_id = new_id("job")
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="50 Scenes Job",
            state="waiting_approval_1",
            format="long_form",
            language="ur",
            stack_profile="offline_fake",
            style_profile="fast_explainer",
        )
        session.add(job)
        session.flush()

        store = FilesystemObjectStore(work / "objects")
        art_store = ArtifactStore(session, store)

        script_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps({"segments": [{"segment_id": "s1", "text": "اردو متن"}]}).encode(
                "utf-8"
            ),
            media_type="application/json",
        )
        script_ref = art_store.ref_dict(script_row.artifact_id)

        # 50 scenes with English queries
        scenes = [
            {"scene_id": f"sc_{i}", "visual_source": "stock", "visual_query": f"stock query {i}"}
            for i in range(50)
        ]
        shots_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps({"scenes": scenes}).encode("utf-8"),
            media_type="application/json",
        )
        shots_ref = art_store.ref_dict(shots_row.artifact_id)

        approval1_bundle = {
            "kind": "approval1",
            "job_id": job_id,
            "script_ref": script_ref,
            "shots_ref": shots_ref,
            "claim_map": [],
        }

        checkpoint_data = {
            "job_id": job_id,
            "tenant_id": "tenant_default",
            "brief": {
                "topic": "50 scene video",
                "language": "ur",
                "format": "long_form",
                "target_duration_s": 150,
            },
            "script_ref": script_ref,
            "shots_ref": shots_ref,
            "approval1_bundle": approval1_bundle,
            "fmt": "long_form",
            "format": "long_form",
            "language": "ur",
            "target_duration_s": 150,
            "style_name": "fast_explainer",
            "style_profile": load_style_profile(
                Path("config/style_profiles/fast_explainer.yaml")
            ).model_dump(mode="json"),
            "profile_hashes": {"style_profile": "hash1", "stack_profile": "hash2"},
            "stack_profile_name": "offline_fake",
            "render_shorts": False,
        }
        store.put(
            f"checkpoints/{job_id}.json",
            json.dumps(checkpoint_data).encode("utf-8"),
            "application/json",
        )

        from vp.approvals import create_approval, decide

        apr1 = create_approval(
            session,
            tenant_id="tenant_default",
            job_id=job_id,
            kind="approval1",
            bundle=approval1_bundle,
        )
        decide(
            session,
            approval_id=apr1.id,
            decision="approved",
            decided_by="owner",
            bundle_hash=apr1.required_config_hash,
        )

        pipeline = OfflinePipeline(
            session,
            registry,
            store,
            PipelinePaths(work_dir=work),
        )

        orig_pipeline_run = pipeline._run

        def intercept_run(stage, request=None, **kwargs):
            if hasattr(request, "queries"):
                captured_requests.append(request)
                raise StopIteration("Captured stock request")
            return orig_pipeline_run(stage, request=request, **kwargs)

        pipeline._run = intercept_run

        try:
            pipeline._run_step5_to_7(
                job=job,
                report=PipelineReport(job_id=job.id, format="long_form", language="ur"),
                tenant_id="tenant_default",
                profile_hashes={"style_profile": "hash1", "stack_profile": "hash2"},
                script_ref=ArtifactRef.model_validate(script_ref),
                shots_ref=ArtifactRef.model_validate(shots_ref),
                language="ur",
                fmt="long_form",
                style=load_style_profile(Path("config/style_profiles/fast_explainer.yaml")),
                targets=type(
                    "Targets",
                    (),
                    {
                        "proxy_width": 1280,
                        "proxy_height": 720,
                        "long_width": 1920,
                        "long_height": 1080,
                        "long_fps": 30,
                        "long_target_duration_s": 150,
                        "shorts_target_duration_s": 20,
                        "gen_footage_max_long_s": 30.0,
                        "gen_footage_max_short_s": 10.0,
                        "loudness_lufs": -14.0,
                        "true_peak_dbtp": -1.0,
                    },
                )(),
                brief=checkpoint_data["brief"],
                owner_inserts=[],
                t1=0.0,
            )
        except StopIteration:
            pass

    assert len(captured_requests) >= 1
    stock_req = captured_requests[0]
    # Must be capped at 12
    assert stock_req.max_candidates <= 12
