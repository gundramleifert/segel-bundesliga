"""The on-the-water part is gone (Stories WL-1, WL-3, L-1…L-4): SAP Sailing runs races and
tracks boats. Drops the tracking tables (``fix``, ``tracker``, ``mark``, ``course``) and the
race's race-control columns (``signal``, ``preparatory``, ``start_sequence``,
``course_id``); a race keeps its status, ``started_at`` and ``finished_at``.

Only the removed routes ever wrote the four tables — no seed, import or migration did — but
those routes were served on production, so whether a race officer used them cannot be
told from the code. The upgrade therefore refuses, naming the counts, while any of the four
tables holds a row: staging runs it on a copy of production first, and a row found there
is for the owner to decide on, not to be dropped unseen (production data is final). The
race-control columns held only what a screen displayed while a race ran.

Revision ID: 0018_no_tracking
Revises: 0017_invited_role
Create Date: 2027-01-02
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_no_tracking"
down_revision: str | None = "0017_invited_role"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("fix", "tracker", "mark", "course")


def upgrade() -> None:
    bind = op.get_bind()
    held = {
        table: bind.execute(sa.text(f"SELECT count(*) FROM {table}")).scalar_one()
        for table in TABLES
    }
    if any(held.values()):
        raise RuntimeError(f"tracking tables hold rows, not dropped: {held}")
    op.drop_constraint(op.f("fk_race_course_id_course"), "race", type_="foreignkey")
    op.drop_column("race", "course_id")
    op.drop_column("race", "start_sequence")
    op.drop_column("race", "preparatory")
    op.drop_column("race", "signal")
    op.drop_table("fix")
    op.drop_table("tracker")
    op.drop_table("mark")
    op.drop_table("course")


def downgrade() -> None:
    timestamps = (
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
    )
    op.create_table(
        "course",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("laps", sa.Integer(), nullable=False),
        sa.Column("finish_upwind", sa.Boolean(), nullable=False),
        sa.Column("finish_pin_side", sa.String(length=8), nullable=False),
        sa.Column("tws_kn", sa.Float(), nullable=True),
        sa.Column("wind_from_deg", sa.Float(), nullable=True),
        *(column.copy() for column in timestamps),
        sa.ForeignKeyConstraint(["event_id"], ["event.id"], name=op.f("fk_course_event_id_event")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_course")),
    )
    op.create_index(op.f("ix_course_event_id"), "course", ["event_id"], unique=False)
    op.create_table(
        "mark",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("course_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("set_at", sa.DateTime(timezone=True), nullable=False),
        *(column.copy() for column in timestamps),
        sa.ForeignKeyConstraint(["course_id"], ["course.id"], name=op.f("fk_mark_course_id_course")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mark")),
        sa.UniqueConstraint("course_id", "role", name=op.f("uq_mark_course_id")),
    )
    op.create_index(op.f("ix_mark_course_id"), "mark", ["course_id"], unique=False)
    op.create_table(
        "tracker",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_id", sa.Integer(), nullable=False),
        sa.Column("boat_id", sa.Integer(), nullable=True),
        sa.Column("mark_role", sa.String(length=16), nullable=True),
        sa.Column("device_token", sa.String(length=64), nullable=False),
        sa.Column("active_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("active_to", sa.DateTime(timezone=True), nullable=True),
        *(column.copy() for column in timestamps),
        sa.ForeignKeyConstraint(["boat_id"], ["boat.id"], name=op.f("fk_tracker_boat_id_boat")),
        sa.ForeignKeyConstraint(["event_id"], ["event.id"], name=op.f("fk_tracker_event_id_event")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_tracker")),
    )
    op.create_index(op.f("ix_tracker_boat_id"), "tracker", ["boat_id"], unique=False)
    op.create_index(op.f("ix_tracker_device_token"), "tracker", ["device_token"], unique=True)
    op.create_index(op.f("ix_tracker_event_id"), "tracker", ["event_id"], unique=False)
    op.create_table(
        "fix",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tracker_id", sa.Integer(), nullable=False),
        sa.Column("t", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lat", sa.Float(), nullable=False),
        sa.Column("lon", sa.Float(), nullable=False),
        sa.Column("sog", sa.Float(), nullable=False),
        sa.Column("cog", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["tracker_id"], ["tracker.id"], name=op.f("fk_fix_tracker_id_tracker")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_fix")),
        sa.UniqueConstraint("tracker_id", "t", name=op.f("uq_fix_tracker_id")),
    )
    op.create_index(op.f("ix_fix_t"), "fix", ["t"], unique=False)
    op.create_index(op.f("ix_fix_tracker_id"), "fix", ["tracker_id"], unique=False)
    op.add_column("race", sa.Column("signal", sa.String(length=8), nullable=True))
    op.add_column(
        "race",
        sa.Column("preparatory", sa.String(length=8), server_default="P", nullable=False),
    )
    op.alter_column("race", "preparatory", server_default=None)
    op.add_column("race", sa.Column("start_sequence", sa.JSON(), nullable=True))
    op.add_column("race", sa.Column("course_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_race_course_id_course"), "race", "course", ["course_id"], ["id"]
    )
