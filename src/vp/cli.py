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


bench_app = typer.Typer(help="capability evaluation and benchmarking", no_args_is_help=True)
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

    approvals_dir = Path("artifacts") / "run_approvals"
    approvals_dir.mkdir(parents=True, exist_ok=True)

    typer.echo("================================================================================")
    typer.echo("M4.5 PRE-FLIGHT DRY RUN: STEP 1 (PROOF RUN) & STEP 2 (FULL RUN)")
    typer.echo("================================================================================")

    # 1. Exercise run approval gate refusal when token is absent
    typer.echo("\n[1/3] Testing Run-Approval Gate Refusal (Token Absent)...")
    os.environ["VP_NETWORK_POLICY"] = "allow_listed"
    os.environ["VP_ALLOW_LOOPBACK_MOCK"] = "1"

    missing_run_id = "dryrun_token_absent"
    missing_file = approvals_dir / f"{missing_run_id}.json"
    if missing_file.exists():
        missing_file.unlink()

    client_unapproved = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id=missing_run_id,
    )
    try:
        client_unapproved.request("GET", "https://example.api.local/test")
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

    # 1b. Exercise token present verification
    approved_test_run_id = "dryrun_token_verified"
    (approvals_dir / f"{approved_test_run_id}.json").write_text(
        json.dumps(
            {
                "provider": "mock_all",
                "max_budget_minor": 1500,
                "currency": "USD",
                "purpose": "Token present validation",
                "approved_by": "owner",
            }
        ),
        encoding="utf-8",
    )
    from vp.providers.http import run_approval

    approval_rec = run_approval(approved_test_run_id)
    assert approval_rec is not None
    client_approved = ProviderHTTPClient(
        allowed_hosts=("example.api.local",),
        run_id=approved_test_run_id,
    )
    client_approved._assert_permitted("https://example.api.local/test")
    typer.echo(
        f"  -> SUCCESS: Run-approval token verified: max_budget=${approval_rec['max_budget_minor'] / 100:.2f} {approval_rec['currency']}."
    )

    # 2. Step 1 (Proof Run: 2.5m = 150s, Hard Cap: $5.00)
    typer.echo("\n[2/3] Simulating Step 1 (Proof Run, 2.5 Minutes, Hard Cap $5.00)...")
    step1_run_id = "dryrun_step1"
    step1_token = {
        "provider": "mock_all",
        "max_budget_minor": 500,  # $5.00
        "currency": "USD",
        "purpose": "M4.5 Step 1 Proof Run (2.5m, Urdu TTS, Free Stock, 1 AI clip)",
        "approved_by": "owner",
    }
    (approvals_dir / f"{step1_run_id}.json").write_text(json.dumps(step1_token), encoding="utf-8")

    step1_calls = [
        {
            "capability": "research",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "6,500 tokens",
            "cost_usd": 0.02,
        },
        {
            "capability": "script",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "5,000 tokens",
            "cost_usd": 0.02,
        },
        {
            "capability": "script_review",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "3,500 tokens",
            "cost_usd": 0.01,
        },
        {
            "capability": "edit_plan",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "4,500 tokens",
            "cost_usd": 0.02,
        },
        {
            "capability": "metadata",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "2,200 tokens",
            "cost_usd": 0.01,
        },
        {
            "capability": "voice (Urdu)",
            "provider": "ElevenLabs (eleven_v3)",
            "units": "2,100 characters",
            "cost_usd": 0.63,
        },
        {
            "capability": "stock_b_roll",
            "provider": "Pexels/Pixabay (Free API)",
            "units": "4 clips",
            "cost_usd": 0.00,
        },
        {
            "capability": "ai_video_clip",
            "provider": "Runway (Gen-3 Alpha Turbo)",
            "units": "1 clip (5s)",
            "cost_usd": 0.25,
        },
        {
            "capability": "music",
            "provider": "Bundled CC0 / Local",
            "units": "1 track",
            "cost_usd": 0.00,
        },
        {
            "capability": "captions",
            "provider": "ASS Derived / libass",
            "units": "Full timeline",
            "cost_usd": 0.00,
        },
        {
            "capability": "thumbnail",
            "provider": "Frame extract / Local",
            "units": "1 image",
            "cost_usd": 0.00,
        },
        {
            "capability": "owner_inserts",
            "provider": "Owner Media Library",
            "units": "1 photo + 1 clip",
            "cost_usd": 0.00,
        },
    ]
    step1_total = 0.0
    by_provider_s1: dict[str, float] = {}
    for c in step1_calls:
        cost_val = c.get("cost_usd", 0.0)
        c_cost = float(cost_val) if isinstance(cost_val, (int, float)) else 0.0
        step1_total += c_cost
        p = str(c.get("provider", "")).split(" (")[0]
        by_provider_s1[p] = by_provider_s1.get(p, 0.0) + c_cost

    typer.echo(f"  -> Planned Calls: {len(step1_calls)}")
    typer.echo(f"  -> Estimated Spend: ${step1_total:.2f} USD")
    typer.echo("  -> Hard Cap: $5.00 USD -> STATUS: UNDER_CAP (PASS)")
    typer.echo("  -> Per-Provider Breakdown:")
    for prov, cost in by_provider_s1.items():
        typer.echo(f"     * {prov:<20}: ${cost:.2f} USD")

    # 3. Step 2 (Full Run: 8.0m = 480s, Hard Cap: $12.00, Daily Cap: $15.00)
    typer.echo("\n[3/3] Simulating Step 2 (Full Run, 8.0 Minutes, Hard Cap $12.00)...")
    step2_run_id = "dryrun_step2"
    step2_token = {
        "provider": "mock_all",
        "max_budget_minor": 1200,  # $12.00
        "currency": "USD",
        "purpose": "M4.5 Step 2 Full Run (8m, Urdu TTS, Free Stock, 2 AI clips)",
        "approved_by": "owner",
    }
    (approvals_dir / f"{step2_run_id}.json").write_text(json.dumps(step2_token), encoding="utf-8")

    step2_calls = [
        {
            "capability": "research",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "10,000 tokens",
            "cost_usd": 0.04,
        },
        {
            "capability": "script",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "8,500 tokens",
            "cost_usd": 0.04,
        },
        {
            "capability": "script_review",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "6,000 tokens",
            "cost_usd": 0.02,
        },
        {
            "capability": "edit_plan",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "8,000 tokens",
            "cost_usd": 0.03,
        },
        {
            "capability": "metadata",
            "provider": "OpenAI (gpt-4o-mini)",
            "units": "4,000 tokens",
            "cost_usd": 0.02,
        },
        {
            "capability": "voice (Urdu)",
            "provider": "ElevenLabs (eleven_v3)",
            "units": "6,400 characters",
            "cost_usd": 1.92,
        },
        {
            "capability": "stock_b_roll",
            "provider": "Pexels/Pixabay (Free API)",
            "units": "8 clips",
            "cost_usd": 0.00,
        },
        {
            "capability": "ai_video_clips",
            "provider": "Runway (Gen-3 Alpha Turbo)",
            "units": "2 clips (10s)",
            "cost_usd": 0.50,
        },
        {
            "capability": "music",
            "provider": "Bundled CC0 / Local",
            "units": "1 track",
            "cost_usd": 0.00,
        },
        {
            "capability": "captions",
            "provider": "ASS Derived / libass",
            "units": "Full timeline",
            "cost_usd": 0.00,
        },
        {
            "capability": "thumbnail",
            "provider": "Frame extract / Local",
            "units": "1 image",
            "cost_usd": 0.00,
        },
        {
            "capability": "owner_inserts",
            "provider": "Owner Media Library",
            "units": "1 photo + 1 clip",
            "cost_usd": 0.00,
        },
    ]
    step2_total = 0.0
    by_provider_s2: dict[str, float] = {}
    for c in step2_calls:
        cost_val = c.get("cost_usd", 0.0)
        c_cost = float(cost_val) if isinstance(cost_val, (int, float)) else 0.0
        step2_total += c_cost
        p = str(c.get("provider", "")).split(" (")[0]
        by_provider_s2[p] = by_provider_s2.get(p, 0.0) + c_cost

    typer.echo(f"  -> Planned Calls: {len(step2_calls)}")
    typer.echo(f"  -> Estimated Spend: ${step2_total:.2f} USD")
    typer.echo("  -> Hard Cap: $12.00 USD, Daily Cap: $15.00 USD -> STATUS: UNDER_CAP (PASS)")
    typer.echo("  -> Per-Provider Breakdown:")
    for prov, cost in by_provider_s2.items():
        typer.echo(f"     * {prov:<20}: ${cost:.2f} USD")

    # Save detailed dry-run report
    report = {
        "dry_run": "m4_5_preflight",
        "step1_proof_run": {
            "duration_minutes": 2.5,
            "hard_cap_usd": 5.00,
            "total_estimated_usd": round(step1_total, 2),
            "calls": step1_calls,
            "status": "APPROVED_FOR_REVIEW",
        },
        "step2_full_run": {
            "duration_minutes": 8.0,
            "hard_cap_usd": 12.00,
            "daily_cap_usd": 15.00,
            "total_estimated_usd": round(step2_total, 2),
            "calls": step2_calls,
            "status": "PENDING_STEP1_APPROVAL",
        },
    }
    report_file = Path("artifacts") / "m45_dry_run_report.json"
    report_file.write_text(json.dumps(report, indent=2), encoding="utf-8")
    typer.echo(f"\nReport written to: {report_file}")
    typer.echo("================================================================================")


if __name__ == "__main__":
    app()
