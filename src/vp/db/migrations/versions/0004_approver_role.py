"""approvals.approver_role says whose approval it is

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-24

owner | developer_test | automatic_test. Rows decided before this column are
`unknown`: they are not the owner's, and such a job cannot be published until
the owner approves again.
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy import inspect

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    insp = inspect(op.get_bind())
    cols = {c["name"] for c in insp.get_columns("approvals")}
    if "approver_role" not in cols:
        op.add_column(
            "approvals",
            sa.Column("approver_role", sa.String(24), nullable=False, server_default="unknown"),
        )


def downgrade() -> None:
    insp = inspect(op.get_bind())
    cols = {c["name"] for c in insp.get_columns("approvals")}
    if "approver_role" in cols:
        op.drop_column("approvals", "approver_role")
