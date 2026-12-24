"""Consolidate Content Engine + Talking Avatar lip-sync run evidence into one pack."""

from __future__ import annotations

import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vp.hashing import sha256_hex


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _git_head(root: Path | None) -> str | None:
    if root is None or not root.is_dir():
        return None
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout.strip() or None


def _digest_if_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return sha256_hex(path.read_bytes())


def _collect_bridges(scene_work: Path, job_id: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    if not scene_work.is_dir():
        return found
    bridges = sorted(scene_work.rglob("bridge.json"))
    matched = [path for path in bridges if job_id in path.parts]
    for bridge in matched or bridges:
        data = _read_json(bridge)
        if data is None:
            continue
        part = {
            "path": str(bridge),
            "identity": data.get("identity"),
            "execution_attempt_id": data.get("execution_attempt_id"),
            "operation": data.get("operation"),
            "started_at_utc": data.get("started_at_utc"),
            "status_state": (data.get("status") or {}).get("state"),
            "simulated_backend": (data.get("status") or {}).get("simulated_backend"),
            "output_path": data.get("output_path"),
            "output_sha256": data.get("output_sha256"),
            "wall_seconds": None,
            "provider_accounting": data.get("hf_accounting"),
            "provider_reported_charge_usd": data.get("provider_reported_charge_usd", "UNKNOWN"),
        }
        started = data.get("started_at_utc")
        finished = (data.get("status") or {}).get("at_utc")
        if isinstance(started, str) and isinstance(finished, str):
            try:
                t0 = datetime.fromisoformat(started)
                t1 = datetime.fromisoformat(finished)
                part["wall_seconds"] = round((t1 - t0).total_seconds(), 3)
            except ValueError:
                pass
        record_root = data.get("record_root")
        if isinstance(record_root, str):
            job = _read_json(Path(record_root) / "job.json")
            if job:
                part["provider_job_id"] = job.get("job_id")
                part["submit_count"] = job.get("submit_count")
                part["provider_state"] = job.get("state")
        found.append(part)
    return found


def _collect_batch_boundaries(scene_work: Path, job_id: str) -> list[dict[str, Any]]:
    boundaries: list[dict[str, Any]] = []
    if not scene_work.is_dir():
        return boundaries
    for request_path in sorted(scene_work.rglob("request.json")):
        if job_id not in request_path.parts:
            continue
        data = _read_json(request_path)
        if data is None:
            continue
        scenes = data.get("scenes") or []
        scene = scenes[0] if scenes else {}
        segment = None
        for part in request_path.parts:
            if part.startswith("S") and part[1:].isdigit():
                segment = part
                break
        boundaries.append(
            {
                "segment_id": segment,
                "request_path": str(request_path),
                "source_start_seconds": scene.get("source_start_seconds"),
                "source_end_seconds": scene.get("source_end_seconds"),
                "audio_sha256": scene.get("audio_sha256"),
                "source_sha256": scene.get("source_sha256"),
            }
        )
    return boundaries


def _collect_outputs(work_dir: Path, job_id: str) -> list[dict[str, Any]]:
    out_dir = work_dir / "outputs"
    if not out_dir.is_dir():
        return []
    rows = []
    for path in sorted(out_dir.glob(f"{job_id}_*.mp4")):
        rows.append(
            {
                "path": str(path),
                "sha256": _digest_if_file(path),
                "size_bytes": path.stat().st_size,
            }
        )
    return rows


def consolidate_lipsync_run_evidence(
    *,
    job_id: str,
    work_dir: Path,
    db_url: str | None = None,
    run_dir: Path | None = None,
    output_json: Path | None = None,
    output_md: Path | None = None,
) -> dict[str, Any]:
    """Gather hashes, batch cuts, timings, provider IDs, QC and outputs for one job."""
    work_dir = work_dir.expanduser().absolute()
    run_dir = run_dir.expanduser().absolute() if run_dir else work_dir.parent
    checkpoint_path = work_dir / "objects" / "checkpoints" / f"{job_id}.json"
    checkpoint = _read_json(checkpoint_path) or {}
    brief_value = checkpoint.get("brief")
    brief: dict[str, Any] = brief_value if isinstance(brief_value, dict) else {}
    lipsync_value = brief.get("lipsync")
    lipsync: dict[str, Any] = lipsync_value if isinstance(lipsync_value, dict) else {}
    supplied_value = brief.get("supplied_narration")
    supplied: dict[str, Any] = supplied_value if isinstance(supplied_value, dict) else {}
    config_hashes = _read_json(run_dir / "config_hashes.json") or {}

    scene_work = Path(str(lipsync.get("work_dir") or (run_dir / "scene-work")))
    store_root = Path(str(lipsync.get("store_root") or (run_dir / "avatar-store")))
    package_root = Path(str(lipsync["package_root"])) if lipsync.get("package_root") else None
    photo_sha256 = lipsync.get("photo_sha256")
    photo_input = lipsync.get("photo_input")
    if not photo_sha256 and isinstance(photo_input, dict):
        photo_sha256 = photo_input.get("sha256")

    stages: list[dict[str, Any]] = []
    approvals: dict[str, Any] = {}
    job_state = None
    if db_url:
        from vp.approvals import latest
        from vp.db.models import Job, StageRun
        from vp.db.session import make_engine, session_scope

        engine = make_engine(db_url)
        try:
            with session_scope(engine) as session:
                job = session.get(Job, job_id)
                job_state = job.state if job else None
                for run in session.query(StageRun).filter_by(job_id=job_id).all():
                    wall = None
                    if run.started_at and run.ended_at:
                        wall = round((run.ended_at - run.started_at).total_seconds(), 3)
                    stages.append(
                        {
                            "stage": run.stage,
                            "adapter_id": run.adapter_id,
                            "status": run.status,
                            "attempt": run.attempt,
                            "wall_seconds": wall,
                            "error": (run.error_json or {}).get("message")
                            if isinstance(run.error_json, dict)
                            else None,
                        }
                    )
                for kind in ("approval1", "approval2"):
                    apr = latest(session, job_id=job_id, kind=kind)
                    if apr is None:
                        continue
                    approvals[kind] = {
                        "decision": apr.decision,
                        "decided_by": apr.decided_by,
                        "approver_role": apr.approver_role,
                        "notes": apr.notes,
                    }
        finally:
            engine.dispose()

    bridges = _collect_bridges(scene_work, job_id)
    # Also scan store_root job.json files linked from bridges.
    simulated = any(b.get("simulated_backend") for b in bridges) if bridges else None
    if simulated is None and lipsync:
        backend = _read_json(Path(str(lipsync.get("backend_config") or "")))
        if backend:
            simulated = backend.get("kind") == "fake"

    qc_value = checkpoint.get("report_qc")
    qc: dict[str, Any] = qc_value if isinstance(qc_value, dict) else {}
    pack: dict[str, Any] = {
        "schema_version": "lipsync-run-evidence-1",
        "consolidated_at_utc": datetime.now(UTC).isoformat(),
        "job_id": job_id,
        "job_state": job_state,
        "work_dir": str(work_dir),
        "run_dir": str(run_dir),
        "pipeline_commit": _git_head(Path(__file__).resolve().parents[2]),
        "avatar_commit": _git_head(package_root),
        "config_hashes": config_hashes,
        "input_hashes": {
            "audio_sha256": supplied.get("audio_sha256"),
            "transcript_sha256": supplied.get("transcript_sha256"),
            "timings_sha256": supplied.get("timings_sha256"),
            "source_sha256": lipsync.get("source_sha256"),
            "photo_sha256": photo_sha256,
            "backend_config": lipsync.get("backend_config"),
            "backend_sha256": _digest_if_file(Path(str(lipsync["backend_config"])))
            if lipsync.get("backend_config")
            else None,
        },
        "batch_boundaries": _collect_batch_boundaries(scene_work, job_id),
        "component_timings": checkpoint.get("report_timings")
        if isinstance(checkpoint.get("report_timings"), dict)
        else {},
        "stage_runs": stages,
        "approvals": approvals,
        "bridges": bridges,
        "provider_jobs": [
            {
                "segment_path": b.get("path"),
                "identity": b.get("identity"),
                "provider_job_id": b.get("provider_job_id"),
                "submit_count": b.get("submit_count"),
                "state": b.get("provider_state") or b.get("status_state"),
            }
            for b in bridges
        ],
        "costs": {
            "simulated_backend": simulated,
            "provider_charge": "n/a" if simulated else "UNKNOWN",
            "gpu_seconds": "n/a" if simulated else "UNKNOWN",
        },
        "qc": {
            "proxy_overall": (qc.get("proxy_technical") or {}).get("overall"),
            "master_overall": (qc.get("master_technical") or {}).get("overall"),
            "vertical_overall": (qc.get("vertical_technical") or {}).get("overall"),
            "edit_overall": (qc.get("edit") or {}).get("overall"),
            "policy_overall": (qc.get("policy") or {}).get("overall"),
            "raw": qc,
        },
        "artifacts": checkpoint.get("report_artifacts")
        if isinstance(checkpoint.get("report_artifacts"), dict)
        else {},
        "outputs": _collect_outputs(work_dir, job_id),
        "avatar_store_root": str(store_root),
        "scene_work_root": str(scene_work),
    }

    json_path = output_json or (run_dir / "run_evidence.json")
    md_path = output_md or (run_dir / "run_evidence.md")
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(pack, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    md_path.write_text(_render_markdown(pack), encoding="utf-8")
    pack["evidence_json"] = str(json_path)
    pack["evidence_md"] = str(md_path)
    return pack


def _render_markdown(pack: dict[str, Any]) -> str:
    costs = pack.get("costs") or {}
    qc = pack.get("qc") or {}
    lines = [
        "# Lip-sync run evidence (consolidated)",
        "",
        "Machine source: `run_evidence.json`. Keep private; do not commit media.",
        "",
        "## Identity",
        "",
        f"- Consolidated at (UTC): {pack.get('consolidated_at_utc')}",
        f"- Pipeline job ID: {pack.get('job_id')}",
        f"- Job state: {pack.get('job_state')}",
        f"- Pipeline commit: {pack.get('pipeline_commit')}",
        f"- Avatar commit: {pack.get('avatar_commit')}",
        f"- Work dir: {pack.get('work_dir')}",
        "",
        "## Configuration / input hashes",
        "",
        "```json",
        json.dumps(
            {
                "config_hashes": pack.get("config_hashes"),
                "input_hashes": pack.get("input_hashes"),
            },
            indent=2,
            ensure_ascii=False,
        ),
        "```",
        "",
        "## Batch boundaries",
        "",
        "```json",
        json.dumps(pack.get("batch_boundaries"), indent=2, ensure_ascii=False),
        "```",
        "",
        "## Component timings",
        "",
        "```json",
        json.dumps(pack.get("component_timings"), indent=2, ensure_ascii=False),
        "```",
        "",
        "## Stage runs",
        "",
        "```json",
        json.dumps(pack.get("stage_runs"), indent=2, ensure_ascii=False),
        "```",
        "",
        "## Provider jobs",
        "",
        "```json",
        json.dumps(pack.get("provider_jobs"), indent=2, ensure_ascii=False),
        "```",
        "",
        "## Costs",
        "",
        f"- Simulated backend: {costs.get('simulated_backend')}",
        f"- Provider charge: {costs.get('provider_charge')}",
        f"- GPU seconds: {costs.get('gpu_seconds')}",
        "",
        "## QC",
        "",
        f"- Proxy: {qc.get('proxy_overall')}",
        f"- Master: {qc.get('master_overall')}",
        f"- Vertical: {qc.get('vertical_overall')}",
        f"- Edit: {qc.get('edit_overall')}",
        f"- Policy: {qc.get('policy_overall')}",
        "",
        "## Outputs",
        "",
        "```json",
        json.dumps(pack.get("outputs"), indent=2, ensure_ascii=False),
        "```",
        "",
        "## Approvals",
        "",
        "```json",
        json.dumps(pack.get("approvals"), indent=2, ensure_ascii=False),
        "```",
        "",
    ]
    return "\n".join(lines)
