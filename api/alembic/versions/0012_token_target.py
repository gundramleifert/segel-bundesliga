"""An access token narrowed to one object of its area — "applies to" (Story S-11,
decided 2026-12-30).

Revision ID: 0012_token_target
Revises: 0011_personal_token
Create Date: 2026-12-30
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_token_target"
down_revision: str | None = "0011_personal_token"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("personal_token", sa.Column("target_kind", sa.String(length=16), nullable=True))
    op.add_column("personal_token", sa.Column("target_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("personal_token", "target_id")
    op.drop_column("personal_token", "target_kind")
