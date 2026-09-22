"""vp — command-line interface (brief §5.17).

Real commands only: everything listed here works against the local
configuration and database. Offline by default; no command makes a paid call.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import typer

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stderr.reconfigure(encoding="utf-8")  # type: ignore[union-attr]

from vp.adapters.registry import AdapterRegistry
from vp.contracts.base import Capability
from vp.db.session import database_url
from vp.profiles.stack_profile import load_stack_profile
from vp.profiles.style_profile import load_style_profile
from vp.profiles.targets import load_targets_document, resolve_targets, targets_hash

app = typer.Typer(help="video_pipeline control CLI (offline by default)", no_args_is_help=True)
db_app = typer.Typer(help="database migrations", no_args_is_help=True)
app.add_typer(db_app, name="db")

ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"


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
    """List the versioned capability contracts (brief Â§5.4)."""
    for cap in Capability:
        typer.echo(cap.value)


@db_app.command("upgrade")
def db_upgrade() -> None:
    """Apply all pending migrations to VP_DATABASE_URL (default offline sqlite)."""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", database_url())
    command.upgrade(cfg, "head")
    typer.echo(f"upgraded: {database_url()}")


@db_app.command("downgrade")
def db_downgrade(rev: str = typer.Argument("-1")) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", database_url())
    command.downgrade(cfg, rev)
    typer.echo(f"downgraded to {rev}: {database_url()}")


@app.command("engine-info")
def engine_info() -> None:
    """Show non-secret runtime facts (store URL shape, python version)."""
    url = database_url()
    typer.echo(json.dumps({"database": url.split("://")[0], "python": "3.12"}, indent=2))


demo_app = typer.Typer(
    help="offline demonstrations (no network, no paid calls)", no_args_is_help=True
)
app.add_typer(demo_app, name="demo")

review_app = typer.Typer(help="review UI (local only)", no_args_is_help=True)
app.add_typer(review_app, name="review")

ix_app = typer.Typer(help="timeline interchange (OTIO, best-effort)", no_args_is_help=True)
app.add_typer(ix_app, name="interchange")


@review_app.command("serve")
def review_serve(
    job_id: str = typer.Option(..., "--job-id"), port: int = typer.Option(8760, "--port")
) -> None:
    """Serve the local review UI for one job's latest timeline version."""
    import uvicorn

    from vp.db.session import make_engine, session_scope
    from vp.review import create_app

    engine = make_engine()
    with session_scope(engine) as session:
        app_ui = create_app(session)
        uvicorn.run(app_ui, host="127.0.0.1", port=port, log_level="warning")


@ix_app.command("export")
def ix_export(
    job_id: str = typer.Option(..., "--job-id"),
    out: str = typer.Option("artifacts/interchange", "--out"),
) -> None:
    """Export the latest timeline version to OTIO + unsupported_features.json."""
    from pathlib import Path

    from sqlalchemy import select

    from vp.db.models import TimelineVersionRow
    from vp.db.session import make_engine, session_scope
    from vp.domain.timeline import Timeline
    from vp.media.interchange import export_timeline

    engine = make_engine()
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
    job_id: str = typer.Option(..., "--job-id"), otio_file: str = typer.Option(..., "--otio")
) -> None:
    """Merge supported OTIO edits into a new immutable timeline version."""
    from pathlib import Path

    from sqlalchemy import select

    from vp.db.models import TimelineVersionRow
    from vp.db.session import make_engine, session_scope
    from vp.domain.timeline import Timeline
    from vp.media.interchange import import_timeline

    engine = make_engine()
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
def ops_summary_cmd() -> None:
    """Basic operational summary (jobs, stage counts, spend)."""
    from vp.db.session import make_engine, session_scope
    from vp.observability import ops_summary

    engine = make_engine()
    with session_scope(engine) as session:
        typer.echo(json.dumps(ops_summary(session), indent=2))


@demo_app.command("offline-e2e")
def demo_offline_e2e(
    topic: str = typer.Option("the physics of paper planes", "--topic"),
    language: str = typer.Option("en", "--language", help="en | ur"),
    fmt: str = typer.Option("long_form", "--format", help="long_form | shorts"),
    duration: int = typer.Option(20, "--duration", help="target seconds (offline demo)"),
    style: str = typer.Option("fast_explainer", "--style"),
    auto_approve: bool = typer.Option(True, "--auto-approve/--wait-approvals"),
    render_shorts_variant: bool = typer.Option(True, "--shorts/--no-shorts"),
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

    work = Path("artifacts") / "demo"
    work.mkdir(parents=True, exist_ok=True)
    db_path = work / "demo.db"
    url = f"sqlite:///{db_path}"
    cfg = AlembicConfig(str(ROOT / "alembic.ini"))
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
            commercial_use_cleared=False,
            consent=ConsentStatus.NOT_APPLICABLE,
        )
        clip_rights = create_rights_record(
            session,
            tenant_id="tenant_default",
            kind=RightsKind.OWNER_MEDIA,
            subject="fixture clip",
            synthetic_fixture=True,
            commercial_use_cleared=False,
            consent=ConsentStatus.NOT_APPLICABLE,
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
        report = pipeline.run(
            brief={
                "topic": topic,
                "language": language,
                "format": fmt,
                "target_duration_s": duration,
                "style_profile": style,
            },
            owner_inserts=inserts,
            style=style_profile,
            auto_approve=auto_approve,
            render_shorts=render_shorts_variant,
        )
        typer.echo(report.to_json())


if __name__ == "__main__":
    app()
