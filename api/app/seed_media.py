"""The pictures a fresh installation starts with — Story R-2.

**Test pictures, drawn by the seed** (decided 2026-12-22): a coloured surface with
"Testbild" and what the picture stands for, in the size and shape a photograph there
would have, so galleries, covers and home-page backdrops have something to lay out. No
photograph is in this repository: it is public and under the EUPL, and photographs are
their photographers' (README, *Status and license*). The association's own pictures
(Sven Jürgensen's, credited "Foto: © SvenJJJ") were stored into production's library
once; staging copies them from there. Nothing is downloaded.

Each is placed as a photograph would be: under its 1. Liga act, so the act's report shows
it as its gallery and cover (`COVERS`), or under its series. Stored through
`app.services.media.store` like any upload — the original kept privately, the WebP sizes
made from it.

A step of `app.seed_test_setup`, not of `app.seed`: the test suite seeds with `seed()` in
every worker, and drawing and encoding pictures there would be time spent on nothing it
checks.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app.db import SessionLocal
from app.models import Event, MediaItem, Post, Series
from app.problems import Problem
from app.services.media import Arrival, store

CREDIT = "Testbild"


class SeedPicture(NamedTuple):
    """One picture: its series' slug, its name, what it stands for (its alt text) and
    its size in pixels."""

    series: str
    name: str
    alt: str
    size: tuple[int, int] = (1600, 1067)
    # The act it is of — an event's slug — when it is of one act rather than the series.
    event: str | None = None
    # Its league's home page's picture (Story R-3).
    backdrop: bool = False


def _single(
    event: str, name: str, alt: str, *, backdrop: bool = False, size: tuple[int, int] = (1600, 1067)
) -> SeedPicture:
    return SeedPicture(event.rsplit("-act-", 1)[0], name, alt, size, event, backdrop)


PICTURES: list[SeedPicture] = [
    _single("dsbl-1-2026-act-3", "kiel-start", "Testbild: Start vor Kiel, 2026"),
    # Both divisions sailed Kiel; this one is the 2. Liga's home page picture.
    _single(
        "dsbl-2-2026-act-3",
        "kiel-gennaker",
        "Testbild: Gennaker-Kurs vor Kiel, 2026",
        backdrop=True,
    ),
    _single(
        "dsbl-1-2026-act-4",
        "hamburg-skyline",
        "Testbild: Feld vor der Hamburger Skyline, 2026",
        backdrop=True,
        size=(1600, 1199),
    ),
    _single("dsbl-1-2026-act-4", "alster-gennaker", "Testbild: Gennaker-Feld auf der Außenalster"),
    _single(
        "dsbl-1-2026-act-6",
        "wannsee-ceremony",
        "Testbild: Siegerehrung des Finales am Wannsee",
        size=(1600, 1200),
    ),
]

# The Junioren-Liga's: 24, in the shapes a regatta album has (mostly landscape, a few
# square and upright); the third is its home page's picture.
SQUARE, UPRIGHT, WIDE = (1600, 1600), (1067, 1600), (1600, 1198)
JUNIOR_SHAPES = {1: SQUARE, 2: WIDE, 6: UPRIGHT, 11: SQUARE, 22: UPRIGHT, 24: UPRIGHT}
PICTURES += [
    SeedPicture(
        "junioren-2026",
        f"junioren-{number:02}",
        f"Testbild: Junioren-Liga ({number})",
        JUNIOR_SHAPES.get(number, (1600, 1067)),
        backdrop=number == 3,
    )
    for number in range(1, 25)
]

# The DSL-Pokal has no picture of its own; one of the juniors' is its home page's.
CUP_BACKDROP = "junioren-16"
PICTURES = [
    picture._replace(series="dsl-pokal-2026", backdrop=True)
    if picture.name == CUP_BACKDROP
    else picture
    for picture in PICTURES
]

#: A report's slug → its cover, a picture's name; the report then belongs to that act.
COVERS: dict[str, str] = {
    "kiel-muehlenberger-sc-und-sc-ville-gewinnen-den-dritten-spieltag": "kiel-start",
    "muehlenberger-segel-club-gewinnt-den-3-spieltag-der-1-segel-bundesliga-in-kiel": (
        "kiel-gennaker"
    ),
    "hamburg-der-nrv-gewinnt-zu-hause-und-fuehrt-die-tabelle-an": "hamburg-skyline",
    "heimsieg-auf-der-alster-norddeutscher-regatta-verein-gewinnt-den-4-spieltag": (
        "alster-gennaker"
    ),
    "neunter-titel-fuer-den-nrv-und-ein-aufbruchsignal-fuer-die-segel-bundesliga": (
        "wannsee-ceremony"
    ),
}


Fetch = Callable[[SeedPicture], bytes | None]


def drawn(picture: SeedPicture) -> bytes:
    """A test picture: a gradient in a colour of its own (its name decides it, so every
    picture's bytes differ and the library keeps each), "Testbild" and what it stands for."""
    width, height = picture.size
    hue = hashlib.sha256(picture.name.encode()).digest()
    top = (40 + hue[0] % 80, 70 + hue[1] % 100, 120 + hue[2] % 120)
    bottom = tuple(channel // 3 for channel in top)
    image = Image.linear_gradient("L").resize((width, height))
    image = Image.composite(
        Image.new("RGB", (width, height), bottom), Image.new("RGB", (width, height), top), image
    )
    draw = ImageDraw.Draw(image)
    margin = width // 16
    draw.text(
        (margin, height // 2 - width // 12),
        "Testbild",
        fill="white",
        font=ImageFont.load_default(size=width // 10),
    )
    draw.text(
        (margin, height // 2 + width // 40),
        picture.alt.removeprefix("Testbild: "),
        fill="white",
        font=ImageFont.load_default(size=width // 32),
    )
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=80)
    return buffer.getvalue()


async def seed_media(pictures: list[SeedPicture] = PICTURES, fetch: Fetch = drawn) -> int:
    """Stores the pictures — again on every run, which `store` answers with the entry the
    same bytes already are. Returns how many were new."""
    created = 0
    missing: list[str] = []
    async with SessionLocal() as session:
        series = dict((await session.execute(select(Series.slug, Series.id))).tuples().all())
        events = dict((await session.execute(select(Event.slug, Event.id))).tuples().all())
        stored_as: dict[str, MediaItem] = {}
        for picture in pictures:
            raw = fetch(picture)
            if raw is None:
                missing.append(picture.name)
                continue
            event_id = events.get(picture.event) if picture.event else None
            series_id = None if event_id else series.get(picture.series)
            try:
                stored = await store(
                    session,
                    raw,
                    original_name=f"{picture.name}.jpg",
                    arrival=Arrival(event_id=event_id, series_id=series_id),
                    alt=picture.alt,
                    credit=CREDIT,
                )
            except Problem:
                # Not a picture after all: left out like one that could not be had.
                await session.rollback()
                missing.append(picture.name)
                continue
            if not stored.created and (stored.item.event_id, stored.item.series_id) != (
                event_id,
                series_id,
            ):
                # The seed re-creates its events and series under new ids; the entry the
                # same bytes already are follows them, or it would be a picture of nothing.
                stored.item.event_id, stored.item.series_id = event_id, series_id
                await session.commit()
            created += stored.created
            if stored.item.backdrop != picture.backdrop:
                stored.item.backdrop = picture.backdrop
                await session.commit()
            stored_as[picture.name] = stored.item
        for post in (await session.execute(select(Post).where(Post.slug.in_(COVERS)))).scalars():
            cover = stored_as.get(COVERS[post.slug])
            if cover is not None:
                post.photo_url, post.photo_credit = cover.url, CREDIT
                post.event_id = cover.event_id
        # Every other post gets a picture too, each a different one while the library has
        # enough (decided 2026-11-07) — the cover only, the post stays where it was.
        spare = [item for name, item in stored_as.items() if name not in COVERS.values()]
        bare = (
            await session.execute(
                select(Post)
                .where(Post.photo_url.is_(None))
                .order_by(Post.published_on.desc(), Post.id)
            )
        ).scalars()
        for index, post in enumerate(bare if spare else []):
            post.photo_url, post.photo_credit = spare[index % len(spare)].url, CREDIT
        await session.commit()
    print(
        f"Pictures: {created} new, {len(pictures) - created - len(missing)} already in the "
        f"library" + (f", {len(missing)} not fetched ({', '.join(missing)})" if missing else "")
    )
    return created
