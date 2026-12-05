"""initial empty: baseline revision, no tables yet

Revision ID: 176836c5af18
Revises:
Create Date: 2026-12-04 21:54:15.939115

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "176836c5af18"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
