"""Migration upgrade/downgrade tests (brief §7) — run with no external services."""

from __future__ import annotations

from pathlib import Path

import sqlalchemy as sa

ROOT = Path(__file__).resolve().parents[1]


def _run(url: str, *cmd: tuple[str, str]) -> None:
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", url)
    for name, rev in cmd:
        getattr(command, name)(cfg, rev)


def test_upgrade_creates_schema_downgrade_drops(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'mig.db'}"
    _run(url, ("upgrade", "head"))

    engine = sa.create_engine(url)
    inspector = sa.inspect(engine)
    tables = set(inspector.get_table_names())
    expected = {
        "jobs",
        "stage_runs",
        "artifacts",
        "lineage_edges",
        "ledger_entries",
        "kill_switch",
        "approvals",
        "timeline_versions",
        "owner_media_items",
        "rights_records",
        "cache_entries",
        "quota_observations",
        "deletion_requests",
        "adapter_registrations",
        "alembic_version",
    }
    assert expected <= tables, f"missing tables: {expected - tables}"

    # Downgrade to base then re-upgrade: migrations are reversible.
    _run(url, ("downgrade", "base"))
    inspector = sa.inspect(engine)
    assert "jobs" not in set(inspector.get_table_names())
    _run(url, ("upgrade", "head"))
    engine.dispose()


def test_upgrade_is_idempotent_at_head(tmp_path: Path) -> None:
    url = f"sqlite:///{tmp_path / 'mig2.db'}"
    _run(url, ("upgrade", "head"), ("upgrade", "head"))  # no-op at head
