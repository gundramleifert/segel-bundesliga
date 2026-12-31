"""A club's admin and manager are its active members (Story A-8, decided 2026-12-31).

From now on `grants.grant` makes whoever it names `admin` or `manager` of a club an
active member of it (`participation.activate`). This brings the organizers on record
before that in, as the app would: an open invitation or request becomes the membership,
a missing one is created active, and the account gets the club's `member` tuple. Each
person and club that changes gets an audit row (`join_club`, by `system`), written first
so it can find them. Running it twice changes nothing more. Not reversible — which
memberships it made is in the audit log, and they are memberships like any other.

Revision ID: 0014_organizers_are_members
Revises: 0013_no_substitute
Create Date: 2026-12-31
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014_organizers_are_members"
down_revision: str | None = "0013_no_substitute"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Every person and club where the person's account holds `admin` or `manager` on the club.
_ORGANIZERS = """
    SELECT DISTINCT p.id AS person_id, p.user_id, g.club_id
    FROM access_grant g JOIN person p ON p.user_id = g.user_id
    WHERE g.relation IN ('admin', 'manager') AND g.club_id IS NOT NULL
"""

#: In this order; read by the story test, which runs them on rows written as they stood
#: before (`tests/stories/test_club_members.py::TestOrganizersOnRecord`).
MAP = (
    f"""
    INSERT INTO audit_log (entity_type, entity_id, action, actor, payload)
    SELECT 'person', o.person_id, 'join_club', 'system',
           json_build_object('club_id', o.club_id, 'reason', 'organizer')
    FROM ({_ORGANIZERS}) o
    LEFT JOIN club_membership m ON m.person_id = o.person_id AND m.club_id = o.club_id
    WHERE m.id IS NULL OR m.status <> 'active'
    """,
    f"""
    UPDATE club_membership m SET status = 'active', updated_at = now()
    FROM ({_ORGANIZERS}) o
    WHERE m.person_id = o.person_id AND m.club_id = o.club_id AND m.status <> 'active'
    """,
    f"""
    INSERT INTO club_membership (person_id, club_id, status, created_for_invitation)
    SELECT o.person_id, o.club_id, 'active', false
    FROM ({_ORGANIZERS}) o
    WHERE NOT EXISTS (
        SELECT 1 FROM club_membership m
        WHERE m.person_id = o.person_id AND m.club_id = o.club_id
    )
    """,
    f"""
    INSERT INTO access_grant (user_id, relation, club_id)
    SELECT o.user_id, 'member', o.club_id
    FROM ({_ORGANIZERS}) o
    WHERE NOT EXISTS (
        SELECT 1 FROM access_grant g
        WHERE g.user_id = o.user_id AND g.relation = 'member' AND g.club_id = o.club_id
    )
    """,
)


def upgrade() -> None:
    for statement in MAP:
        op.execute(statement)


def downgrade() -> None:
    """Nothing to undo: the memberships it made are memberships like any other."""
