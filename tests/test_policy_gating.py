import tempfile
from pathlib import Path

import pytest

from vp.adapters.builtins import BUILTIN_ADAPTERS
from vp.adapters.registry import AdapterRegistry
from vp.db.models import Approval, Job
from vp.db.session import make_engine, session_scope
from vp.failures import FailureType, PipelineFailure
from vp.fixtures import ensure_fixtures
from vp.owner_media import (
    create_rights_record,
    import_owner_media,
    insert_request_for,
)
from vp.pipeline import OfflinePipeline, PipelinePaths
from vp.profiles.style_profile import load_style_profile
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parent.parent
TENANT = "tenant_default"


def test_nf02_policy_qc_failure_strictly_gates_renders_and_delivery():
    """NF02: Policy QC failure (e.g. uncleared commercial rights) must stop the job,
    mark approval2 as rejected, set job.state to qc_rejected, raise PipelineFailure,
    and leave NO master file, NO vertical file, and NO delivery record.
    """
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        url = f"sqlite:///{(work / 'e2e.db').as_posix()}"
        from alembic import command
        from alembic.config import Config

        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", url)
        command.upgrade(cfg, "head")

        reg = AdapterRegistry()
        for _adapter_id, cls in BUILTIN_ADAPTERS.items():
            reg.register(cls.manifest(), cls)

        engine = make_engine(url)
        store = FilesystemObjectStore(work / "objects")

        with session_scope(engine) as session:
            artifacts = ArtifactStore(session, store)
            fixtures = ensure_fixtures(work / "fixtures")

            # commercial_use_cleared=False ensures Policy QC fails
            photo_rights = create_rights_record(
                session,
                tenant_id=TENANT,
                kind="owner_media",
                subject="photo",
                synthetic_fixture=True,
                commercial_use_cleared=False,
                consent="not_applicable",
            )
            clip_rights = create_rights_record(
                session,
                tenant_id=TENANT,
                kind="owner_media",
                subject="clip",
                synthetic_fixture=True,
                commercial_use_cleared=False,
                consent="not_applicable",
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
                reg,
                store,
                PipelinePaths(work_dir=work, font_dir=ROOT / "config" / "fonts"),
            )

            brief = {
                "topic": "the physics of paper planes",
                "language": "en",
                "format": "long_form",
                "target_duration_s": 20,
                "style_profile": "fast_explainer",
            }

            # Under NF02, a policy QC failure MUST raise PipelineFailure(INTEGRITY_FAILED)
            with pytest.raises(PipelineFailure) as exc_info:
                pipeline.run(
                    brief=brief,
                    owner_inserts=[ins1, ins2],
                    style=style,
                    auto_approve=True,
                )

            assert exc_info.value.failure_type == FailureType.INTEGRITY_FAILED
            assert "policy" in str(exc_info.value).lower()

            # Inspect database: job state must be qc_rejected
            job = session.query(Job).first()
            assert job is not None
            assert job.state == "qc_rejected"

            # Approval 2 must be recorded as rejected
            apr2 = session.query(Approval).filter_by(kind="approval2").first()
            assert apr2 is not None
            assert apr2.decision == "rejected"

            # Outputs directory must NOT contain master video or vertical video
            out_dir = work / "outputs"
            if out_dir.exists():
                master_files = list(out_dir.glob("*_master.mp4"))
                vertical_files = list(out_dir.glob("*_vertical.mp4"))
                assert master_files == [], (
                    f"Master video was rendered to disk despite rights failure: {master_files}"
                )
                assert vertical_files == [], (
                    f"Vertical video was rendered to disk despite rights failure: {vertical_files}"
                )

            # Delivery outputs must not exist
            if out_dir.exists():
                all_delivered = list(out_dir.glob("*"))
                assert all_delivered == [], (
                    f"Files were delivered to outputs/ despite rights failure: {all_delivered}"
                )

        engine.dispose()


def test_cleared_assets_with_synthetic_disclosure_pass_policy_qc_and_produce_outputs():
    """Prove that when assets have genuine clearance (commercial_use_cleared=True)
    and synthetic disclosure is acknowledged, Policy QC passes and outputs render.
    """
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        url = f"sqlite:///{(work / 'e2e_pass.db').as_posix()}"
        from alembic import command
        from alembic.config import Config

        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("sqlalchemy.url", url)
        command.upgrade(cfg, "head")

        reg = AdapterRegistry()
        for _adapter_id, cls in BUILTIN_ADAPTERS.items():
            reg.register(cls.manifest(), cls)

        engine = make_engine(url)
        store = FilesystemObjectStore(work / "objects")

        with session_scope(engine) as session:
            artifacts = ArtifactStore(session, store)
            fixtures = ensure_fixtures(work / "fixtures")

            # commercial_use_cleared=True and valid consent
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
                reg,
                store,
                PipelinePaths(work_dir=work, font_dir=ROOT / "config" / "fonts"),
            )

            brief = {
                "topic": "the physics of paper planes",
                "language": "en",
                "format": "long_form",
                "target_duration_s": 20,
                "style_profile": "fast_explainer",
                "synthetic_disclosure": True,
            }

            report = pipeline.run(
                brief=brief,
                owner_inserts=[ins1, ins2],
                style=style,
                auto_approve=True,
            )

            assert report.status == "completed"
            assert report.qc.get("policy", {}).get("overall") == "pass"

            # Master video must exist
            out_dir = work / "outputs"
            assert out_dir.exists()
            master_files = list(out_dir.glob("*_master.mp4"))
            assert len(master_files) == 1

        engine.dispose()
