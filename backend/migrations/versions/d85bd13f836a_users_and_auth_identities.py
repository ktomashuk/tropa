"""users and auth identities

Revision ID: d85bd13f836a
Revises: 176836c5af18
Create Date: 2026-12-08 18:17:11.049034

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d85bd13f836a"
down_revision: str | Sequence[str] | None = "176836c5af18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Uuid(), server_default=sa.func.gen_random_uuid(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
    )
    op.create_table(
        "auth_identities",
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("provider_user_id", sa.Text(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "provider IN ('telegram', 'dev')", name=op.f("ck_auth_identities_provider")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_auth_identities_user_id_users")
        ),
        sa.PrimaryKeyConstraint("provider", "provider_user_id", name=op.f("pk_auth_identities")),
    )


def downgrade() -> None:
    op.drop_table("auth_identities")
    op.drop_table("users")
