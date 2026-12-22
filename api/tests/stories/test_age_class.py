"""Story V-18: a junior series names its oldest age class; who is older is marked — for
the team manager and the event's organizers, never in public.

The age class is the series' year minus the year of birth (the league office, 2026-12-22:
in 2027 up to AK23, the 2004s for the last time).
"""

from datetime import date

from app.models.auth import Grant, Relation, Role
from tests.stories.test_master_data import as_role
from tests.stories.test_my_space import SOON, _club, _event, _person, _series, _tag, _team
from tests.stories.test_reimbursements import login


async def _junior_squad():
    """A 2027 series up to AK23 with a club's squad: one born 2003 (AK24, over age), one
    2004 (AK23, the last year — a December birthday changes nothing), one without a birth
    date. The club entered the series' planned act."""
    club = await _club()
    series = await _series(year=2027, max_age_class=23, published=True)
    act = await _event(series_id=series, starts_on=SOON)
    squad = await _team(club, series_id=series)
    await _team(club, series_id=series, event_id=act)
    born = {"old": date(2003, 1, 1), "last": date(2004, 12, 31), "unknown": None}
    ids = {
        key: await _person(f"v18-{key}-{_tag()}@example.com", squad, birth_date=day)
        for key, day in born.items()
    }
    return club, series, act, squad, ids


class TestTheOldestAgeClass:
    async def test_the_series_admin_sets_it(self, client, caplog):
        """V-18: configuration of the series, set with the squad size; empty is no limit."""
        admin = await as_role(client, caplog, f"v18-a-{_tag()}@example.com", Role.ADMIN)
        series = await _series(year=2027)
        url = f"/api/admin/series/{series}"
        changed = await client.patch(url, headers=admin, json={"max_age_class": 23})
        assert changed.status_code == 200, changed.text
        assert changed.json()["max_age_class"] == 23
        cleared = await client.patch(url, headers=admin, json={"max_age_class": None})
        assert cleared.json()["max_age_class"] is None

    async def test_the_team_manager_sees_who_is_over_age(self, client, caplog):
        """V-18: in the squad and in the club's waiver list — by year of birth only."""
        club, series, _, squad, ids = await _junior_squad()
        manager = await login(
            client,
            caplog,
            f"v18-tm-{_tag()}@example.com",
            Grant(relation=Relation.MANAGER, club_id=club),
        )
        shown = await client.get(f"/api/admin/teams/{squad}/members", headers=manager)
        assert shown.status_code == 200, shown.text
        assert shown.json()["over_age"] == [ids["old"]]

        waivers = (await client.get(f"/api/clubs/{club}/waivers", headers=manager)).json()
        block = next(b for b in waivers["competitions"] if b["scope_id"] == series)
        assert {p["person_id"] for p in block["people"] if p["over_age"]} == {ids["old"]}

    async def test_the_events_organizers_see_it_at_check_in(self, client, caplog):
        """V-18: the check-in list marks the row for the series' organizer."""
        _, series, act, _, ids = await _junior_squad()
        organizer = await login(
            client,
            caplog,
            f"v18-sm-{_tag()}@example.com",
            Grant(relation=Relation.MANAGER, series_id=series),
        )
        listed = await client.get(f"/api/admin/events/{act}/waivers", headers=organizer)
        assert listed.status_code == 200, listed.text
        marked = {row["person_id"] for row in listed.json()["people"] if row["over_age"]}
        assert marked == {ids["old"]}

    async def test_nobody_else_sees_it(self, client, caplog):
        """V-18: a squad is readable by every signed-in account (participation is public),
        but the mark is the club's own; guests' pages carry no trace of it."""
        club, series, _, squad, _ = await _junior_squad()
        member = await login(
            client,
            caplog,
            f"v18-m-{_tag()}@example.com",
            Grant(relation=Relation.MEMBER, club_id=club),
        )
        shown = await client.get(f"/api/admin/teams/{squad}/members", headers=member)
        assert shown.status_code == 200, shown.text
        assert shown.json()["over_age"] == []

        for url in (f"/api/clubs/{club}", "/api/series?year=2027", f"/api/series/{series}/table"):
            response = await client.get(url)
            assert response.status_code == 200, (url, response.text)
            assert "over_age" not in response.text and "max_age_class" not in response.text
