"""User story V-11 (2026-12-04): the club's admin uploads a header picture for the page.

The picture is a library entry (R-2) — re-encoded, WebP in a few sizes, the original never
served — linked from ``Club.header_media_id``. The admin uploads, replaces and removes it on
the page; they never browse the library.
"""

import io

from PIL import Image
from sqlalchemy import select

from app.db import SessionLocal
from app.models import MediaItem
from app.models.auth import Role
from tests.stories.test_club_page_edit import _headers, _new_club


def _photo(color=(30, 90, 160), size=(2000, 600)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="JPEG")
    return buf.getvalue()


async def _items(names: list[str]) -> list[str]:
    async with SessionLocal() as session:
        rows = await session.scalars(select(MediaItem.name).where(MediaItem.name.in_(names)))
        return list(rows)


def _name(header: dict) -> str:
    return header["url"].split("/")[-1].split(".")[0]


class TestTheClubHeaderPicture:
    """V-11: As a club admin, I want to give our club page a header picture."""

    async def test_the_club_admin_uploads_it_and_the_page_shows_it_in_sizes(self, client, caplog):
        """V-11: uploaded on the page; the public page answers it with srcset and size."""
        office = await _headers(client, caplog, "header-office@example.com", Role.ADMIN)
        club = await _new_club(client, office, "HDA")
        chair = await _headers(
            client, caplog, "header-chair@example.com", Role.CLUB_ADMIN, club_id=club["id"]
        )
        assert (await client.get(f"/api/clubs/{club['id']}")).json()["header"] is None

        uploaded = await client.post(
            f"/api/admin/clubs/{club['id']}/header",
            headers=chair,
            files={"file": ("harbour.jpg", _photo(), "image/jpeg")},
        )
        assert uploaded.status_code == 200, uploaded.text

        header = (await client.get(f"/api/clubs/{club['id']}")).json()["header"]
        assert (header["width"], header["height"]) == (2000, 600)
        assert header["url"].endswith(".webp")
        sizes = [entry.split() for entry in header["srcset"].split(", ")]
        assert [width for _, width in sizes] == ["480w", "960w", "1600w", "2000w"]
        smallest = await client.get(sizes[0][0])
        assert smallest.headers["content-type"] == "image/webp"

    async def test_replacing_and_removing_delete_the_old_picture(self, client, caplog):
        """V-11: the old library entry goes when nothing else uses it."""
        office = await _headers(client, caplog, "header-office2@example.com", Role.ADMIN)
        club = await _new_club(client, office, "HDB")
        url = f"/api/admin/clubs/{club['id']}/header"

        # Colours of their own: the same file in another test would be the same entry.
        await client.post(
            url, headers=office, files={"file": ("a.jpg", _photo((90, 0, 90)), "image/jpeg")}
        )
        first = _name((await client.get(f"/api/clubs/{club['id']}")).json()["header"])
        await client.post(
            url, headers=office, files={"file": ("b.jpg", _photo((200, 0, 0)), "image/jpeg")}
        )
        second = _name((await client.get(f"/api/clubs/{club['id']}")).json()["header"])
        assert first != second
        assert await _items([first, second]) == [second]
        assert (await client.get(f"/api/media/{first}-480.webp")).status_code == 404

        removed = await client.delete(url, headers=office)
        assert removed.status_code == 204
        assert (await client.get(f"/api/clubs/{club['id']}")).json()["header"] is None
        assert await _items([second]) == []
        # Removing what is not there is no error.
        assert (await client.delete(url, headers=office)).status_code == 204

    async def test_a_picture_another_club_uses_is_kept(self, client, caplog):
        """V-11: the same file is one library entry; removing it from one club keeps it
        for the other."""
        office = await _headers(client, caplog, "header-office3@example.com", Role.ADMIN)
        one = await _new_club(client, office, "HDC")
        two = await _new_club(client, office, "HDD")
        picture = _photo((5, 120, 60))
        for club in (one, two):
            await client.post(
                f"/api/admin/clubs/{club['id']}/header",
                headers=office,
                files={"file": ("same.jpg", picture, "image/jpeg")},
            )
        name = _name((await client.get(f"/api/clubs/{two['id']}")).json()["header"])
        await client.delete(f"/api/admin/clubs/{one['id']}/header", headers=office)
        assert await _items([name]) == [name]
        assert (await client.get(f"/api/clubs/{two['id']}")).json()["header"] is not None

    async def test_only_the_clubs_admin_and_only_a_picture(self, client, caplog):
        """V-11: the team manager and another club's admin are refused; a file that only
        claims to be a picture is refused by its content."""
        office = await _headers(client, caplog, "header-office4@example.com", Role.ADMIN)
        club = await _new_club(client, office, "HDE")
        other = await _new_club(client, office, "HDF")
        manager = await _headers(
            client, caplog, "header-manager@example.com", Role.TEAM_MANAGER, club_id=club["id"]
        )
        stranger = await _headers(
            client, caplog, "header-stranger@example.com", Role.CLUB_ADMIN, club_id=other["id"]
        )
        url = f"/api/admin/clubs/{club['id']}/header"
        for headers in (manager, stranger):
            response = await client.post(
                url, headers=headers, files={"file": ("a.jpg", _photo(), "image/jpeg")}
            )
            assert response.status_code == 403
            assert response.json()["type"] == "/errors/club-page-not-yours"
            assert (await client.delete(url, headers=headers)).status_code == 403

        fake = await client.post(
            url, headers=office, files={"file": ("a.jpg", b"%PDF-1.4 not a picture", "image/jpeg")}
        )
        assert fake.status_code == 422
        assert fake.json()["type"] == "/errors/media-invalid-type"

        missing = await client.post(
            "/api/admin/clubs/999999/header",
            headers=office,
            files={"file": ("a.jpg", _photo(), "image/jpeg")},
        )
        assert missing.status_code == 404
