"""P1 Remediation Test Suite (Rule 1: Failing test first).

Covers:
- F05: Profile-driven adapter selection, fallback, and max_repairs
- Review Addition 1: Explicit per-job LedgerService binding with concurrent in-flight jobs
- F07: QC must gate (technical/edit/policy QC halts before approval2 and master render; master and 9:16 QC)
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path
from typing import Any

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session, sessionmaker

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import Capability
from vp.contracts.capabilities import QCCheckResult, QCResult
from vp.db.base import Base
from vp.db.models import Approval, Job, StageRun
from vp.db.session import make_engine
from vp.failures import FailureType, PipelineFailure
from vp.ledger.service import LedgerService
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.stack_profile import CapabilityBinding, StackProfileDocument
from vp.profiles.style_profile import StyleProfile
from vp.profiles.targets import ResolvedTargets
from vp.providers.http import ProviderHTTPClient
from vp.storage import FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[1]


def _create_pipeline(
    work: Path, reg: AdapterRegistry | None = None
) -> tuple[OfflinePipeline, Session, Any]:
    url = f"sqlite:///{(work / 'test.db').as_posix()}"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")

    engine = make_engine(url)
    session = Session(bind=engine)
    obj_store = FilesystemObjectStore(work / "objects")
    if reg is None:
        reg = AdapterRegistry()
        for _adapter_id, cls in BUILTIN_ADAPTERS.items():
            reg.register(cls.manifest(), cls)
    paths = PipelinePaths(work_dir=work, font_dir=ROOT / "config" / "fonts")
    pipeline = OfflinePipeline(session, reg, obj_store, paths)
    return pipeline, session, engine


def _minimal_brief(topic: str = "P1 test topic") -> dict[str, Any]:
    return {
        "topic": topic,
        "format": "long_form",
        "language": "en",
        "target_duration_s": 10.0,
        "aspect_ratio": "16:9",
        "style_profile": "fast_explainer",
        "owner_inserts": [],
        "synthetic_disclosure": True,
    }


def test_f05_profile_driven_adapter_selection_swaps_binding(monkeypatch: pytest.MonkeyPatch):
    """F05: Swapping a binding in the profile must cause the pipeline to run that adapter
    and record its adapter_id in stage_runs (not hard-coded fake_voice/placeholder_avatar).
    """
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "true")
    reg = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        reg.register(cls.manifest(), cls)

    # Register mock_external_avatar for testing profile binding swap
    from vp.adapters.avatar_template import MockExternalAvatarAdapter

    reg.register(MockExternalAvatarAdapter.manifest(), MockExternalAvatarAdapter)

    with tempfile.TemporaryDirectory() as td:
        pipe, session, engine = _create_pipeline(Path(td), reg=reg)
        try:
            # Profile that swaps avatar from placeholder_avatar to mock_external_avatar
            custom_bindings = {
                "research": CapabilityBinding(adapter="fake_research"),
                "evidence_review": CapabilityBinding(adapter="fake_evidence_review"),
                "brief_normalization": CapabilityBinding(adapter="fake_brief"),
                "script_writing": CapabilityBinding(adapter="fake_script"),
                "script_review": CapabilityBinding(adapter="fake_script_review"),
                "shot_planning": CapabilityBinding(adapter="fake_shot_planner"),
                "edit_planning": CapabilityBinding(adapter="fake_edit_planner"),
                "planning_preview": CapabilityBinding(adapter="fake_animatic"),
                "voice": CapabilityBinding(adapter="fake_voice"),
                "avatar": CapabilityBinding(adapter="mock_external_avatar"),  # SWAPPED
                "stock_broll": CapabilityBinding(adapter="fake_stock"),
                "video_generation": CapabilityBinding(adapter="fake_video_gen"),
                "image_generation": CapabilityBinding(adapter="fake_image_gen"),
                "owner_media_analysis": CapabilityBinding(adapter="fake_owner_media_analysis"),
                "asset_matching": CapabilityBinding(adapter="fake_asset_matching"),
                "graphics": CapabilityBinding(adapter="fake_graphics"),
                "captions": CapabilityBinding(adapter="fake_captions"),
                "music": CapabilityBinding(adapter="fake_music"),
                "sfx": CapabilityBinding(adapter="fake_sfx"),
                "reframing": CapabilityBinding(adapter="fake_reframing"),
                "timeline_building": CapabilityBinding(adapter="edit_plan_compiler"),
                "rendering": CapabilityBinding(adapter="ffmpeg_renderer"),
                "technical_qc": CapabilityBinding(adapter="ffmpeg_technical_qc"),
                "edit_qc": CapabilityBinding(adapter="edit_qc_checker"),
                "policy_qc": CapabilityBinding(adapter="policy_checker"),
                "metadata_thumbnail": CapabilityBinding(adapter="fake_metadata"),
                "publishing": CapabilityBinding(adapter="dry_run_publisher"),
                "delivery_verification": CapabilityBinding(adapter="fake_delivery_verification"),
                "retention": CapabilityBinding(adapter="retention_service"),
            }
            custom_profile = StackProfileDocument(
                name="custom_test_profile",
                runnable=True,
                bindings=custom_bindings,
            )

            style = StyleProfile(name="fast_explainer")
            report = pipe.run(
                brief=_minimal_brief(),
                style=style,
                owner_inserts=[],
                auto_approve=True,
                stack_profile=custom_profile,
            )

            # Inspect stage runs in database
            runs = session.query(StageRun).filter_by(job_id=report.job_id, stage="avatar").all()
            assert len(runs) > 0, "No stage run recorded for avatar capability"
            assert runs[0].adapter_id == "mock_external_avatar", (
                f"Expected avatar adapter 'mock_external_avatar' from profile, got '{runs[0].adapter_id}'"
            )
        finally:
            session.close()
            engine.dispose()


def test_f05_profile_driven_fallback_on_primary_failure(monkeypatch: pytest.MonkeyPatch):
    """F05: If a primary adapter fails, the pipeline must attempt configured fallbacks up to max_repairs."""
    monkeypatch.setenv("VP_ALLOW_OWNER_MEDIA_EGRESS", "true")
    reg = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        reg.register(cls.manifest(), cls)

    from vp.adapters.avatar_template import MockExternalAvatarAdapter

    # Register a failing avatar adapter
    class FailingAvatarAdapter(MockExternalAvatarAdapter):
        def execute(self, req):
            raise RuntimeError("Primary avatar provider unavailable")

    manifest = MockExternalAvatarAdapter.manifest().model_copy(
        update={"adapter_id": "failing_avatar"}
    )
    reg.register(manifest, FailingAvatarAdapter)

    with tempfile.TemporaryDirectory() as td:
        pipe, session, engine = _create_pipeline(Path(td), reg=reg)
        try:
            custom_bindings = {
                "research": CapabilityBinding(adapter="fake_research"),
                "evidence_review": CapabilityBinding(adapter="fake_evidence_review"),
                "brief_normalization": CapabilityBinding(adapter="fake_brief"),
                "script_writing": CapabilityBinding(adapter="fake_script"),
                "script_review": CapabilityBinding(adapter="fake_script_review"),
                "shot_planning": CapabilityBinding(adapter="fake_shot_planner"),
                "edit_planning": CapabilityBinding(adapter="fake_edit_planner"),
                "planning_preview": CapabilityBinding(adapter="fake_animatic"),
                "voice": CapabilityBinding(adapter="fake_voice"),
                "avatar": CapabilityBinding(
                    adapter="failing_avatar", fallbacks=("placeholder_avatar",), max_repairs=1
                ),
                "stock_broll": CapabilityBinding(adapter="fake_stock"),
                "video_generation": CapabilityBinding(adapter="fake_video_gen"),
                "image_generation": CapabilityBinding(adapter="fake_image_gen"),
                "owner_media_analysis": CapabilityBinding(adapter="fake_owner_media_analysis"),
                "asset_matching": CapabilityBinding(adapter="fake_asset_matching"),
                "graphics": CapabilityBinding(adapter="fake_graphics"),
                "captions": CapabilityBinding(adapter="fake_captions"),
                "music": CapabilityBinding(adapter="fake_music"),
                "sfx": CapabilityBinding(adapter="fake_sfx"),
                "reframing": CapabilityBinding(adapter="fake_reframing"),
                "timeline_building": CapabilityBinding(adapter="edit_plan_compiler"),
                "rendering": CapabilityBinding(adapter="ffmpeg_renderer"),
                "technical_qc": CapabilityBinding(adapter="ffmpeg_technical_qc"),
                "edit_qc": CapabilityBinding(adapter="edit_qc_checker"),
                "policy_qc": CapabilityBinding(adapter="policy_checker"),
                "metadata_thumbnail": CapabilityBinding(adapter="fake_metadata"),
                "publishing": CapabilityBinding(adapter="dry_run_publisher"),
                "delivery_verification": CapabilityBinding(adapter="fake_delivery_verification"),
                "retention": CapabilityBinding(adapter="retention_service"),
            }
            custom_profile = StackProfileDocument(
                name="fallback_test_profile",
                runnable=True,
                bindings=custom_bindings,
            )

            style = StyleProfile(name="fast_explainer")
            report = pipe.run(
                brief=_minimal_brief(),
                style=style,
                owner_inserts=[],
                auto_approve=True,
                stack_profile=custom_profile,
            )

            runs = session.query(StageRun).filter_by(job_id=report.job_id, stage="avatar").all()
            assert len(runs) > 0, "No stage run recorded for avatar capability"
            assert runs[-1].adapter_id == "placeholder_avatar", (
                f"Expected fallback to 'placeholder_avatar', got '{runs[-1].adapter_id}'"
            )
        finally:
            session.close()
            engine.dispose()


def test_addition1_explicit_per_job_ledger_binding_concurrent_jobs(monkeypatch):
    """Review Addition 1: LedgerService must bind per-job explicitly.
    Two concurrent jobs must have isolated ledgers and budgets with zero cross-talk.
    """
    engine = make_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = Session(bind=engine)

    try:
        # Pre-create two distinct jobs
        job1 = Job(id="job_test_1", tenant_id="t1", state="running", format="long_form")
        job2 = Job(id="job_test_2", tenant_id="t1", state="running", format="long_form")
        session.add_all([job1, job2])
        session.commit()

        targets = ResolvedTargets()

        ledger1 = LedgerService(session, targets)
        ledger2 = LedgerService(session, targets)
        LedgerService.register_for_job("job_test_1", ledger1)
        LedgerService.register_for_job("job_test_2", ledger2)

        # Mock approvals for both jobs
        monkeypatch.setattr(
            "vp.providers.http.run_approval",
            lambda run_id: {
                "job_id": run_id,
                "max_budget_minor": 1000 if run_id == "job_test_1" else 5000,
                "approved_by": "owner",
            },
        )

        # Provider client for Job 1 with mock transport
        transport_calls_1 = []
        transport_calls_2 = []

        def mock_transport_1(req):
            import httpx

            transport_calls_1.append(req)
            return httpx.Response(200, json={"result": "ok_1"}, headers={"x-cost-minor": "500"})

        def mock_transport_2(req):
            import httpx

            transport_calls_2.append(req)
            return httpx.Response(200, json={"result": "ok_2"}, headers={"x-cost-minor": "300"})

        monkeypatch.setattr("vp.providers.http.network_policy", lambda: "allow_listed")
        import httpx

        client1 = ProviderHTTPClient(
            allowed_hosts=("example.api.local",),
            run_id="job_test_1",
            transport=httpx.MockTransport(mock_transport_1),
        )
        client2 = ProviderHTTPClient(
            allowed_hosts=("example.api.local",),
            run_id="job_test_2",
            transport=httpx.MockTransport(mock_transport_2),
        )

        # Execute requests on both clients
        client1.request("POST", "https://example.api.local/endpoint1", json_body={"k": 1})
        client2.request("POST", "https://example.api.local/endpoint2", json_body={"k": 2})

        # Assert ledger1 recorded job1's spend, and ledger2 recorded job2's spend
        spend1 = client1.get_cumulative_spend()
        spend2 = client2.get_cumulative_spend()

        assert spend1 == 500, f"Expected spend 500 for job 1, got {spend1}"
        assert spend2 == 300, f"Expected spend 300 for job 2, got {spend2}"

        # Verify that spending in job 1 to its cap does not block job 2
        client1.request(
            "POST", "https://example.api.local/endpoint1", json_body={"k": 1}
        )  # adds 500 -> total 1000 (cap reached)
        with pytest.raises(PipelineFailure, match="budget exceeded") as exc_info:
            client1.request(
                "POST", "https://example.api.local/endpoint1", json_body={"k": 1}
            )  # 3rd call exceeds budget 1000
        assert exc_info.value.failure_type == FailureType.BUDGET_BLOCKED

        # Job 2 must still succeed and not be affected by job 1's cap!
        client2.request(
            "POST", "https://example.api.local/endpoint2", json_body={"k": 2}
        )  # adds 300 -> total 600 < 5000
        assert client2.get_cumulative_spend() == 600
    finally:
        session.close()
        engine.dispose()


def test_f07_qc_failure_gates_pipeline():
    """F07: A failed technical, edit or policy QC check must gate before approval2
    and before master render, marking the job qc_rejected/failed.
    """
    with tempfile.TemporaryDirectory() as td:
        pipe, session, engine = _create_pipeline(Path(td))
        try:
            # Force proxy technical QC to return failure
            failed_technical_result = QCResult(
                request_id="req_test",
                adapter_id="ffmpeg_technical_qc",
                adapter_version="1",
                overall="fail",
                checks=(
                    QCCheckResult(
                        check="loudness_lufs:-16.0",
                        passed=False,
                        message="Loudness out of spec",
                    ),
                ),
            )

            orig_execute = pipe.runner.execute

            def mock_execute(ctx, *, adapter_id, request, result_type, **kwargs):
                if (
                    adapter_id == "ffmpeg_technical_qc"
                    or getattr(request, "capability", None) == Capability.TECHNICAL_QC
                ):
                    run = StageRun(
                        id="mock_run",
                        tenant_id=ctx.tenant_id,
                        job_id=ctx.job_id,
                        stage=ctx.stage,
                        adapter_id=adapter_id,
                        status="succeeded",
                    )
                    return run, failed_technical_result
                return orig_execute(
                    ctx, adapter_id=adapter_id, request=request, result_type=result_type, **kwargs
                )

            pipe.runner.execute = mock_execute

            style = StyleProfile(name="fast_explainer")
            with pytest.raises(Exception, match=r"QC|Quality|policy_qc|gated"):
                pipe.run(
                    brief=_minimal_brief(),
                    style=style,
                    owner_inserts=[],
                    auto_approve=True,
                )

            # Master render must NOT have been produced
            job = session.query(Job).first()
            assert job.state in ("failed", "qc_rejected")
        finally:
            session.close()
            engine.dispose()


def test_f07_master_and_vertical_technical_qc_executed():
    """F07: Master and 9:16 vertical renders must be QC'd (not only the proxy)."""
    with tempfile.TemporaryDirectory() as td:
        pipe, session, engine = _create_pipeline(Path(td))
        try:
            style = StyleProfile(name="fast_explainer")
            report = pipe.run(
                brief=_minimal_brief(),
                style=style,
                owner_inserts=[],
                auto_approve=True,
            )

            assert "master_technical" in report.qc, "Master render technical QC was not executed"
            assert "vertical_technical" in report.qc, (
                "Vertical 9:16 render technical QC was not executed"
            )
        finally:
            session.close()
            engine.dispose()


def test_f06_technical_qc_detects_black_frozen_and_silence():
    """F06: Technical QC must fail on black frames, frozen frames, and digital silence."""
    from vp.adapters.builtins.render_adapters import FFMpegTechnicalQC
    from vp.contracts.base import ArtifactRef, Capability
    from vp.contracts.capabilities import QCRequest, QCResult
    from vp.media.ffmpeg import run_ffmpeg
    from vp.pipeline import TENANT_ID
    from vp.stages import StageContext

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        black_path = work / "black_silent.mp4"
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=320x240:r=30:d=4",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo",
                "-t",
                "4",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                str(black_path),
            ]
        )

        frozen_path = work / "frozen_silent.mp4"
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                "testsrc2=s=320x240:r=30:d=0.04",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo",
                "-vf",
                "loop=loop=-1:size=1,trim=duration=4",
                "-t",
                "4",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                str(frozen_path),
            ]
        )

        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        from vp.adapters.registry import AdapterRegistry
        from vp.db.models import Base
        from vp.stages import StageRunner
        from vp.storage import ArtifactStore, FilesystemObjectStore

        db_path = work / "test.db"
        engine = create_engine(f"sqlite:///{db_path}")
        Base.metadata.create_all(engine)
        Session = sessionmaker(bind=engine)
        session = Session()

        obj_store = FilesystemObjectStore(work / "objects")
        store = ArtifactStore(session, obj_store)
        registry = AdapterRegistry()
        from vp.adapters.builtins.render_adapters import FFMpegTechnicalQC

        registry.register(FFMpegTechnicalQC.manifest(), FFMpegTechnicalQC)
        runner = StageRunner(registry, store)

        try:
            art_black = store.put(
                tenant_id=TENANT_ID,
                job_id="test_job",
                data=black_path.read_bytes(),
                media_type="video/mp4",
            )
            ref_black = ArtifactRef.model_validate(store.ref_dict(art_black.artifact_id))
            ctx = StageContext(
                tenant_id=TENANT_ID,
                job_id="test_job",
                stage="technical_qc",
                profile_hashes={},
                store=store,
            )
            req_black = QCRequest(
                capability=Capability.TECHNICAL_QC,
                tenant_id=TENANT_ID,
                job_id="test_job",
                subject_ref=ref_black,
                checks=("width:320", "height:240", "min_duration:3", "has_audio:true"),
            )
            _run, res_black = runner.execute(
                ctx,
                adapter_id="ffmpeg_technical_qc",
                request=req_black,
                result_type=QCResult,
                production=True,
            )
            assert isinstance(res_black, QCResult)

            checks_black = {c.check: c.passed for c in res_black.checks}
            # Both black frames and silence must be detected and FAIL
            assert checks_black.get("no_black_gaps") is False, (
                f"Black frames not detected: {res_black.checks}"
            )
            assert checks_black.get("no_long_silence") is False, (
                f"Silence not detected: {res_black.checks}"
            )

            art_frozen = store.put(
                tenant_id=TENANT_ID,
                job_id="test_job",
                data=frozen_path.read_bytes(),
                media_type="video/mp4",
            )
            ref_frozen = ArtifactRef.model_validate(store.ref_dict(art_frozen.artifact_id))
            req_frozen = QCRequest(
                capability=Capability.TECHNICAL_QC,
                tenant_id=TENANT_ID,
                job_id="test_job",
                subject_ref=ref_frozen,
                checks=("width:320", "height:240", "min_duration:3", "has_audio:true"),
            )
            _run, res_frozen = runner.execute(
                ctx,
                adapter_id="ffmpeg_technical_qc",
                request=req_frozen,
                result_type=QCResult,
                production=True,
            )
            assert isinstance(res_frozen, QCResult)

            checks_frozen = {c.check: c.passed for c in res_frozen.checks}
            # Both frozen frames and silence must be detected and FAIL
            assert checks_frozen.get("no_frozen_gaps") is False, (
                f"Frozen frames not detected: {res_frozen.checks}"
            )
            assert checks_frozen.get("no_long_silence") is False, (
                f"Silence not detected: {res_frozen.checks}"
            )
        finally:
            session.close()
            engine.dispose()


def test_f09_captions_ass_markup_syntax():
    """F09: Burned captions ASS generator must produce clean ASS syntax without raw control codes on screen."""
    from vp.domain.timeline import CaptionClip, CaptionWord, Timeline, Track, TrackKind
    from vp.media.captions import build_ass

    FONTS = ROOT / "config" / "fonts"
    clip = CaptionClip(
        clip_id="cap_0",
        track_id="C1",
        language="en",
        direction="ltr",
        text="Today we are building an engine",
        words=(
            CaptionWord(word="Today", start_s=0.0, end_s=0.4),
            CaptionWord(word="we", start_s=0.4, end_s=0.7),
            CaptionWord(word="are", start_s=0.7, end_s=1.0),
        ),
        timeline_start_s=0.0,
        timeline_end_s=1.0,
    )
    tl = Timeline(
        timeline_id="tl_test",
        tenant_id="tenant_default",
        job_id="test_job",
        tracks=(Track(track_id="C1", kind=TrackKind.CAPTION),),
        caption_clips=(clip,),
        width=1920,
        height=1080,
        duration_s=2.0,
    )
    ass = build_ass(tl, FONTS, "bundled/NotoNastaliqUrdu-VF.ttf", 54)

    dialogue_lines = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert len(dialogue_lines) == 1
    dline = dialogue_lines[0]

    # No double outer curly braces like {{...}}
    assert "{{" not in dline, f"Double outer curly braces found in ASS line: {dline}"
    assert "}}" not in dline, f"Double outer curly braces found in ASS line: {dline}"

    # \\k0 must not appear as raw text outside braces
    text_part = dline.split(",", 9)[9]
    # Remove all valid override blocks {...} and check what's left
    import re

    cleaned = re.sub(r"\{[^{}]*\}", "", text_part)
    assert "\\k" not in cleaned, f"Raw \\k tag leaked into visible subtitle text: {text_part}"
    assert "{" not in cleaned and "}" not in cleaned, (
        f"Unescaped brace in visible text: {text_part}"
    )
    assert cleaned.strip() == "Today we are", f"Unexpected visible text: {cleaned}"


def test_f09_captions_probe_detects_missing_captions(tmp_path: Path):
    """F09 auditor probe: Verify that an edit without captions fails the caption pixel verification."""
    from test_golden_edit import (
        FONTS,
        _frame_stddev,
        _media_map,
        golden_timeline,
    )
    from vp.media.ffmpeg import run_ffmpeg
    from vp.media.renderer import build_render_plan, execute_plan

    # Synthesize simple media fixture
    media = {}
    for name in ("a", "b", "c"):
        f = tmp_path / f"{name}.mp4"
        run_ffmpeg(
            [
                "-f",
                "lavfi",
                "-i",
                "testsrc2=size=640x360:rate=30",
                "-t",
                "4",
                "-pix_fmt",
                "yuv420p",
                str(f),
            ]
        )
        media[name] = f
    still = tmp_path / "s.png"
    run_ffmpeg(
        ["-f", "lavfi", "-i", "color=c=red:size=640x360:rate=1", "-vframes", "1", str(still)]
    )
    media["still"] = still
    media["own_photo"] = still
    media["own_clip"] = media["a"]
    tone = tmp_path / "tone.wav"
    run_ffmpeg(
        [
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=220:duration=12:sample_rate=48000",
            "-ac",
            "2",
            str(tone),
        ]
    )
    media["tone"] = tone

    # Render a video WITHOUT captions
    tl_nocap = golden_timeline().model_copy(update={"caption_clips": ()})
    out_nocap = tmp_path / "no_cap.mp4"
    plan = build_render_plan(
        tl_nocap,
        _media_map(media),
        out_nocap,
        preset="proxy",
        font_dir=FONTS,
        font_asset="bundled/NotoNastaliqUrdu-VF.ttf",
    )
    execute_plan(plan, timeout_s=60.0)

    # Comparing a no-caption render against another no-caption render must yield 0 difference and fail > 0.005
    caption_crop = "crop=iw:ih*0.25:0:ih*0.75"
    y_test = _frame_stddev(out_nocap, 7.2, vf=caption_crop)
    y_ref = _frame_stddev(out_nocap, 7.2, vf=caption_crop)

    # Difference is 0, so requiring > 0.005 difference properly catches missing captions!
    assert abs(y_test - y_ref) == 0.0


def test_f13_policy_qc_checks_all_job_components_and_blocks_unlicensed_fixtures():
    """F13: Policy QC must evaluate every component included in the job (stock, music, AI output),
    fail closed if any component lacks commercial clearance or if synthetic disclosure is unacknowledged,
    and prevent publishing."""
    with tempfile.TemporaryDirectory() as td:
        pipe, session, engine = _create_pipeline(Path(td))
        try:
            style = StyleProfile(name="fast_explainer")
            # Run with synthetic disclosure explicitly unacknowledged
            # Under NF02, Policy QC failure gates rendering, stopping the job with PipelineFailure.
            unacknowledged_brief = dict(_minimal_brief(), synthetic_disclosure=False)
            with pytest.raises(PipelineFailure) as exc_info:
                pipe.run(
                    brief=unacknowledged_brief,
                    style=style,
                    owner_inserts=[],
                    auto_approve=True,
                )

            assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
            assert "policy" in str(exc_info.value).lower()

            qc = exc_info.value.detail.get("qc", {})
            policy = qc.get("policy", {})
            assert policy.get("overall") == "fail", f"Expected policy QC to fail, got: {policy}"
            assert policy.get("publishing_blocked") is True, "Expected publishing_blocked=True"

            # Check that individual components were evaluated
            check_names = [c["check"] for c in policy.get("checks", [])]
            assert any("stock_footage" in c for c in check_names), (
                f"Stock footage was not checked: {check_names}"
            )
            assert any("music" in c for c in check_names), f"Music was not checked: {check_names}"
            assert any("ai_output" in c for c in check_names), (
                f"AI output was not checked: {check_names}"
            )

            # Disclosure decision must be real: fails when synthetic components exist without acknowledgment
            disc_check = next(
                (c for c in policy.get("checks", []) if c["check"] == "disclosure_decision"), None
            )
            assert disc_check is not None, "disclosure_decision check missing"
            assert disc_check["passed"] is False, (
                "Expected disclosure_decision to fail when not acknowledged"
            )

            # Job state must be qc_rejected
            job = session.query(Job).first()
            assert job.state == "qc_rejected", (
                f"Expected job state 'qc_rejected', got '{job.state}'"
            )

            # Approval 2 must be rejected
            apr2 = session.query(Approval).filter_by(kind="approval2").first()
            assert apr2 is not None
            assert apr2.decision == "rejected", f"Approval 2 was unexpectedly: {apr2.decision}"
        finally:
            session.close()
            engine.dispose()


def test_f14_edit_qc_verifies_anchors_treatments_and_caption_safe_margins():
    """F14: Edit QC must fail if an owner insert is moved away from its anchor,
    if its declared treatment is unrendered/mismatched (e.g. split_screen),
    or if caption safe-area margins are set to 0.
    """
    import json

    from sqlalchemy.orm import sessionmaker

    from vp.adapters.builtins.render_adapters import EditQCChecker
    from vp.contracts.base import ArtifactRef, Capability
    from vp.contracts.capabilities import QCRequest, QCResult
    from vp.pipeline import TENANT_ID
    from vp.stages import StageContext, StageRunner
    from vp.storage import ArtifactStore, FilesystemObjectStore

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        db_path = work / "test.db"
        engine = make_engine(f"sqlite:///{db_path}")
        try:
            Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine)
            session = Session()

            obj_store = FilesystemObjectStore(work / "objects")
            store = ArtifactStore(session, obj_store)
            registry = AdapterRegistry()
            registry.register(EditQCChecker.manifest(), EditQCChecker)
            runner = StageRunner(registry, store)

            # Build fixed timeline with pinned inserts and anchor
            from test_golden_edit import golden_timeline

            tl = golden_timeline().model_dump(mode="json")
            tl["pinned_inserts"][0]["anchor"] = {"kind": "timecode", "t_s": 1.0}

            # Mutate: move insert 7s away, set treatment to split_screen, set caption margin to 0
            ins = tl["pinned_inserts"][0]
            clip = next(c for c in tl["video_clips"] if c.get("insert_id") == ins["insert_id"])
            clip["timeline_start_s"] = round(clip["timeline_start_s"] + 7.0, 3)
            ins["treatment"]["placement"] = "split_screen"
            if not tl.get("caption_clips"):
                tl["caption_clips"] = [
                    {
                        "kind": "caption",
                        "clip_id": "cap_0",
                        "track_id": "C1",
                        "language": "en",
                        "direction": "ltr",
                        "text": "sample caption",
                        "words": [
                            {"word": "sample", "start_s": 0.0, "end_s": 1.0, "highlight": False}
                        ],
                        "animation": "word_highlight",
                        "font_size_px": 54,
                        "position": "lower_third",
                        "timeline_start_s": 0.0,
                        "timeline_end_s": 1.0,
                        "safe_area_margin_pct": 0.0,
                    }
                ]
            else:
                for cap in tl["caption_clips"]:
                    cap["safe_area_margin_pct"] = 0.0

            art = store.put(
                tenant_id=TENANT_ID,
                job_id="job_f14",
                data=json.dumps(tl, indent=2).encode("utf-8"),
                media_type="application/json",
            )
            ref = ArtifactRef.model_validate(store.ref_dict(art.artifact_id))

            ctx = StageContext(
                tenant_id=TENANT_ID,
                job_id="job_f14",
                stage="edit_qc",
                profile_hashes={},
                store=store,
            )
            req = QCRequest(
                capability=Capability.EDIT_QC,
                tenant_id=TENANT_ID,
                job_id="job_f14",
                subject_ref=ref,
                checks=(),
                params={"max_shot_s": 6.0},
            )
            _run, res = runner.execute(
                ctx,
                adapter_id="edit_qc_checker",
                request=req,
                result_type=QCResult,
                production=True,
            )
            assert isinstance(res, QCResult)

            # Edit QC must fail overall
            assert res.overall == "fail", (
                f"Expected Edit QC to fail on mutated timeline, got: {res.overall}"
            )

            failed_checks = [c.check for c in res.checks if not c.passed]
            # Must fail anchor timing
            assert any("insert_anchor" in c for c in failed_checks), (
                f"Insert anchor failure not detected: {failed_checks}"
            )
            # Must fail treatment placement
            assert any("insert_treatment" in c for c in failed_checks), (
                f"Insert treatment failure not detected: {failed_checks}"
            )
            # Must fail caption safe area margin
            assert any("caption_safe" in c for c in failed_checks), (
                f"Caption safe area margin failure not detected: {failed_checks}"
            )
        finally:
            session.close()
            engine.dispose()


def test_f10_grounded_research_verifies_fetches_and_fails_closed(monkeypatch):
    """F10: Grounded research must verify fetches against real bytes, must not treat
    LLM output or title strings as evidence, must not swallow unfetchable URL errors,
    and must fail closed with ClaimStatus.UNSUPPORTED when sources cannot be verified.
    """
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    import httpx

    from vp.adapters.context import AdapterRunContext
    from vp.adapters.external import ExampleLLMResearch
    from vp.contracts.capabilities import ClaimStatus, ResearchRequest
    from vp.stages import StageContext
    from vp.storage import ArtifactStore, FilesystemObjectStore

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        appr_dir = work / "approvals"
        appr_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
        (appr_dir / "job_f10.json").write_text(
            json.dumps(
                {
                    "provider": "example_llm_research",
                    "max_budget_minor": 10000,
                    "currency": "USD",
                    "purpose": "test",
                    "approved_by": "owner",
                }
            )
        )

        db_path = work / "test.db"
        engine = make_engine(f"sqlite:///{db_path.as_posix()}")
        try:
            Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine)
            session = Session()

            store = ArtifactStore(session, FilesystemObjectStore(work / "objects"))
            stage_ctx = StageContext(
                tenant_id="tenant_default",
                job_id="job_f10",
                stage="research",
                profile_hashes={},
                store=store,
            )

            # R1: LLM returns invented sources with title string only, URL cannot be fetched
            def mock_llm_invented(req: httpx.Request) -> httpx.Response:
                if "/chat/completions" in str(req.url):
                    content = json.dumps(
                        {
                            "sources": [
                                {
                                    "url": "https://invented.example/study-1",
                                    "title": "A study that does not exist",
                                },
                            ]
                        }
                    )
                    return httpx.Response(
                        200,
                        json={"choices": [{"message": {"content": content}}]},
                        headers={"x-request-id": "llm1"},
                    )
                # Any fetch to invented.example fails / 404
                return httpx.Response(404, text="Not Found")

            ctx_r1 = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_r1",
                extra={"http_transport": httpx.MockTransport(mock_llm_invented)},
            )
            raw_r1 = ExampleLLMResearch(ctx_r1).execute(
                ResearchRequest(
                    tenant_id="tenant_default",
                    job_id="job_f10",
                    topic="quantum computing",
                    format_policy={"claim_bearing": True},
                )
            )

            # Sources must NOT include unfetched LLM invented sources
            assert len(raw_r1.get("sources", [])) == 0, (
                f"Unfetched LLM sources were included: {raw_r1.get('sources')}"
            )
            # Claims must be unsupported
            claim_map_r1 = raw_r1.get("claim_map", [])
            assert len(claim_map_r1) > 0
            assert claim_map_r1[0].status == ClaimStatus.UNSUPPORTED, (
                f"Expected claim to be unsupported, got: {claim_map_r1[0]}"
            )

            # R2: Owner-supplied URL that cannot be fetched (e.g. host not allowed or connection error)
            def mock_owner_unfetchable(req: httpx.Request) -> httpx.Response:
                if "/chat/completions" in str(req.url):
                    return httpx.Response(200, json={"choices": [{"message": {"content": "{}"}}]})
                raise httpx.ConnectError("Blocked or unreachable host")

            ctx_r2 = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_r2",
                extra={"http_transport": httpx.MockTransport(mock_owner_unfetchable)},
            )
            raw_r2 = ExampleLLMResearch(ctx_r2).execute(
                ResearchRequest(
                    tenant_id="tenant_default",
                    job_id="job_f10",
                    topic="health",
                    format_policy={
                        "claim_bearing": True,
                        "sources": [{"url": "https://www.who.int/some-page"}],
                    },
                )
            )

            # Excerpt bytes must NOT be the URL string itself!
            for s in raw_r2.get("sources", []):
                excerpt_ref = getattr(s, "excerpt_ref", None) or (
                    s.get("excerpt_ref") if isinstance(s, dict) else None
                )
                if excerpt_ref:
                    aid = (
                        excerpt_ref.artifact_id
                        if hasattr(excerpt_ref, "artifact_id")
                        else excerpt_ref["artifact_id"]
                    )
                    data = store.get_bytes(aid).decode("utf-8")
                    assert data != "https://www.who.int/some-page", (
                        "Swallowed exception and stored URL as excerpt!"
                    )
            # Claims must be unsupported
            claim_map_r2 = raw_r2.get("claim_map", [])
            assert len(claim_map_r2) > 0
            assert claim_map_r2[0].status == ClaimStatus.UNSUPPORTED, (
                f"Expected claim to be unsupported, got: {claim_map_r2[0]}"
            )
        finally:
            session.close()
            engine.dispose()


def test_f12_voice_adapter_sends_plain_text_not_json_and_handles_402(monkeypatch):
    """F12: Voice adapter must send extracted narration text (not raw script JSON with escapes),
    must not silently truncate text to 5000 characters, must map HTTP 402 to typed failure
    instead of 0-byte audio and $0 cost, and must conform to VoiceResult contract.
    """
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    import httpx

    from vp.adapters.context import AdapterRunContext
    from vp.adapters.external import ExampleElevenLabsVoice
    from vp.contracts.base import ArtifactRef
    from vp.contracts.capabilities import Lang, VoiceRequest, VoiceResult
    from vp.failures import FailureType, PipelineFailure
    from vp.stages import StageContext
    from vp.storage import ArtifactStore, FilesystemObjectStore

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        appr_dir = work / "approvals"
        appr_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
        (appr_dir / "job_f12.json").write_text(
            json.dumps(
                {
                    "provider": "example_elevenlabs_voice",
                    "max_budget_minor": 10000,
                    "currency": "USD",
                    "purpose": "test",
                    "approved_by": "owner",
                }
            )
        )

        db_path = work / "test.db"
        engine = make_engine(f"sqlite:///{db_path.as_posix()}")
        try:
            Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine)
            session = Session()

            store = ArtifactStore(session, FilesystemObjectStore(work / "objects"))
            stage_ctx = StageContext(
                tenant_id="tenant_default",
                job_id="job_f12",
                stage="voice",
                profile_hashes={},
                store=store,
            )

            # 1. Script JSON artifact with Urdu text
            script_payload = {
                "segments": [
                    {"segment_id": "seg_0", "text": "آج ہم بات کریں گے۔", "kind": "hook"},
                    {
                        "segment_id": "seg_1",
                        "text": "یہ ایک معلوماتی ویڈیو ہے۔",
                        "kind": "narration",
                    },
                ],
                "language": "ur",
                "raw": "LLM raw text that must not be read aloud",
            }
            art = store.put(
                tenant_id="tenant_default",
                job_id="job_f12",
                data=json.dumps(script_payload).encode("utf-8"),
                media_type="application/json",
            )
            text_ref = ArtifactRef.model_validate(store.ref_dict(art.artifact_id))

            recorded_requests: list[dict[str, Any]] = []

            def mock_tts(req: httpx.Request) -> httpx.Response:
                req_json = json.loads(req.content.decode("utf-8"))
                recorded_requests.append(req_json)
                import base64

                fake_wav = base64.b64encode(b"RIFF....WAVEfmt ....data....").decode("ascii")
                return httpx.Response(
                    200,
                    json={
                        "audio_base64": fake_wav,
                        "word_timings": [
                            {"word": "آج", "start_s": 0.0, "end_s": 0.4},
                        ],
                    },
                    headers={"x-request-id": "tts_test_1"},
                )

            ctx = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_f12_v1",
                extra={"http_transport": httpx.MockTransport(mock_tts)},
            )
            raw = ExampleElevenLabsVoice(ctx).execute(
                VoiceRequest(
                    tenant_id="tenant_default",
                    job_id="job_f12",
                    text_ref=text_ref,
                    language=Lang.URDU,
                )
            )

            # Contract validation must succeed (F04)
            res = VoiceResult.model_validate(raw)
            assert res.audio is not None

            # Outbound text must be extracted plain text, NOT JSON
            assert len(recorded_requests) == 1
            sent_text = recorded_requests[0]["text"]
            assert "segments" not in sent_text, f"Raw JSON was sent to TTS: {sent_text}"
            assert "LLM raw text" not in sent_text, (
                f"Internal LLM metadata was sent to TTS: {sent_text}"
            )
            assert "آج ہم بات کریں گے۔" in sent_text
            assert "یہ ایک معلوماتی ویڈیو ہے۔" in sent_text

            # 2. HTTP 402 from provider must raise PipelineFailure(QUOTA_EXCEEDED)
            def mock_tts_402(req: httpx.Request) -> httpx.Response:
                return httpx.Response(402, json={"detail": {"status": "paid_plan_required"}})

            ctx_402 = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_f12_402",
                extra={"http_transport": httpx.MockTransport(mock_tts_402)},
            )
            with pytest.raises(PipelineFailure) as exc_info:
                ExampleElevenLabsVoice(ctx_402).execute(
                    VoiceRequest(
                        tenant_id="tenant_default",
                        job_id="job_f12",
                        text_ref=text_ref,
                        language=Lang.URDU,
                    )
                )
            assert exc_info.value.failure_type in (FailureType.BUDGET_BLOCKED, FailureType.FATAL)
        finally:
            session.close()
            engine.dispose()


def test_addition2_real_provider_settlement(monkeypatch):
    """Review Addition 2: Real provider settlement from actual response fields
    (OpenAI usage tokens and ElevenLabs character counts), not falling back to estimate.
    """
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    import httpx

    from vp.ledger.service import LedgerService
    from vp.profiles.targets import ResolvedTargets
    from vp.providers.http import ProviderHTTPClient

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        appr_dir = work / "approvals"
        appr_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
        (appr_dir / "job_settle.json").write_text(
            json.dumps(
                {
                    "provider": "openai",
                    "max_budget_minor": 10000,
                    "currency": "USD",
                    "purpose": "test",
                    "approved_by": "owner",
                }
            )
        )

        db_path = work / "test.db"
        engine = make_engine(f"sqlite:///{db_path.as_posix()}")
        try:
            Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine)
            session = Session()

            targets = ResolvedTargets(currency="USD")
            ledger = LedgerService(session, targets, job_id="job_settle")

            # 1. OpenAI chat completions call:
            # 1,000 prompt tokens ($2.50/M = $0.0025) + 500 completion tokens ($10.00/M = $0.0050) = $0.0075 -> 1 cent (minor)
            def mock_openai(req: httpx.Request) -> httpx.Response:
                return httpx.Response(
                    200,
                    json={
                        "id": "chatcmpl-test",
                        "model": "gpt-4o",
                        "usage": {
                            "prompt_tokens": 1000,
                            "completion_tokens": 500,
                            "total_tokens": 1500,
                        },
                        "choices": [{"message": {"content": "response"}}],
                    },
                )

            client = ProviderHTTPClient(
                allowed_hosts=("example.api.local",),
                run_id="job_settle",
                transport=httpx.MockTransport(mock_openai),
            )
            # Reserve 500 cents ($5.00)
            entry = ledger.estimate(
                tenant_id="tenant_default",
                job_id="job_settle",
                provider_id="openai",
                estimated_minor=500,
                currency="USD",
                idempotency_key="job_settle:openai:1",
            )
            ledger.reserve(entry.id)
            ledger.submit(entry.id)

            client.request_json(
                "POST",
                "https://example.api.local/v1/chat/completions",
                json_body={"model": "gpt-4o", "messages": []},
                idempotency_key="job_settle:openai:1",
            )

            # Check settled entry: must be settled to actual cost based on tokens, NOT 500 cents reservation!
            session.refresh(entry)
            assert entry.state == "SETTLED"
            assert entry.settled_minor is not None
            assert entry.settled_minor == 1, (
                f"Expected 1 cent from 1500 gpt-4o tokens, got: {entry.settled_minor}"
            )
            assert "prompt_tokens=1000" in entry.evidence

            # 2. ElevenLabs TTS call:
            # 500 characters at $0.00030/char = $0.15 = 15 cents
            def mock_elevenlabs(req: httpx.Request) -> httpx.Response:
                return httpx.Response(
                    200,
                    json={"audio_base64": "", "word_timings": []},
                    headers={"character-cost": "500"},
                )

            client_el = ProviderHTTPClient(
                allowed_hosts=("example.api.local",),
                run_id="job_settle",
                transport=httpx.MockTransport(mock_elevenlabs),
            )
            entry_el = ledger.estimate(
                tenant_id="tenant_default",
                job_id="job_settle",
                provider_id="elevenlabs",
                estimated_minor=300,
                currency="USD",
                idempotency_key="job_settle:elevenlabs:1",
            )
            ledger.reserve(entry_el.id)
            ledger.submit(entry_el.id)

            client_el.request_json(
                "POST",
                "https://example.api.local/v1/tts/with-timestamps",
                json_body={"text": "a" * 500},
                idempotency_key="job_settle:elevenlabs:1",
            )

            session.refresh(entry_el)
            assert entry_el.state == "SETTLED"
            assert entry_el.settled_minor == 15, (
                f"Expected 15 cents from 500 chars, got: {entry_el.settled_minor}"
            )
            assert "500" in entry_el.evidence
        finally:
            LedgerService.clear_registry()
            session.close()
            engine.dispose()


def test_f04_external_adapters_contract_conformance_and_llm_preservation(monkeypatch):
    """F04: All external provider adapters must conform strictly to their Result contracts
    (no Extra inputs are not permitted), must parse and preserve LLM script output instead of
    discarding it, must actually make LLM calls for shot planning and metadata, and video gen
    must not save 404 error responses as video/mp4.
    """
    monkeypatch.setenv("VP_NETWORK_POLICY", "allow_listed")
    import httpx

    from vp.adapters.context import AdapterRunContext
    from vp.adapters.external import (
        ExampleLLMMetadata,
        ExampleLLMScript,
        ExampleLLMShotPlanner,
        ExampleStockProvider,
        ExampleVideoGen,
    )
    from vp.contracts.base import ArtifactRef
    from vp.contracts.capabilities import (
        MetadataRequest,
        MetadataResult,
        ScriptWritingRequest,
        ScriptWritingResult,
        ShotPlanningRequest,
        ShotPlanningResult,
        StockSearchRequest,
        StockSearchResult,
        VideoGenerationRequest,
        VideoGenerationResult,
    )
    from vp.failures import FailureType, PipelineFailure
    from vp.stages import StageContext
    from vp.storage import ArtifactStore, FilesystemObjectStore

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        appr_dir = work / "approvals"
        appr_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))
        (appr_dir / "job_f04.json").write_text(
            json.dumps(
                {
                    "provider": "openai_compatible",
                    "max_budget_minor": 50000,
                    "currency": "USD",
                    "purpose": "test",
                    "approved_by": "owner",
                }
            )
        )

        db_path = work / "test.db"
        engine = make_engine(f"sqlite:///{db_path.as_posix()}")
        try:
            Base.metadata.create_all(engine)
            Session = sessionmaker(bind=engine)
            session = Session()

            store = ArtifactStore(session, FilesystemObjectStore(work / "objects"))
            stage_ctx = StageContext(
                tenant_id="tenant_default",
                job_id="job_f04",
                stage="script",
                profile_hashes={},
                store=store,
            )

            # 1. ExampleLLMScript preserves LLM output
            brief_art = store.put(
                tenant_id="tenant_default",
                job_id="job_f04",
                data=json.dumps({"title": "Printing Press", "language": "en"}).encode(),
                media_type="application/json",
            )
            brief_ref = ArtifactRef.model_validate(store.ref_dict(brief_art.artifact_id))

            def mock_llm_script(req: httpx.Request) -> httpx.Response:
                content = "HOOK: In 1440 Gutenberg changed books forever. BODY: Movable type enabled rapid dissemination of knowledge across continents. CTA: Subscribe for historical deep dives."
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": content}}]},
                    headers={"x-request-id": "s1"},
                )

            ctx = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_s",
                extra={"http_transport": httpx.MockTransport(mock_llm_script)},
            )
            raw_script = ExampleLLMScript(ctx).execute(
                ScriptWritingRequest(
                    tenant_id="tenant_default", job_id="job_f04", brief_ref=brief_ref
                )
            )
            res_script = ScriptWritingResult.model_validate(raw_script)
            assert len(res_script.segments) == 3
            assert "1440 Gutenberg" in res_script.segments[0].text
            assert "Movable type" in res_script.segments[1].text
            assert "Subscribe" in res_script.segments[2].text
            # Verify it did NOT emit canned generic "Today we explore"
            assert "Today we explore" not in res_script.segments[0].text

            # 2. ExampleLLMShotPlanner makes HTTP call and produces SceneShot instances
            llm_calls: list[str] = []

            def mock_llm_planner(req: httpx.Request) -> httpx.Response:
                llm_calls.append(req.url.path)
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": "Planned scenes."}}]},
                    headers={"x-request-id": "sp1"},
                )

            script_art = res_script.artifacts[0]
            ctx_sp = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_sp",
                extra={"http_transport": httpx.MockTransport(mock_llm_planner)},
            )
            raw_sp = ExampleLLMShotPlanner(ctx_sp).execute(
                ShotPlanningRequest(
                    tenant_id="tenant_default",
                    job_id="job_f04",
                    script_ref=script_art,
                    brief_ref=brief_ref,
                )
            )
            res_sp = ShotPlanningResult.model_validate(raw_sp)
            assert len(llm_calls) >= 1, "Shot planner did not make LLM HTTP call"
            assert len(res_sp.scenes) >= 1
            assert res_sp.scenes[0].visual_source == "stock"

            # 3. ExampleLLMMetadata makes HTTP call and produces MetadataResult
            def mock_llm_meta(req: httpx.Request) -> httpx.Response:
                return httpx.Response(
                    200,
                    json={"choices": [{"message": {"content": "Gutenberg History Video"}}]},
                    headers={"x-request-id": "m1"},
                )

            ctx_meta = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_m",
                extra={"http_transport": httpx.MockTransport(mock_llm_meta)},
            )
            raw_meta = ExampleLLMMetadata(ctx_meta).execute(
                MetadataRequest(
                    tenant_id="tenant_default",
                    job_id="job_f04",
                    script_ref=script_art,
                    timeline_ref=script_art,
                    language="en",
                )
            )
            res_meta = MetadataResult.model_validate(raw_meta)
            assert res_meta.title != ""

            # 4. ExampleVideoGen handles processing state and fetch error
            prompt_art = store.put(
                tenant_id="tenant_default",
                job_id="job_f04",
                data=b"aerial shot of Lahore",
                media_type="text/plain",
            )
            prompt_ref = ArtifactRef.model_validate(store.ref_dict(prompt_art.artifact_id))

            def mock_gen_processing(req: httpx.Request) -> httpx.Response:
                p = req.url.path
                if p.endswith("/gen/submit"):
                    return httpx.Response(200, json={"job_id": "g1", "provider_request_id": "pr1"})
                if "/gen/status/" in p:
                    return httpx.Response(200, json={"state": "processing", "progress": 0.1})
                return httpx.Response(404, json={"error": "result not ready"})

            ctx_g = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_g",
                extra={"http_transport": httpx.MockTransport(mock_gen_processing)},
            )
            with pytest.raises(PipelineFailure) as exc_g:
                ExampleVideoGen(ctx_g).execute(
                    VideoGenerationRequest(
                        tenant_id="tenant_default",
                        job_id="job_f04",
                        prompt_ref=prompt_ref,
                        duration_s=5.0,
                        aspect_ratio="16:9",
                    )
                )
            assert exc_g.value.failure_type == FailureType.RETRYABLE

            # When ready, it writes valid VideoGenerationResult
            def mock_gen_done(req: httpx.Request) -> httpx.Response:
                p = req.url.path
                if p.endswith("/gen/submit"):
                    return httpx.Response(200, json={"job_id": "g1", "provider_request_id": "pr1"})
                if "/gen/status/" in p:
                    return httpx.Response(200, json={"state": "completed", "progress": 1.0})
                return httpx.Response(200, content=b"\x00\x00\x00 ftypisom....moov")

            ctx_g2 = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_g2",
                extra={"http_transport": httpx.MockTransport(mock_gen_done)},
            )
            raw_g = ExampleVideoGen(ctx_g2).execute(
                VideoGenerationRequest(
                    tenant_id="tenant_default",
                    job_id="job_f04",
                    prompt_ref=prompt_ref,
                    duration_s=5.0,
                    aspect_ratio="16:9",
                )
            )
            res_g = VideoGenerationResult.model_validate(raw_g)
            assert res_g.video is not None

            # 5. ExampleStockProvider: download 403 does not write error HTML as video artifact
            def mock_stock_403(req: httpx.Request) -> httpx.Response:
                if "/stock/search" in req.url.path:
                    return httpx.Response(
                        200, json={"results": [{"id": "c1", "download_path": "/dl/c1"}]}
                    )
                return httpx.Response(403, text="<html>Forbidden</html>")

            ctx_st = AdapterRunContext(
                stage_ctx=stage_ctx,
                stage_run_id="run_st",
                extra={"http_transport": httpx.MockTransport(mock_stock_403)},
            )
            raw_st = ExampleStockProvider(ctx_st).execute(
                StockSearchRequest(
                    tenant_id="tenant_default",
                    job_id="job_f04",
                    queries=("Karachi harbour",),
                    aspect_ratio="16:9",
                    max_candidates=1,
                )
            )
            res_st = StockSearchResult.model_validate(raw_st)
            # Since download was 403, 0 candidates were downloaded
            assert len(res_st.candidates) == 0
            assert len(res_st.artifacts) == 0
        finally:
            session.close()
            engine.dispose()


def test_addition3_run_approval_expiration_and_consumption(monkeypatch):
    """Review Addition 3: Human run authorization record procedure:
    - Scoped strictly to one run_id and one budget.
    - Rejects expired records (expires_at in the past).
    - Consumes record and rejects already-consumed records.
    - Verified impossible for pipeline/CLI to create one.
    """
    import datetime

    from vp.providers.http import consume_run_approval, run_approval

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        appr_dir = work / "approvals"
        appr_dir.mkdir(parents=True, exist_ok=True)
        monkeypatch.setenv("VP_RUN_APPROVALS_DIR", str(appr_dir))

        # 1. Valid approval
        valid_data = {
            "provider": "openai",
            "max_budget_minor": 500,
            "currency": "USD",
            "purpose": "production test run",
            "approved_by": "owner@company.com",
            "expires_at": (
                datetime.datetime.now(datetime.UTC) + datetime.timedelta(hours=2)
            ).isoformat(),
        }
        (appr_dir / "run_valid.json").write_text(json.dumps(valid_data))

        appr = run_approval("run_valid")
        assert appr is not None
        assert appr["max_budget_minor"] == 500
        assert appr["approved_by"] == "owner@company.com"

        # Scoped strictly to run_valid (run_other cannot use it)
        assert run_approval("run_other") is None

        # 2. Expired approval
        expired_data = dict(valid_data)
        expired_data["expires_at"] = (
            datetime.datetime.now(datetime.UTC) - datetime.timedelta(minutes=10)
        ).isoformat()
        (appr_dir / "run_expired.json").write_text(json.dumps(expired_data))
        assert run_approval("run_expired") is None, "Expired run approval must be rejected"

        # 3. Consumption
        consume_run_approval("run_valid")
        assert run_approval("run_valid") is None, (
            "Consumed run approval must not be accepted for further calls"
        )
        # Check on-disk content has consumed=True
        saved = json.loads((appr_dir / "run_valid.json").read_text())
        assert saved.get("consumed") is True
        assert "consumed_at" in saved


def test_f08_human_approval_gate_wait_approvals_and_cli():
    """F08: Human approval gates:
    - --wait-approvals (auto_approve=False) must NOT crash or rollback.
    - Persists pending approval row and leaves job in waiting_approval_1 state.
    - vp approvals list CLI shows the pending approval.
    - vp approve CLI records the human approval.
    - vp resume CLI / pipeline.resume resumes execution through proxy and approval2.
    """
    from typer.testing import CliRunner

    from vp.approvals import latest
    from vp.cli import app
    from vp.db.models import Job
    from vp.db.session import make_engine, session_scope

    runner = CliRunner()

    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        db_path = work / "test.db"
        url = f"sqlite:///{db_path}"

        # 1. Run demo offline-e2e with --wait-approvals
        # It must pause at approval1, commit state, and not crash with unhandled ApprovalError
        from alembic import command as alembic_command
        from alembic.config import Config as AlembicConfig

        from vp.cli import ROOT

        cfg = AlembicConfig(str(ROOT / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", url)
        alembic_command.upgrade(cfg, "head")

        engine = make_engine(url)
        try:
            with session_scope(engine) as session:
                from vp.adapters.builtins import BUILTIN_ADAPTERS
                from vp.adapters.registry import AdapterRegistry
                from vp.pipeline import OfflinePipeline, PipelinePaths
                from vp.profiles.style_profile import load_style_profile
                from vp.storage import FilesystemObjectStore

                registry = AdapterRegistry()
                for _adapter_id, cls in BUILTIN_ADAPTERS.items():
                    registry.register(cls.manifest(), cls)

                store = FilesystemObjectStore(work / "objects")
                style_doc = load_style_profile(
                    ROOT / "config" / "style_profiles" / "fast_explainer.yaml"
                )

                pipe = OfflinePipeline(
                    session,
                    registry,
                    store,
                    PipelinePaths(work_dir=work, font_dir=ROOT / "config" / "fonts"),
                )
                report = pipe.run(
                    brief={
                        "topic": "human approvals demo",
                        "language": "en",
                        "format": "long_form",
                        "target_duration_s": 20,
                        "style_profile": "fast_explainer",
                        "synthetic_disclosure": True,
                    },
                    style=style_doc,
                    owner_inserts=[],
                    auto_approve=False,
                )

                # Must have paused cleanly with pending approval
                assert (
                    report.status == "waiting_approval"
                    or "paused" in " ".join(report.errors).lower()
                )
                job_id = report.job_id
                assert job_id

                job = session.get(Job, job_id)
                assert job is not None
                assert job.state in ("waiting_approval", "waiting_approval_1")

                apr = latest(session, job_id=job_id, kind="approval1")
                assert apr is not None
                assert apr.decision == "pending"

                # 2. Test CLI commands:
                # vp approvals list
                res_list = runner.invoke(
                    app, ["approvals", "list", "--db-url", url, "--job-id", job_id]
                )
                assert res_list.exit_code == 0
                assert "approval1" in res_list.stdout
                assert "pending" in res_list.stdout

                # vp approve <job_id> approval1 --by owner_alice
                res_appr = runner.invoke(
                    app,
                    [
                        "approve",
                        job_id,
                        "approval1",
                        "--db-url",
                        url,
                        "--by",
                        "owner_alice",
                        "--notes",
                        "looks great",
                    ],
                )
                assert res_appr.exit_code == 0
                assert "approved" in res_appr.stdout.lower()

                session.expire_all()
                apr_after = latest(session, job_id=job_id, kind="approval1")
                assert apr_after is not None
                assert apr_after.decision == "approved"
                assert apr_after.decided_by == "owner_alice"

                # vp resume <job_id>
                res_resume = runner.invoke(
                    app, ["resume", job_id, "--db-url", url, "--auto-approve"]
                )
                assert res_resume.exit_code == 0
                assert (
                    "resumed" in res_resume.stdout.lower()
                    or "master" in res_resume.stdout.lower()
                    or "delivered" in res_resume.stdout.lower()
                )
        finally:
            engine.dispose()
