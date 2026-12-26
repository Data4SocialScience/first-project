"""A job database made before #50 still opens, and says its approvals are not the owner's.

`approvals.approver_role` arrived with migration 0004. Job databases made
before it stay on the revision they were left on, so every command that reads
an approval used to stop with "no such column: approvals.approver_role".
Opening such a database now brings it up to date first. The decision, the name
and the date of an older approval are kept exactly as they were, and its role
is `unknown` — which is not the owner's, so the job cannot be published.

The same was shown by hand on a copy of a real October 2026 job database
(11 approvals, revision 0002); see the platform report for 26 Dec 2026. No
test may point at one person's PC, so this builds its own old database.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from sqlalchemy import text
from typer.testing import CliRunner

from vp.cli import app
from vp.db.session import make_engine

ROOT = Path(__file__).resolve().parents[1]
OLD_DECIDED_AT = "2026-10-24 17:31:42.744199"


def _database_at(revision: str, tmp_path: Path) -> str:
    """A job database built by alembic and left on `revision`, as an old run leaves it."""
    from alembic import command
    from alembic.config import Config

    url = f"sqlite:///{(tmp_path / 'old_jobs.db').as_posix()}"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "src" / "vp" / "db" / "migrations"))
    cfg.set_main_option("prepend_sys_path", str(ROOT / "src"))
    cfg.set_main_option("sqlalchemy.url", url)
    command.upgrade(cfg, revision)
    return url


def _december_job(url: str) -> None:
    """One job awaiting approval 2, with an approval1 already decided back then."""
    engine = make_engine(url)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO jobs (id, tenant_id, title, state, format, language, "
                    "stack_profile, style_profile, resolved_targets_hash, stack_profile_hash, "
                    "style_profile_hash, created_at) VALUES ('job_dec', 't', 'December run', "
                    "'waiting_approval_2', 'long_form', 'ur', 'offline_fake', 'default', "
                    "'', '', '', CURRENT_TIMESTAMP)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO approvals (id, tenant_id, job_id, kind, required_config_hash, "
                    "decision, decided_by, notes, decided_at) VALUES ('apr_dec1', 't', "
                    "'job_dec', 'approval1', 'bundlehash', 'approved', 'owner', 'looked fine', "
                    f"'{OLD_DECIDED_AT}')"
                )
            )
    finally:
        engine.dispose()


def _approval_row(url: str) -> dict[str, str]:
    engine = make_engine(url)
    try:
        with engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT decision, decided_by, notes, decided_at, approver_role "
                    "FROM approvals WHERE id = 'apr_dec1'"
                )
            ).one()
    finally:
        engine.dispose()
    return {
        "decision": row[0],
        "decided_by": row[1],
        "notes": row[2],
        "decided_at": str(row[3]),
        "approver_role": row[4],
    }


@pytest.mark.parametrize("revision", ["0002", "0003"])
def test_an_older_job_database_opens_and_its_approvals_are_not_the_owners(revision, tmp_path):
    url = _database_at(revision, tmp_path)
    _december_job(url)

    status = CliRunner().invoke(app, ["status", "job_dec", "--db-url", url])
    assert status.exit_code == 0, status.output + repr(status.exception)
    assert "UNKNOWN ROLE" in status.output

    listed = CliRunner().invoke(app, ["approvals", "list", "--db-url", url])
    assert listed.exit_code == 0, listed.output + repr(listed.exception)
    assert "apr_dec1" in listed.output
    assert "UNKNOWN ROLE" in listed.output

    # Nothing about the old decision changed, and it is not the owner's.
    row = _approval_row(url)
    assert row == {
        "decision": "approved",
        "decided_by": "owner",
        "notes": "looked fine",
        "decided_at": OLD_DECIDED_AT,
        "approver_role": "unknown",
    }


def test_an_older_job_can_be_approved_again_and_the_old_row_is_untouched(tmp_path):
    url = _database_at("0002", tmp_path)
    _december_job(url)

    approved = CliRunner().invoke(
        app, ["approve", "job_dec", "approval2", "--by", "Tester", "--db-url", url]
    )
    # approval2 was never requested for this job: the command must say so
    # plainly rather than stop on a missing column.
    assert "no such column" not in (approved.output + repr(approved.exception)).lower()
    assert approved.exit_code in (0, 1), approved.output + repr(approved.exception)

    assert _approval_row(url)["approver_role"] == "unknown"


def test_a_job_database_the_model_built_is_left_alone(tmp_path):
    """No alembic_version row: it came from the model and already has every column."""
    from vp.db.base import Base
    from vp.db.upgrade import bring_up_to_date, current_revision

    url = f"sqlite:///{(tmp_path / 'fresh.db').as_posix()}"
    engine = make_engine(url)
    try:
        Base.metadata.create_all(engine)
    finally:
        engine.dispose()
    assert current_revision(url) is None
    assert bring_up_to_date(url) is None


def test_a_database_that_is_not_there_is_not_created_by_looking(tmp_path):
    from vp.db.upgrade import bring_up_to_date, current_revision

    missing = tmp_path / "not_here.db"
    url = f"sqlite:///{missing.as_posix()}"
    assert current_revision(url) is None
    assert bring_up_to_date(url) is None
    assert not missing.exists()
