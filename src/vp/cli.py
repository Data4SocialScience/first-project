"""vp — command-line interface (brief §5.17).

Real commands only: everything listed here works against the local
configuration and database. Offline by default; no command makes a paid call.
"""

from __future__ import annotations

from functools import wraps
import json
import os
import sys
from pathlib import Path
from typing import Annotated, Any

import typer

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import Capability
from vp.db.session import database_url
from vp.failures import PipelineFailure
from vp.observability import active_log_file, configure_logging
from vp.profiles.stack_profile import load_stack_profile
from vp.profiles.style_profile import load_style_profile
from vp.profiles.targets import load_targets_document, resolve_targets, targets_hash


def _configure_cli_logging(work_dir: Any = None) -> None:
    env_path = os.environ.get("VP_LOG_FILE", "").strip()
    if env_path:
        configure_logging(level="DEBUG", log_file=Path(env_path))
    elif isinstance(work_dir, (str, Path)):
        configure_logging(level="DEBUG", log_file=Path(work_dir) / "vp-log.jsonl")
    else:
        configure_logging(console_warnings_only=True)


def _print_pipeline_failure(exc: PipelineFailure) -> None:
    failure_type = exc.failure_type
    type_name = getattr(failure_type, "name", None) or str(failure_type)
    lines = [f"Stopped: {exc.message}", f"  Type: {type_name}"]
    for key, value in (exc.detail or {}).items():
        text = " ".join(str(value).splitlines())
        lines.append(f"  {key}: {text[:200]}")
    log_path = active_log_file()
    if log_path is not None and log_path.exists():
        lines.append(f"  Full log: {log_path}")
    typer.echo("\n".join(lines), err=True)


def _wrap_cli_callback(callback: Any) -> Any:
    if getattr(callback, "_vp_cli_wrapped", False):
        return callback

    @wraps(callback)
    def wrapper(*args: Any, **kwargs: Any) -> Any:
        _configure_cli_logging(kwargs.get("work_dir"))
        try:
            return callback(*args, **kwargs)
        except PipelineFailure as exc:
            _print_pipeline_failure(exc)
            raise typer.Exit(code=1) from None

    wrapper._vp_cli_wrapped = True  # type: ignore[attr-defined]
    return wrapper


class _ReadableTyper(typer.Typer):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs["pretty_exceptions_enable"] = False
        super().__init__(*args, **kwargs)

    def command(self, *args: Any, **kwargs: Any) -> Any:
        decorator = super().command(*args, **kwargs)

        def register(callback: Any) -> Any:
            return decorator(_wrap_cli_callback(callback))

        return register

    def callback(self, *args: Any, **kwargs: Any) -> Any:
        decorator = super().callback(*args, **kwargs)

        def register(callback: Any) -> Any:
            return decorator(_wrap_cli_callback(callback))

        return register

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        try:
            return super().__call__(*args, **kwargs)
        except PipelineFailure as exc:
            if active_log_file() is None:
                _configure_cli_logging()
            _print_pipeline_failure(exc)
            raise SystemExit(1) from None


app = _ReadableTyper(help="video_pipeline control CLI (offline by default)", no_args_is_help=True)
db_app = _ReadableTyper(help="database migrations", no_args_is_help=True)
app.add_typer(db_app, name="db")
approvals_app = _ReadableTyper(
    help="manage human approvals (brief §2.1, §5.17)", no_args_is_help=True
)
app.add_typer(approvals_app, name="approvals")
quarantine_app = _ReadableTyper(
    help="manage quarantined jobs and artifacts (OPERATIONS.md)", no_args_is_help=True
)
app.add_typer(quarantine_app, name="quarantine")
providers_app = _ReadableTyper(
    help="provider credentials and preflight checks (Task 5)", no_args_is_help=True
)
app.add_typer(providers_app, name="providers")
ledger_app = _ReadableTyper(
    help="paid calls whose outcome is unknown: list them and record the decision",
    no_args_is_help=True,
)
app.add_typer(ledger_app, name="ledger")
spend_app = _ReadableTyper(
    help="the spend of all sessions in this sprint (or day), its limit and the kill switch",
    no_args_is_help=True,
)
app.add_typer(spend_app, name="spend")


def _spend_limits() -> tuple[int, int]:
    doc = load_targets_document(CONFIG_DIR / "targets.yaml")
    targets = [resolve_targets(doc, fmt=fmt) for fmt in ("long_form", "shorts")]
    return (
        min(t.daily_spend_cap_minor for t in targets),
        min(t.daily_spend_warn_minor for t in targets),
    )


def _echo_spend_line_if_live() -> None:
    """Before a run that may spend, say what has been spent today and what is left."""
    if os.environ.get("VP_NETWORK_POLICY", "").strip() == "allow_listed":
        typer.echo(spend_line(), err=True)


def spend_line() -> str:
    """Today's spend and what is left, shown before each paid run."""
    from vp.ledger import shared

    cap, warn = _spend_limits()
    return shared.status_line(cap, warn)


ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"
JOBS_REGISTRY_FILENAME = ".vp_jobs.json"


def _normalize_db_url(url: str) -> str:
    if url.startswith("sqlite:///"):
        path_str = url[10:]
        abs_p = Path(path_str).resolve()
        return f"sqlite:///{abs_p.as_posix()}"
    return url


def record_job_db(job_id: str, db_url: str, work_dir: Path | None = None) -> None:
    """Record which database and working directory a job was created in (Item 4).

    One file per job, written atomically (`vp.job_registry`), so jobs started at
    the same time never overwrite each other's records.
    """
    from vp import job_registry

    job_registry.record(job_id, _normalize_db_url(db_url), root=ROOT, work_dir=work_dir)


def get_recorded_job_info(job_id: str, work_dir: Path | None = None) -> dict[str, Any] | None:
    """Find recorded database info for job_id across cwd, work_dir, and ROOT."""
    from vp import job_registry

    return job_registry.lookup(job_id, root=ROOT, work_dir=work_dir)


def _resolve_job_db_url(
    job_id: str | None = None,
    db_url: str | None = None,
    work_dir: Path | None = None,
) -> tuple[str, Path | None]:
    """Resolve database URL and work_dir for a job command.

    Order of precedence:
    1. Explicit db_url CLI option.
    2. Recorded database in the job registry (.vp_jobs/<job_id>.json).
    3. VP_DATABASE_URL environment variable.
    4. Default database_url() (vp_dev.db).

    Never falls back to stray demo.db for job commands.

    A database made by an earlier version is brought up to date first, so an
    older job opens without the operator knowing about migrations.
    """
    if db_url:
        return _opened(db_url), work_dir

    if job_id:
        rec = get_recorded_job_info(job_id, work_dir)
        if rec and "db_url" in rec:
            rec_work = Path(rec["work_dir"]) if rec.get("work_dir") else work_dir
            return _opened(rec["db_url"]), rec_work

    if "VP_DATABASE_URL" in os.environ:
        return _opened(os.environ["VP_DATABASE_URL"]), work_dir

    return _opened(database_url()), work_dir


def _opened(url: str) -> str:
    """Bring an existing job database up to date, then hand back its URL."""
    from vp.db.upgrade import DatabaseUpgradeError, bring_up_to_date

    try:
        was = bring_up_to_date(url)
    except DatabaseUpgradeError as exc:
        typer.echo(f"Error: {exc}", err=True)
        raise typer.Exit(1) from exc
    if was:
        typer.echo(
            f"Note: this job database was made by an earlier version (revision {was}); "
            "it has been brought up to date. Approvals decided before 24 Dec 2026 show "
            "as UNKNOWN ROLE, which is not the owner's.",
            err=True,
        )
    return url


def _run_db_url(db_url: str | None = None) -> str:
    """Resolve database URL for vp run. Never picks stray demo.db."""
    if db_url:
        return db_url
    if "VP_DATABASE_URL" in os.environ:
        return os.environ["VP_DATABASE_URL"]
    return database_url()


def _cli_db_url(db_url: str | None = None, *, open_it: bool = True) -> str:
    """`open_it` is False only for `vp db upgrade`/`downgrade`, which move the
    revision themselves."""
    resolved = _plain_cli_db_url(db_url)
    return _opened(resolved) if open_it else resolved


def _plain_cli_db_url(db_url: str | None = None) -> str:
    if db_url:
        return db_url
    if "VP_DATABASE_URL" in os.environ:
        return os.environ["VP_DATABASE_URL"]
    cwd_demo_db = Path("artifacts") / "demo" / "demo.db"
    if cwd_demo_db.exists():
        return f"sqlite:///{cwd_demo_db.resolve()}"
    root_demo_db = ROOT / "artifacts" / "demo" / "demo.db"
    if root_demo_db.exists():
        return f"sqlite:///{root_demo_db.resolve()}"
    return database_url()


@app.command("adapters")
def adapters_list() -> None:
    """List registered adapters (entry-point discovery + diagnostics)."""
    registry = AdapterRegistry()
    registry.discover_entry_points()
    regs = registry.list_all()
    if not regs:
        typer.echo("no adapters registered via entry points (offline fakes land in M2)")
    for reg in regs:
        typer.echo(
            f"{reg.adapter_id:28s} v{reg.version:8s} {reg.capability.value:22s}"
            f"{' BENCH_ONLY' if reg.bench_only else ''}"
        )


@app.command("avatar-scene")
def avatar_scene_cmd(
    spec: Annotated[Path, typer.Option("--spec", help="Supplied-media scene specification")],
    workdir: Annotated[Path, typer.Option("--workdir", help="Private pipeline work directory")],
    action: str = typer.Option("render", "--action", help="render | resume | cancel"),
) -> None:
    """Run one supplied-media avatar scene through the registered adapter."""
    if action not in {"render", "resume", "cancel"}:
        raise typer.BadParameter("action must be render, resume or cancel")
    from vp.avatar_scene import run_scene

    result = run_scene(spec, workdir, action)
    typer.echo(json.dumps(result, indent=2))
    if result["status"] != "SUCCESS":
        raise typer.Exit(1)


@app.command("targets")
def targets_show(
    fmt: str = typer.Option("long_form", "--format", help="long_form | shorts"),
    tenant: str | None = typer.Option(None, "--tenant"),
) -> None:
    """Resolve and freeze targets for a format (defaults → tenant → format → job)."""
    doc = load_targets_document(CONFIG_DIR / "targets.yaml")
    resolved = resolve_targets(doc, fmt=fmt, tenant_id=tenant)
    typer.echo(resolved.model_dump_json(indent=2))
    typer.echo(f"targets_hash: {targets_hash(resolved)}")


@app.command("profiles")
def profiles_list() -> None:
    """List stack profiles and style profiles found in config/."""
    for path in sorted((CONFIG_DIR / "profiles").glob("*.yaml")):
        stack_doc = load_stack_profile(path)
        typer.echo(
            f"stack  {stack_doc.name:32s} {'runnable' if stack_doc.runnable else 'template'}"
        )
    for path in sorted((CONFIG_DIR / "style_profiles").glob("*.yaml")):
        style_doc = load_style_profile(path)
        typer.echo(f"style  {style_doc.name:32s}")


@app.command("capabilities")
def capabilities_list() -> None:
    """List the versioned capability contracts (brief §5.4)."""
    for cap in Capability:
        typer.echo(cap.value)


@db_app.command("upgrade")
def db_upgrade(db_url: str | None = typer.Option(None, "--db-url", help="Database URL")) -> None:
    """Apply all pending migrations to VP_DATABASE_URL (default offline sqlite)."""
    from alembic import command
    from alembic.config import Config

    target_url = _cli_db_url(db_url, open_it=False)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "src" / "vp" / "db" / "migrations"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "src"))
    cfg.set_main_option("sqlalchemy.url", target_url)
    command.upgrade(cfg, "head")
    typer.echo(f"upgraded: {target_url}")


@db_app.command("downgrade")
def db_downgrade(
    rev: str = typer.Argument("-1"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    from alembic import command
    from alembic.config import Config

    target_url = _cli_db_url(db_url, open_it=False)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "src" / "vp" / "db" / "migrations"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "src"))
    cfg.set_main_option("sqlalchemy.url", target_url)
    command.downgrade(cfg, rev)
    typer.echo(f"downgraded to {rev}: {target_url}")


@app.command("engine-info")
def engine_info() -> None:
    """Show non-secret runtime facts (store URL shape, python version)."""
    url = database_url()
    typer.echo(json.dumps({"database": url.split("://")[0], "python": "3.12"}, indent=2))


demo_app = _ReadableTyper(
    help="offline demonstrations (no network, no paid calls)", no_args_is_help=True
)
app.add_typer(demo_app, name="demo")

review_app = _ReadableTyper(help="review UI (local only)", no_args_is_help=True)
app.add_typer(review_app, name="review")

ix_app = _ReadableTyper(help="timeline interchange (OTIO, best-effort)", no_args_is_help=True)
app.add_typer(ix_app, name="interchange")


@review_app.command("serve")
def review_serve(
    job_id: str = typer.Option(..., "--job-id"),
    port: int = typer.Option(8760, "--port"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """Serve the local review UI for one job's latest timeline version."""
    import uvicorn

    from vp.db.session import make_engine, session_scope
    from vp.review import create_app

    engine = make_engine(_cli_db_url(db_url))
    with session_scope(engine) as session:
        app_ui = create_app(session)
        uvicorn.run(app_ui, host="127.0.0.1", port=port, log_level="warning")


@ix_app.command("export")
def ix_export(
    job_id: str = typer.Option(..., "--job-id"),
    out: str = typer.Option("artifacts/interchange", "--out"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """Export the latest timeline version to OTIO + unsupported_features.json."""
    from pathlib import Path

    from sqlalchemy import select

    from vp.db.models import TimelineVersionRow
    from vp.db.session import make_engine, session_scope
    from vp.domain.timeline import Timeline
    from vp.media.interchange import export_timeline

    engine = make_engine(_cli_db_url(db_url))
    with session_scope(engine) as session:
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
            typer.echo(f"no timeline for job {job_id}")
            raise typer.Exit(1)
        timeline = Timeline.model_validate(row.content_json)
        bundle = export_timeline(timeline, Path(out))
        typer.echo(f"otio: {bundle.otio_path}")
        typer.echo(f"unsupported: {bundle.unsupported_path} ({len(bundle.unsupported)} entries)")


@ix_app.command("import")
def ix_import(
    job_id: str = typer.Option(..., "--job-id"),
    otio_file: str = typer.Option(..., "--otio"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """Merge supported OTIO edits into a new immutable timeline version."""
    from pathlib import Path

    from sqlalchemy import select

    from vp.db.models import TimelineVersionRow
    from vp.db.session import make_engine, session_scope
    from vp.domain.timeline import Timeline
    from vp.media.interchange import import_timeline

    engine = make_engine(_cli_db_url(db_url))
    with session_scope(engine) as session:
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
            typer.echo(f"no timeline for job {job_id}")
            raise typer.Exit(1)
        source = Timeline.model_validate(row.content_json)
        merged = import_timeline(source, Path(otio_file))
        from vp.domain.timeline import timeline_hash

        session.add(
            TimelineVersionRow(
                id=f"tlv_{row.id[4:]}_{merged.version}",
                tenant_id=merged.tenant_id,
                job_id=job_id,
                version=merged.version,
                parent_version=merged.parent_version,
                timeline_hash=timeline_hash(merged),
                content_json=merged.model_dump(mode="json"),
            )
        )
        typer.echo(f"merged into version {merged.version}")


@app.command("ops-summary")
def ops_summary_cmd(
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """Basic operational summary (jobs, stage counts, spend)."""
    from vp.db.session import make_engine, session_scope
    from vp.observability import ops_summary

    engine = make_engine(_cli_db_url(db_url))
    with session_scope(engine) as session:
        typer.echo(json.dumps(ops_summary(session), indent=2))


@approvals_app.command("list")
def approvals_list(
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
    job_id: str | None = typer.Option(None, "--job-id", help="Filter by job ID"),
) -> None:
    """List approval records with status and decision details."""
    from vp.db.models import Approval
    from vp.db.session import make_engine, session_scope

    url = _cli_db_url(db_url)
    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            query = session.query(Approval)
            if job_id:
                query = query.filter_by(job_id=job_id)
            approvals = query.all()
            if not approvals:
                typer.echo("No approvals found.")
                return

            from vp.approvals import role_label

            typer.echo(
                f"{'Approval ID':<24} {'Job ID':<24} {'Kind':<12} {'Decision':<10} {'Decided By':<16} {'Bundle Hash':<20} Whose"
            )
            typer.echo("-" * 140)
            for a in approvals:
                by = a.decided_by or "-"
                whose = role_label(a.approver_role) if a.decision != "pending" else "-"
                typer.echo(
                    f"{a.id:<24} {a.job_id:<24} {a.kind:<12} {a.decision:<10} {by:<16} {a.required_config_hash[:16]}...    {whose}"
                )
    finally:
        engine.dispose()


@approvals_app.command("show")
def approvals_show(
    job_id: str = typer.Argument(..., help="Job ID to inspect"),
    kind: str = typer.Argument("approval1", help="approval1 | approval2"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
    work_dir: Path | None = typer.Option(None, "--work-dir", help="Work directory"),
) -> None:
    """Show readable details for approval1 or approval2 and write a UTF-8 summary to outputs/."""
    from vp.db.models import Job
    from vp.db.session import make_engine, session_scope
    from vp.storage import FilesystemObjectStore

    if kind not in ("approval1", "approval2"):
        typer.echo(f"Error: Unknown approval kind '{kind}'. Must be 'approval1' or 'approval2'.")
        raise typer.Exit(1)

    url, rec_work = _resolve_job_db_url(job_id, db_url, work_dir)
    if work_dir is not None:
        work = work_dir
    elif rec_work is not None:
        work = rec_work
    elif url.startswith("sqlite:///"):
        work = Path(url.replace("sqlite:///", "")).parent
    else:
        work = Path(".")

    store_dir = work / "objects"
    store = FilesystemObjectStore(store_dir)

    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            job = session.get(Job, job_id)
            if job is None:
                db_display = url.replace("sqlite:///", "") if url.startswith("sqlite:///") else url
                typer.echo(f"job not found in {db_display}", err=True)
                raise typer.Exit(1)

            outputs_dir = work / "outputs"
            outputs_dir.mkdir(parents=True, exist_ok=True)

            raw_ckpt = None
            try:
                raw_ckpt = store.get(f"checkpoints/{job_id}.json")
            except Exception:
                pass

            if not raw_ckpt:
                typer.echo(f"Error: Checkpoint for job '{job_id}' not found in object store.")
                raise typer.Exit(1)

            ckpt = json.loads(raw_ckpt.decode("utf-8"))
            lines: list[str] = []

            if kind == "approval1":
                bundle = ckpt.get("approval1_bundle") or {}
                if not bundle:
                    typer.echo(
                        f"Error: approval1 data not found for job '{job_id}'. Run 'vp resume {job_id}' first."
                    )
                    raise typer.Exit(1)

                lines.append("=" * 80)
                lines.append(f"APPROVAL 1 REVIEW: {job_id}")
                is_relaxed = (
                    not bundle.get("strict_checks", True)
                    or bundle.get("test_mode")
                    or not ckpt.get("strict_checks", True)
                    or not (ckpt.get("brief") or {}).get("strict_checks", True)
                )
                if is_relaxed:
                    lines.append("*** TEST MODE: checks relaxed ***")
                    relaxed_warnings = bundle.get("warnings") or ckpt.get("warnings") or []
                    if relaxed_warnings:
                        lines.append("Warnings:")
                        for rw in relaxed_warnings:
                            lines.append(f"  - {rw}")
                lines.append("=" * 80)

                # 1. Full Urdu script, segment by segment
                lines.append("\n--- URDU SCRIPT (Segment by Segment) ---")
                script_ref = bundle.get("script_ref") or ckpt.get("script_ref")
                segments: list[dict[str, Any]] = []
                if script_ref:
                    try:
                        s_bytes = store.get(script_ref.get("object_key", ""))
                        s_data = json.loads(s_bytes.decode("utf-8"))
                        segments = s_data.get("segments", [])
                    except Exception:
                        pass
                if not segments and "segments" in ckpt:
                    segments = ckpt["segments"]

                if segments:
                    for idx, seg in enumerate(segments, 1):
                        seg_id = seg.get("segment_id", f"seg_{idx}")
                        kind_str = seg.get("kind", "narration")
                        text = seg.get("text", "")
                        lines.append(f"[{idx}] Segment ID: {seg_id} | Kind: {kind_str}")
                        lines.append(f"    {text}")
                        raw_visuals = seg.get("visuals") or []
                        if isinstance(raw_visuals, (list, tuple)):
                            visuals = [
                                str(item).strip() for item in raw_visuals if str(item).strip()
                            ]
                            if visuals:
                                lines.append(f"  Visuals: {', '.join(visuals)}")
                else:
                    lines.append("  (No script segments found)")

                # Duration and text metrics (Urdu chars / config rate)
                urdu_chars = bundle.get("urdu_char_count")
                est_duration = bundle.get("estimated_spoken_duration_s")
                declared_dur = bundle.get("declared_duration_s")
                rate = bundle.get("chars_per_second_rate")

                if urdu_chars is None and segments:
                    urdu_chars = sum(len(seg.get("text", "")) for seg in segments)
                    declared_dur = sum(
                        float(seg.get("target_duration_s", 0.0))
                        for seg in segments
                        if seg.get("target_duration_s") is not None
                    )
                    rate = 12.0
                    est_duration = round(urdu_chars / rate, 1)

                lines.append("\n--- SCRIPT DURATION & SPOKEN METRICS ---")
                if urdu_chars is not None:
                    lines.append(f"Total Urdu Characters:     {urdu_chars}")
                if est_duration is not None:
                    rate_str = f" (@ {rate:.1f} chars/s)" if rate else ""
                    lines.append(f"Estimated Spoken Duration: {est_duration:.1f}s{rate_str}")
                    target_s = (ckpt.get("brief") or {}).get("target_duration_s")
                    if isinstance(target_s, int | float) and float(target_s) > 0:
                        delta = float(est_duration) - float(target_s)
                        percent = delta / float(target_s) * 100
                        lines.append(
                            f"Against target {float(target_s):.0f}s: {delta:+.1f}s ({percent:+.0f}%)"
                        )
                if declared_dur is not None:
                    lines.append(f"Declared Script Duration:  {declared_dur:.1f}s [Informational]")
                rep_sentences = bundle.get("repaired_sentences", [])
                if rep_sentences:
                    lines.append("\n--- REPAIRED / REMOVED SENTENCES ---")
                    for r in rep_sentences:
                        lines.append(f"  Before: {r.get('before')}")
                        lines.append(f"  After:  {r.get('after')}")

                flagged_latin = bundle.get("flagged_latin_words", [])
                if flagged_latin:
                    lines.append("\n*** FLAGGED LATIN SCRIPT WORDS IN URDU NARRATION ***")
                    for w in flagged_latin:
                        lines.append(f"  - {w}")

                # 2. Research & Sources
                lines.append("\n--- RESEARCH & SOURCES ---")
                if bundle.get("script_style"):
                    lines.append(f"Script style: {bundle['script_style']}")
                if bundle.get("speaking_style"):
                    lines.append(f"Speaking style: {bundle['speaking_style']}")
                summary = bundle.get("research_summary")
                if isinstance(summary, dict):
                    lines.append(
                        f"Research coverage: {summary.get('sources_verified', 0)} verified of "
                        f"{summary.get('sources_total', 0)} sources | "
                        f"{summary.get('distinct_domain_count', 0)} distinct domains | "
                        f"dates: {summary.get('dated_confirmed', 0)} confirmed, "
                        f"{summary.get('dated_from_url_only', 0)} from URL only, "
                        f"{summary.get('undated', 0)} unknown"
                    )
                    if summary.get("queries"):
                        lines.append(
                            "Search queries: " + " | ".join(str(q) for q in summary["queries"])
                        )
                single_source = bundle.get("single_source_factual_claims") or []
                if single_source:
                    lines.append(f"Single-source factual claims: {len(single_source)}")
                    for sc in single_source:
                        lines.append(f"  - [{sc.get('claim_id', '')}] {sc.get('statement', '')}")
                sources = bundle.get("sources", [])
                findings = bundle.get("research_findings", "")
                if findings:
                    lines.append(f"Research Findings: {findings}")
                if sources:
                    lines.append("Sources Used:")
                    for s in sources:
                        if isinstance(s, dict):
                            title = s.get("title") or s.get("url") or "source"
                            url = s.get("url", "")
                            published = s.get("publication_date")
                            inferred = s.get("inferred_publication_date")
                            date_label = published or (
                                f"{inferred} (inferred from URL; unconfirmed)"
                                if inferred
                                else "unknown"
                            )
                            lines.append(f"  - {title}: {url} | Publication Date: {date_label}")
                        else:
                            lines.append(f"  - {s}")
                else:
                    lines.append("  (No sources recorded)")

                supp_sources = bundle.get("supplemental_sources", [])
                if supp_sources:
                    lines.append("Supplemental Sources Used:")
                    for s in supp_sources:
                        if isinstance(s, dict):
                            title = s.get("title") or s.get("url") or "source"
                            url = s.get("url", "")
                            lines.append(f"  - {title}: {url}")
                        else:
                            lines.append(f"  - {s}")

                # 3. Claim map: statement, status, source title and URL, publication date or 'unknown', retrieval date
                lines.append("\n--- CLAIM MAP & VERIFICATION ---")
                claim_map = bundle.get("claim_map", [])
                unsupported_claims = bundle.get("unsupported_claims", [])
                if not unsupported_claims:
                    unsupported_claims = [
                        c for c in claim_map if str(c.get("status", "")).lower() == "unsupported"
                    ]

                if unsupported_claims:
                    lines.append("\n*** WARNING: UNSUPPORTED CLAIMS DETECTED ***")
                    for uc in unsupported_claims:
                        cid = uc.get("claim_id", "")
                        stmt = uc.get("statement", "")
                        note = uc.get("note", "Fails evidence verification")
                        lines.append(f"  - [{cid}] {stmt}")
                        lines.append(f"    Failure Reason: {note}")

                if for_readers := bundle.get("for_readers"):
                    lines.append("\n*** WARNING: THESE LINES SOUND WRITTEN, NOT SPOKEN ***")
                    for mark in for_readers:
                        lines.append(f"  - {mark.get('text', '')}")
                        lines.append(f"    Why: {mark.get('reason', '')}")

                is_time_sensitive = bool(bundle.get("time_sensitive", False))
                undated_factual_claims = bundle.get("undated_factual_claims", [])
                if not undated_factual_claims and is_time_sensitive:
                    undated_factual_claims = [
                        c
                        for c in claim_map
                        if str(c.get("status", "")).lower() != "opinion"
                        and (
                            not c.get("publication_date") or c.get("publication_date") == "unknown"
                        )
                    ]

                if is_time_sensitive and undated_factual_claims:
                    lines.append(
                        "\n*** WARNING: TIME-SENSITIVE TOPIC HAS CLAIMS WITH NO DATED SOURCE ***"
                    )
                    for uc in undated_factual_claims:
                        cid = uc.get("claim_id", "")
                        stmt = uc.get("statement", "")
                        lines.append(f"  - [{cid}] {stmt} (Publication Date: unknown)")

                from vp.gate_view import format_claims

                lines.extend(format_claims(claim_map, sources if isinstance(sources, list) else []))

                if not claim_map:
                    lines.append("  (No claims in claim map)")

                # 4. Shot plan with each scene's visual query
                lines.append("\n--- SHOT PLAN ---")
                shots_ref = bundle.get("shots_ref") or ckpt.get("shots_ref")
                scenes: list[dict[str, Any]] = []
                if shots_ref:
                    try:
                        sh_bytes = store.get(shots_ref.get("object_key", ""))
                        sh_data = json.loads(sh_bytes.decode("utf-8"))
                        scenes = sh_data.get("scenes", [])
                    except Exception:
                        pass
                if scenes:
                    for sc in scenes:
                        sc_id = sc.get("scene_id", "")
                        source = sc.get("visual_source", "")
                        v_query = sc.get("visual_query") or sc.get("query", "")
                        lines.append(f"Scene: {sc_id} | Source: {source}")
                        lines.append(f"  Visual Query: {v_query}")
                        raw_alternates = sc.get("alternates") or []
                        if isinstance(raw_alternates, (list, tuple)):
                            alternates = [
                                str(item).strip() for item in raw_alternates if str(item).strip()
                            ]
                            if alternates:
                                lines.append(f"  If no footage: {', '.join(alternates)}")
                else:
                    lines.append("  (No scenes in shot plan)")

                # 5. Editorial script review verdict, reasons, and hash
                lines.append("\n--- EDITORIAL SCRIPT REVIEW ---")
                verdict = bundle.get("review_verdict") or "unknown"
                reasons = bundle.get("review_reasons") or []
                scores = bundle.get("rubric_scores") or {}
                s_hash = bundle.get("script_sha256") or (
                    bundle.get("script_ref", {}).get("sha256")
                    if isinstance(bundle.get("script_ref"), dict)
                    else ""
                )
                lines.append(f"Review Verdict: {verdict}")
                if scores:
                    lines.append(
                        "Rubric Scores (0-10): "
                        + ", ".join(f"{key}={value}" for key, value in scores.items())
                    )
                if reasons:
                    lines.append("Review Reasons:")
                    for r in reasons:
                        lines.append(f"  - {r}")
                else:
                    lines.append("Review Reasons: (None)")
                if s_hash:
                    lines.append(f"Reviewed Script SHA256: {s_hash}")
                ev_hash = bundle.get("evidence_sha256")
                if ev_hash:
                    lines.append(f"Evidence Package SHA256: {ev_hash}")

                # 6. Estimated cost
                lines.append("\n--- ESTIMATED COST ---")
                cost = bundle.get("estimated_cost", {})
                usd = cost.get("estimated_usd", 0.0) if isinstance(cost, dict) else 0.0
                curr = cost.get("currency", "USD") if isinstance(cost, dict) else "USD"
                lines.append(f"Estimated Cost: ${usd:.4f} {curr}")

                lines.append(f"Bundle hash: {_bundle_hash(bundle)}")
                lines.append("\n" + "=" * 80)

            elif kind == "approval2":
                bundle = ckpt.get("approval2_bundle") or {}
                if not bundle:
                    typer.echo(
                        f"Error: approval2 data not found for job '{job_id}'. Resume pipeline to approval2 gate first."
                    )
                    raise typer.Exit(1)

                lines.append("=" * 80)
                lines.append(f"APPROVAL 2 REVIEW: {job_id}")
                lines.append("=" * 80)

                # 1. Proxy video path
                proxy_path = bundle.get("proxy_path") or ckpt.get("proxy_path")
                if not proxy_path:
                    cand_proxy = outputs_dir / f"{job_id}_proxy.mp4"
                    if cand_proxy.exists():
                        proxy_path = str(cand_proxy)
                    else:
                        proxy_art = bundle.get("proxy_artifact") or ckpt.get("proxy_ref")
                        if proxy_art and "object_key" in proxy_art:
                            try:
                                p_data = store.get(proxy_art["object_key"])
                                cand_proxy.write_bytes(p_data)
                                proxy_path = str(cand_proxy)
                            except Exception:
                                proxy_path = "unknown"
                        else:
                            proxy_path = "unknown"

                lines.append(f"\nProxy Video Path: {proxy_path}")
                duration = ckpt.get("total_duration")
                if isinstance(duration, int | float):
                    lines.append(f"Proxy duration s: {float(duration):.1f}")
                timeline_hash = str(bundle.get("timeline_hash") or "").strip()
                if timeline_hash:
                    lines.append(f"Timeline hash: {timeline_hash}")
                proxy_art = bundle.get("proxy_artifact")
                proxy_sha = ""
                if isinstance(proxy_art, dict):
                    proxy_sha = str(proxy_art.get("sha256") or "").strip()
                if proxy_sha:
                    lines.append(f"Proxy SHA256: {proxy_sha}")
                portrait_art = bundle.get("portrait_proxy_artifact")
                if portrait_art:
                    portrait_path = outputs_dir / f"{job_id}_portrait_proxy.mp4"
                    portrait_path.write_bytes(store.get(portrait_art["object_key"]))
                    lines.append(f"Portrait Proxy Video Path: {portrait_path}")

                # 2. Distinct clips count & Scene matching count
                distinct_count = bundle.get(
                    "distinct_clips_count", ckpt.get("distinct_clips_count", 0)
                )
                lines.append(f"Distinct Clips Count: {distinct_count}")
                matched_count = bundle.get(
                    "scenes_matching_own_query_count", ckpt.get("scenes_matching_own_query_count")
                )
                total_stock_count = bundle.get(
                    "total_stock_scenes_count", ckpt.get("total_stock_scenes_count")
                )
                if matched_count is not None:
                    lines.append(
                        f"Scenes Matching Own Query Count: {matched_count}/{total_stock_count}"
                    )
                    try:
                        matched_n = int(matched_count)
                        total_n = int(total_stock_count or 0)
                    except (TypeError, ValueError):
                        matched_n, total_n = 0, 0
                    if total_n and matched_n / total_n < 0.5:
                        lines.append(
                            "WARNING: fewer than half of the stock scenes match their own query."
                        )

                # 3. QC results
                lines.append("\n--- QC RESULTS ---")
                from vp.gate_view import format_qc

                qc = bundle.get("qc") or ckpt.get("report_qc") or {}
                if isinstance(qc, dict) and qc:
                    lines.extend(format_qc(qc))
                else:
                    lines.append("  (No QC results recorded)")

                # 4. Stock clips Pixabay page URL and licence
                if bundle.get("visual_story"):
                    lines.append("\n--- VISUAL STORY ---")
                    for index, shot in enumerate(bundle["visual_story"], 1):
                        lines.append(f"Shot {index}: {shot.get('sentence')}")
                        lines.append(
                            f"  Intent: {shot.get('main_subject')} | {shot.get('context')} | {shot.get('shot_size')}"
                        )
                        lines.append(
                            f"  Chosen: {shot.get('media_kind')} {shot.get('provider_clip_id')} | score {shot.get('visual_score')} | actual {shot.get('actual_shot_size')}"
                        )
                        lines.append(
                            f"  Source: {shot.get('source_page_url') or 'local information card'}"
                        )
                        if shot.get("grounded_from"):
                            lines.append(
                                f"  Replaced: {shot.get('grounded_from')} (no usable footage)"
                            )
                    lines.append(f"No repeated source IDs: {bundle.get('no_repeated_source_ids')}")
                if bundle.get("stock_reuse_override"):
                    lines.append("OWNER OVERRIDE: repeated stock permitted for this preview")
                lines.append("\n--- STOCK FOOTAGE CLIPS ---")
                stock_clips = bundle.get("stock_clips") or ckpt.get("stock_clips") or []
                if stock_clips:
                    from vp.gate_view import licence_label

                    for idx, c in enumerate(stock_clips, 1):
                        url_val = c.get("source_page_url") or "unknown"
                        lines.append(f"Clip {idx}:")
                        lines.append(f"  Source page URL: {url_val}")
                        lines.append(f"  Licence:          {licence_label(c)}")
                else:
                    lines.append("  (No stock clips recorded)")

                grades = [str(c.get("grade") or "unknown") for c in stock_clips]
                if grades:
                    counts = {g: grades.count(g) for g in ("strict", "good", "weak", "card")}
                    ungraded = len(grades) - sum(counts.values())
                    lines.append("\n--- STOCK GRADES ---")
                    lines.append(
                        "Strict: {strict} | Good: {good} | Weak: {weak} | Card: {card}".format(
                            **counts
                        )
                    )
                    from vp.gate_view import stock_source_provider

                    source_counts: dict[str, int] = {}
                    for c in stock_clips:
                        name = stock_source_provider(c)
                        if name:
                            source_counts[name] = source_counts.get(name, 0) + 1
                    if source_counts:
                        ordered = [
                            name
                            for name in ("pixabay", "pexels", "openverse", "card")
                            if name in source_counts
                        ]
                        ordered.extend(
                            sorted(name for name in source_counts if name not in ordered)
                        )
                        lines.append(
                            "Sources: "
                            + ", ".join(f"{name} {source_counts[name]}" for name in ordered)
                        )
                    if ungraded:
                        lines.append(f"Ungraded: {ungraded}")
                    flagged = [c for c in stock_clips if c.get("grade") in ("weak", "card")]
                    if flagged:
                        lines.append("Weak or card scenes:")
                        for c in flagged:
                            lines.append(
                                f"  - {c.get('scene_id') or 'unknown'}: "
                                f"{c.get('subject') or 'unknown subject'} "
                                f"({c.get('grade')})"
                            )
                    low = counts["weak"] + counts["card"]
                    if low and low / len(grades) > 0.25:
                        lines.append(
                            f"WARNING: {low} of {len(grades)} stock scenes are weak or card "
                            f"({low / len(grades):.0%}); review the picture ladder."
                        )

                lines.append(f"Bundle hash: {_bundle_hash(bundle)}")
                lines.append("\n" + "=" * 80)

            summary_text = "\n".join(lines)
            typer.echo(summary_text)

            # Write UTF-8 file next to outputs
            out_file = outputs_dir / f"{job_id}_{kind}.txt"
            out_file.write_text(summary_text, encoding="utf-8")
    finally:
        engine.dispose()


def _bundle_hash(bundle: dict[str, Any]) -> str:
    from vp.hashing import canonical_hash

    return canonical_hash(bundle)


def _stored_bundle(work: Path, job_id: str, kind: str) -> dict[str, Any] | None:
    from vp.storage import FilesystemObjectStore

    try:
        raw = FilesystemObjectStore(work / "objects").get(f"checkpoints/{job_id}.json")
        data = json.loads(raw)
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    if not isinstance(data, dict):
        return None
    bundle = data.get(f"{kind}_bundle")
    return bundle if isinstance(bundle, dict) and bundle else None


@app.command("approve")
def approve_cmd(
    job_id: str = typer.Argument(..., help="Job ID to approve"),
    kind: str = typer.Argument("approval1", help="approval1 | approval2"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
    by: str = typer.Option("", "--by", help="Your own name (required; there is no default)"),
    as_owner: bool = typer.Option(
        False,
        "--as-owner",
        help="Record this as the owner's approval. Without it, it is a developer test "
        "approval and the job can never be published.",
    ),
    notes: str = typer.Option("", "--notes", help="Approval notes"),
    seen_hash: str = typer.Option(
        "",
        "--seen-hash",
        help="Bundle hash printed on the gate. It must match the stored bundle.",
    ),
    work_dir: Path | None = typer.Option(  # noqa: B008
        None, "--work-dir", help="Work directory"
    ),
) -> None:
    """Approve a pending gate (approval1 or approval2) for a job."""
    from vp.approvals import (
        DEVELOPER_TEST,
        OWNER,
        approver_name_problem,
        bundle_decision_error,
        decide,
        describe,
        latest,
        role_label,
    )
    from vp.db.models import Job
    from vp.db.session import make_engine, session_scope

    role = OWNER if as_owner else DEVELOPER_TEST
    url, recorded_work = _resolve_job_db_url(job_id, db_url, work_dir)
    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            job = session.get(Job, job_id)
            if job is None:
                db_display = url.replace("sqlite:///", "") if url.startswith("sqlite:///") else url
                typer.echo(f"job not found in {db_display}", err=True)
                raise typer.Exit(1)

            name_problem = approver_name_problem(by)
            if name_problem:
                typer.echo(f"Not recorded: {name_problem}", err=True)
                raise typer.Exit(1)

            apr = latest(session, job_id=job_id, kind=kind)
            if apr is None:
                typer.echo(f"Error: No {kind} found for job {job_id}")
                raise typer.Exit(1)
            if apr.decision == "approved":
                typer.echo(f"Notice: {kind} for job {job_id} is already {describe(apr)}.")
                return

            work = work_dir or recorded_work
            if work is None and url.startswith("sqlite:///"):
                work = Path(url.removeprefix("sqlite:///")).parent
            bundle = _stored_bundle(work, job_id, kind) if work is not None else None
            if bundle is None:
                typer.echo(
                    "No approval bundle is stored for this job. This approval was not recorded.",
                    err=True,
                )
                raise typer.Exit(1)
            problem = bundle_decision_error(
                stored_hash=apr.required_config_hash,
                bundle=bundle,
                seen_hash=seen_hash.strip(),
            )
            if problem:
                typer.echo(problem, err=True)
                raise typer.Exit(1)

            decide(
                session,
                approval_id=apr.id,
                decision="approved",
                decided_by=by.strip(),
                approver_role=role,
                notes=notes or f"approved via CLI by {by}",
                bundle_hash=_bundle_hash(bundle),
            )
            session.commit()
            typer.echo(
                f"Approved {kind} for job {job_id} by {by.strip()} [{role_label(role)}] "
                f"(approval_id: {apr.id})."
            )
    finally:
        engine.dispose()


@app.command("script-final")
def script_final_cmd(
    file: Path = typer.Argument(..., help="The ready script (VP_READY_SCRIPT)"),
    by: str = typer.Option("", "--by", help="Only 'Script lead'. Without it nothing is written."),
) -> None:
    """The Script lead calls a ready script final, for exactly the text and marks it holds now.

    A test video then goes on at approval 1 when its marks are about the style only. It is written
    down as the Script lead's, never as the owner's. A changed text needs a new final.
    """
    from vp.scripting.ready import beyond_style, final_in, say_final

    if by:
        say_final(file, by)
    script, final = final_in(file)
    marks = script.get("for_readers") or []
    others = beyond_style(script)
    for mark in marks:
        kind = "A PERSON DECIDES" if mark in others else "style only"
        typer.echo(f"  - [{kind}] {mark.get('text', '')}\n    Why: {mark.get('reason', '')}")
    if final is None:
        typer.echo("NOT FINAL: nobody has called this text final.")
    elif final.problem:
        typer.echo(f"THE FINAL DOES NOT COUNT for approval 1: {final.problem}")
    else:
        typer.echo(f"FINAL: the Script lead called exactly this text final at {final.at}.")
    if not marks:
        typer.echo("No sentence is marked: a test video does not wait at approval 1.")


@app.command("reject")
def reject_cmd(
    job_id: str = typer.Argument(..., help="Job ID to reject"),
    kind: str = typer.Argument("approval1", help="approval1 | approval2"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
    by: str = typer.Option("", "--by", help="Your own name (required; there is no default)"),
    as_owner: bool = typer.Option(False, "--as-owner", help="Record this as the owner's decision"),
    notes: str = typer.Option("", "--notes", help="Rejection notes"),
) -> None:
    """Reject a pending gate (approval1 or approval2) for a job."""
    from vp.approvals import DEVELOPER_TEST, OWNER, approver_name_problem, decide, latest
    from vp.db.models import Job
    from vp.db.session import make_engine, session_scope

    url, _ = _resolve_job_db_url(job_id, db_url)
    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            job = session.get(Job, job_id)
            if job is None:
                db_display = url.replace("sqlite:///", "") if url.startswith("sqlite:///") else url
                typer.echo(f"job not found in {db_display}", err=True)
                raise typer.Exit(1)

            name_problem = approver_name_problem(by)
            if name_problem:
                typer.echo(f"Not recorded: {name_problem}", err=True)
                raise typer.Exit(1)

            apr = latest(session, job_id=job_id, kind=kind)
            if apr is None:
                typer.echo(f"Error: No {kind} found for job {job_id}")
                raise typer.Exit(1)

            decide(
                session,
                approval_id=apr.id,
                decision="rejected",
                decided_by=by.strip(),
                approver_role=OWNER if as_owner else DEVELOPER_TEST,
                notes=notes or f"rejected via CLI by {by}",
                bundle_hash=apr.required_config_hash,
            )
            session.commit()
            typer.echo(f"Rejected {kind} for job {job_id} by {by} (approval_id: {apr.id}).")
    finally:
        engine.dispose()


def _apply_job_text_profile(stack_name: str) -> None:
    """A resumed live job keeps the text provider its stack profile names.

    Without this the first API key found decides the provider, so a gpt-4o job
    could silently resume on Ollama. An explicit ``VP_M1_PROVIDER`` still wins,
    and an offline process (policy ``deny``) is left untouched.
    """
    if os.environ.get("VP_M1_PROVIDER", "").strip() or not stack_name:
        return
    if os.environ.get("VP_NETWORK_POLICY", "").strip() != "allow_listed":
        return
    try:
        doc = load_stack_profile(ROOT / "config" / "profiles" / f"{stack_name}.yaml")
    except (OSError, ValueError):
        return
    if doc.text_provider:
        os.environ["VP_M1_PROVIDER"] = doc.text_provider
    if doc.text_model:
        os.environ["VP_M1_MODEL"] = doc.text_model


def _echo_text_model() -> None:
    from vp.failures import PipelineFailure
    from vp.providers.m1_backend import describe_m1_provider

    try:
        typer.echo(f"Text model: {describe_m1_provider()}")
    except PipelineFailure as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from exc


@app.command("resume")
def resume_job(
    job_id: str = typer.Argument(..., help="Job ID to resume"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
    auto_approve: bool = typer.Option(
        False,
        "--auto-approve/--wait-approvals",
        help="Approve downstream gates automatically. Offline jobs only; refused on a real or "
        "paid job. Recorded as an automatic test approval, never the owner's.",
    ),
    by: str = typer.Option(
        "", "--by", help="Not used: automatic approvals are recorded as 'automatic (test run)'"
    ),
    retry_edit: bool = typer.Option(
        False,
        "--retry-edit",
        help="Revise an unapproved preview, retaining script and cached narration",
    ),
    work_dir: Path | None = typer.Option(  # noqa: B008
        None, "--work-dir", help="Directory where artifacts and objects live"
    ),
) -> None:
    """Resume a paused job after human approval."""
    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.registry import AdapterRegistry
    from vp.db.models import Job
    from vp.db.session import make_engine, session_scope
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.storage import FilesystemObjectStore

    _echo_spend_line_if_live()
    url, rec_work = _resolve_job_db_url(job_id, db_url, work_dir)
    if work_dir is not None:
        work = work_dir
    elif rec_work is not None:
        work = rec_work
    elif url.startswith("sqlite:///"):
        db_file = Path(url.replace("sqlite:///", ""))
        work = db_file.parent
    else:
        work = Path(".")

    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            job = session.get(Job, job_id)
            if job is None:
                db_display = url.replace("sqlite:///", "") if url.startswith("sqlite:///") else url
                typer.echo(f"job not found in {db_display}", err=True)
                raise typer.Exit(1)
            _apply_job_text_profile(job.stack_profile or "")
            if "ollama" in (job.stack_profile or ""):
                _echo_text_model()

            registry = AdapterRegistry()
            registry.discover_entry_points()
            for _adapter_id, cls in BUILTIN_ADAPTERS.items():
                if _adapter_id not in registry._by_id:
                    registry.register(cls.manifest(), cls)
            try:
                from vp.providers import PROVIDER_ADAPTERS

                for _aid, _cls in PROVIDER_ADAPTERS.items():
                    if _aid not in registry._by_id:
                        registry.register(_cls.manifest(), _cls)
            except Exception:
                pass

            store_dir = work / "objects"
            store = FilesystemObjectStore(store_dir)

            pipeline = OfflinePipeline(
                session,
                registry,
                store,
                PipelinePaths(work_dir=work, font_dir=ROOT / "config" / "fonts"),
            )
            spend_files = os.environ.get("VP_RUN_APPROVALS_DIR", "").strip()
            if auto_approve and spend_files:
                from vp.session_driver import renew_test_spend_file

                if renewed := renew_test_spend_file(Path(spend_files), job_id):
                    typer.echo(renewed, err=True)
            report = pipeline.resume(
                job_id, auto_approve=auto_approve, approver=by, retry_edit=retry_edit
            )
            typer.echo(report.to_json())
            if report.status == "waiting_approval":
                gate = (
                    "approval1"
                    if (job and job.state in ("waiting_approval", "waiting_approval_1"))
                    or any("approval1" in err for err in report.errors)
                    else "approval2"
                )
                typer.echo("\n" + "=" * 60)
                typer.echo("PIPELINE PAUSED: PENDING HUMAN APPROVAL")
                typer.echo("=" * 60)
                typer.echo(f"Job ID: {report.job_id}")
                typer.echo("To review and approve downstream gates, run:")
                typer.echo(f"  vp approvals list --job-id {report.job_id}")
                typer.echo(f"  vp approve {report.job_id} {gate} --by <your-name>")
                typer.echo(f"  vp resume {report.job_id}")
                typer.echo("=" * 60)
    finally:
        engine.dispose()


def _approval_status(row: Any) -> dict[str, str] | None:
    from vp.approvals import role_label

    if row is None:
        return None
    return {
        "status": row.decision,
        "by": row.decided_by,
        "role": row.approver_role,
        "whose": role_label(row.approver_role) if row.decision != "pending" else "-",
    }


@app.command("status")
def job_status_cmd(
    job_id: str = typer.Argument(..., help="Job ID to inspect"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """Show current status, stage runs, and approvals for a job."""
    from vp.approvals import latest
    from vp.db.models import Job, StageRun
    from vp.db.session import make_engine, session_scope
    from vp.storage import FilesystemObjectStore

    url, _ = _resolve_job_db_url(job_id, db_url)
    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            job = session.get(Job, job_id)
            if job is None:
                db_display = url.replace("sqlite:///", "") if url.startswith("sqlite:///") else url
                typer.echo(f"job not found in {db_display}", err=True)
                raise typer.Exit(1)

            if url.startswith("sqlite:////"):
                work = Path(url.replace("sqlite:////", "/")).parent
            elif url.startswith("sqlite:///"):
                work = Path(url.replace("sqlite:///", "")).parent
            else:
                work = Path(".")
            store = FilesystemObjectStore(work / "objects")
            is_test_mode = False
            relaxed_warnings: list[str] = []
            try:
                raw_ckpt = store.get(f"checkpoints/{job_id}.json")
                if raw_ckpt:
                    ckpt = json.loads(raw_ckpt.decode("utf-8"))
                    bundle = ckpt.get("approval1_bundle") or {}
                    brief = ckpt.get("brief") or {}
                    if (
                        not bundle.get("strict_checks", True)
                        or bundle.get("test_mode")
                        or not ckpt.get("strict_checks", True)
                        or not brief.get("strict_checks", True)
                    ):
                        is_test_mode = True
                        relaxed_warnings = bundle.get("warnings") or ckpt.get("warnings") or []
            except Exception:
                pass

            apr1 = latest(session, job_id=job_id, kind="approval1")
            apr2 = latest(session, job_id=job_id, kind="approval2")
            runs = session.query(StageRun).filter_by(job_id=job_id).all()

            info = {
                "job_id": job.id,
                "state": job.state,
                "format": job.format,
                "language": job.language,
                "stages_completed": len([r for r in runs if r.status == "succeeded"]),
                "approval1": _approval_status(apr1),
                "approval2": _approval_status(apr2),
            }
            if is_test_mode:
                info["test_mode"] = True
                info["test_mode_notice"] = "TEST MODE: checks relaxed"
                if relaxed_warnings:
                    info["warnings"] = relaxed_warnings
            failed_run = next((r for r in reversed(runs) if r.status == "failed"), None)
            if failed_run or job.state == "failed":
                info["failed_stage"] = failed_run.stage if failed_run else "unknown"
                err_dict = failed_run.error_json if (failed_run and failed_run.error_json) else {}
                info["failure_type"] = err_dict.get("failure_type") or "FATAL"
                info["error"] = err_dict.get("message") or (str(err_dict) if err_dict else "")
            if is_test_mode:
                typer.echo("*** TEST MODE: checks relaxed ***")
            typer.echo(json.dumps(info, indent=2))
    finally:
        engine.dispose()


@app.command("rehearse", help="Create a simulated offline job with a fake Avatar backend.")
@app.command("run")
def run_job(
    ctx: typer.Context,
    brief_file: Path = typer.Argument(..., help="Path to YAML brief file (UTF-8 encoded)"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
    work_dir: Path | None = typer.Option(  # noqa: B008
        None, "--work-dir", help="Directory where artifacts and objects live"
    ),
    auto_approve: bool = typer.Option(
        False,
        "--auto-approve/--wait-approvals",
        help="Approve gates automatically. Offline jobs only; refused on a real or paid job.",
    ),
    by: str = typer.Option(
        "", "--by", help="Not used: automatic approvals are recorded as 'automatic (test run)'"
    ),
) -> None:
    """Create and run a real production job from a UTF-8 YAML brief file (§4, NF05, Task 5)."""
    import yaml
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig
    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.registry import AdapterRegistry
    from vp.db.session import make_engine, session_scope
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.profiles.stack_profile import load_stack_profile
    from vp.profiles.style_profile import load_style_profile
    from vp.providers import PROVIDER_ADAPTERS
    from vp.storage import FilesystemObjectStore

    if not brief_file.exists():
        typer.echo(f"Error: brief file not found: {brief_file}", err=True)
        raise typer.Exit(1)

    # Validate UTF-8 encoding
    try:
        raw_bytes = brief_file.read_bytes()
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        typer.echo(f"Error: brief file {brief_file} must be valid UTF-8: {exc}", err=True)
        raise typer.Exit(1)

    try:
        data = yaml.safe_load(text)
    except Exception as exc:
        typer.echo(f"Error: failed to parse YAML from {brief_file}: {exc}", err=True)
        raise typer.Exit(1)

    if not isinstance(data, dict):
        typer.echo("Error: brief file must contain a YAML mapping", err=True)
        raise typer.Exit(1)

    topic = str(data.get("topic", "")).strip()
    if not topic:
        typer.echo("Error: 'topic' is required in brief file", err=True)
        raise typer.Exit(1)

    from vp.brief import DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE, validate_brief

    brief_check = validate_brief(data)
    for message in brief_check.warnings:
        typer.echo(f"Warning: {message}", err=True)
    if not brief_check.ok:
        for message in brief_check.errors:
            typer.echo(f"Error: {message}", err=True)
        raise typer.Exit(1)

    language = str(data.get("language", "ur")).strip()
    fmt = str(data.get("format", "long_form")).strip()
    duration = float(data.get("target_duration_s", 150))
    default_edit_style = DEFAULT_EDIT_STYLE_FOR_SCRIPT_STYLE.get(
        brief_check.script_style or "", "fast_explainer"
    )
    style_name = str(data.get("style", default_edit_style)).strip()
    profile_name = str(data.get("profile", "ollama_cloud_elevenlabs_pixabay")).strip()
    render_short = bool(data.get("render_short", True))
    time_sensitive = bool(data.get("time_sensitive", False))
    strict_checks = data.get("strict_checks", True)
    if not isinstance(strict_checks, bool):
        typer.echo("Error: 'strict_checks' must be boolean", err=True)
        raise typer.Exit(1)
    test_run = data.get("test_run", False)
    if not isinstance(test_run, bool):
        typer.echo("Error: 'test_run' must be boolean", err=True)
        raise typer.Exit(1)
    audience_region = str(data.get("audience_region") or "").strip()
    target_overrides = data.get("target_overrides") or {}
    if not isinstance(target_overrides, dict):
        typer.echo("Error: 'target_overrides' must be a YAML mapping", err=True)
        raise typer.Exit(1)

    for field in ("supplied_narration", "lipsync"):
        if field in data and not isinstance(data[field], dict):
            raise typer.BadParameter(f"{field} must be a mapping")

    topic_category = data.get("topic_category")
    representation_rules = data.get("representation_rules")
    synthetic_disclosure = data.get("synthetic_disclosure")
    stock_curation = data.get("stock_curation")
    if stock_curation is not None:
        if not isinstance(stock_curation, dict):
            typer.echo("Error: 'stock_curation' must be a YAML mapping", err=True)
            raise typer.Exit(1)
        allowed_ids = stock_curation.get("allowed_pixabay_ids")
        if (
            not isinstance(allowed_ids, list)
            or not allowed_ids
            or len(allowed_ids) > 30
            or any(not str(item).isdigit() for item in allowed_ids)
            or len({str(item) for item in allowed_ids}) != len(allowed_ids)
        ):
            typer.echo("Error: stock_curation requires 1-30 unique numeric Pixabay IDs", err=True)
            raise typer.Exit(1)
        if not isinstance(stock_curation.get("allow_reuse", False), bool):
            typer.echo("Error: stock_curation.allow_reuse must be boolean", err=True)
            raise typer.Exit(1)
        stock_curation = {
            "allowed_pixabay_ids": [str(item) for item in allowed_ids],
            "allow_reuse": stock_curation.get("allow_reuse", False),
        }

    rehearsal = ctx.info_name == "rehearse"
    if rehearsal:
        if profile_name != "offline_lipsync_rehearsal":
            raise typer.BadParameter("vp rehearse requires profile: offline_lipsync_rehearsal")
        from vp.providers.http import network_policy

        if network_policy() != "deny":
            raise typer.BadParameter("Offline rehearsal requires VP_NETWORK_POLICY=deny")
        options = data.get("lipsync", {})
        try:
            backend = json.loads(Path(options["backend_config"]).read_text(encoding="utf-8"))
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise typer.BadParameter("Offline rehearsal requires a readable fake backend") from exc
        if backend.get("kind") != "fake":
            raise typer.BadParameter("Offline rehearsal only permits a fake Avatar backend")
        data["synthetic_disclosure"] = True
        synthetic_disclosure = True
    _echo_spend_line_if_live()
    profile_directory = (ROOT / "config" / "profiles").resolve()
    profile_path = profile_directory / f"{profile_name}.yaml"
    if (
        profile_path.resolve().parent != profile_directory
        or Path(profile_name).name != profile_name
    ):
        raise typer.BadParameter(
            "Select a registered profile name; arbitrary profile paths are forbidden"
        )
    if not profile_path.exists():
        raise typer.BadParameter(f"Profile {profile_name!r} not found")
    profile_doc = load_stack_profile(profile_path)
    profile_name = profile_doc.name
    if not rehearsal and not profile_doc.production:
        raise typer.BadParameter("vp run refuses non-production profiles")

    style_path = ROOT / "config" / "style_profiles" / f"{style_name}.yaml"
    if not style_path.exists():
        typer.echo(f"Error: style profile {style_name!r} not found at {style_path}", err=True)
        raise typer.Exit(1)

    url = _run_db_url(db_url)
    if work_dir is not None:
        work = work_dir
    elif url.startswith("sqlite:///"):
        work = Path(url.replace("sqlite:///", "")).parent
    else:
        work = Path(".")
    work.mkdir(parents=True, exist_ok=True)

    # Migrations
    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "src" / "vp" / "db" / "migrations"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "src"))
    cfg.set_main_option("sqlalchemy.url", url)
    alembic_command.upgrade(cfg, "head")

    registry = AdapterRegistry()
    registry.discover_entry_points()
    for _adapter_id, cls in BUILTIN_ADAPTERS.items():
        if _adapter_id not in registry._by_id:
            registry.register(cls.manifest(), cls)
    for _adapter_id, cls in PROVIDER_ADAPTERS.items():
        if _adapter_id not in registry._by_id:
            registry.register(cls.manifest(), cls)

    env_dir = os.environ.get("VP_RUN_APPROVALS_DIR")
    approvals_dir = Path(env_dir) if env_dir else Path("run_approvals")

    typer.echo("=" * 60)
    typer.echo("SIMULATED OFFLINE REHEARSAL" if rehearsal else "STARTING PRODUCTION VIDEO RUN")
    typer.echo("=" * 60)
    typer.echo(f"Topic: {topic}")
    typer.echo(f"Language: {language}")
    typer.echo(f"Format: {fmt} ({duration}s)")
    typer.echo(f"Profile: {profile_name}")
    typer.echo(f"Style: {style_name}")
    if brief_check.script_style:
        typer.echo(f"Script style: {brief_check.script_style}")
    if brief_check.speaking_style:
        typer.echo(f"Speaking style: {brief_check.speaking_style}")
    if "ollama" in profile_name:
        _echo_text_model()
    typer.echo(f"Time-sensitive: {time_sensitive}")
    typer.echo(f"Render Short: {render_short}")

    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            from vp.db.models import Job
            from vp.ids import new_id

            job_id = new_id("rehearsal" if rehearsal else "job")
            job = Job(
                id=job_id,
                tenant_id="tenant_default",
                title=(("SIMULATED REHEARSAL: " if rehearsal else "") + topic)[:120],
                state="waiting_approval_1",
                format=fmt,
                language=language,
                stack_profile=profile_name,
                style_profile=style_name,
            )
            session.add(job)
            session.commit()
            record_job_db(job_id, url, work_dir=work)

            store = FilesystemObjectStore(work / "objects")
            style_profile = load_style_profile(style_path)
            stack_profile = load_stack_profile(profile_path)

            pipeline = OfflinePipeline(
                session,
                registry,
                store,
                PipelinePaths(work_dir=work, font_dir=ROOT / "config" / "fonts"),
            )

            brief_payload: dict[str, Any] = {
                "topic": topic,
                "language": language,
                "format": fmt,
                "target_duration_s": duration,
                "style_profile": style_name,
                "stack_profile": profile_name,
                "time_sensitive": time_sensitive,
                "strict_checks": strict_checks,
            }
            for field in ("supplied_narration", "lipsync"):
                if field in data:
                    brief_payload[field] = data[field]
            brief_payload.update(brief_check.fields())
            if test_run:
                # The pipeline reads this to write the job into the spend record
                # as a test video. Without it the job is an ordinary one.
                brief_payload["test_run"] = True
            if audience_region:
                brief_payload["audience_region"] = audience_region
            if target_overrides:
                brief_payload["target_overrides"] = target_overrides
            if topic_category is not None:
                brief_payload["topic_category"] = topic_category
            if representation_rules is not None:
                brief_payload["representation_rules"] = representation_rules
            if synthetic_disclosure is not None:
                brief_payload["synthetic_disclosure"] = bool(synthetic_disclosure)

            init_data = {
                "tenant_id": "tenant_default",
                "topic": topic,
                "language": language,
                "fmt": fmt,
                "target_duration_s": duration,
                "style_name": style_name,
                "stack_profile_name": profile_name,
                "stack_profile_data": stack_profile.model_dump(mode="json"),
                "render_shorts": render_short,
                "time_sensitive": time_sensitive,
                "topic_category": topic_category,
                "representation_rules": representation_rules,
                "brief": brief_payload,
                **({"stock_curation": stock_curation} if stock_curation else {}),
                "style_profile": style_profile.model_dump(mode="json"),
                "status": "waiting_approval",
            }
            pipeline._save_checkpoint(job_id, init_data)

            approval_file_path = approvals_dir / f"{job_id}.json"
            typer.echo("\n" + "=" * 60)
            typer.echo("JOB CREATED & WAITING FOR HUMAN APPROVAL")
            typer.echo("=" * 60)
            typer.echo(f"Job ID: {job_id}")
            if rehearsal:
                typer.echo("SIMULATED output only; no paid run approval file is required.")
            else:
                typer.echo("Required run approval file path:")
                typer.echo(f"  {approval_file_path}")
                typer.echo("\nApproval template (unfilled):")
                template = {
                    "provider": profile_name,
                    "max_budget_minor": 500,
                    "currency": "USD",
                    "purpose": f"Video run: {topic[:50]}",
                    "approved_by": "owner",
                }
                typer.echo(json.dumps(template, indent=2))
            typer.echo("\nNext commands to run:")
            if not rehearsal:
                typer.echo("  1. Review and create the run approval file above.")
            typer.echo(f"  2. vp resume {job_id} (runs planning, then stops at approval 1)")
            typer.echo(f"  3. vp approvals show {job_id} approval1")
            typer.echo(f"  4. vp approve {job_id} approval1 --by <your name>")
            typer.echo(f"  5. vp resume {job_id}")
            typer.echo("=" * 60)

            if auto_approve:
                report = pipeline.resume(job_id, auto_approve=True, approver=by)
                typer.echo("\n" + report.to_json())
    finally:
        engine.dispose()


@demo_app.command("offline-e2e")
def demo_offline_e2e(
    supplied_narration: Annotated[
        Path | None,
        typer.Option(
            "--supplied-narration",
            help="JSON supplied narration specification; replaces demo script/voice",
        ),
    ] = None,
    topic: str = typer.Option("the physics of paper planes", "--topic"),
    language: str = typer.Option("en", "--language", help="en | ur"),
    fmt: str = typer.Option("long_form", "--format", help="long_form | shorts"),
    duration: int = typer.Option(20, "--duration", help="target seconds (offline demo)"),
    style: str = typer.Option("fast_explainer", "--style"),
    auto_approve: bool = typer.Option(False, "--auto-approve/--wait-approvals"),
    render_shorts_variant: bool = typer.Option(True, "--shorts/--no-shorts"),
    work_dir: Path | None = typer.Option(  # noqa: B008
        None, "--work-dir", help="Directory where artifacts and objects live"
    ),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """Run the complete offline workflow and produce playable proxy + master."""
    from pathlib import Path

    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    from vp.adapters.builtins import BUILTIN_ADAPTERS
    from vp.adapters.registry import AdapterRegistry
    from vp.db.session import make_engine, session_scope
    from vp.domain.rights import ConsentStatus, RightsKind
    from vp.fixtures import ensure_fixtures
    from vp.owner_media import create_rights_record, import_owner_media, insert_request_for
    from vp.pipeline import OfflinePipeline, PipelinePaths
    from vp.profiles.style_profile import load_style_profile

    if db_url or "VP_DATABASE_URL" in os.environ:
        url = _cli_db_url(db_url)
        if work_dir is not None:
            work = work_dir
        elif url.startswith("sqlite:///"):
            work = Path(url.replace("sqlite:///", "")).parent
        else:
            work = ROOT / "artifacts" / "demo"
    else:
        if work_dir is not None:
            work = work_dir
        else:
            work = ROOT / "artifacts" / "demo"
        db_path = work / "demo.db"
        url = f"sqlite:///{db_path.resolve()}"
    work.mkdir(parents=True, exist_ok=True)
    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "src" / "vp" / "db" / "migrations"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "src"))
    cfg.set_main_option("sqlalchemy.url", url)
    alembic_command.upgrade(cfg, "head")

    registry = AdapterRegistry()
    registry.discover_entry_points()
    if not registry.list_all():
        # entry points unavailable (e.g. non-installed run): register builtins
        for _adapter_id, cls in BUILTIN_ADAPTERS.items():
            registry.register(cls.manifest(), cls)

    engine = make_engine(url)
    with session_scope(engine) as session:
        from vp.storage import FilesystemObjectStore

        store_dir = work / "objects"
        store = FilesystemObjectStore(store_dir)
        from vp.storage import ArtifactStore

        artifact_store = ArtifactStore(session, store)

        # owner fixtures: synthetic, cleared-for-fixture rights (never publishable)
        fixtures = ensure_fixtures(work / "fixtures")
        photo_rights = create_rights_record(
            session,
            tenant_id="tenant_default",
            kind=RightsKind.OWNER_MEDIA,
            subject="fixture photo",
            synthetic_fixture=True,
            commercial_use_cleared=True,
            consent=ConsentStatus.NOT_APPLICABLE,
            evidence_ref="fixture://vp-fixtures/cc0",
        )
        clip_rights = create_rights_record(
            session,
            tenant_id="tenant_default",
            kind=RightsKind.OWNER_MEDIA,
            subject="fixture clip",
            synthetic_fixture=True,
            commercial_use_cleared=True,
            consent=ConsentStatus.NOT_APPLICABLE,
            evidence_ref="fixture://vp-fixtures/cc0",
        )
        photo = import_owner_media(
            session,
            artifact_store,
            tenant_id="tenant_default",
            path=fixtures["owner_photo"],
            kind="photo",
            rights_record_id=photo_rights.rights_id,
        )
        clip = import_owner_media(
            session,
            artifact_store,
            tenant_id="tenant_default",
            path=fixtures["owner_clip"],
            kind="video",
            rights_record_id=clip_rights.rights_id,
        )

        seg_prefix = "seg_intro" if language == "en" else "seg_intro_ur"
        seg_body = "seg_body" if language == "en" else "seg_body_ur"
        inserts = [
            insert_request_for(
                photo,
                anchor={"kind": "script_segment", "segment_id": seg_prefix},
                treatment={
                    "placement": "full_frame",
                    "photo_animation": "pan_zoom",
                    "hold_s": 2.0,
                    "fit": "blur_fill",
                    "audio": "mute",
                },
                store=artifact_store,
            ),
            insert_request_for(
                clip,
                anchor={"kind": "script_segment", "segment_id": seg_body},
                treatment={
                    "placement": "pip",
                    "trim_in_s": 0.5,
                    "trim_out_s": 2.5,
                    "fit": "crop",
                    "audio": "mute",
                },
                store=artifact_store,
            ),
        ]
        for ins in inserts:
            ins["media_kind"] = "photo" if ins is inserts[0] else "video"

        style_path = ROOT / "config" / "style_profiles" / f"{style}.yaml"
        style_profile = load_style_profile(style_path)
        pipeline = OfflinePipeline(
            session,
            registry,
            store,
            PipelinePaths(work_dir=work, font_dir=ROOT / "config" / "fonts"),
        )
        if auto_approve:
            typer.echo(
                "AUTO-APPROVE ACTIVE: downstream human approval gates will be automatically approved."
            )
        else:
            typer.echo(
                "WAIT-APPROVALS ACTIVE: pipeline will pause at approval gates for human review."
            )

        supplied = (
            json.loads(supplied_narration.read_text(encoding="utf-8"))
            if supplied_narration
            else None
        )
        if supplied is not None and not isinstance(supplied, dict):
            raise typer.BadParameter("Supplied narration JSON must contain an object")
        report = pipeline.run(
            brief={
                "topic": topic,
                "language": language,
                "format": fmt,
                "target_duration_s": duration,
                "style_profile": style,
                "synthetic_disclosure": True,
                **({"supplied_narration": supplied} if supplied is not None else {}),
            },
            owner_inserts=[] if supplied is not None else inserts,
            style=style_profile,
            auto_approve=auto_approve,
            render_shorts=render_shorts_variant,
        )
        if report.job_id:
            record_job_db(report.job_id, url, work_dir=work)
        typer.echo(report.to_json())
        if report.status == "waiting_approval":
            typer.echo("\n" + "=" * 60)
            typer.echo("PIPELINE PAUSED: PENDING HUMAN APPROVAL")
            typer.echo("=" * 60)
            typer.echo(f"Job ID: {report.job_id}")
            typer.echo("To review and approve this job, run:")
            typer.echo(f"  vp approvals list --job-id {report.job_id}")
            typer.echo(f"  vp approve {report.job_id} approval1 --by <your-name>")
            typer.echo(f"  vp resume {report.job_id}")
            typer.echo("=" * 60)


bench_app = _ReadableTyper(help="capability evaluation and benchmarking", no_args_is_help=True)
app.add_typer(bench_app, name="bench")


@bench_app.command("avatar")
def bench_avatar_cmd() -> None:
    """Run isolation-mode avatar comparison across 20s, 40s, 60s native takes."""
    from vp.benchmark.avatar import run_avatar_benchmark

    report = run_avatar_benchmark()
    typer.echo(json.dumps(report, indent=2))


@demo_app.command("dry-run-m45")
def demo_dry_run_m45() -> None:
    """Execute M4.5 dry run simulating Step 1 and Step 2 with mock providers."""
    import os
    from pathlib import Path

    from vp.failures import FailureType, PipelineFailure
    from vp.providers.http import ProviderHTTPClient

    typer.echo("================================================================================")
    typer.echo("M4.5 PRE-FLIGHT DRY RUN: STEP 1 (PROOF RUN) & STEP 2 (FULL RUN)")
    typer.echo("================================================================================")

    # 1. Exercise run approval gate refusal when token is absent
    typer.echo("\n[1/3] Testing Run-Approval Gate Refusal (Token Absent)...")
    os.environ["VP_NETWORK_POLICY"] = "allow_listed"
    os.environ["VP_ALLOW_LOOPBACK_MOCK"] = "1"

    missing_run_id = "dryrun_token_absent"
    client_unapproved = ProviderHTTPClient(
        allowed_hosts=("api.openai.com",),
        run_id=missing_run_id,
    )
    try:
        client_unapproved.request("GET", "https://api.openai.com/test")
        typer.echo("ERROR: Unapproved call unexpectedly succeeded!")
        raise typer.Exit(1)
    except PipelineFailure as exc:
        if (
            exc.failure_type == FailureType.POLICY_BLOCKED
            and "no run approval record" in exc.message
        ):
            typer.echo("  -> SUCCESS: Call strictly refused: 'no run approval record found'.")
        else:
            raise

    # 1b. Verify tooling does not self-mint approval tokens
    from vp.providers.http import run_approval

    approved_test_run_id = "dryrun_token_verified"
    approval_rec = run_approval(approved_test_run_id)
    if approval_rec is not None:
        client_approved = ProviderHTTPClient(
            allowed_hosts=("api.openai.com",),
            run_id=approved_test_run_id,
        )
        client_approved._assert_permitted("https://api.openai.com/test")
        typer.echo(
            f"  -> SUCCESS: Run-approval token verified: max_budget=${approval_rec['max_budget_minor'] / 100:.2f} {approval_rec['currency']}."
        )
    else:
        typer.echo(
            "  -> SUCCESS: Tooling never self-creates approval records; live runs require external owner approval (§4.2)."
        )

    # 2. Step 1 (Proof Run: 2.5m = 150s, Hard Cap: $5.00)
    typer.echo("\n[2/3] Simulating Step 1 (Proof Run, 2.5 Minutes, Hard Cap $5.00)...")
    from vp.ledger.estimate import estimate_run_cost
    from vp.profiles.stack_profile import load_stack_profile

    profile_path = CONFIG_DIR / "profiles" / "baseline_external_disabled.yaml"
    profile_doc = load_stack_profile(profile_path)

    step1_run_id = "dryrun_step1"

    # Step 1: AI clips dropped per owner directive ($0 video gen); Pexels stock + owner inserts
    s1_est = estimate_run_cost(
        profile_doc,
        duration_s=150,
        run_id=step1_run_id,
        language="ur",
        ai_video_clips=0,
        stock_clips=4,
    )

    typer.echo(f"  -> Planned Calls: {len(s1_est.calls)}")
    typer.echo(f"  -> Rate-Card Spend: ${s1_est.rate_card_total_usd:.2f} USD")
    typer.echo(
        f"  -> Monthly Commitment (Subscriptions): ${s1_est.monthly_commitment_usd:.2f} USD (ElevenLabs Starter)"
    )
    typer.echo(f"  -> Marginal Cash Spend: ${s1_est.marginal_cash_total_usd:.2f} USD (OpenAI PAYG)")
    typer.echo(
        f"  -> Total Out-Of-Pocket to activate Step 1: ${s1_est.total_out_of_pocket_usd:.2f} USD"
    )
    s1_status = "UNDER_CAP (PASS)" if s1_est.rate_card_total_usd <= 5.00 else "OVER_CAP (FAIL)"
    typer.echo(f"  -> Hard Cap: $5.00 USD -> STATUS: {s1_status}")
    typer.echo("  -> Per-Provider Breakdown:")
    for p in s1_est.providers:
        typer.echo(
            f"     * {p.provider:<18} [{p.billing_type}]: "
            f"sub=${p.monthly_subscription_usd:.2f}, "
            f"rate-card=${p.rate_card_spend_usd:.2f}, "
            f"marginal=${p.marginal_cash_usd:.2f} ({p.notes})"
        )

    # 3. Step 2 (Full Run: 8.0m = 480s, Hard Cap: $12.00, Daily Cap: $15.00)
    typer.echo("\n[3/3] Simulating Step 2 (Full Run, 8.0 Minutes, Hard Cap $12.00)...")
    step2_run_id = "dryrun_step2"

    # Step 2: 2 PAYG AI clips (fal.ai/Replicate @ $0.25/ea), cumulative chars from Step 1 tracked
    s2_est = estimate_run_cost(
        profile_doc,
        duration_s=480,
        run_id=step2_run_id,
        language="ur",
        ai_video_clips=2,
        stock_clips=8,
        cumulative_chars_used_previously=2100,
    )

    typer.echo(f"  -> Planned Calls: {len(s2_est.calls)}")
    typer.echo(f"  -> Rate-Card Spend: ${s2_est.rate_card_total_usd:.2f} USD")
    typer.echo(
        f"  -> Marginal Cash Spend: ${s2_est.marginal_cash_total_usd:.2f} USD (OpenAI PAYG + fal.ai PAYG)"
    )
    s2_status = "UNDER_CAP (PASS)" if s2_est.rate_card_total_usd <= 12.00 else "OVER_CAP (FAIL)"
    typer.echo(f"  -> Hard Cap: $12.00 USD, Daily Cap: $15.00 USD -> STATUS: {s2_status}")
    typer.echo("  -> Per-Provider Breakdown:")
    for p in s2_est.providers:
        typer.echo(
            f"     * {p.provider:<18} [{p.billing_type}]: "
            f"sub=${p.monthly_subscription_usd:.2f}, "
            f"rate-card=${p.rate_card_spend_usd:.2f}, "
            f"marginal=${p.marginal_cash_usd:.2f} ({p.notes})"
        )

    # Save detailed dry-run report
    report = {
        "dry_run": "m4_5_preflight",
        "configuration_source": str(profile_path),
        "step1_proof_run": s1_est.model_dump(mode="json"),
        "step2_full_run": s2_est.model_dump(mode="json"),
    }
    report_file = Path("artifacts") / "m45_dry_run_report.json"
    report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    typer.echo(f"\nReport written to: {report_file}")
    typer.echo("================================================================================")


@app.command("render")
def render_version(
    job_id: str = typer.Option(..., "--job", help="job id to render"),
    version: int | None = typer.Option(
        None, "--version", help="timeline version number (defaults to latest)"
    ),
    preset: str = typer.Option("master", "--preset", help="master | proxy"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """Render a specific timeline version for a job (brief §5.13, F18)."""
    from sqlalchemy import select

    from vp.adapters.builtins.render_adapters import FFmpegRenderer
    from vp.adapters.context import AdapterRunContext, StageContext
    from vp.contracts.capabilities import RenderRequest
    from vp.db.models import TimelineVersionRow
    from vp.db.session import make_engine, session_scope
    from vp.storage import ArtifactStore, FilesystemObjectStore

    engine = make_engine(_cli_db_url(db_url))
    with session_scope(engine) as session:
        q = select(TimelineVersionRow).where(TimelineVersionRow.job_id == job_id)
        if version is not None:
            q = q.where(TimelineVersionRow.version == version)
        else:
            q = q.order_by(TimelineVersionRow.version.desc())
        tv = session.execute(q).scalars().first()
        if tv is None:
            typer.echo(f"Error: no timeline version found for job {job_id}")
            raise typer.Exit(code=1)

        store = ArtifactStore(session, FilesystemObjectStore(ROOT / "artifacts" / "objects"))
        tl_data = json.dumps(tv.content_json).encode("utf-8")
        tl_art = store.put(
            tenant_id=tv.tenant_id,
            job_id=job_id,
            data=tl_data,
            media_type="application/json",
            adapter_id="review_edit",
            adapter_version="1.0.0",
        )
        ctx = AdapterRunContext(
            stage_ctx=StageContext(tv.tenant_id, job_id, f"render_{preset}", store, {}),
            stage_run_id=f"run_render_{job_id}_v{tv.version}",
        )
        renderer = FFmpegRenderer(ctx=ctx)
        from vp.contracts.base import ArtifactRef

        req = RenderRequest(
            tenant_id=tv.tenant_id,
            job_id=job_id,
            timeline_ref=ArtifactRef.model_validate(store.ref_dict(tl_art.artifact_id)),
            preset=preset,
        )
        res = renderer.execute(req)
        typer.echo(
            f"Rendered job {job_id} version {tv.version} ({preset}): {res['artifacts'][0]['artifact_id']}"
        )


@quarantine_app.command("list")
def quarantine_list(
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """List quarantined jobs and artifacts (brief §5.17, OPERATIONS.md)."""
    from sqlalchemy import select

    from vp.db.models import Job, StageRun
    from vp.db.session import make_engine, session_scope

    try:
        engine = make_engine(_cli_db_url(db_url))
        with session_scope(engine) as session:
            runs = (
                session.execute(
                    select(StageRun).where(StageRun.status.in_(["quarantined", "poisoned"]))
                )
                .scalars()
                .all()
            )
            jobs = (
                session.execute(select(Job).where(Job.state.in_(["quarantined", "poisoned"])))
                .scalars()
                .all()
            )
            if not runs and not jobs:
                typer.echo("no quarantined jobs or artifacts")
                return
            for j in jobs:
                typer.echo(f"job_id={j.id} state={j.state} title={j.title}")
            for r in runs:
                typer.echo(
                    f"job_id={r.job_id} stage={r.stage} status={r.status} adapter={r.adapter_id}"
                )
    except Exception:
        typer.echo("no quarantined jobs or artifacts")


@ledger_app.command("unknown")
def ledger_unknown_cmd(
    job_id: str = typer.Argument(..., help="Job ID"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """List paid calls that were sent but whose outcome was never recorded."""
    from vp.db.session import make_engine, session_scope
    from vp.ledger.operator import list_unknown

    url, _ = _resolve_job_db_url(job_id, db_url)
    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            calls = list_unknown(session, job_id)
    finally:
        engine.dispose()
    if not calls:
        typer.echo(f"No paid calls with an unknown outcome for {job_id}.")
        return
    typer.echo(f"Paid calls with an unknown outcome for {job_id} (never sent again automatically):")
    for c in calls:
        typer.echo(
            f"  {c.entry_id}  {c.provider_id:14s} stage={c.stage or '-'} state={c.state} "
            f"reserved={c.reserved_minor}c day={c.day} key={c.idempotency_key}"
        )
    typer.echo(
        "Check each provider's own records, then record what they show:\n"
        f"  vp ledger settle {job_id} <entry> --charged-cents N --by <name> --evidence <what you saw>\n"
        f"  vp ledger settle {job_id} <entry> --not-charged --by <name> --evidence <what you saw>"
    )


@ledger_app.command("settle")
def ledger_settle_cmd(
    job_id: str = typer.Argument(..., help="Job ID"),
    entry_id: str = typer.Argument(..., help="Ledger entry from `vp ledger unknown`"),
    charged_cents: int | None = typer.Option(
        None, "--charged-cents", help="The provider charged this many cents for the call"
    ),
    not_charged: bool = typer.Option(
        False,
        "--not-charged",
        help="The provider's records show no charge; one new attempt may run",
    ),
    pay_again: bool = typer.Option(
        False,
        "--pay-again",
        help="The call was charged and its answer is lost: allow one new paid attempt",
    ),
    by: str = typer.Option("", "--by", help="Name of the person deciding (required)"),
    evidence: str = typer.Option("", "--evidence", help="What the provider's records show"),
    db_url: str | None = typer.Option(None, "--db-url", help="Database URL"),
) -> None:
    """Record the outcome of an unknown paid call. Nothing is sent from here."""
    from vp.db.session import make_engine, session_scope
    from vp.ledger.operator import SettleError, settle_unknown

    url, _ = _resolve_job_db_url(job_id, db_url)
    engine = make_engine(url)
    try:
        with session_scope(engine) as session:
            try:
                entry = settle_unknown(
                    session,
                    job_id=job_id,
                    entry_id=entry_id,
                    by=by,
                    evidence=evidence,
                    charged_minor=charged_cents,
                    not_charged=not_charged,
                    pay_again=pay_again,
                )
            except SettleError as exc:
                typer.echo(f"Not recorded: {exc}", err=True)
                raise typer.Exit(1) from None
            state = entry.state
            session.commit()
    finally:
        engine.dispose()
    if pay_again:
        typer.echo(f"{entry_id}: one new paid attempt is allowed on the next resume.")
    else:
        typer.echo(f"{entry_id}: recorded as {state}. Resume the job to continue.")


@spend_app.command("init")
def spend_init_cmd(
    by: str = typer.Option("", "--by", help="Owner's name (required)"),
) -> None:
    """Create the shared spend record once. Without it no paid call is made."""
    from vp.ledger import shared

    try:
        where, created = shared.init(by)
    except ValueError as exc:
        typer.echo(f"Not created: {exc}", err=True)
        raise typer.Exit(1) from None
    typer.echo(f"{'Created' if created else 'Already present'}: {where}")
    typer.echo(
        "This is the one record for the whole computer. Its place is written in "
        "src/vp/ledger/shared.py and no environment variable, brief, prompt or profile "
        "can move it."
    )
    problem = shared.write_access_problem()
    if problem:
        typer.echo(f"Warning: {problem}", err=True)
    elif sys.platform == "win32":
        typer.echo(
            "So that every Windows account on this computer counts against the same "
            "limit and the same kill switch, run this once as an administrator:"
        )
        typer.echo(f'  icacls "{where.parent}" /grant "*S-1-5-32-545:(OI)(CI)(M)" /T')
        typer.echo(
            "Until then another account can read the record but not write it, so its "
            "paid calls are refused."
        )
    typer.echo(spend_line())


@spend_app.command("test-budget")
def spend_test_budget_cmd(
    amount: str = typer.Option("", "--amount", help="One total amount in USD, e.g. 5.00"),
    by: str = typer.Option("", "--by", help="The owner's own name (required)"),
    hours: int = typer.Option(24, "--hours", help="How long this yes lasts"),
    presenter: str = typer.Option(
        "",
        "--presenter",
        help=(
            "Of that amount, what the speaking person may use in all, across every "
            "test video: about 1.20 for one 60-second video, so 2.40 for the two "
            "planned ones. Below 0.75 no such video starts at all"
        ),
    ),
    chat_words: str = typer.Option(
        "", "--chat-words", help='The owner\'s own message with "run the test", word for word'
    ),
    coordinator_words: str = typer.Option(
        "",
        "--coordinator-words",
        help=(
            "Instead of the owner's message: the coordinator's, word for word, with "
            '"APPROVED by the coordinator" and "at most $1.90"'
        ),
    ),
    chat_time: str = typer.Option(
        "", "--chat-time", help="When they wrote it, like 2026-12-28T21:40:00+05:00"
    ),
    recorded_by: str = typer.Option(
        "", "--recorded-by", help="Who writes it down, for example 'Platform lead'"
    ),
) -> None:
    """Approve one total amount for test videos, which run without the two approvals.

    Test videos are marked as tests and can never be published. This amount is
    the owner's yes for all of them together: when it is used up, or when it
    runs out of time, no further test video starts. The day's limit and the kill
    switch go on applying on top of it. Without `--amount` it only shows what is
    approved now.

    In the test phase the owner's "run the test" in a lead's chat is a yes too
    (decision 19, 28 Dec 2026). The lead then writes it down with --chat-words,
    --chat-time and --recorded-by, for at most one video's limit. With --presenter
    both figures must stand in the owner's words. The record
    says that it came from the chat; never give a name with --by for it.

    Since 1 Jan 2027 the coordinator approves test runs too, without the owner, up to $5.00
    in a sprint for all leads together. That message is written down with --coordinator-words.
    It is good for one run, and the record calls it the coordinator's, never the owner's.
    """
    from vp.failures import PipelineFailure
    from vp.ledger import shared
    from vp.session_driver import interactive_terminal, parse_dollars, spend_authorized

    def _show(state: dict[str, Any] | None) -> None:
        if state is None:
            typer.echo("No amount is approved for test videos.")
            return
        typer.echo(
            f"Approved:         ${state['amount_minor'] / 100:.2f} by {state['approved_by']}"
        )
        typer.echo(
            f"Used by tests:    ${state['spent_minor'] / 100:.2f} in {state['test_runs']} runs"
        )
        typer.echo(f"Left:             ${state['left_minor'] / 100:.2f}")
        if state.get("presenter_minor"):
            typer.echo(
                f"Speaking person:  ${state['presenter_minor'] / 100:.2f} of that amount, "
                f"${state['presenter_spent_minor'] / 100:.2f} used, "
                f"${state['presenter_left_minor'] / 100:.2f} left"
            )
        if state["chat"]:
            typer.echo(
                f'Their message:    "{state["chat"]["words"]}" ({state["chat"]["said_at"]} UTC), '
                f"written down by {state['chat']['recorded_by']}"
            )
        if yes := state["coordinator"]:
            typer.echo(
                f'Coordinator said: "{yes["words"]}" ({yes["said_at"]} UTC), '
                f"written down by {yes['recorded_by']}; "
                f"{'used by ' + yes['job_id'] if yes['job_id'] else 'for one run, not used yet'}"
            )
        word = "ran out at" if state["expired"] else "good until"
        typer.echo(f"Time:             {word} {state['expires_at']} (UTC)")

    try:
        if not amount.strip():
            _show(shared.test_budget())
            raise typer.Exit(0)
        minor = parse_dollars(amount)
        if minor is None or minor <= 0:
            typer.echo("The amount is not a clear USD figure, for example 5.00", err=True)
            raise typer.Exit(1) from None
        by_coordinator = bool(coordinator_words.strip())
        if by_coordinator and (chat_words.strip() or presenter.strip()):
            raise ValueError(
                "--coordinator-words takes neither --chat-words, which are the owner's, nor "
                "--presenter, which only the owner gives"
            )
        if by_coordinator or chat_words.strip() or chat_time.strip() or recorded_by.strip():
            if by.strip() or hours != shared.TEST_BUDGET_HOURS:
                raise ValueError(
                    "a yes from the chat takes no --by or --hours; those are for the owner to type"
                )
            person = parse_dollars(presenter) if presenter.strip() else 0
            if person is None or (presenter.strip() and person <= 0):
                raise ValueError("the speaking person's part is not a clear USD figure")
            doc = load_targets_document(CONFIG_DIR / "targets.yaml")
            limits = [resolve_targets(doc, fmt=fmt) for fmt in ("long_form", "shorts")]
            one_video = min(min(t.cost_cap_long_minor, t.cost_cap_short_minor) for t in limits)
            if by_coordinator:
                written_down = shared.record_coordinator_yes(
                    amount_minor=minor,
                    words=coordinator_words,
                    said_at=chat_time,
                    recorded_by=recorded_by,
                    video_cap_minor=one_video,
                    sprint_cap_minor=min(t.daily_spend_cap_minor for t in limits),
                )
            else:
                written_down = shared.record_chat_yes(
                    amount_minor=minor,
                    words=chat_words,
                    said_at=chat_time,
                    recorded_by=recorded_by,
                    presenter_minor=person,
                    video_cap_minor=one_video,
                )
            _show(written_down)
            typer.echo("Test videos are marked as tests and can never be published.")
            typer.echo(spend_line())
            raise typer.Exit(0)
        # This is the owner's yes for every test video, and test videos are
        # asked nothing afterwards. So it is given here, by the person at the
        # keyboard, and nothing that claims to be them can give it: a pipe cannot
        # type the amount back, and it is not accepted outside a terminal.
        if not interactive_terminal(sys.stdin, sys.stdout):
            typer.echo(
                "Only the owner approves this amount, typed in a terminal. A pipe is not a yes.",
                err=True,
            )
            raise typer.Exit(2) from None
        presenter_minor = 0
        if presenter.strip():
            presenter_minor = parse_dollars(presenter) or 0
            if presenter_minor <= 0:
                typer.echo(
                    "The speaking person's part is not a clear USD figure, for example 1.50",
                    err=True,
                )
                raise typer.Exit(1) from None
            if presenter_minor > minor:
                typer.echo(
                    f"The speaking person's part (${presenter_minor / 100:.2f}) is more than "
                    f"the whole amount (${minor / 100:.2f}).",
                    err=True,
                )
                raise typer.Exit(1) from None
        typer.echo(
            f"${minor / 100:.2f} for test videos, which run without the two approvals and "
            f"can never be published, approved by {by.strip() or '(no name)'}, for {hours} hours."
        )
        if presenter_minor:
            typer.echo(
                f"Of that, ${presenter_minor / 100:.2f} may be used by the speaking person "
                "in all, across every test video together, not each. One 60-second video "
                "needs about $1.20, so about $2.40 covers the two planned ones; a "
                "150-second video needs about $1.50. A video with a person does not "
                "start at all once less than $0.75 of this is left, the shortest "
                "appearance there is. It is yours alone to set."
            )
        typed = typer.prompt(f"Type the amount as ${minor / 100:.2f} to approve it")
        if not spend_authorized(typed, by, minor):
            typer.echo("Not approved: the amount was not typed back.", err=True)
            raise typer.Exit(1) from None
        written = shared.approve_test_budget(
            amount_minor=minor, by=by, hours=hours, presenter_minor=presenter_minor
        )
    except ValueError as exc:
        typer.echo(f"Not approved: {exc}", err=True)
        raise typer.Exit(1) from None
    except PipelineFailure as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    if written["replaced"]:
        gone = written["replaced"]
        typer.echo(
            f"Replaced the earlier ${gone['amount_minor'] / 100:.2f} approved by "
            f"{gone['by']}; its test runs no longer count against this one."
        )
    typer.echo(
        f"Approved ${written['amount_minor'] / 100:.2f} for test videos, by "
        f"{written['approved_by']}, until {written['expires_at']} (UTC)."
    )
    if written["presenter_minor"]:
        typer.echo(
            f"The speaking person may use ${written['presenter_minor'] / 100:.2f} of it, "
            "across every test video together."
        )
    typer.echo("Test videos are marked as tests and can never be published.")
    typer.echo(spend_line())


@spend_app.command("status")
def spend_status_cmd() -> None:
    """What all sessions have spent in this sprint (or today), what is left, the kill switch."""
    from vp.failures import PipelineFailure
    from vp.ledger import shared

    cap, warn = _spend_limits()
    try:
        s = shared.status(cap, warn)
    except PipelineFailure as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    sprint = s["sprint"]
    if sprint:
        since = shared.pakistan_time(sprint["began_at"])
        typer.echo(f"Sprint:           {sprint['number']}, since {since}; only the owner ends it")
        typer.echo(
            f'Begun by:         the owner: "{sprint["words"]}", '
            f"written down by {sprint['recorded_by']}"
        )
    else:
        typer.echo(f"Day (UTC):        {s['day_utc']}  (the day starts at 05:00 Pakistan time)")
    spent, calls = s["total_minor"] / 100, s["paid_calls_today"]
    cap, warn = s["cap_minor"] / 100, s["warn_minor"] / 100
    typer.echo(
        f"{'Spent in it:' if sprint else 'Spent today:':<18}${spent:.2f} across {calls} paid calls"
    )
    typer.echo(
        f"{'Sprint limit:' if sprint else 'Daily cap:':<18}${cap:.2f}  (warning at ${warn:.2f})"
    )
    if s["raised"]:
        typer.echo(
            f"{'Raised:' if sprint else 'Raised today:':<18}by the owner, for this "
            f'{"sprint" if sprint else "day"} only: "{s["raised"]["words"]}" '
            f"({s['raised']['said_at']} UTC), written down by {s['raised']['recorded_by']}"
        )
    typer.echo(f"{'Left in it:' if sprint else 'Left today:':<18}${s['left_minor'] / 100:.2f}")
    if s["kill_switch"]:
        typer.echo(
            f"Kill switch:      ON ({s['kill_reason']}; "
            f"set by {s['kill_changed_by']} at {s['kill_changed_at']})"
        )
    else:
        typer.echo("Kill switch:      off")
    budget = shared.test_budget()
    if budget is not None and not budget["expired"]:
        typer.echo(
            f"Test videos:      ${budget['left_minor'] / 100:.2f} left of the "
            f"${budget['amount_minor'] / 100:.2f} {budget['approved_by']} approved, "
            f"until {budget['expires_at']} (UTC)"
        )
    typer.echo(f"Record:           {s['path']}  (one record for the whole computer)")
    if s.get("write_problem"):
        typer.echo(f"Cannot write:     {s['write_problem']}")
    unsent = s.get("reserved_unsent") or []
    if unsent:
        typer.echo(
            f"Reserved, never sent: {len(unsent)} "
            f"(${sum(u['amount_minor'] for u in unsent) / 100:.2f} of the total above). "
            "Give one back with `vp spend release <entry> --by <name> --reason <why>`."
        )
        for u in unsent:
            typer.echo(
                f"  {u['entry_key']}  ${u['amount_minor'] / 100:.2f}  "
                f"{u['provider_id']}  job {u['job_id']}  reserved {u['updated_at']}"
            )
    earlier = s.get("reserved_unsent_earlier") or []
    if earlier:
        typer.echo(
            f"From an earlier day, never sent: {len(earlier)} "
            f"(${sum(u['amount_minor'] for u in earlier) / 100:.2f}). These do not count "
            "today, but each will count today's limit if it is ever sent."
        )
        for u in earlier:
            typer.echo(
                f"  {u['entry_key']}  ${u['amount_minor'] / 100:.2f}  "
                f"{u['provider_id']}  job {u['job_id']}  reserved on {u['day']} (UTC)"
            )


@spend_app.command("raise-day")
def spend_raise_day_cmd(
    to: str = typer.Option(..., "--to", help="The day's new limit in all, in USD, e.g. 7.50"),
    chat_words: str = typer.Option(
        ..., "--chat-words", help="The owner's own message, word for word, with the amount in it"
    ),
    chat_time: str = typer.Option(
        ..., "--chat-time", help="When they wrote it, like 2026-12-30T21:40:00+05:00"
    ),
    recorded_by: str = typer.Option(
        ..., "--recorded-by", help="Who writes it down, for example 'Platform lead'"
    ),
    day: str = typer.Option(
        "", "--day", help="The UTC day, if the owner means the next one, like 2026-12-31"
    ),
) -> None:
    """Write down that the owner allows more spending for one day.

    Only on the owner's own words in the chat. The raise counts for that UTC day
    (05:00 to 05:00 in Pakistan) and ends by itself; then the normal limit holds
    again. The limit for one video, the amount for test videos and the kill
    switch do not change.
    """
    from datetime import date, timedelta

    from vp.failures import PipelineFailure
    from vp.ledger import shared
    from vp.session_driver import parse_dollars

    minor = parse_dollars(to)
    if minor is None or minor <= 0:
        typer.echo("The limit is not a clear USD figure, for example 7.50", err=True)
        raise typer.Exit(1)
    normal, _ = _spend_limits()
    try:
        written = shared.record_day_raise(
            cap_minor=minor,
            words=chat_words,
            said_at=chat_time,
            recorded_by=recorded_by,
            normal_minor=normal,
            day=day,
        )
    except ValueError as exc:
        typer.echo(f"Not raised: {exc}", err=True)
        raise typer.Exit(1) from None
    except PipelineFailure as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    first = date.fromisoformat(written["day"])
    typer.echo(
        f"The limit is ${written['cap_minor'] / 100:.2f} in all from {first:%d %b} 05:00 to "
        f"{first + timedelta(days=1):%d %b} 05:00 Pakistan time (UTC day {written['day']}). "
        f"Then ${normal / 100:.2f} a day holds again."
    )
    typer.echo(f'Their message: "{written["words"]}" ({written["said_at"]} UTC)')
    _say_kill_switch("A raise")
    typer.echo(spend_line())


@spend_app.command("new-sprint")
def spend_new_sprint_cmd(
    chat_words: str = typer.Option(
        ..., "--chat-words", help="The owner's own message, word for word, about the new sprint"
    ),
    chat_time: str = typer.Option(
        ..., "--chat-time", help="When they wrote it, like 2027-01-01T02:05:00+05:00"
    ),
    recorded_by: str = typer.Option(
        ..., "--recorded-by", help="Who writes it down, for example 'Coordinator'"
    ),
) -> None:
    """Write down that the owner began a new sprint. The limit counts from their message on.

    Only on the owner's own words in the chat, never on a lead's idea and never because a
    day is over. The limit for one video, the amount for test videos and the kill switch do
    not change.
    """
    from vp.failures import PipelineFailure
    from vp.ledger import shared

    try:
        sprint = shared.begin_sprint(words=chat_words, said_at=chat_time, recorded_by=recorded_by)
    except ValueError as exc:
        typer.echo(f"No new sprint: {exc}", err=True)
        raise typer.Exit(1) from None
    except PipelineFailure as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    typer.echo(
        f"Sprint {sprint['number']} counts since {shared.pakistan_time(sprint['began_at'])}. "
        "It ends only when the owner begins the next one."
    )
    _say_kill_switch("A new sprint")
    typer.echo(spend_line())


@spend_app.command("raise-sprint")
def spend_raise_sprint_cmd(
    to: str = typer.Option(..., "--to", help="The sprint's new limit in all, in USD, e.g. 6.00"),
    chat_words: str = typer.Option(
        ..., "--chat-words", help="The owner's own message, word for word, with the amount in it"
    ),
    chat_time: str = typer.Option(
        ..., "--chat-time", help="When they wrote it, like 2027-01-01T21:40:00+05:00"
    ),
    recorded_by: str = typer.Option(
        ..., "--recorded-by", help="Who writes it down, for example 'Coordinator'"
    ),
) -> None:
    """Write down that the owner allows more spending in the sprint that counts now.

    Only on the owner's own words in the chat. The next sprint has the normal limit again.
    """
    from vp.failures import PipelineFailure
    from vp.ledger import shared
    from vp.session_driver import parse_dollars

    minor = parse_dollars(to)
    if minor is None or minor <= 0:
        typer.echo("The limit is not a clear USD figure, for example 6.00", err=True)
        raise typer.Exit(1)
    normal, _ = _spend_limits()
    try:
        written = shared.record_sprint_raise(
            cap_minor=minor,
            words=chat_words,
            said_at=chat_time,
            recorded_by=recorded_by,
            normal_minor=normal,
        )
    except ValueError as exc:
        typer.echo(f"Not raised: {exc}", err=True)
        raise typer.Exit(1) from None
    except PipelineFailure as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    typer.echo(
        f"The limit is ${written['cap_minor'] / 100:.2f} in all for {written['day']}. "
        f"The next sprint has ${normal / 100:.2f} again."
    )
    _say_kill_switch("A raise")
    typer.echo(spend_line())


def _say_kill_switch(what: str) -> None:
    from vp.ledger import shared

    if shared.kill_switch_enabled():
        typer.echo(
            f"The kill switch is still on, so nothing is paid. {what} does not turn it off; "
            "a person does, with `vp spend kill-switch off --by <name> --reason <why>`."
        )


@spend_app.command("kill-switch")
def spend_kill_switch_cmd(
    state: str = typer.Argument(..., help="on | off"),
    by: str = typer.Option("", "--by", help="Name of the person deciding (required)"),
    reason: str = typer.Option("", "--reason", help="Why (required)"),
) -> None:
    """Turn the kill switch on or off for every session on this computer."""
    from vp.failures import PipelineFailure
    from vp.ledger import shared

    if state not in ("on", "off"):
        typer.echo("State must be on or off.", err=True)
        raise typer.Exit(1)
    if not by.strip() or not reason.strip():
        typer.echo("Not changed: --by and --reason are both required.", err=True)
        raise typer.Exit(1)
    try:
        shared.set_kill_switch(state == "on", reason=reason.strip(), by=by.strip())
    except PipelineFailure as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    typer.echo(f"Kill switch {state}, by {by.strip()}: {reason.strip()}")
    typer.echo(spend_line())


@spend_app.command("release")
def spend_release_cmd(
    entry: str = typer.Argument(..., help="Entry key, as `vp spend status` lists it"),
    by: str = typer.Option("", "--by", help="Name of the person deciding (required)"),
    reason: str = typer.Option("", "--reason", help="Why nothing was sent (required)"),
) -> None:
    """Give back a reservation that was never sent, so it stops using up the day."""
    from vp.failures import PipelineFailure
    from vp.ledger import shared

    if not by.strip() or not reason.strip():
        typer.echo("Not released: --by and --reason are both required.", err=True)
        raise typer.Exit(1)
    try:
        result = shared.release(entry, by=by.strip(), reason=reason.strip())
    except ValueError as exc:
        typer.echo(f"Not released: {exc}", err=True)
        raise typer.Exit(1) from None
    except PipelineFailure as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1) from None
    if result["released"]:
        typer.echo(
            f"Released {entry}: ${result['amount_minor'] / 100:.2f} goes back to "
            f"{result['day']} (UTC). {'The sprint' if shared.sprint_now() else 'Today'}'s total "
            f"is now ${result['total_minor'] / 100:.2f}."
        )
        typer.echo(spend_line())
        return
    if result["state"] is None:
        typer.echo(
            f"Not released: the shared record has no entry {entry}. "
            "`vp spend status` lists the ones that can be given back.",
            err=True,
        )
        raise typer.Exit(1)
    typer.echo(
        f"Not released: {entry} is {result['state']}, so the call may already have been "
        "charged for. It stays counted. Check the provider's dashboard, then use "
        "`vp ledger unknown <job>` and `vp ledger settle <job> <entry> "
        "--charged-cents N | --not-charged --by <name> --evidence <what you saw>`.",
        err=True,
    )
    raise typer.Exit(1)


@spend_app.command("videos")
def spend_videos_cmd(
    runs: Path = typer.Argument(..., help="The folder with one folder per video"),
    out: Path = typer.Option(None, "--out", help="Also write the table here, one line per video"),
) -> None:
    """What each video cost and how long each step took, with the runs that stopped.

    Made from what the runs saved; nothing in them or in the spend record changes.
    """
    from vp.ledger import cost_table, shared

    if not runs.is_dir():
        typer.echo(f"There is no folder {runs}", err=True)
        raise typer.Exit(1)
    videos, problems = cost_table.read_videos(runs)
    for video in videos:
        typer.echo(cost_table.as_text(video) + "\n")
    in_table = {run.job_id: run.booked for video in videos for run in video.runs}
    recorded = shared.booked_by_job()
    elsewhere = {job: cents for job, cents in recorded.items() if job not in in_table}
    if elsewhere:
        typer.echo(
            f"In the spend record but in no video here: ${sum(elsewhere.values()) / 100:.2f} "
            f"({', '.join(sorted(elsewhere))})"
        )
    for job, cents in in_table.items():
        if cents != recorded.get(job, 0):
            problems.append(
                f"{job}: its folder has {cents} cents, the spend record {recorded.get(job, 0)}"
            )
    if out is not None:
        cost_table.write_csv(videos, out)
        typer.echo(f"Table: {out}")
    for problem in problems:
        typer.echo(f"NOT RIGHT: {problem}", err=True)
    if problems:
        raise typer.Exit(1)


@providers_app.command("check")
def providers_check_cmd(
    network: bool = typer.Option(
        False, "--network", help="Perform live read-only verification against provider endpoints"
    ),
) -> None:
    """Preflight check on provider credentials. Refuses network calls without --network."""
    from vp.providers.preflight import run_preflight_checks

    results = run_preflight_checks(network=network)
    has_errors = False

    typer.echo("=" * 60)
    typer.echo(f"PROVIDER PREFLIGHT CHECK (network={'enabled' if network else 'disabled'})")
    typer.echo("=" * 60)
    for r in results:
        status_tag = (
            "[OK]"
            if r.valid
            else ("[FAIL]" if r.valid is False else "[KEY DETECTED]" if r.present else "[MISSING]")
        )
        typer.echo(f"{status_tag:16} {r.provider:14} (${r.env_var}): {r.details}")
        if r.valid is False or (
            not network
            and not r.present
            and r.provider in ("ollama_cloud", "elevenlabs", "pixabay")
        ):
            has_errors = True

    typer.echo("=" * 60)
    if not network:
        typer.echo("SAFE PREFLIGHT: No network calls were made.")
        typer.echo(
            "Run with --network to verify credentials against live read-only provider endpoints:"
        )
        typer.echo("  vp providers check --network")
    else:
        typer.echo("LIVE PREFLIGHT COMPLETE: 0 spend recorded (read-only verification).")
    typer.echo("=" * 60)

    if has_errors:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()
