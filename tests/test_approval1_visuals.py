"""Approval 1 review shows segment visuals and shot alternates when present."""

import json
from pathlib import Path

from typer.testing import CliRunner

from vp.approvals import create_approval
from vp.cli import app
from vp.db.models import Base, Job
from vp.db.session import make_engine, session_scope
from vp.ids import new_id
from vp.storage import ArtifactStore, FilesystemObjectStore

runner = CliRunner()


def _show_approval1(
    tmp_path: Path,
    *,
    segments: list[dict[str, object]],
    scenes: list[dict[str, object]],
) -> str:
    work = tmp_path / "work"
    work.mkdir(parents=True, exist_ok=True)
    db_url = f"sqlite:///{(work / 'test.db').resolve()}"
    engine = make_engine(db_url)
    Base.metadata.create_all(engine)

    job_id = new_id("job")
    with session_scope(engine) as session:
        session.add(
            Job(
                id=job_id,
                tenant_id="tenant_default",
                title="Approval display test",
                state="waiting_approval_1",
                format="long_form",
                language="ur",
                stack_profile="offline_fake",
                style_profile="fast_explainer",
            )
        )
        session.flush()
        store = FilesystemObjectStore(work / "objects")
        art_store = ArtifactStore(session, store)

        script_row = art_store.put(
            tenant_id="tenant_default",
            job_id=job_id,
            data=json.dumps({"segments": segments}).encode("utf-8"),
            media_type="application/json",
        )
        script_ref = art_store.ref_dict(script_row.artifact_id)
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
        store.put(
            f"checkpoints/{job_id}.json",
            json.dumps(
                {
                    "job_id": job_id,
                    "script_ref": script_ref,
                    "shots_ref": shots_ref,
                    "approval1_bundle": approval1_bundle,
                }
            ).encode("utf-8"),
            "application/json",
        )
        create_approval(
            session,
            tenant_id="tenant_default",
            job_id=job_id,
            kind="approval1",
            bundle=approval1_bundle,
        )

    result = runner.invoke(
        app,
        ["approvals", "show", job_id, "approval1", "--work-dir", str(work), "--db-url", db_url],
    )
    assert result.exit_code == 0, result.output
    return result.output


def test_approval1_shows_visuals_and_alternates(tmp_path: Path) -> None:
    out = _show_approval1(
        tmp_path,
        segments=[
            {
                "segment_id": "seg_1",
                "text": "first spoken line",
                "kind": "hook",
                "visuals": ["alpha", "beta", "gamma", "delta"],
            },
            {"segment_id": "seg_2", "text": "second spoken line", "kind": "body"},
        ],
        scenes=[
            {
                "scene_id": "scene_1",
                "visual_source": "stock",
                "visual_query": "first query",
                "alternates": ["one", "two", "three"],
            },
            {
                "scene_id": "scene_2",
                "visual_source": "card",
                "visual_query": "second query",
                "alternates": [],
            },
        ],
    )
    first = out.index("first spoken line")
    assert out.count("  Visuals: alpha, beta, gamma, delta") == 1
    assert (
        first < out.index("  Visuals: alpha, beta, gamma, delta") < out.index("second spoken line")
    )
    assert "second query" in out
    assert out.count("  If no footage: one, two, three") == 1
    assert (
        out.index("first query")
        < out.index("  If no footage: one, two, three")
        < out.index("Scene: scene_2")
    )


def test_approval1_without_visuals_or_alternates_is_unchanged(tmp_path: Path) -> None:
    out = _show_approval1(
        tmp_path,
        segments=[{"segment_id": "seg_1", "text": "first spoken line", "kind": "hook"}],
        scenes=[
            {
                "scene_id": "scene_1",
                "visual_source": "stock",
                "visual_query": "first query",
            }
        ],
    )
    assert "  Visuals:" not in out
    assert "  If no footage:" not in out
    assert out.index("first spoken line") < out.index("\n---", out.index("first spoken line"))
    assert "Scene: scene_1 | Source: stock\n  Visual Query: first query" in out
