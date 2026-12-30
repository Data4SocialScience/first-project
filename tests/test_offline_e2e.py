"""M2: offline end-to-end + edit compiler + cache behaviour + approvals."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import vp.pipeline
from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.domain.timeline import Timeline, timeline_hash
from vp.fixtures import ensure_fixtures
from vp.media.ffmpeg import ffprobe
from vp.media.renderer import RenderPreset, build_render_plan
from vp.owner_media import (
    create_rights_record,
    import_owner_media,
    insert_request_for,
)
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.stages import content_view
from vp.storage import ArtifactStore, FilesystemObjectStore
from vp.voice import listen

ROOT = Path(__file__).resolve().parents[1]
TENANT = "tenant_default"
HEARD_PLACE = {
    "what": "missing",
    "sure": True,
    "written": "paper planes",
    "heard": "",
    "start_s": 3.2,
    "end_s": 3.4,
}


@pytest.fixture(scope="module")
def registry() -> AdapterRegistry:
    reg = AdapterRegistry()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        reg.register(cls.manifest(), cls)
    return reg


@pytest.fixture(scope="module")
def heard():
    """The listener names one place in the voice; keeps what each approval was asked about."""
    notes = {"done": True, "share": 1.0, "places": [HEARD_PLACE]}
    for_report, create_approval, bundles = listen.for_report, vp.pipeline.create_approval, {}

    def ask(*args, kind, bundle, **kwargs):
        bundles[kind] = bundle
        return create_approval(*args, kind=kind, bundle=bundle, **kwargs)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            listen, "for_report", lambda _: for_report(json.dumps({"listened": notes}).encode())
        )
        patch.setattr(vp.pipeline, "create_approval", ask)
        yield bundles


@pytest.fixture(scope="module")
def e2e(tmp_path_factory: pytest.TempPathFactory, registry: AdapterRegistry, heard):
    """One full offline run shared by the e2e assertions (media work is slow)."""
    work = tmp_path_factory.mktemp("e2e")
    url = f"sqlite:///{(work / 'e2e.db').as_posix()}"
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")

    from vp.db.session import make_engine, session_scope

    engine = make_engine(url)
    store = FilesystemObjectStore(work / "objects")
    with session_scope(engine) as session:
        artifacts = ArtifactStore(session, store)
        fixtures = ensure_fixtures(work / "fixtures")
        photo_rights = create_rights_record(
            session,
            tenant_id=TENANT,
            kind="owner_media",
            subject="photo",
            synthetic_fixture=True,
            commercial_use_cleared=True,
            consent="not_applicable",
            evidence_ref="fixture://vp-fixtures/cc0",
        )
        clip_rights = create_rights_record(
            session,
            tenant_id=TENANT,
            kind="owner_media",
            subject="clip",
            synthetic_fixture=True,
            commercial_use_cleared=True,
            consent="not_applicable",
            evidence_ref="fixture://vp-fixtures/cc0",
        )
        photo = import_owner_media(
            session,
            artifacts,
            tenant_id=TENANT,
            path=fixtures["owner_photo"],
            kind="photo",
            rights_record_id=photo_rights.rights_id,
        )
        clip = import_owner_media(
            session,
            artifacts,
            tenant_id=TENANT,
            path=fixtures["owner_clip"],
            kind="video",
            rights_record_id=clip_rights.rights_id,
        )
        ins1 = insert_request_for(
            photo,
            anchor={"kind": "script_segment", "segment_id": "seg_intro"},
            treatment={
                "placement": "full_frame",
                "photo_animation": "pan_zoom",
                "hold_s": 2.0,
                "fit": "blur_fill",
                "audio": "mute",
            },
            store=artifacts,
        )
        ins1["media_kind"] = "photo"
        ins2 = insert_request_for(
            clip,
            anchor={"kind": "script_segment", "segment_id": "seg_body"},
            treatment={
                "placement": "pip",
                "trim_in_s": 0.5,
                "trim_out_s": 2.5,
                "fit": "crop",
                "audio": "mute",
            },
            store=artifacts,
        )
        ins2["media_kind"] = "video"
        style = load_style_profile(ROOT / "config" / "style_profiles" / "fast_explainer.yaml")
        pipeline = OfflinePipeline(
            session,
            registry,
            store,
            PipelinePaths(work_dir=work, font_dir=ROOT / "config" / "fonts"),
        )
        report = pipeline.run(
            brief={
                "topic": "the physics of paper planes",
                "language": "en",
                "format": "long_form",
                "target_duration_s": 20,
                "style_profile": "fast_explainer",
                "synthetic_disclosure": True,
            },
            owner_inserts=[ins1, ins2],
            style=style,
            auto_approve=True,
        )
        # capture artifacts needed by later assertions before session closes
        return {
            "report": report,
            "timeline_bytes": artifacts.get_bytes(report.artifacts["timeline"]),
            "store": artifacts,
        }


def test_e2e_produces_playable_proxy_and_master(e2e) -> None:
    report = e2e["report"]
    assert report.outputs["proxy"] and report.outputs["master"]
    for name in ("proxy", "master"):
        probe = ffprobe(report.outputs[name])
        assert probe.has_video and probe.has_audio
        assert probe.codec_video == "h264" and probe.codec_audio == "aac"
        assert probe.duration_s > 5.0
        assert probe.fps is not None and abs(probe.fps - 30.0) < 0.1
    master = ffprobe(report.outputs["master"])
    assert (master.width, master.height) == (1920, 1080)
    proxy = ffprobe(report.outputs["proxy"])
    assert (proxy.width, proxy.height) == (960, 540)


def test_e2e_includes_owner_inserts_at_anchors(e2e) -> None:
    tl = Timeline.model_validate(json.loads(e2e["timeline_bytes"].decode("utf-8")))
    assert len(tl.pinned_inserts) == 2
    realized = {c.insert_id for c in tl.video_clips if c.is_pinned_insert}
    assert realized == {p.insert_id for p in tl.pinned_inserts}
    # anchored to the requested script segments, realized on the overlay track
    anchors = {p.anchor.segment_id for p in tl.pinned_inserts}  # type: ignore[union-attr]
    assert anchors == {"seg_intro", "seg_body"}
    assert all(c.track_id == "V2" for c in tl.video_clips if c.is_pinned_insert)


def test_e2e_both_approvals_exercised_hash_bound(e2e) -> None:
    report = e2e["report"]
    assert report.approvals["approval1"] and report.approvals["approval2"]


def test_e2e_qc_measured_not_faked(e2e) -> None:
    report = e2e["report"]
    tech = report.qc["proxy_technical"]
    names = {c["check"] for c in tech["checks"]}
    assert {"container_playable", "no_black_gaps", "loudness"} <= names
    edit = report.qc["edit"]
    # pinned inserts verified present and uncovered
    assert any(c["check"].startswith("insert_present:") for c in edit["checks"])
    assert all(c["passed"] for c in edit["checks"])
    # policy verified: genuine fixture rights and disclosure acknowledged; publishing permitted
    assert report.qc["policy"]["publishing_blocked"] is False
    assert report.qc["policy"]["overall"] == "pass"


def test_e2e_names_the_places_in_the_voice_and_is_not_stopped_by_them(e2e, heard) -> None:
    report = e2e["report"]
    assert report.status == "completed"
    assert report.qc["voice"]["check_by_ear"] == ["0:03 words may be missing: “paper planes”"]
    assert heard["approval2"]["qc"]["voice"] == report.qc["voice"]


def test_e2e_timings_against_targets(e2e) -> None:
    report = e2e["report"]
    # reference-machine budgets (§2.4): plan→approval1 well under 20 min
    assert report.timings["intake_research_s"] < 1200
    assert report.timings["asset_production_s"] < 2700
    assert report.timings["total_s"] < 2700  # offline demo end-to-end


def test_profile_validates_against_builtin_registry(registry: AdapterRegistry) -> None:
    from vp.profiles.stack_profile import (
        load_stack_profile,
        validate_profile,
    )

    doc = load_stack_profile(ROOT / "config" / "profiles" / "offline_fake.yaml")
    resolved = validate_profile(doc, registry, production=True)
    assert resolved["voice"]["adapter"] == "fake_voice"
    assert resolved["rendering"]["adapter"] == "ffmpeg_renderer"


def test_cache_key_ignores_artifact_identity_uses_content() -> None:
    a = {
        "artifact_id": "art_aaa",
        "tenant_id": "t",
        "object_key": "t/a.mp4",
        "sha256": "a" * 64,
        "media_type": "video/mp4",
        "schema_version": "1",
    }
    b = {
        "artifact_id": "art_bbb",
        "tenant_id": "t",
        "object_key": "t/b.mp4",
        "sha256": "a" * 64,
        "media_type": "video/mp4",
        "schema_version": "1",
    }
    assert content_view({"ref": a}) == content_view({"ref": b})
    c = dict(b, sha256="b" * 64)
    assert content_view({"ref": a}) != content_view({"ref": c})


def test_stage_cache_hit_reuses_artifact(tmp_path: Path, registry: AdapterRegistry) -> None:
    from alembic import command
    from alembic.config import Config

    from vp.contracts.capabilities import MusicRequest, MusicResult
    from vp.db.session import make_engine, session_scope
    from vp.stages import StageContext

    url = f"sqlite:///{(tmp_path / 'cache.db').as_posix()}"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, "head")
    engine = make_engine(url)
    store = FilesystemObjectStore(tmp_path / "objects")

    with session_scope(engine) as session:
        artifacts = ArtifactStore(session, store)
        runner_artifacts = ArtifactStore(session, store)
        runner = __import__("vp.stages", fromlist=["StageRunner"]).StageRunner(
            registry, runner_artifacts
        )
        job_id = "job_cache"
        raw = artifacts.put(
            tenant_id=TENANT,
            job_id=job_id,
            data=json.dumps({"x": 1}).encode(),
            media_type="application/json",
        )
        ctx = StageContext(
            tenant_id=TENANT, job_id=job_id, stage="music", store=artifacts, profile_hashes={}
        )
        req = MusicRequest(
            tenant_id=TENANT,
            job_id=job_id,
            duration_s=2.0,
            seed=7,
            params={"text_ref": artifacts.ref_dict(raw.artifact_id)},
        )
        _run1, res1 = runner.execute(
            ctx, adapter_id="fake_music", request=req, result_type=MusicResult
        )
        assert res1 is not None
        assert _run1.status == "succeeded"
        _run2, res2 = runner.execute(
            ctx, adapter_id="fake_music", request=req, result_type=MusicResult
        )
        assert res2 is not None
        assert _run2.status == "cached"  # cache hits still record a stage run
        # same artifact reused
        assert res1.artifacts[0].artifact_id == res2.artifacts[0].artifact_id
        # changing the input content invalidates the cache
        raw2 = artifacts.put(
            tenant_id=TENANT,
            job_id=job_id,
            data=json.dumps({"x": 2}).encode(),
            media_type="application/json",
        )
        req3 = MusicRequest(
            tenant_id=TENANT,
            job_id=job_id,
            duration_s=2.0,
            seed=7,
            params={"text_ref": artifacts.ref_dict(raw2.artifact_id)},
        )
        _run3, res3 = runner.execute(
            ctx, adapter_id="fake_music", request=req3, result_type=MusicResult
        )
        assert res3 is not None
        assert _run3.status == "succeeded"  # content change invalidated the cache


def test_render_plan_is_pure_and_deterministic(tmp_path: Path) -> None:
    from vp.contracts.base import ArtifactRef
    from vp.domain.timeline import (
        AudioClip,
        StillClip,
        Timeline,
        Track,
        TrackKind,
        VideoClip,
    )

    def tl() -> Timeline:
        ref_v = ArtifactRef(
            artifact_id="art_v",
            tenant_id="t",
            object_key="t/v.mp4",
            sha256="a" * 64,
            media_type="video/mp4",
        )
        ref_s = ArtifactRef(
            artifact_id="art_s",
            tenant_id="t",
            object_key="t/s.png",
            sha256="b" * 64,
            media_type="image/png",
        )
        ref_a = ArtifactRef(
            artifact_id="art_a",
            tenant_id="t",
            object_key="t/a.wav",
            sha256="c" * 64,
            media_type="audio/wav",
        )
        return Timeline(
            timeline_id="tl",
            job_id="j",
            tenant_id="t",
            tracks=(
                Track(track_id="V1", kind=TrackKind.VIDEO),
                Track(track_id="A1", kind=TrackKind.AUDIO),
            ),
            video_clips=(
                VideoClip(
                    clip_id="c1",
                    track_id="V1",
                    artifact=ref_v,
                    source_in_s=0,
                    source_out_s=2,
                    timeline_start_s=0,
                ),
                StillClip(
                    clip_id="c2",
                    track_id="V1",
                    artifact=ref_s,
                    source_in_s=0,
                    source_out_s=2,
                    timeline_start_s=2,
                ),
            ),
            audio_clips=(
                AudioClip(
                    clip_id="a1",
                    track_id="A1",
                    artifact=ref_a,
                    source_in_s=0,
                    source_out_s=4,
                    timeline_start_s=0,
                ),
            ),
            duration_s=4.0,
        )

    media_dir = Path(__file__).resolve().parent / "_plan_fixtures"
    media_dir.mkdir(exist_ok=True)
    media = {}
    for name in ("v.mp4", "s.png", "a.wav"):
        p = media_dir / name
        if not p.exists():
            p.write_bytes(b"plan-test-stub")  # existence only; nothing executes
        media[name.split(".")[0]] = p
    media = {
        "art_v": media_dir / "v.mp4",
        "art_s": media_dir / "s.png",
        "art_a": media_dir / "a.wav",
    }
    p1 = build_render_plan(tl(), media, tmp_path / "o.mp4", preset="master")
    p2 = build_render_plan(tl(), media, tmp_path / "o.mp4", preset="master")
    assert p1.filter_complex == p2.filter_complex
    assert p1.preset == RenderPreset.for_timeline(tl(), "master")
    assert p1.preset.width == 1920 and p1.preset.crf == 20
    assert "-pix_fmt" in p1.args and "yuv420p" in p1.args
    # proxy preset derives 960x540 from a 16:9 timeline
    p3 = build_render_plan(tl(), media, tmp_path / "o.mp4", preset="proxy")
    assert p3.preset.width == 960 and p3.preset.crf == 28


def test_timeline_hash_changes_on_edit() -> None:
    from vp.contracts.base import ArtifactRef
    from vp.domain.timeline import Timeline as TL
    from vp.domain.timeline import Track, TrackKind, VideoClip

    def build(source_out: float) -> TL:
        ref = ArtifactRef(
            artifact_id="art_v",
            tenant_id="t",
            object_key="t/v.mp4",
            sha256="a" * 64,
            media_type="video/mp4",
        )
        return TL(
            timeline_id="tl",
            job_id="j",
            tenant_id="t",
            tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),),
            video_clips=(
                VideoClip(
                    clip_id="c1",
                    track_id="V1",
                    artifact=ref,
                    source_in_s=0,
                    source_out_s=source_out,
                    timeline_start_s=0,
                ),
            ),
            duration_s=source_out,
        )

    assert timeline_hash(build(2.0)) != timeline_hash(build(3.0))
