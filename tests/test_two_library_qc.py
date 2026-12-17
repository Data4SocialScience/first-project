"""Two-library stock QC, policy clearance and Approval 2 display labels."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

from typer.testing import CliRunner

from vp.adapters.builtins.render_adapters import EditQCChecker, PolicyChecker
from vp.contracts.base import Capability
from vp.contracts.capabilities import ArtifactRef, QCRequest
from vp.domain.timeline import Timeline, Track, TrackKind, VideoClip
from vp.gate_view import licence_label
from vp.visual_story import visual_story_rows


def _component(provider: str, licence_type: str, *, cleared: bool = True) -> dict:
    return {
        "kind": "stock_footage",
        "provider": provider,
        "subject": provider,
        "licence_type": licence_type,
        "commercial_use_cleared": cleared,
        "consent": "not_applicable",
    }


def _policy_result(components: list[dict]) -> dict:
    request = QCRequest(
        tenant_id="tenant_default",
        job_id="job_qc",
        capability=Capability.POLICY_QC,
        subject_ref=ArtifactRef(
            artifact_id="a",
            tenant_id="tenant_default",
            object_key="o",
            sha256="0" * 64,
            media_type="application/json",
        ),
        params={"components": components},
    )
    return PolicyChecker(ctx=SimpleNamespace()).execute(request)


def test_pexels_clip_passes_commercial_clearance_and_unknown_provider_fails() -> None:
    pexels = _policy_result([_component("pexels", "Pexels License")])
    assert pexels["overall"] == "pass"
    assert pexels["checks"][0]["passed"] is True

    pixabay = _policy_result([_component("pixabay", "Pixabay Content License")])
    assert pixabay["overall"] == "pass"

    unknown = _policy_result([_component("mystery_clips", "Pexels License")])
    assert unknown["overall"] == "fail"
    assert unknown["checks"][0]["passed"] is False
    assert "provider" in unknown["checks"][0]["message"]


def test_duplicate_pexels_id_is_flagged_but_two_libraries_do_not_collide() -> None:
    duplicate = {
        "video_clips": [
            {
                "visual_intent": {
                    "provider": "pexels",
                    "provider_clip_id": "pexels:42",
                    "source_key": "video:pexels:42",
                }
            },
            {
                "visual_intent": {
                    "provider": "pexels",
                    "provider_clip_id": "pexels:42",
                    "source_key": "video:pexels:42",
                }
            },
        ]
    }
    rows, unique = visual_story_rows(duplicate)
    assert len(rows) == 2
    assert unique is False

    two_libraries = {
        "video_clips": [
            {
                "visual_intent": {
                    "provider": "pixabay",
                    "provider_clip_id": "42",
                    "source_key": "video:42",
                }
            },
            {
                "visual_intent": {
                    "provider": "pexels",
                    "provider_clip_id": "pexels:42",
                    "source_key": "video:pexels:42",
                }
            },
        ]
    }
    assert visual_story_rows(two_libraries)[1] is True


class _MemoryContext:
    tenant_id = "tenant_default"
    job_id = "job_qc"

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}

    def write_artifact(self, data: bytes, media_type: str = "video/mp4") -> dict:
        aid = f"art_{len(self.data)}"
        self.data[aid] = data
        return ArtifactRef(
            artifact_id=aid,
            tenant_id=self.tenant_id,
            object_key=aid,
            sha256="0" * 64,
            media_type=media_type,
        ).model_dump(mode="json")

    def put(self, value: dict) -> dict:
        return self.write_artifact(json.dumps(value).encode("utf-8"), "application/json")

    def read_bytes(self, aid: str) -> bytes:
        return self.data[aid]


def test_visual_story_rows_keeps_same_pixabay_number_for_photo_and_video() -> None:
    base = {
        "provider": "pixabay",
        "provider_clip_id": "42",
        "media_kind": "video",
        "source_key": "video:42",
    }
    timeline = {
        "video_clips": [
            {"visual_intent": dict(base)},
            {"visual_intent": {**base, "media_kind": "photo", "source_key": "photo:42"}},
        ]
    }
    rows, unique = visual_story_rows(timeline)
    assert len(rows) == 2
    assert unique is True


def test_job_components_emit_one_stock_component_per_provider(session, tmp_path) -> None:
    from vp.adapters.registry import AdapterRegistry
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.storage import FilesystemObjectStore

    objects = FilesystemObjectStore(tmp_path / "objects")
    pipe = OfflinePipeline(session, AdapterRegistry(), objects, PipelinePaths(work_dir=tmp_path))

    pexels_only = SimpleNamespace(
        candidates=[SimpleNamespace(provider="pexels", licence_type="Pexels License")]
    )
    components = pipe._collect_job_components("tenant_default", {"stock": {}}, [], pexels_only)
    stock = [c for c in components if c["kind"] == "stock_footage"]
    assert len(stock) == 1
    assert stock[0]["subject"] == "pexels"
    assert stock[0]["licence_type"] == "Pexels License"
    assert _policy_result(stock)["overall"] == "pass"

    mixed = SimpleNamespace(
        candidates=[
            SimpleNamespace(provider="pixabay", licence_type="Pixabay Content License"),
            SimpleNamespace(provider="pexels", licence_type="Pexels License"),
        ]
    )
    components = pipe._collect_job_components("tenant_default", {"stock": {}}, [], mixed)
    stock = [c for c in components if c["kind"] == "stock_footage"]
    assert [c["subject"] for c in stock] == ["pixabay", "pexels"]
    assert {c["subject"]: c["licence_type"] for c in stock}["pexels"] == "Pexels License"
    policy = _policy_result(stock)
    assert policy["overall"] == "pass"
    assert len(policy["checks"]) >= 2


class _EditContext:
    tenant_id = "tenant_default"
    job_id = "job_edit_grounded"

    def __init__(self) -> None:
        self.data: dict[str, bytes] = {}

    def write_artifact(self, data: bytes, media_type: str = "video/mp4", **kwargs):
        aid = f"art_{len(self.data) + 1}"
        self.data[aid] = data
        return ArtifactRef(
            artifact_id=aid,
            tenant_id=self.tenant_id,
            object_key=aid,
            sha256="0" * 64,
            media_type=media_type,
        )

    def put(self, value: dict):
        return self.write_artifact(json.dumps(value).encode("utf-8"), "application/json")

    def read_bytes(self, aid: str) -> bytes:
        return self.data[aid]


def test_grounded_from_reaches_approval2_visual_intent_through_builders() -> None:
    from vp.adapters.builtins.edit_adapters import EditPlanCompiler
    from vp.contracts.capabilities import TimelineBuildingRequest
    from vp.domain.timeline import Timeline
    from vp.pipeline import _stock_clip_dict

    ctx = _EditContext()
    ref = ctx.write_artifact(b"clip", "video/mp4")
    candidate = SimpleNamespace(
        provider="pexels",
        provider_clip_id="pexels:9",
        media_kind="video",
        actual_shot_size="wide",
        visual_score=8,
        source_page_url="https://www.pexels.com/video/9/",
        subject="wooden table",
        context="table",
        sentence="The table stands by the window.",
        requested_shot_size="wide",
        grade="good",
        grounded_from="invented subject",
        query="wooden table",
        scene_id="s0",
    )
    stock = _stock_clip_dict(ref, candidate)
    assert stock["grounded_from"] == "invented subject"
    plan_ref = ctx.put(
        {
            "scenes": [
                {
                    "scene_id": "s0",
                    "script_segment_ids": ["seg_0"],
                    "source_policy": {"primary": "stock"},
                    "target_duration_s": 3.0,
                    "visual_query": "wooden table",
                }
            ],
        }
    )
    result = EditPlanCompiler(ctx).execute(
        TimelineBuildingRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            edit_plan_ref=plan_ref,
            style_profile_hash="0" * 64,
            format="long_form",
            params={
                "timeline_id": "tl_test",
                "job_id": ctx.job_id,
                "tenant_id": ctx.tenant_id,
                "fps": 30,
                "width": 1920,
                "height": 1080,
                "assets": {"stock_clips": [stock]},
                "media_meta": {ref.artifact_id: {"duration_s": 10.0}},
                "total_duration_s": 3.0,
            },
        )
    )
    timeline = Timeline.model_validate(
        json.loads(ctx.read_bytes(result["artifacts"][0].artifact_id).decode("utf-8"))
    )
    rows, _unique = visual_story_rows(timeline.model_dump(mode="json"))
    assert rows[0]["grounded_from"] == "invented subject"


def test_stock_stage_identity_uses_pexels_bool_not_key(monkeypatch) -> None:
    from vp.pipeline import _stock_stage_identity
    from vp.providers import pexels, pixabay

    assert pixabay.PixabayStock.version == "0.2.0"
    monkeypatch.setattr(pexels, "pexels_api_key", lambda: None)
    assert _stock_stage_identity() == {"pexels_enabled": False}
    monkeypatch.setattr(pexels, "pexels_api_key", lambda: "super_secret_key")
    identity = _stock_stage_identity()
    assert identity == {"pexels_enabled": True}
    assert "super_secret_key" not in json.dumps(identity)


def test_edit_qc_flags_duplicate_pexels_clip_id() -> None:
    ctx = _MemoryContext()
    refs = [ctx.write_artifact(b"clip") for _ in range(2)]
    timeline = Timeline(
        timeline_id="tl",
        tenant_id=ctx.tenant_id,
        job_id=ctx.job_id,
        duration_s=6,
        tracks=(Track(track_id="V1", kind=TrackKind.VIDEO),),
        video_clips=tuple(
            VideoClip(
                clip_id=f"c{i}",
                track_id="V1",
                artifact=ArtifactRef.model_validate(ref),
                source_in_s=0,
                source_out_s=3,
                timeline_start_s=i * 3,
                visual_intent={
                    "provider": "pexels",
                    "provider_clip_id": "pexels:42",
                    "source_key": "video:pexels:42",
                },
            )
            for i, ref in enumerate(refs)
        ),
    )
    subject = ctx.put(timeline.model_dump(mode="json"))
    qc = EditQCChecker(ctx).execute(
        QCRequest(
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            capability=Capability.EDIT_QC,
            subject_ref=ArtifactRef.model_validate(subject),
        )
    )
    unique_check = next(check for check in qc["checks"] if check["check"] == "unique_pixabay_ids")
    assert unique_check["passed"] is False
    assert "stock source" in unique_check["message"]


def test_display_labels_and_provider_counts() -> None:
    assert (
        licence_label({"provider": "pexels", "licence": "Pexels License", "source_page_url": ""})
        == "Pexels License"
    )
    assert licence_label({"provider": "openverse", "licence": "CC0"}) == "CC0"
    assert licence_label({"provider": "local_card", "licence": "commercial"}) == "local card"
    assert (
        licence_label({"source_page_url": "unknown", "licence": "CC0-1.0"})
        == "fixture, no Pixabay licence"
    )


def test_approvals_show_uses_source_page_url_replaced_line_and_source_counts(
    tmp_path: Path,
) -> None:
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{(work / 'test.db').resolve()}"

    from vp.approvals import create_approval
    from vp.db.models import Base, Job
    from vp.db.session import make_engine, session_scope
    from vp.ids import new_id
    from vp.storage import FilesystemObjectStore

    engine = make_engine(db_url)
    Base.metadata.create_all(engine)
    job_id = new_id("job")
    with session_scope(engine) as session:
        session.add(
            Job(
                id=job_id,
                tenant_id="tenant_default",
                title="Stock test",
                state="waiting_approval_2",
                format="long_form",
                language="en",
                stack_profile="offline_fake",
                style_profile="fast_explainer",
            )
        )
        session.flush()

    bundle = {
        "kind": "approval2",
        "job_id": job_id,
        "proxy_path": "",
        "distinct_clips_count": 4,
        "qc": {},
        "visual_story": [
            {
                "sentence": "A line about the subject.",
                "main_subject": "plain subject",
                "context": "outdoor",
                "shot_size": "wide",
                "media_kind": "video",
                "provider_clip_id": "pexels:9",
                "visual_score": 8,
                "actual_shot_size": "wide",
                "source_page_url": "https://www.pexels.com/video/9/",
                "grounded_from": "invented subject",
            }
        ],
        "stock_clips": [
            {"provider": "pixabay", "grade": "strict", "licence": "Pixabay Content License"},
            {"provider": "pixabay", "grade": "good", "licence": "Pixabay Content License"},
            {
                "provider": "pexels",
                "grade": "good",
                "source_page_url": "https://www.pexels.com/video/9/",
                "licence": "Pexels License",
            },
            {"provider": "openverse", "grade": "weak", "licence": "CC0"},
            {"provider": "local_card", "grade": "card", "licence": "commercial"},
        ],
    }
    with session_scope(engine) as session:
        store = FilesystemObjectStore(work / "objects")
        store.put(
            f"checkpoints/{job_id}.json",
            json.dumps({"approval2_bundle": bundle}).encode("utf-8"),
            "application/json",
        )
        create_approval(
            session,
            tenant_id="tenant_default",
            job_id=job_id,
            kind="approval2",
            bundle=bundle,
        )

    from vp.cli import app

    result = CliRunner().invoke(
        app,
        ["approvals", "show", job_id, "approval2", "--work-dir", str(work), "--db-url", db_url],
    )
    assert result.exit_code == 0, result.output
    out = result.output
    assert "Source page URL: https://www.pexels.com/video/9/" in out
    assert "Pixabay Page URL" not in out
    assert "Replaced: invented subject (no usable footage)" in out
    assert "Licence:          Pexels License" in out
    assert "Licence:          local card" in out
    assert "Sources: pixabay 2, pexels 1, openverse 1, card 1" in out


def test_owner_map_card_licence_is_cleared() -> None:
    from vp.adapters.builtins.render_adapters import _stock_licence_allowed

    assert _stock_licence_allowed("local_card", "owner-supplied map")
    assert not _stock_licence_allowed("local_card", "unknown licence")
