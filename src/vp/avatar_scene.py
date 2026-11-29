"""Single supplied scene through the normal registry, StageRunner and artifact store.

No script, voice, other provider, fallback or publishing stages are called.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from alembic import command
from alembic.config import Config

from vp.adapters.context import StageContext
from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import ArtifactRef
from vp.contracts.capabilities import AvatarRequest, AvatarResult, Lang
from vp.db.models import Job
from vp.db.session import make_engine, session_scope
from vp.failures import PipelineFailure
from vp.hashing import sha256_hex
from vp.ledger.service import LedgerService
from vp.media.ffmpeg import ffprobe
from vp.profiles.targets import load_targets_document, resolve_targets
from vp.stages import StageRunner
from vp.storage import ArtifactStore, FilesystemObjectStore

ROOT = Path(__file__).resolve().parents[2]


def run_scene(spec_path: Path, workdir: Path, action: str = "render") -> dict[str, Any]:
    clock = time.perf_counter()
    started = datetime.now(UTC).isoformat()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    workdir = workdir.resolve()
    workdir.mkdir(parents=True, exist_ok=True)
    db_url = "sqlite:///" + (workdir / "pipeline.db").as_posix()
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    cfg.set_main_option("script_location", str(ROOT / "src/vp/db/migrations"))
    command.upgrade(cfg, "head")
    engine = make_engine(db_url)
    registry = AdapterRegistry()
    registry.discover_entry_points()
    objects = FilesystemObjectStore(workdir / "objects")
    result_record = {
        "job_id": spec["job_id"],
        "adapter": "lipsync_avatar",
        "action": action,
        "started_at_utc": started,
    }
    try:
        with session_scope(engine) as session:
            job = session.get(Job, spec["job_id"])
            if job is None:
                job = Job(
                    id=spec["job_id"],
                    tenant_id=spec["tenant_id"],
                    title="Supplied Canary A avatar scene",
                    language="ur",
                    stack_profile="lipsync_single_scene_internal",
                )
                session.add(job)
                session.flush()
            store = ArtifactStore(session, objects)
            request_file = workdir / "avatar_request.json"
            if request_file.exists():
                req = AvatarRequest.model_validate_json(request_file.read_text(encoding="utf-8"))
                if (
                    req.job_id != spec["job_id"]
                    or req.params["lipsync"]["identity"] != spec["lipsync"]["identity"]
                    or req.params["lipsync"].get("execution_attempt_id")
                    != spec["lipsync"].get("execution_attempt_id")
                ):
                    raise ValueError("EXISTING_PIPELINE_REQUEST_IDENTITY_MISMATCH")
            else:

                def import_file(path: str, digest: str, media_type: str) -> ArtifactRef:
                    data = Path(path).read_bytes()
                    if sha256_hex(data) != digest:
                        raise ValueError("OWNER_INPUT_HASH_MISMATCH")
                    row = store.put(
                        tenant_id=job.tenant_id,
                        job_id=job.id,
                        data=data,
                        media_type=media_type,
                        synthetic=False,
                        adapter_id="owner_intake",
                        adapter_version="1.0.0",
                    )
                    return ArtifactRef.model_validate(store.ref_dict(row.artifact_id))

                source = import_file(spec["source"], spec["source_sha256"], "video/mp4")
                audio = import_file(spec["audio"], spec["audio_sha256"], "audio/wav")
                source_probe = ffprobe(spec["source"])
                aspect_ratio = (
                    "16:9"
                    if source_probe.width == 1920 and source_probe.height == 1080
                    else "9:16"
                    if source_probe.width == 1080 and source_probe.height == 1920
                    else None
                )
                if aspect_ratio is None:
                    raise ValueError("SOURCE_MUST_BE_1080P_LANDSCAPE_OR_PORTRAIT")
                timing = store.put(
                    tenant_id=job.tenant_id,
                    job_id=job.id,
                    data=json.dumps(
                        {
                            "state": "NOT_EVALUATED",
                            "word_timings": [],
                            "note": "Owner audio supplied; no speech or lip alignment generated",
                        }
                    ).encode(),
                    media_type="application/json",
                    synthetic=False,
                )
                req = AvatarRequest(
                    tenant_id=job.tenant_id,
                    job_id=job.id,
                    identity_refs=(source,),
                    narration_ref=audio,
                    timing_map_ref=ArtifactRef.model_validate(store.ref_dict(timing.artifact_id)),
                    language=Lang.URDU,
                    duration_s=spec["duration_s"],
                    aspect_ratio=aspect_ratio,
                    continuity_group="canary-A",
                    params={"lipsync": spec["lipsync"]},
                )
                session.commit()
                request_file.write_text(req.model_dump_json(indent=2), encoding="utf-8")
            opts = dict(req.params["lipsync"], operation=action)
            req = req.model_copy(update={"params": {"lipsync": opts}})
            targets = resolve_targets(
                load_targets_document(ROOT / "config/targets.yaml"),
                fmt="long_form",
                job_overrides={"cost_cap_long_minor": 180, "daily_spend_cap_minor": 180},
            )
            LedgerService(session, targets, job.id)
            from vp.adapters.lipsync_inputs import bind_backend_config

            req = req.model_copy(
                update={
                    "params": {**req.params, "lipsync": bind_backend_config(req.params["lipsync"])}
                }
            )
            context = StageContext(job.tenant_id, job.id, "avatar", store, {}, run_id=job.id)
            try:
                run, result = StageRunner(registry, store).execute(
                    context,
                    adapter_id="lipsync_avatar",
                    request=req,
                    result_type=AvatarResult,
                    parent_artifact_ids=tuple(
                        x.artifact_id
                        for x in (*req.identity_refs, req.narration_ref, req.timing_map_ref)
                    ),
                    production=False,
                )
                assert isinstance(result, AvatarResult) and result.video is not None
                result_record.update(
                    status="SUCCESS",
                    stage_run_id=run.id,
                    result=result.model_dump(mode="json"),
                    pipeline_artifact_path=str(objects._path(result.video.object_key)),
                )
                job.state = "internal_review"
            except PipelineFailure as exc:
                result_record.update(
                    status="UNKNOWN" if str(exc.failure_type) == "UNKNOWN_OUTCOME" else "FAILURE",
                    error=exc.to_dict(),
                )
                job.state = (
                    "awaiting_same_job_recovery"
                    if result_record["status"] == "UNKNOWN"
                    else "failed"
                )
    finally:
        LedgerService.unregister_for_job(spec["job_id"])
        engine.dispose()
    result_record.update(
        finished_at_utc=datetime.now(UTC).isoformat(),
        pipeline_wall_seconds=time.perf_counter() - clock,
    )
    (workdir / "pipeline_result.json").write_text(
        json.dumps(result_record, indent=2), encoding="utf-8"
    )
    return result_record
