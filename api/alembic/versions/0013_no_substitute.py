"""Two crew roles, helm and crew: every stored reserve (`substitute`) becomes crew (Story
V-1, decided 2026-12-31).

The role is a plain string column (`String(16)`), not a Postgres enum, so no type changes:
the rows do. Not reversible — which rows were reserves is not kept, and nothing reads it.

Revision ID: 0013_no_substitute
Revises: 0012_token_target
Create Date: 2026-12-31
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013_no_substitute"
down_revision: str | None = "0012_token_target"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Every column holding a `CrewRole` — a squad place and a lineup place. Read by the story
#: test, which runs these on rows written as they stood before.
MAP = (
    "UPDATE team_membership SET role = 'crew' WHERE role = 'substitute'",
    "UPDATE event_crew SET role = 'crew' WHERE role = 'substitute'",
)


def upgrade() -> None:
    for statement in MAP:
        op.execute(statement)


def downgrade() -> None:
    """Nothing to undo: `substitute` is a value the code no longer knows."""
