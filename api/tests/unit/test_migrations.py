"""The migrations build exactly the schema the models describe.

The test database is made by `alembic upgrade head` (tests/conftest.py), never by
`create_all` — so a model changed without a migration would still pass every other test
against a schema that production never gets. This compares the two, as `alembic check`
does.
"""

import hashlib
from pathlib import Path

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import String, text

from app.db import engine
from app.models import Base


async def test_the_migrations_match_the_models(seeded):
    def differences(connection):
        context = MigrationContext.configure(
            connection, opts={"compare_type": True, "compare_server_default": False}
        )
        return compare_metadata(context, Base.metadata)

    async with engine.connect() as connection:
        found = await connection.run_sync(differences)

    assert not found, (
        "The models and the migrations differ — add a migration "
        f"(docs/deploy-server.md § Migrations): {found}"
    )


async def test_the_database_collates_what_the_models_collate(seeded):
    """Alembic's comparison does not see a column's collation: a model given
    ``reading(…)`` without a migration would pass the test above and sort by the server's
    collation in production. So the collations are compared here, column by column."""
    wanted = {
        (table.name, column.name): column.type.collation
        for table in Base.metadata.tables.values()
        for column in table.columns
        if isinstance(column.type, String)
    }
    async with engine.connect() as connection:
        rows = (
            await connection.execute(
                text(
                    "SELECT table_name, column_name, collation_name FROM information_schema.columns"
                    " WHERE table_schema = current_schema() AND collation_name IS NOT NULL"
                )
            )
        ).all()
    found = {(row.table_name, row.column_name): row.collation_name for row in rows}
    differ = {
        f"{table}.{column}: model {collation!r}, database {found.get((table, column))!r}"
        for (table, column), collation in wanted.items()
        if collation != found.get((table, column))
    }
    assert not differ, "Collations differ — add a migration: " + "; ".join(sorted(differ))


#: The migration deutsche-segelliga.de was installed with (2026-11-19). It is the baseline:
#: never edited or regenerated again — every model change is a new migration on top of it.
BASELINE = "7133017ca682_initial_schema.py"
BASELINE_SHA256 = "68860ba53389cedc0d67a34ebda7a60186fe06b33bdbf1b13609a0223c569cb9"


def test_the_baseline_migration_is_never_changed():
    path = Path(__file__).parents[2] / "alembic" / "versions" / BASELINE
    assert hashlib.sha256(path.read_bytes()).hexdigest() == BASELINE_SHA256, (
        f"{BASELINE} ran in production and is frozen — add a migration on top instead "
        "(docs/deploy-server.md § Migrations)"
    )
