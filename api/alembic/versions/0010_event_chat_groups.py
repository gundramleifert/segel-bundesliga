"""An event's chat group links and a person's phone number (Stories VA-16, S-10, #72).

Revision ID: 0010_event_chat_groups
Revises: 0009_confidentiality_undertaking
Create Date: 2026-12-22
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_event_chat_groups"
down_revision: str | None = "0009_confidentiality_undertaking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("event", sa.Column("chat_groups", sa.JSON(), nullable=True))
    op.add_column("person", sa.Column("phone", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("person", "phone")
    op.drop_column("event", "chat_groups")
