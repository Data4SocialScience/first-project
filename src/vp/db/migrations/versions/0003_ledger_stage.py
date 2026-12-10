"""ledger_entries.stage names the text stage that reserved the call

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-11

A failed stage still has its rows. The column is empty on older entries.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = inspect(op.get_bind())
    cols = {c["name"] for c in insp.get_columns("ledger_entries")}
    if "stage" not in cols:
        op.add_column(
            "ledger_entries",
            sa.Column("stage", sa.String(32), nullable=False, server_default=""),
        )


def downgrade() -> None:
    insp = inspect(op.get_bind())
    cols = {c["name"] for c in insp.get_columns("ledger_entries")}
    if "stage" in cols:
        op.drop_column("ledger_entries", "stage")
