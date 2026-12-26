"""Bring an existing job database up to date when it is opened.

Job databases are created with every migration applied (`vp run`, `vp db
upgrade`), but a database made by an earlier version stays at the revision it
was left on. Opening it then fails on the first column the model has and the
file has not, for example `approvals.approver_role` on a December 2026 job
("no such column"). Reading or approving an old job must not need the operator
to know about migrations, so an open brings the file up to date first.

Only a database that alembic itself made (it has an `alembic_version` row) is
touched, and only when it is behind. A database built straight from the model
metadata has no version row and already has every column, so it is left alone.
Nothing in a row is read, written or re-interpreted here: the migrations only
add columns, and an approval decided before the role was recorded keeps its
decision, its name and its date, with the role `unknown` — which is not the
owner's.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import inspect, text

_SQLITE_PREFIX = "sqlite:///"
ROOT = Path(__file__).resolve().parents[3]


class DatabaseUpgradeError(RuntimeError):
    """An old job database needs one update and it could not be applied."""


def _alembic_config(url: str) -> object:
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "src" / "vp" / "db" / "migrations"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "src"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


def head_revision() -> str:
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(_alembic_config("sqlite://"))  # type: ignore[arg-type]
    return str(script.get_current_head())


def current_revision(url: str) -> str | None:
    """The revision this database is on, or None when alembic never made it."""
    from vp.db.session import make_engine

    if url.startswith(_SQLITE_PREFIX):
        # Never bring an empty file into being just to look at it.
        path = Path(url[len(_SQLITE_PREFIX) :].split("?", 1)[0])
        if not path.is_file():
            return None
    engine = make_engine(url)
    try:
        if "alembic_version" not in set(inspect(engine).get_table_names()):
            return None
        with engine.connect() as conn:
            row = conn.execute(text("SELECT version_num FROM alembic_version")).fetchone()
    except Exception:
        # An unreadable or half-written file is not this function's problem;
        # the command that opens it reports its own error.
        return None
    finally:
        engine.dispose()
    return str(row[0]) if row and row[0] else None


def bring_up_to_date(url: str) -> str | None:
    """Apply missing migrations to an existing job database.

    Returns the revision it came from when it moved, else None. Raises
    DatabaseUpgradeError when the file is behind and cannot be written.
    """
    was = current_revision(url)
    if was is None or was == head_revision():
        return None
    from alembic import command

    try:
        command.upgrade(_alembic_config(url), "head")  # type: ignore[arg-type]
    except Exception as exc:
        raise DatabaseUpgradeError(
            f"this job database was made by an earlier version (revision {was}) and needs "
            f"one update before it can be opened, which failed: {exc}. "
            "If the file is read only, work on a copy; otherwise run "
            f"`vp db upgrade --db-url {url}`."
        ) from exc
    return was
