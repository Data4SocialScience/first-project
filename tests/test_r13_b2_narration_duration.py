"""Tests for Task 13 Item B2: Measure real narration length after ElevenLabs.

Requirements:
- Record actual audio duration.
- Record measured characters per second, and report it so configured rate can be corrected.
- Do not change configured rate automatically.
- If duration is outside tolerance, stop before rendering with a typed failure
  (FailureType.INTEGRITY_FAILED) that shows the owner the numbers.
- Do not automatically re-synthesize or rewrite.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import httpx
import pytest

from vp.contracts.base import ArtifactRef, Capability
from vp.contracts.capabilities import VoiceRequest, VoiceResult, WordTiming
from vp.failures import FailureType, PipelineFailure
from vp.pipeline import OfflinePipeline, PipelinePaths, PipelineReport
from vp.profiles.style_profile import StyleProfile
from vp.profiles.targets import ResolvedTargets


def _as_ref(data: dict[str, Any]) -> ArtifactRef:
    return ArtifactRef.model_validate(data)


def _make_pipeline_with_mocks(
    tmp_path: Path,
    target_duration_s: float,
    audio_duration_s: float,
    script_char_count: int = 1800,
):
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{(work / 'test_b2.db').resolve().as_posix()}"

    from vp.db.session import make_engine, session_scope
    from vp.db.models import Base, Job
    from vp.ids import new_id
    from vp.storage import ArtifactStore, FilesystemObjectStore
    from vp.adapters.registry import AdapterRegistry

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    store = FilesystemObjectStore(work / "objects")
    script_text = ("اردو اسکرپٹ برائے ٹیسٹ " * 100)[:script_char_count]
    script_data = {
        "segments": [
            {
                "segment_id": "seg_1",
                "text": script_text,
                "target_duration_s": target_duration_s,
            }
        ]
    }
    s_bytes = json.dumps(script_data, ensure_ascii=False).encode("utf-8")

    shots_data = {
        "scenes": [
            {
                "scene_id": "s1",
                "visual_source": "stock",
                "visual_query": "oil trading market",
                "script_segment_ids": ["seg_1"],
            }
        ]
    }
    sh_bytes = json.dumps(shots_data).encode("utf-8")

    job_id = new_id("job")
    with session_scope(engine) as session:
        job = Job(
            id=job_id,
            tenant_id="tenant_default",
            title="Narration Length Test",
            state="running",
            format="long_form",
            language="ur",
            stack_profile="baseline_external_disabled",
            style_profile="fast_explainer",
        )
        session.add(job)
        art_store = ArtifactStore(session, store)
        script_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=s_bytes,
            media_type="application/json",
        )
        shots_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=sh_bytes,
            media_type="application/json",
        )
        stock_art = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=b"fake_mp4",
            media_type="video/mp4",
        )
        audio_art = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=b"RIFFfake_wav",
            media_type="audio/wav",
        )
        timings_art = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=b"[]",
            media_type="application/json",
        )

        script_ref = _as_ref(art_store.ref_dict(script_row.artifact_id))
        shots_ref = _as_ref(art_store.ref_dict(shots_row.artifact_id))
        stock_ref = _as_ref(art_store.ref_dict(stock_art.artifact_id))
        audio_ref = _as_ref(art_store.ref_dict(audio_art.artifact_id))
        timings_ref = _as_ref(art_store.ref_dict(timings_art.artifact_id))

    voice_calls = 0

    def mock_run(ctx, request, result_type=None, **kwargs):
        nonlocal voice_calls
        stage = getattr(ctx, "stage", "")
        if stage == "stock":
            res = MagicMock()
            cand = MagicMock(duration_s=audio_duration_s, query="oil trading market")
            # MagicMock attrs are truthy unless set; soft-select must not trip POLICY_BLOCKED.
            cand.review_required = False
            cand.fallback_tier = ""
            res.artifacts = [stock_ref]
            res.candidates = [cand]
            return res
        if stage == "voice":
            voice_calls += 1
            res = MagicMock()
            res.artifacts = [audio_ref, timings_ref]
            res.word_timings = [WordTiming(word="لفظ", start_s=0.0, end_s=audio_duration_s)]
            res.measured_duration_s = audio_duration_s
            return res
        if stage == "edit_planning":
            res = MagicMock()
            plan_art = ctx.store.put(
                tenant_id="tenant_default",
                job_id=job_id,
                data=json.dumps(
                    {
                        "scenes": [
                            {
                                "scene_id": "s1",
                                "target_duration_s": audio_duration_s,
                                "source_policy": {"primary": "stock"},
                            }
                        ],
                        "audio": {},
                    }
                ).encode("utf-8"),
                media_type="application/json",
            )
            res.artifacts = [_as_ref(ctx.store.ref_dict(plan_art.artifact_id))]
            return res
        if stage == "timeline_building":
            res = MagicMock()
            tl_data = {
                "timeline_id": "tl_test",
                "job_id": job_id,
                "tenant_id": "tenant_default",
                "duration_s": audio_duration_s,
                "tracks": [],
                "video_clips": [],
                "audio_clips": [],
            }
            tl_art = ctx.store.put(
                tenant_id="tenant_default",
                job_id=job_id,
                data=json.dumps(tl_data).encode("utf-8"),
                media_type="application/json",
            )
            res.artifacts = [_as_ref(ctx.store.ref_dict(tl_art.artifact_id))]
            res.timeline_hash = "fake_tl_hash"
            return res
        res = MagicMock()
        res.artifacts = [stock_ref]
        return res

    def get_voice_calls():
        return voice_calls

    return {
        "engine": engine,
        "job_id": job_id,
        "store": store,
        "script_ref": script_ref,
        "shots_ref": shots_ref,
        "mock_run": mock_run,
        "get_voice_calls": get_voice_calls,
        "work": work,
    }


def test_narration_outside_tolerance_stops_before_rendering_with_typed_failure(
    tmp_path: Path,
) -> None:
    """If ElevenLabs audio duration is outside tolerance, stop before rendering with typed failure showing numbers."""
    from vp.db.session import session_scope
    from vp.db.models import Job

    # Target duration 150s, but actual narration is 90.0s (36s under min 127.5s, >15% off)
    setup = _make_pipeline_with_mocks(
        tmp_path,
        target_duration_s=150.0,
        audio_duration_s=90.0,
        script_char_count=1800,
    )

    targets = ResolvedTargets(
        urdu_chars_per_second=12.0,
        spoken_duration_tolerance_pct=0.15,
        long_target_duration_s=150,
    )
    style = StyleProfile(name="fast_explainer")

    with session_scope(setup["engine"]) as session:
        job = session.get(Job, setup["job_id"])
        pipeline = OfflinePipeline(
            session=session,
            registry=MagicMock(),
            objects=setup["store"],
            paths=PipelinePaths(work_dir=setup["work"], outputs_dir=setup["work"] / "export"),
        )
        pipeline._run = setup["mock_run"]
        pipeline.resolved_bindings = {}
        pipeline.current_stack_profile = MagicMock(
            not_used=("avatar", "video_generation", "image_generation", "music", "sfx", "captions")
        )
        report = PipelineReport(job_id=job.id)

        with pytest.raises(PipelineFailure) as exc_info:
            pipeline._run_step5_to_7(
                job=job,
                report=report,
                tenant_id="tenant_default",
                profile_hashes={"style_profile": "dummy_hash"},
                script_ref=setup["script_ref"],
                shots_ref=setup["shots_ref"],
                language="ur",
                fmt="long_form",
                style=style,
                targets=targets,
                brief={"topic": "Oil Market", "target_duration_s": 150.0},
                owner_inserts=[],
                t1=0.0,
            )

    # Must be typed error FailureType.INTEGRITY_FAILED
    assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED

    # Error message and detail must show the owner the exact numbers
    err_msg = str(exc_info.value)
    details = exc_info.value.detail or {}

    assert "90.0" in err_msg or "90" in err_msg
    assert "150" in err_msg
    assert "1800" in err_msg
    assert "20.0" in err_msg or "20" in err_msg  # 1800 chars / 90s = 20.0 chars/s
    assert "12.0" in err_msg or "12" in err_msg  # configured rate 12.0 chars/s

    assert details.get("actual_audio_duration_s") == 90.0
    assert details.get("target_duration_s") == 150.0
    assert details.get("tolerance_pct") == 0.15
    assert details.get("measured_chars_per_second") == 20.0
    assert details.get("configured_chars_per_second") == 12.0
    assert details.get("script_char_count") == 1800

    # Must not re-synthesize (call count must be exactly 1)
    assert setup["get_voice_calls"]() == 1


def test_narration_within_tolerance_records_duration_and_measured_rate(tmp_path: Path) -> None:
    """When narration audio is within tolerance, duration and measured chars/s are recorded, and configured rate is untouched."""
    from vp.db.session import session_scope
    from vp.db.models import Job

    # Target 150s, actual audio 148.0s (measured cps: 1800 / 148 = 12.16 chars/s)
    setup = _make_pipeline_with_mocks(
        tmp_path,
        target_duration_s=150.0,
        audio_duration_s=148.0,
        script_char_count=1800,
    )

    targets = ResolvedTargets(
        urdu_chars_per_second=12.0,
        spoken_duration_tolerance_pct=0.15,
        long_target_duration_s=150,
    )
    style = StyleProfile(name="fast_explainer")

    with session_scope(setup["engine"]) as session:
        job = session.get(Job, setup["job_id"])
        pipeline = OfflinePipeline(
            session=session,
            registry=MagicMock(),
            objects=setup["store"],
            paths=PipelinePaths(work_dir=setup["work"], outputs_dir=setup["work"] / "export"),
        )
        pipeline._run = setup["mock_run"]
        pipeline.resolved_bindings = {}
        pipeline.current_stack_profile = MagicMock(
            not_used=("avatar", "video_generation", "image_generation", "music", "sfx", "captions")
        )
        report = PipelineReport(job_id=job.id)

        rep_mid = pipeline._run_step5_to_7(
            job=job,
            report=report,
            tenant_id="tenant_default",
            profile_hashes={"style_profile": "dummy_hash"},
            script_ref=setup["script_ref"],
            shots_ref=setup["shots_ref"],
            language="ur",
            fmt="long_form",
            style=style,
            targets=targets,
            brief={"topic": "Oil Market", "target_duration_s": 150.0},
            owner_inserts=[],
            t1=0.0,
        )

        assert rep_mid is not None
        assert setup["get_voice_calls"]() == 1

        # Check recorded metrics
        assert report.timings.get("actual_audio_duration_s") == 148.0
        assert report.metrics.get("actual_audio_duration_s") == 148.0
        assert report.metrics.get("measured_urdu_chars_per_second") == 12.16
        assert report.metrics.get("configured_urdu_chars_per_second") == 12.0
        assert report.metrics.get("script_char_count") == 1800

        # Configured rate must NOT be changed automatically
        assert targets.urdu_chars_per_second == 12.0
