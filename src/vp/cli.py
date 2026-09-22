"""vp — command-line interface (brief §5.17).

Real commands only: everything listed here works against the local
configuration and database. Offline by default; no command makes a paid call.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer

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
    """List the versioned capability contracts (brief §5.4)."""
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


if __name__ == "__main__":
    app()
