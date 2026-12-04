"""User story B-23: every picture comes in the size it is shown.

A crest (V-3) and a sailor's photo (S-2) are stored once, as uploaded — a PNG with its
transparency, a 512 px JPEG square. Shown at 32 to 128 px, they are answered as WebP at the
size asked for (``?w=``), made from the stored file on first request and kept beside it:
the files already on the site need no migration, and nothing stored is rewritten.
"""

import io

from PIL import Image

from app.crests import crest_key
from app.models.auth import Role
from app.storage import storage
from tests.stories.test_club_crest import _headers, _jpeg, _new_club, _png
from tests.stories.test_sailor_profile import (
    _ADULT_BIRTH,
    _account_for,
    _admin,
    _jpeg_bytes,
    _minor_birth,
    _new_person,
)


def _opened(response) -> Image.Image:
    return Image.open(io.BytesIO(response.content))


class TestPicturesInTheirSize:
    """B-23: As a visitor on a phone, I want every picture no larger than it is shown."""

    async def test_a_crest_is_answered_as_webp_in_the_size_asked_for(self, client, caplog):
        """B-23: ``?w=`` answers WebP with the crest's transparency, never larger than asked
        (rounded up to a size the server keeps) and never blown up; without it, the PNG."""
        office = await _headers(client, caplog, "sized-office@example.com", Role.ADMIN)
        club = await _new_club(client, office, short_name="SZA")
        uploaded = await client.post(
            f"/api/admin/clubs/{club['id']}/logo",
            headers=office,
            files={"file": ("crest.png", _png((400, 240)), "image/png")},
        )
        assert uploaded.status_code == 200, uploaded.text
        logo = uploaded.json()["logo_url"]

        small = await client.get(f"{logo}&w=64")
        assert small.status_code == 200
        assert small.headers["content-type"] == "image/webp"
        image = _opened(small)
        assert image.format == "WEBP"
        assert max(image.size) == 64
        assert image.mode == "RGBA"
        assert image.getpixel((2, image.size[1] // 2))[3] == 0  # the transparent half

        # An odd size is rounded up to one the server keeps — never a file per pixel.
        odd = _opened(await client.get(f"{logo}&w=50"))
        assert max(odd.size) == 64

        # Larger than the crest is: the crest's own size, not a blown-up copy.
        large = _opened(await client.get(f"{logo}&w=4000"))
        assert max(large.size) == 400

        # Without a size, the stored PNG, as every consumer had it.
        whole = await client.get(logo)
        assert whole.headers["content-type"] == "image/png"

    async def test_a_crest_stored_before_sizes_existed_is_sized_too(self, client, caplog):
        """B-23: a crest stored long ago — only its PNG in the store — is sized on first
        request; the PNG itself is left as it is (production data is final)."""
        office = await _headers(client, caplog, "sized-office2@example.com", Role.ADMIN)
        club = await _new_club(client, office, short_name="SZB")
        buf = io.BytesIO()
        Image.new("RGBA", (300, 300), (10, 20, 30, 255)).save(buf, format="PNG")
        storage().put(crest_key(club["id"]), buf.getvalue())

        sized = await client.get(f"/api/clubs/{club['id']}/logo?w=32")
        assert sized.headers["content-type"] == "image/webp"
        assert _opened(sized).size == (32, 32)
        assert storage().get(crest_key(club["id"])) == buf.getvalue()

    async def test_a_replaced_crest_is_never_answered_in_its_old_sizes(self, client, caplog):
        """B-23: replacing or removing the crest drops the sizes made from it."""
        office = await _headers(client, caplog, "sized-office3@example.com", Role.ADMIN)
        club = await _new_club(client, office, short_name="SZC")
        url = f"/api/admin/clubs/{club['id']}/logo"
        await client.post(url, headers=office, files={"file": ("a.png", _png(), "image/png")})
        first = _opened(await client.get(f"/api/clubs/{club['id']}/logo?w=64"))
        assert first.size == (64, 38)

        await client.post(
            url, headers=office, files={"file": ("b.jpg", _jpeg((100, 200)), "image/jpeg")}
        )
        second = _opened(await client.get(f"/api/clubs/{club['id']}/logo?w=64"))
        assert second.size == (32, 64)

        await client.delete(url, headers=office)
        gone = await client.get(f"/api/clubs/{club['id']}/logo?w=64")
        assert gone.status_code == 404

    async def test_a_photo_is_answered_as_webp_under_the_same_rule(self, client, caplog):
        """B-23, S-2: a photo in its size, and a minor's still only for those connected."""
        admin = await _admin(client, caplog)
        adult = await _new_person(
            client, admin, email="sized.adult@example.com", birth_date=_ADULT_BIRTH
        )
        account = await _account_for(client, caplog, "sized.adult@example.com")
        await client.post(
            "/api/people/me/photo",
            headers=account,
            files={"file": ("me.jpg", _jpeg_bytes(), "image/jpeg")},
        )
        sized = await client.get(f"/api/people/{adult}/photo?w=128")
        assert sized.status_code == 200
        assert sized.headers["content-type"] == "image/webp"
        assert _opened(sized).size == (128, 128)

        minor = await _new_person(
            client, admin, email="sized.minor@example.com", birth_date=_minor_birth()
        )
        minor_account = await _account_for(client, caplog, "sized.minor@example.com")
        await client.post(
            "/api/people/me/photo",
            headers=minor_account,
            files={"file": ("me.jpg", _jpeg_bytes(), "image/jpeg")},
        )
        guest = await client.get(f"/api/people/{minor}/photo?w=64")
        assert guest.status_code == 403
        own = await client.get(f"/api/people/{minor}/photo?w=64", headers=minor_account)
        assert own.headers["content-type"] == "image/webp"
