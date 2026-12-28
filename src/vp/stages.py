"""Stage runner: one capability execution, recorded, cached, typed (§5.10/§5.12).

The runner wraps an adapter call with: stage-run bookkeeping, cache lookup
(full-key material per §5.10), typed failure capture, and lineage. Workflows
never call this directly — an activity does. Cache hits still create a
stage-run record pointing at the reused artifact; the cached result payload
is stored with the entry so multi-artifact results round-trip exactly.
"""

from __future__ import annotations

import contextvars
import json
import os
import sys
import threading
import time
from typing import Any

from pydantic import BaseModel

from vp.adapters.context import AdapterRunContext, StageContext
from vp.adapters.manifest import AdapterManifest
from vp.adapters.registry import AdapterRegistry
from vp.db.base import utcnow
from vp.db.models import ArtifactRow, CacheEntryRow, StageRun
from vp.domain.artifacts import cache_key
from vp.failures import FailureType, PipelineFailure
from vp.hashing import canonical_hash
from vp.ids import new_id
from vp.observability import get_logger
from vp.storage import ArtifactStore

_logger = get_logger("vp.stages")

# The stage name of the text call currently inside adapter.execute.
# Provider HTTP reads it so a ledger row can name the stage, including a stage
# that then fails.
current_text_stage: contextvars.ContextVar[str] = contextvars.ContextVar(
    "vp_text_stage", default=""
)

_TEXT_STAGES = frozenset({"research", "script", "evidence", "script_review"})


def text_stage_timeout_s() -> float:
    """Limit for one text-stage call. Tests set VP_TEXT_STAGE_TIMEOUT_S."""
    raw = os.environ.get("VP_TEXT_STAGE_TIMEOUT_S", "180")
    try:
        return float(raw)
    except ValueError:
        return 180.0


def call_with_timeout(fn: Any, timeout_s: float, stage: str) -> Any:
    """Run fn on this thread when there is no limit, otherwise wait up to timeout_s.

    On expiry the stage is failed by the caller. The next paid stage is not started.
    """
    if timeout_s <= 0:
        return fn()
    box: dict[str, Any] = {}
    errors: list[BaseException] = []
    ctx = contextvars.copy_context()

    def run() -> None:
        try:
            box["value"] = ctx.run(fn)
        except BaseException as exc:
            errors.append(exc)

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(timeout_s)
    if worker.is_alive():
        raise PipelineFailure(
            FailureType.POLICY_BLOCKED,
            f"stage {stage} exceeded {timeout_s:g}s",
            {"stage": stage, "limit_s": timeout_s},
        )
    if errors:
        raise errors[0]
    return box.get("value")


_STAGE_LABELS = {
    "brief": "Brief",
    "research": "Research",
    "script": "Script",
    "evidence": "Evidence review",
    "script_review": "Script review",
    "shot_planning": "Shot plan",
    "stock": "Stock footage",
    "voice": "Narration",
    "avatar": "Presenter",
    "video_gen": "Video generation",
    "image_gen": "Image generation",
    "music": "Music",
    "sfx": "Sound effects",
    "captions": "Captions",
    "edit_planning": "Edit plan",
    "timeline_building": "Timeline",
    "render_proxy": "Preview render",
    "technical_qc_proxy": "Preview check",
    "edit_qc": "Edit check",
    "policy_qc": "Policy check",
    "reframing": "Vertical frame",
    "render_portrait_proxy": "Vertical preview",
    "render_master": "Master render",
    "technical_qc_master": "Master check",
    "render_vertical": "Vertical render",
    "technical_qc_vertical": "Vertical check",
    "metadata": "Titles and description",
    "publish_dry_run": "Publish (dry run, nothing posted)",
    "publish": "Publish",
}


_PHASES: tuple[tuple[str, frozenset[str]], ...] = (
    (
        "Plan",
        frozenset({"brief", "research", "evidence", "script", "script_review", "shot_planning"}),
    ),
    (
        "Picture and sound",
        frozenset(
            {"stock", "voice", "avatar", "video_gen", "image_gen", "music", "sfx", "captions"}
        ),
    ),
    (
        "Preview",
        frozenset(
            {
                "edit_planning",
                "timeline_building",
                "render_proxy",
                "technical_qc_proxy",
                "edit_qc",
                "policy_qc",
            }
        ),
    ),
    (
        "Master",
        frozenset(
            {"render_master", "technical_qc_master", "metadata", "publish_dry_run", "publish"}
        ),
    ),
    (
        "Vertical",
        frozenset(
            {"reframing", "render_portrait_proxy", "render_vertical", "technical_qc_vertical"}
        ),
    ),
)
_open_phase = ""


def _phase_name(stage: str) -> str:
    for name, stages in _PHASES:
        if stage in stages:
            return name
    return ""


def _paint(text: str, code: str) -> str:
    if os.environ.get("NO_COLOR") or not sys.stderr.isatty():
        return text
    return f"\033[{code}m{text}\033[0m"


def _heartbeat(stage: str, started: float, stop: threading.Event) -> None:
    while not stop.wait(60):
        elapsed = time.monotonic() - started
        label = _STAGE_LABELS.get(stage, stage.replace("_", " "))
        print(
            _paint(f"{label}: still running, {elapsed:.0f}s", "33"),
            file=sys.stderr,
            flush=True,
        )


def _announce(stage: str, state: str) -> None:
    global _open_phase
    phase = _phase_name(stage)
    if phase and phase != _open_phase and sys.stderr.isatty():
        print(file=sys.stderr)
        print(_paint(phase, "1;36"), file=sys.stderr, flush=True)
        _open_phase = phase
    label = _STAGE_LABELS.get(stage, stage.replace("_", " "))
    line = f"{label}: {state}"
    if "finished" in state or state.startswith("cached"):
        line = _paint(line, "32")
    elif "fail" in state.lower():
        line = _paint(line, "31")
    print(line, file=sys.stderr, flush=True)


def _emit(kind: str, text: str) -> None:
    for line in text.splitlines():
        cleaned = line.strip()
        if cleaned:
            print(f"{kind}: {cleaned}", file=sys.stderr, flush=True)


def _emit_queries(request: Any) -> None:
    raw_queries = getattr(request, "queries", None) or ()
    queries = [str(q).strip() for q in raw_queries if str(q).strip()]
    if not queries:
        topic = str(getattr(request, "topic", "") or "").strip()
        if topic:
            queries = [topic]
    kind = "query (re-check)" if bool(getattr(request, "is_supplemental", False)) else "query"
    for query in queries[:8]:
        _emit(kind, query)
    if len(queries) > 8:
        _emit(kind, f"... and {len(queries) - 8} more")


def _spend_text(session: Any, job_id: str, run_id: str) -> str:
    try:
        from vp.ledger.service import spend_by_stage

        no_autoflush = getattr(session, "no_autoflush", None)
        if no_autoflush is not None:
            with no_autoflush:
                total_minor = spend_by_stage(session, job_id)["total_minor"]
        else:
            total_minor = spend_by_stage(session, job_id)["total_minor"]
        note = f"spent ${int(total_minor) / 100:.2f}"
        from vp.providers.http import run_approval

        approval = run_approval(run_id)
    except Exception:
        return ""
    if isinstance(approval, dict):
        budget = approval.get("max_budget_minor")
        if isinstance(budget, int) and budget > 0:
            note = f"{note} of ${budget / 100:.2f} cap"
    return note


def _with_spend(state: str, session: Any, job_id: str, run_id: str) -> str:
    note = _spend_text(session, job_id, run_id)
    return f"{state} — {note}" if note else state


def _result_note(result: BaseModel) -> str:
    notes: list[str] = []
    sources = getattr(result, "sources", None)
    if isinstance(sources, list | tuple) and sources:
        notes.append(f"{len(sources)} sources")
    segments = getattr(result, "segments", None)
    if isinstance(segments, list | tuple) and segments:
        notes.append(f"{len(segments)} script sections")
    claim_map = getattr(result, "claim_map", None)
    if isinstance(claim_map, list | tuple) and claim_map:
        counts: dict[str, int] = {}
        for item in claim_map:
            status = getattr(item, "status", None)
            if status is None and isinstance(item, dict):
                status = item.get("status", "")
            label = str(getattr(status, "value", status) or "unknown").lower()
            counts[label] = counts.get(label, 0) + 1
        notes.append(", ".join(f"{count} {name}" for name, count in counts.items()))
    scenes = getattr(result, "scenes", None)
    if isinstance(scenes, list | tuple) and scenes:
        notes.append(f"{len(scenes)} shots")
    risks = getattr(result, "unresolved_risks", None)
    if isinstance(risks, list | tuple) and risks:
        notes.append(f"{len(risks)} risks")
    repair = getattr(result, "repair_attempt", None)
    if isinstance(repair, int) and claim_map:
        notes.append(f"repair round {repair}")
    if not notes:
        artifacts = getattr(result, "artifacts", None)
        if isinstance(artifacts, list | tuple) and artifacts:
            count = len(artifacts)
            notes.append("1 file" if count == 1 else f"{count} files")
    return "; ".join(notes)


def _seconds(started: float) -> str:
    return f"{time.monotonic() - started:.1f}s"


def _finished_state(word: str, elapsed: float, adapter_id: str, result: BaseModel) -> str:
    if word == "cached":
        state = f"cached ({adapter_id})"
    else:
        state = f"finished in {elapsed:.1f}s ({adapter_id})"
    note = _result_note(result)
    if note:
        state = f"{state} — {note}"
    return state


_DEFAULT_TEXT_MODELS = {
    "openai": "gpt-4o",
    "gemini": "gemini-3.5-flash-lite",
    "ollama": "gemma4:31b",
    "openrouter": "unset",  # its model is always named
}


def _text_identity() -> dict[str, str]:
    """Resolved provider and model, including defaults, so two models never share a cache entry."""
    provider = os.environ.get("VP_M1_PROVIDER", "").strip().lower()
    if provider in {"openapi", "open_ai"}:
        provider = "openai"
    if provider not in _DEFAULT_TEXT_MODELS:
        provider = "unset"
    model = os.environ.get("VP_M1_MODEL", "").strip() or _DEFAULT_TEXT_MODELS.get(provider, "unset")
    return {"text_provider": provider, "text_model": model}


__all__ = ["StageContext", "StageRunner", "content_view"]


def content_view(obj: Any) -> Any:
    """Request view for hashing: artifact references collapse to their content
    identity (sha256 + media type + schema version), so cache keys depend on
    WHAT an input is, not which run produced it (§5.10)."""
    if isinstance(obj, dict):
        if "sha256" in obj and "media_type" in obj and "artifact_id" in obj:
            return {
                "sha256": obj["sha256"],
                "media_type": obj["media_type"],
                "schema_version": obj.get("schema_version", "1"),
            }
        return {
            k: content_view(v)
            for k, v in obj.items()
            if k not in ("job_id", "stage_run_id", "request_id", "run_id")
        }
    if isinstance(obj, (list, tuple)):
        return [content_view(v) for v in obj]
    return obj


class StageRunner:
    def __init__(self, registry: AdapterRegistry, store: ArtifactStore) -> None:
        self.registry = registry
        self.store = store

    def execute(
        self,
        ctx: StageContext,
        *,
        adapter_id: str,
        request: BaseModel,
        result_type: type[BaseModel],
        seed: int | None = None,
        parent_artifact_ids: tuple[str, ...] = (),
        production: bool = True,
    ) -> tuple[StageRun, BaseModel | None]:
        # Every capability request carries capability + contract_version; read
        # them dynamically so the runner stays contract-agnostic.
        capability: Any = getattr(request, "capability")  # noqa: B009 — dynamic by design
        contract_version: str = str(getattr(request, "contract_version"))  # noqa: B009
        manifest_reg = self.registry.require(
            adapter_id, capability=capability, production=production
        )
        manifest: AdapterManifest = manifest_reg.manifest
        run_id = getattr(ctx, "run_id", None) or ctx.job_id
        inputs_hash = canonical_hash(content_view(request.model_dump(mode="json")))
        key = cache_key(
            tenant_id=ctx.tenant_id,
            capability=str(getattr(capability, "value", capability)),
            contract_version=contract_version,
            adapter_id=manifest.adapter_id,
            adapter_version=manifest.version,
            resolved_model=(manifest.provider.model_id if manifest.provider else None),
            input_hashes={"request": inputs_hash},
            quality_params={
                "parents": sorted(parent_artifact_ids),
                "params": request.model_dump(mode="json").get("params", {}),
                **_text_identity(),
            },
            seed=seed,
            language=str(getattr(request, "language", "") or "") or None,
            aspect_ratio=str(getattr(request, "aspect_ratio", "") or "") or None,
            policy_version=ctx.policy_version,
        )

        # Cache lookup — tenant-scoped by key construction.
        entry = self.store.session.get(CacheEntryRow, key)
        if entry is not None and entry.result_json is not None:
            art = self.store.session.get(ArtifactRow, entry.artifact_id)
            if art is not None:
                entry.hits += 1
                run = self._record_cache_hit(ctx, key, art.artifact_id)
                payload = dict(entry.result_json)
                payload["request_id"] = f"cach_{key[:16]}"  # stable for reuse
                cached = result_type.model_validate(payload)
                _logger.info(
                    "stage.cache_hit",
                    stage=ctx.stage,
                    job_id=ctx.job_id,
                    cache_key=key,
                    artifact_id=art.artifact_id,
                )
                _announce(
                    ctx.stage,
                    _with_spend(
                        _finished_state("cached", 0.0, manifest.adapter_id, cached),
                        self.store.session,
                        ctx.job_id,
                        run_id,
                    ),
                )
                return run, cached

        if manifest.network.owner_media_leaves_machine:
            from vp.providers.http import allow_owner_media_egress

            if not allow_owner_media_egress(ctx):
                _logger.error(
                    "stage.policy_blocked",
                    stage=ctx.stage,
                    job_id=ctx.job_id,
                    adapter_id=manifest.adapter_id,
                    error="owner media egress forbidden by tenant policy",
                )
                raise PipelineFailure(
                    FailureType.POLICY_BLOCKED,
                    f"Adapter {manifest.adapter_id!r} declares owner_media_leaves_machine=True, "
                    f"but owner media egress is forbidden by network policy (§4, §5.4)",
                )

        _logger.info(
            "stage.started",
            stage=ctx.stage,
            job_id=ctx.job_id,
            tenant_id=ctx.tenant_id,
            adapter_id=manifest.adapter_id,
        )
        _announce(ctx.stage, f"started ({manifest.adapter_id})")
        if ctx.stage == "research":
            _emit_queries(request)
        started = time.monotonic()
        run = StageRun(
            id=new_id("run"),
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            stage=ctx.stage,
            adapter_id=manifest.adapter_id,
            adapter_version=manifest.version,
            status="running",
            inputs_hash=inputs_hash,
            cache_key=key,
        )
        self.store.session.add(run)
        self.store.session.flush()

        run_ctx = AdapterRunContext(
            stage_ctx=ctx,
            stage_run_id=run.id,
            seed=seed if manifest.deterministic else None,
            extra={"run_id": getattr(ctx, "run_id", None) or ctx.job_id},
        )
        adapter = manifest_reg.factory(run_ctx)
        stop_heartbeat = threading.Event()
        heartbeat = threading.Thread(
            target=_heartbeat,
            args=(ctx.stage, started, stop_heartbeat),
            daemon=True,
        )
        heartbeat.start()
        stage_token = current_text_stage.set(ctx.stage)
        try:
            timeout_s = text_stage_timeout_s() if ctx.stage in _TEXT_STAGES else 0.0
            raw = call_with_timeout(lambda: adapter.execute(request), timeout_s, ctx.stage)
            result = result_type.model_validate(raw)
        except PipelineFailure as exc:
            run.status = "failed"
            run.ended_at = utcnow()
            run.error_json = exc.to_dict()
            _logger.error("stage.failed", stage=ctx.stage, job_id=ctx.job_id, error=str(exc))
            _announce(
                ctx.stage,
                _with_spend(
                    f"failed after {_seconds(started)} ({manifest.adapter_id})",
                    self.store.session,
                    ctx.job_id,
                    run_id,
                ),
            )
            _emit("error", exc.message)
            risks = exc.detail.get("unresolved_risks") if isinstance(exc.detail, dict) else None
            if isinstance(risks, list):
                for risk in risks:
                    if str(risk).strip() and str(risk).strip() not in exc.message:
                        _emit("error", str(risk))
            _write_spend_report(self.store.session, ctx.job_id)
            raise
        except Exception as exc:  # unexpected: typed FATAL, never blindly retried
            run.status = "failed"
            run.ended_at = utcnow()
            run.error_json = PipelineFailure(FailureType.FATAL, repr(exc)).to_dict()
            _logger.error("stage.failed", stage=ctx.stage, job_id=ctx.job_id, error=repr(exc))
            _announce(
                ctx.stage,
                _with_spend(
                    f"failed after {_seconds(started)} ({manifest.adapter_id})",
                    self.store.session,
                    ctx.job_id,
                    run_id,
                ),
            )
            _emit("error", repr(exc))
            _write_spend_report(self.store.session, ctx.job_id)
            raise PipelineFailure(FailureType.FATAL, repr(exc)) from exc
        finally:
            current_text_stage.reset(stage_token)
            stop_heartbeat.set()

        run.status = "succeeded"
        run.ended_at = utcnow()
        _logger.info("stage.succeeded", stage=ctx.stage, job_id=ctx.job_id, stage_run_id=run.id)
        _announce(
            ctx.stage,
            _with_spend(
                _finished_state("finished", time.monotonic() - started, manifest.adapter_id, result),
                self.store.session,
                ctx.job_id,
                run_id,
            ),
        )

        # Record cache entry with the full (volatile-field-stripped) result.
        payload = json.loads(result.model_dump_json(exclude={"request_id"}))
        main_artifact = payload["artifacts"][0]["artifact_id"] if payload.get("artifacts") else None
        if main_artifact:
            self.store.session.add(
                CacheEntryRow(
                    cache_key=key,
                    tenant_id=ctx.tenant_id,
                    artifact_id=main_artifact,
                    stage=ctx.stage,
                    result_json=payload,
                )
            )
        _write_spend_report(self.store.session, ctx.job_id)
        return run, result

    def _record_cache_hit(self, ctx: StageContext, key: str, artifact_id: str) -> StageRun:
        run = StageRun(
            id=new_id("run"),
            tenant_id=ctx.tenant_id,
            job_id=ctx.job_id,
            stage=ctx.stage,
            status="cached",
            cache_key=key,
        )
        self.store.session.add(run)
        self.store.session.flush()
        return run


def _write_spend_report(session: Any, job_id: str) -> None:
    """Refresh the per-stage spend file. Includes calls from a stage that failed."""
    try:
        from vp.ledger.service import spend_by_stage, spend_report_path

        path = spend_report_path(session)
        if path is None:
            return
        path.write_text(
            json.dumps(spend_by_stage(session, job_id), indent=2) + "\n",
            encoding="utf-8",
        )
    except Exception:
        return
