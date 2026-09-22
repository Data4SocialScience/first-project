"""cache_entries.result_json for exact multi-artifact cache round-trips

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-21

Revision 0001 builds the current model metadata (see its docstring), so on a
fresh database this column already exists; on databases migrated before the
column was introduced it does not. The guard keeps both paths correct.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = inspect(op.get_bind())
    cols = {c["name"] for c in insp.get_columns("cache_entries")}
    if "result_json" not in cols:
        op.add_column("cache_entries", sa.Column("result_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    insp = inspect(op.get_bind())
    cols = {c["name"] for c in insp.get_columns("cache_entries")}
    if "result_json" in cols:
        op.drop_column("cache_entries", "result_json")
