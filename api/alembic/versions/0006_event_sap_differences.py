"""Where SAP's net points are not ours, kept on the event (Story WL-5, J-10.9).

Revision ID: 0006_event_sap_differences
Revises: 0005_feedback
Create Date: 2026-12-03
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_event_sap_differences"
down_revision: str | None = "0005_feedback"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("event", sa.Column("sap_differences", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("event", "sap_differences")
