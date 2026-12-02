"""Story V-4 (decided 2026-12-01): the date of birth is the person's to change, and nobody
else's — not the team manager, not the club's admin, not the league office.

The club may give it when it creates the person; afterwards `PATCH /api/admin/people/{id}`
refuses another date (`person-birth-date-own`) — also filling in a missing one — and still
takes the rest (a spelling). The person changes it on their own profile (Story S-2,
`PATCH /api/people/me`, tested there).
"""

from __future__ import annotations

from datetime import date

from app.db import SessionLocal
from app.models import Person
from app.models.auth import Grant, Relation
from tests.stories.test_my_space import _club, _club_person, _tag
from tests.stories.test_reimbursements import login


async def _born(person_id: int) -> date | None:
    async with SessionLocal() as session:
        return (await session.get(Person, person_id)).birth_date


class TestTheDateOfBirthIsTheirOwn:
    async def test_nobody_else_changes_it(self, client, caplog):
        """V-4: the club's team manager and admin and the league office are each refused
        another date; a spelling still goes through."""
        club = await _club()
        person_id = await _club_person(club, date(2001, 4, 3))
        others = [
            await login(
                client,
                caplog,
                f"v4-tm-{_tag()}@example.com",
                Grant(relation=Relation.MANAGER, club_id=club),
            ),
            await login(
                client,
                caplog,
                f"v4-ca-{_tag()}@example.com",
                Grant(relation=Relation.ADMIN, club_id=club),
            ),
            await login(
                client, caplog, f"v4-site-{_tag()}@example.com", Grant(relation=Relation.ADMIN)
            ),
        ]
        for headers in others:
            refused = await client.patch(
                f"/api/admin/people/{person_id}", headers=headers, json={"birth_date": "2001-03-04"}
            )
            assert refused.status_code == 403, refused.text
            assert refused.json()["type"] == "/errors/person-birth-date-own"
        assert await _born(person_id) == date(2001, 4, 3)

        spelled = await client.patch(
            f"/api/admin/people/{person_id}", headers=others[0], json={"last_name": "Kidder"}
        )
        assert spelled.status_code == 200, spelled.text
        # Sending the date it already has changes nothing, so it is no refusal.
        same = await client.patch(
            f"/api/admin/people/{person_id}", headers=others[0], json={"birth_date": "2001-04-03"}
        )
        assert same.status_code == 200, same.text

    async def test_nobody_else_fills_in_a_missing_one(self, client, caplog):
        """A person without a date gets it from themselves, not from the club."""
        club = await _club()
        person_id = await _club_person(club, None)
        manager = await login(
            client,
            caplog,
            f"v4-fill-{_tag()}@example.com",
            Grant(relation=Relation.MANAGER, club_id=club),
        )
        refused = await client.patch(
            f"/api/admin/people/{person_id}", headers=manager, json={"birth_date": "2010-06-01"}
        )
        assert refused.status_code == 403, refused.text
        assert await _born(person_id) is None
