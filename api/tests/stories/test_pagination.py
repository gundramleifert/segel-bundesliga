"""Story A-13: one list mechanism, and every long list is paged.

Written against the *envelope* rather than against any one endpoint: the point of the
story is that a screen can page, sort and count without knowing which list it is looking
at, and a test per endpoint that checks its own shape would not notice the day one of them
drifts.
"""

import re
import unicodedata

import pytest
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Club, Venue
from app.models.auth import Role
from tests.stories.test_master_data import as_role

#: Every list that grows with the database, with the role that may read it. A new paged
#: endpoint is one line here and is then held to all of the rules below.
PAGED = [
    ("/api/admin/people", Role.ADMIN),
    ("/api/auth/users", Role.ADMIN),
    ("/api/admin/clubs", Role.ADMIN),
    ("/api/admin/series", Role.ADMIN),
    ("/api/admin/events", Role.ADMIN),
    ("/api/clubs", None),
    ("/api/events", None),
]


#: A name of letters, digits and single spaces — where `reading_order` and ICU agree.
WORDS = re.compile(r"[^\W_]+(?: [^\W_]+)*")


def reading_order(text: str) -> str:
    """How a reader orders names: case and accents aside (``Über`` with the U's), a space
    before any letter — the order the columns' ICU collation gives (`app.models.base.reading`)."""
    plain = unicodedata.normalize("NFD", text.casefold())
    return "".join(c for c in plain if not unicodedata.combining(c))


async def headers_for(client, caplog, path: str, role: Role | None) -> dict[str, str]:
    if role is None:
        return {}
    # One account per path, because `as_role` creates the account and two tests sharing an
    # address would be the same person with the union of their roles.
    address = f"page-{path.strip('/').replace('/', '-')}@example.com"
    return await as_role(client, caplog, address, role)


class TestEveryPagedListSpeaksTheSameShape:
    """As a screen, every list answers the same way — so one table can show them all."""

    @pytest.mark.parametrize("path,role", PAGED)
    async def test_the_answer_is_an_envelope(self, client, caplog, path, role):
        """Shape, page size, cap, offset and sort refusal — each list held to all of them.

        One test per list rather than one per rule: the rules live in `app/pagination.py`
        once, and what can drift per list is whether it goes through that helper at all.
        """
        head = await headers_for(client, caplog, path, role)
        response = await client.get(path, headers=head)
        assert response.status_code == 200, response.text

        page = response.json()
        assert set(page) == {"items", "total", "limit", "offset"}
        assert isinstance(page["items"], list)
        assert page["offset"] == 0
        assert page["total"] >= len(page["items"])

        page = (await client.get(path, params={"limit": 2}, headers=head)).json()
        assert page["limit"] == 2
        assert len(page["items"]) <= 2

        # The cap is a refusal, not a silent clamp: a caller who asked for 5000 and got 100
        # would page through 5% of the list believing they had seen all of it.
        assert (await client.get(path, params={"limit": 5000}, headers=head)).status_code == 422

        page = (await client.get(path, params={"offset": 10_000}, headers=head)).json()
        assert page["items"] == []
        # Still says how many there are — that is what lets the screen offer "back to the
        # first page" rather than an error.
        assert page["total"] >= 0
        assert page["offset"] == 10_000

        response = await client.get(path, params={"sort": "no-such-column"}, headers=head)
        assert response.status_code == 422, response.text
        problem = response.json()
        assert problem["type"] == "/errors/unknown-sort-column"
        # The refusal names what it would have accepted, so the caller does not have to
        # read the router to find out.
        assert problem["sortable"]

    @pytest.mark.parametrize("path,role", PAGED)
    async def test_paging_walks_the_list_without_repeating_a_row(self, client, caplog, path, role):
        head = await headers_for(client, caplog, path, role)
        # Pages of two: the seed holds three events, and a larger page only ever had a
        # second one because other tests had created events first in the same database.
        first = (await client.get(path, params={"limit": 2, "offset": 0}, headers=head)).json()
        second = (await client.get(path, params={"limit": 2, "offset": 2}, headers=head)).json()

        if first["total"] < 3:
            pytest.skip(f"{path} holds fewer than three rows in the seed")

        ids = [item["id"] for item in first["items"]]
        assert len(set(ids)) == len(ids)
        assert not set(ids) & {item["id"] for item in second["items"]}


class TestSearchingAndSorting:
    """As an administrator, I want the list I am looking at to be the list I asked for."""

    async def test_sorting_reverses_with_a_minus(self, client, caplog):
        head = await as_role(client, caplog, "page-sort@example.com", Role.ADMIN)

        up = (
            await client.get(
                "/api/admin/people", params={"sort": "last_name", "limit": 50}, headers=head
            )
        ).json()
        down = (
            await client.get(
                "/api/admin/people", params={"sort": "-last_name", "limit": 50}, headers=head
            )
        ).json()

        ascending = [s["last_name"] for s in up["items"]]
        descending = [s["last_name"] for s in down["items"]]
        # Words only: where punctuation goes (ICU puts `_` before `-`) is the collation's
        # and not what `reading_order` copies; the names other tests leave carry both.
        up_words = [n for n in ascending if WORDS.fullmatch(n)]
        down_words = [n for n in descending if WORDS.fullmatch(n)]
        assert up_words == sorted(up_words, key=reading_order)
        assert down_words == sorted(down_words, key=reading_order, reverse=True)

        # Not the reverse of each other: with 180 people and a page of 50, these are
        # opposite *ends* of the register. Which is the point — the first page of "Z first"
        # has to hold different people from the first page of "A first".
        assert reading_order(descending[0]) >= reading_order(ascending[-1])

    async def test_names_sort_as_a_reader_reads_them_whatever_the_database_server(
        self, client, caplog
    ):
        """#47: a lowercase name, an umlaut and a space each sort where a reader looks.

        Before, the order was the database server's collation: glibc's ignores spaces
        (``Van Dyk`` after ``Vanderbilt``), musl's — the Alpine image the site runs on — is
        byte order (``Über`` after ``zander``). Either way the same list sorted differently
        on two machines, and the person test above failed depending on its neighbours.
        """
        head = await as_role(client, caplog, "page-sort-case@example.com", Role.ADMIN)
        expected = ["anders", "Bauer", "Über", "Ulm", "Van Dyk", "Vanderbilt", "Vogel", "zander"]
        for i, name in enumerate(reversed(expected)):
            await unique_club(client, head, name, f"SRT{i}", "Sortierstadt")

        async def names(**params) -> list[str]:
            page = (
                await client.get(
                    "/api/admin/clubs", params={"q": "sortierstadt", **params}, headers=head
                )
            ).json()
            return [club["name"] for club in page["items"]]

        assert await names(sort="name") == expected
        assert await names(sort="-name") == expected[::-1]
        # The default order is the same reader's order.
        assert await names() == expected

    async def test_the_whole_list_is_reachable_by_paging(self, client, caplog):
        """The old `/api/people` answered with at most 500 rows and no way to ask for 501."""
        head = await as_role(client, caplog, "page-walk@example.com", Role.ADMIN)

        seen: list[int] = []
        offset = 0
        while True:
            page = (
                await client.get(
                    "/api/admin/people", params={"limit": 100, "offset": offset}, headers=head
                )
            ).json()
            seen.extend(item["id"] for item in page["items"])
            offset += page["limit"]
            if offset >= page["total"]:
                break

        assert len(seen) == len(set(seen)) == page["total"]
        assert page["total"] >= 180  # the seed registers one sailor per squad place


#: Every paged list someone would *search*, with a term the seed already answers to.
#: Same idea as ``PAGED``: the rules below hold for all of them, so a new searchable list
#: is one line rather than five tests.
SEARCHABLE = [
    ("/api/clubs", None, "hamburg"),
    ("/api/events", None, "act"),
    ("/api/admin/clubs", Role.ADMIN, "hamburg"),
    ("/api/admin/events", Role.ADMIN, "act"),
    ("/api/admin/series", Role.ADMIN, "2026"),
    ("/api/admin/people", Role.ADMIN, "a"),
    ("/api/auth/users", Role.ADMIN, "example.com"),
]


async def unique_club(client, headers, name: str, short: str, city: str) -> int:
    response = await client.post(
        "/api/admin/clubs",
        headers=headers,
        json={"name": name, "short_name": short, "city": city},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def seed_id(model, slug: str) -> int:
    """The primary key of a seeded row, which the API offers no way to look up by slug."""
    async with SessionLocal() as session:
        return (await session.execute(select(model.id).where(model.slug == slug))).scalar_one()


async def make_event(client, headers, title: str, **fields) -> int:
    body = {"title": title, "starts_on": "2026-09-05", "published": True, **fields}
    response = await client.post("/api/admin/events", headers=headers, json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


class TestEverySearchableListSearchesTheSameWay:
    """As someone looking for one row, I want the server to find it — on any of the lists.

    The searches themselves are the point of the story: a screen that fetches a page and
    filters it in the browser can only ever find what happened to be on that page.
    """

    @pytest.mark.parametrize("path,role,term", SEARCHABLE)
    async def test_a_search_narrows_counts_and_ignores_case(self, client, caplog, path, role, term):
        """No match, matches beyond the page, either case, a blank box — on every list.

        One test per list: the rules are `apply_search`'s, and what can drift per list is
        whether its search goes through it before the count.
        """
        head = await headers_for(client, caplog, path, role)
        unfiltered = (await client.get(path, headers=head)).json()

        response = await client.get(path, params={"q": "quokkaburg"}, headers=head)
        assert response.status_code == 200, response.text
        page = response.json()
        assert page["items"] == []
        # And `total` follows the filter rather than the table: the same list without a
        # search has rows in it.
        assert page["total"] == 0
        assert unfiltered["total"] > 0

        page = (await client.get(path, params={"q": term, "limit": 1}, headers=head)).json()
        assert len(page["items"]) == 1
        # The number the paging control is built from. Counting the page would make every
        # search claim to be complete on its first screen.
        assert page["total"] > 1

        lower = (await client.get(path, params={"q": term.lower()}, headers=head)).json()
        upper = (await client.get(path, params={"q": term.upper()}, headers=head)).json()
        assert lower["total"] > 0
        assert upper["total"] == lower["total"]
        assert [i["id"] for i in upper["items"]] == [i["id"] for i in lower["items"]]

        # An emptied search box must show the whole list, not nothing. The trap is the `%%`
        # pattern a blank term turns into: it looks like "match everything" and quietly
        # drops every row whose searched columns are all NULL.
        blank = (await client.get(path, params={"q": "   "}, headers=head)).json()
        assert blank["total"] == unfiltered["total"]


def _id_of(key: str):
    return lambda item: (item.get(key) or {}).get("id")


def _field(key: str):
    return lambda item: item.get(key)


#: Every filter of every paged list (decided 2026-10-25): the query parameter, and where an
#: item shows the value it was filtered by. A new filter is one line here.
FILTERABLE = [
    ("/api/admin/events", Role.ADMIN, "series_id", _id_of("series")),
    ("/api/admin/events", Role.ADMIN, "host_club_id", _id_of("host_club")),
    ("/api/admin/events", Role.ADMIN, "status", _field("status")),
    ("/api/admin/events", Role.ADMIN, "published", _field("published")),
    ("/api/admin/series", Role.ADMIN, "league_id", _field("league_id")),
    ("/api/admin/series", Role.ADMIN, "year", _field("year")),
    ("/api/admin/series", Role.ADMIN, "published", _field("published")),
    ("/api/admin/series", Role.ADMIN, "id", _field("id")),
    ("/api/admin/events", Role.ADMIN, "id", _field("id")),
    ("/api/admin/clubs", Role.ADMIN, "visible", _field("visible")),
    ("/api/admin/people", Role.ADMIN, "club_id", _field("club_ids")),
    ("/api/events", None, "host_club_id", _id_of("host_club")),
]


class TestEveryFilterableListFiltersTheSameWay:
    """A-13 (decided 2026-10-25): as a screen showing "this series' events", I want the
    server to narrow the list — never a page of everything filtered in the browser, which
    stops at the page's end without a word."""

    @pytest.mark.parametrize("path,role,param,shown", FILTERABLE)
    async def test_a_filter_narrows_and_counts(self, client, caplog, path, role, param, shown):
        """Every row answered carries the value asked for; ``total`` counts the filtered
        rows; leaving the filter out is the whole list (`apply_filters`)."""
        head = await headers_for(client, caplog, path, role)
        whole = (await client.get(path, params={"limit": 100}, headers=head)).json()
        values = [shown(item) for item in whole["items"]]
        value = next(v for v in values if v not in (None, []))
        value = value[0] if isinstance(value, list) else value
        sent = str(value).lower() if isinstance(value, bool) else value

        response = await client.get(path, params={param: sent, "limit": 100}, headers=head)
        assert response.status_code == 200, response.text
        page = response.json()
        assert page["items"], f"{path}?{param}={sent} found nothing"
        for item in page["items"]:
            got = shown(item)
            assert value in got if isinstance(got, list) else got == value, (param, got, value)
        assert page["total"] <= whole["total"]
        assert page["total"] >= len(page["items"])

    async def test_a_wrong_type_is_refused(self, client, caplog):
        head = await headers_for(client, caplog, "/api/admin/events", Role.ADMIN)
        response = await client.get(
            "/api/admin/events", params={"series_id": "first"}, headers=head
        )
        assert response.status_code == 422


class TestSearchingTheClubList:
    """As a visitor, I want to find my club by what I remember of it."""

    async def test_searching_the_club_list_finds_a_club_by_its_city(self, client):
        """Tutzing is in DTYC's *city*, not in its name — so this can only be the search."""
        page = (await client.get("/api/clubs", params={"q": "tutzing"})).json()

        assert "DTYC" in {club["short_name"] for club in page["items"]}
        assert all("tutzing" in club["city"].lower() for club in page["items"])

    async def test_a_club_past_the_hundredth_is_found_by_searching(self, client, caplog):
        """#87: a page holds at most a hundred clubs, so a picker that filters one page in
        the browser cannot offer the rest; the search is the server's and reaches every
        club. Named to sort after every other club, so the last is past the hundredth."""
        head = await as_role(client, caplog, "page-club-picker@example.com", Role.ADMIN)
        ids = [
            await unique_club(client, head, f"Zz Hundred {n:03}", f"ZH{n}", "Hundertstadt")
            for n in range(1, 102)
        ]

        first = (await client.get("/api/admin/clubs", params={"limit": 100}, headers=head)).json()
        assert first["total"] > 100
        assert ids[-1] not in {club["id"] for club in first["items"]}

        found = (
            await client.get("/api/admin/clubs", params={"q": "zz hundred 101"}, headers=head)
        ).json()
        assert [club["id"] for club in found["items"]] == [ids[-1]]

    async def test_a_club_that_is_not_public_cannot_be_found_by_searching(self, client, caplog):
        """Searching narrows what a visitor may see; it never widens it (Story VA-8).

        A club is public only once it is registered for a published series — and a search
        term is not a way around that.
        """
        head = await as_role(client, caplog, "page-hidden-club@example.com", Role.ADMIN)
        await unique_club(client, head, "Quokka Segelclub", "QUOKKA", "Quokkastadt")

        public = (await client.get("/api/clubs", params={"q": "quokka"})).json()
        assert public["total"] == 0

        # The admin list is the one that has to find it — that is where it gets registered.
        admin = (await client.get("/api/admin/clubs", params={"q": "quokka"}, headers=head)).json()
        assert [club["short_name"] for club in admin["items"]] == ["QUOKKA"]


class TestSearchingTheEventCalendar:
    """As a visitor, I want to find a matchday by where it is sailed or who runs it."""

    async def test_searching_the_calendar_finds_an_event_by_its_venue(self, client, caplog, ids):
        """The venue is not in the title, so only a join can find this one."""
        head = await as_role(client, caplog, "page-event-venue@example.com", Role.ADMIN)
        event_id = await make_event(
            client,
            head,
            "Wombat Cup",
            venue_id=await seed_id(Venue, "berlin-wannsee"),
        )

        found = {
            event["id"]
            for event in (
                await client.get("/api/events", params={"q": "wannsee", "limit": 100})
            ).json()["items"]
        }
        assert event_id in found
        # And the search narrows: an act sailed somewhere else is not in the answer.
        assert ids.event("dsbl-1-2026-act-1") not in found

    async def test_searching_the_calendar_finds_an_event_by_its_host_club(
        self, client, caplog, ids
    ):
        head = await as_role(client, caplog, "page-event-host@example.com", Role.ADMIN)
        event_id = await make_event(
            client,
            head,
            "Wombat Trophy",
            host_club_id=await seed_id(Club, "fsc"),
        )

        found = {
            event["id"]
            for event in (
                await client.get("/api/events", params={"q": "flensburger", "limit": 100})
            ).json()["items"]
        }
        assert event_id in found
        assert ids.event("dsbl-1-2026-act-1") not in found

    async def test_searching_narrows_the_year_it_is_asked_for(self, client, ids):
        """A search and a filter are applied together, not one instead of the other.

        Worth its own test because the year filter joins the series and the search joins
        the venue and the host: three joins that have to be one readable query.
        """
        page = (
            await client.get("/api/events", params={"q": "kiel", "year": 2026, "limit": 100})
        ).json()

        found = {event["id"] for event in page["items"]}
        assert ids.event("dsbl-1-2026-act-3") in found  # the act sailed in Kiel
        assert ids.event("dsbl-1-2026-act-1") not in found  # Starnberg

    async def test_a_draft_event_is_not_findable_by_searching(self, client, caplog):
        """The public calendar answers for published events only — search included."""
        head = await as_role(client, caplog, "page-event-draft@example.com", Role.ADMIN)
        event_id = await make_event(client, head, "Numbat Invitational", published=False)

        assert (await client.get("/api/events", params={"q": "numbat"})).json()["total"] == 0

        admin = (await client.get("/api/admin/events", params={"q": "numbat"}, headers=head)).json()
        assert [event["id"] for event in admin["items"]] == [event_id]


class TestSearchingTheSeriesList:
    """As an administrator planning several years ahead, I want to find one series."""

    async def test_searching_the_series_list_finds_a_series_by_its_short_name(self, client, caplog):
        """'SCL' is only in the short name; the series is called Sailing Champions League."""
        head = await as_role(client, caplog, "page-series@example.com", Role.ADMIN)
        page = (await client.get("/api/admin/series", params={"q": "scl"}, headers=head)).json()

        assert [series["short_name"] for series in page["items"]] == ["SCL 2026"]
