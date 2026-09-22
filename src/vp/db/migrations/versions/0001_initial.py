"""initial schema

Revision ID: 0001
Revises:
Create Date: 2026-09-21
"""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import op

# Allow running the migration standalone; the schema's source of truth is
# vp.db.models (brief §5.10: versioned migrations). The initial revision
# creates the full metadata; later revisions are hand-written and tested.
sys.path.insert(0, str(Path(__file__).resolve().parents[4]))

from vp.db import models  # noqa: F401
from vp.db.base import Base

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    Base.metadata.create_all(op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(op.get_bind())
