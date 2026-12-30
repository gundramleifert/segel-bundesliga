"""The columns a list is sorted by carry the ICU reading collation (``und-x-icu``), so a
plain ``ORDER BY`` reads the same on every server — glibc's default ignores spaces,
musl's is byte order (#47). Until now only ``ListFilter`` asked for it, in its ORDER BY;
about twenty other orderings still sorted by the server's collation (PR #95).

Revision ID: 0010_reading_collation
Revises: 0009_confidentiality_undertaking
Create Date: 2026-12-23
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0010_reading_collation"
down_revision: str | None = "0009_confidentiality_undertaking"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: (table, column, length) — `app.models.base.reading` on the model.
COLUMNS = [
    ("club", "name", 200),
    ("club", "short_name", 32),
    ("club", "city", 120),
    ("person", "first_name", 80),
    ("person", "last_name", 80),
    ("team", "name", 120),
    ("series", "name", 160),
    ("series", "short_name", 48),
    ("venue", "name", 160),
    ("venue", "city", 120),
    ("event", "title", 200),
    ("post", "title", 200),
    ("app_user", "email", 254),
    ("app_user", "display_name", 120),
]


def _set(collation: str) -> None:
    # ALTER … TYPE rebuilds the column's indexes (app_user.email's unique one) under the
    # new collation; the values do not change.
    for table, column, length in COLUMNS:
        op.execute(
            f'ALTER TABLE "{table}" ALTER COLUMN "{column}" '
            f'TYPE varchar({length}) COLLATE "{collation}"'
        )


def upgrade() -> None:
    _set("und-x-icu")


def downgrade() -> None:
    _set("default")
