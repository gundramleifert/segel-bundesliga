# alembic env.py migrates the database the settings name, whatever sqlalchemy.url the Config is given

**Symptom** — a test that ran `command.upgrade(config, "0007…")` on its own empty database,
then inserted a row there, failed with `relation "league" does not exist`: the migration had
run, but somewhere else.

**Cause** — `alembic/env.py` sets `sqlalchemy.url` from `app.config.settings.database_url`
itself, overwriting whatever the caller put on the `Config`. Misled by: "`config.set_main_option("sqlalchemy.url", url)`
picks the database" — `tests/conftest.py` does it too, and only works because there the two
are the same database.

**Rule** — to migrate another database from a test, point the settings at it
(`monkeypatch.setattr(settings, "database_url", url)`), not only the `Config`.

**Evidence** — `alembic/env.py` line 13; `api/tests/stories/test_site.py::test_the_migration_writes_the_association_s_row_only_where_it_runs`.

**Seen** — 2026-12-13
