from datetime import UTC, datetime

from sqlalchemy import DateTime, MetaData, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Fixed names, so a migration can name the constraint it alters or drops — and two
# unique constraints on one table must not share a name (see app/models/common.py).
NAMENSKONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Common base for all models."""

    metadata = MetaData(naming_convention=NAMENSKONVENTION)


def utcnow() -> datetime:
    return datetime.now(UTC)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


#: The ICU root collation: case and accents second to the letters, a space before any
#: letter — the same on every server that has ICU (Postgres' images, Debian and Alpine,
#: all do). The server's own default differs by machine: glibc's ignores spaces, musl's on
#: the Alpine image is byte order and puts ``Über`` after ``zander`` (#47). A column a list
#: is sorted by carries it, so a plain ``ORDER BY`` reads right everywhere
#: (`tests/architecture/test_rules.py::test_a_text_column_sorts_as_a_reader_reads`).
READING = "und-x-icu"


def reading(length: int) -> String:
    """A string column sorted as a reader reads — names, titles, addresses."""
    return String(length, collation=READING)
