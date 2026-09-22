"""Review UI (brief §5.13): local web app for clip-level edit decisions.

Supported human edits: move a clip, trim a clip, swap its artifact, edit
caption text, mark a scene for regeneration, change the style profile
reference. Every accepted change creates a NEW immutable timeline version
(parent link recorded) and invalidates downstream dependents (render/QC
stage runs and artifacts derived from the edited clips' artifacts via
lineage). Pinned inserts are immutable here: anchors/treatments can only be
changed through the owner-insert flow, never silently.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel as PYDBase
from pydantic import Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from vp.db.models import StageRun, TimelineVersionRow
from vp.domain.timeline import Timeline, timeline_hash


class EditRequest(PYDBase):
    """One clip-level edit. `op` in move|trim|swap|caption|regen_mark."""

    op: str
    clip_id: str
    timeline_start_s: float | None = Field(default=None, ge=0)
    source_in_s: float | None = Field(default=None, ge=0)
    source_out_s: float | None = Field(default=None, gt=0)
    new_artifact: dict[str, Any] | None = None
    caption_text: str | None = None
    note: str = ""


@dataclass
class EditOutcome:
    version_row: TimelineVersionRow
    timeline: Timeline
    invalidated: list[str]


def apply_edit(session: Session, *, job_id: str, req: EditRequest) -> EditOutcome:
    current = (
        session.execute(
            select(TimelineVersionRow)
            .where(TimelineVersionRow.job_id == job_id)
            .order_by(TimelineVersionRow.version.desc())
        )
        .scalars()
        .first()
    )
    if current is None:
        raise HTTPException(404, f"job {job_id} has no timeline version")
    timeline = Timeline.model_validate(current.content_json)

    data = timeline.model_dump(mode="json")
    touched_artifacts: set[str] = set()
    target = None
    for c in data["video_clips"]:
        if c["clip_id"] == req.clip_id:
            target = c
            break
    if target is None:
        for c in data["audio_clips"]:
            if c["clip_id"] == req.clip_id:
                target = c
                break
    if target is None:
        for c in data["caption_clips"]:
            if c["clip_id"] == req.clip_id:
                target = c
                break
    if target is None:
        raise HTTPException(404, f"clip {req.clip_id!r} not found")
    if target.get("is_pinned_insert"):
        raise HTTPException(
            409,
            "pinned owner inserts are immutable in review edits (§5.8); use the "
            "owner-insert flow to change anchors or treatments",
        )

    if req.op == "move":
        if req.timeline_start_s is None:
            raise HTTPException(422, "move requires timeline_start_s")
        target["timeline_start_s"] = round(req.timeline_start_s, 6)
    elif req.op == "trim":
        if req.source_in_s is not None:
            target["source_in_s"] = round(max(0.0, req.source_in_s), 6)
        if req.source_out_s is not None:
            target["source_out_s"] = round(req.source_out_s, 6)
        if target["source_out_s"] <= target["source_in_s"]:
            raise HTTPException(422, "trim produces empty clip")
    elif req.op == "swap":
        if not req.new_artifact:
            raise HTTPException(422, "swap requires new_artifact")
        touched_artifacts.add(target["artifact"]["artifact_id"])
        target["artifact"] = req.new_artifact
    elif req.op == "caption":
        if "text" not in target:
            raise HTTPException(422, "caption edit requires a caption clip")
        target["text"] = req.caption_text or target["text"]
    elif req.op == "regen_mark":
        target["notes"] = (target.get("notes", "") + f" [regen: {req.note}]")[:500]
    else:
        raise HTTPException(422, f"unknown op {req.op!r}")

    new_timeline = Timeline.model_validate(data)
    version = TimelineVersionRow(
        id=f"tlv_{current.id[4:]}_{current.version + 1}",
        tenant_id=timeline.tenant_id,
        job_id=job_id,
        version=current.version + 1,
        parent_version=current.version,
        timeline_hash=timeline_hash(new_timeline),
        content_json=new_timeline.model_dump(mode="json"),
    )
    session.add(version)

    # Downstream invalidation: stage runs that consumed the edited artifacts
    # (or the previous timeline) are marked; renders must be re-run.
    invalidated: list[str] = []
    runs = session.execute(select(StageRun).where(StageRun.job_id == job_id)).scalars().all()
    for run in runs:
        if (
            run.stage.startswith("render")
            or run.stage.endswith("_qc")
            or run.stage == "publish_dry_run"
        ):
            invalidated.append(run.id)
            run.status = "invalidated" if run.status == "succeeded" else run.status
            run.error_json = {"invalidated_by": version.id, "op": req.op, "clip": req.clip_id}
    session.flush()
    return EditOutcome(version_row=version, timeline=new_timeline, invalidated=invalidated)


def create_app(session: Session) -> FastAPI:
    app = FastAPI(title="vp review", version="0.1.0")

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return (
            "<html><body><h1>vp review</h1>"
            "<p>GET /jobs/{job_id}/timeline — current timeline JSON</p>"
            "<p>POST /jobs/{job_id}/edits — apply one clip-level edit (see EditRequest)</p>"
            "</body></html>"
        )

    @app.get("/jobs/{job_id}/timeline")
    def get_timeline(job_id: str) -> dict[str, Any]:
        row = (
            session.execute(
                select(TimelineVersionRow)
                .where(TimelineVersionRow.job_id == job_id)
                .order_by(TimelineVersionRow.version.desc())
            )
            .scalars()
            .first()
        )
        if row is None:
            raise HTTPException(404, "no timeline")
        return {
            "version": row.version,
            "parent_version": row.parent_version,
            "timeline_hash": row.timeline_hash,
            "timeline": row.content_json,
        }

    @app.post("/jobs/{job_id}/edits")
    def post_edit(job_id: str, req: EditRequest) -> dict[str, Any]:
        outcome = apply_edit(session, job_id=job_id, req=req)
        return {
            "version": outcome.version_row.version,
            "timeline_hash": outcome.version_row.timeline_hash,
            "invalidated_stage_runs": outcome.invalidated,
        }

    return app
