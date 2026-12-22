"""What the association's home page and its leagues say about themselves (Story A-16).

Until now texts in the frontend's code (`web/src/content/index.ts`): the association's
founding, history, record, its service for clubs and its board; per league what it is and
what is at stake — each in the site's two languages. They become the settings row's
`about` and each league's `about`, written word for word where they ran: the row the
running site has (migration `0009_site_profile` wrote it only where there are leagues), and
the leagues by their slugs. Nothing that exists is rewritten — two new columns, filled.

Revision ID: 0010_site_about
Revises: 0009_site_profile
Create Date: 2026-12-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_site_about"
down_revision: str | None = "0009_site_profile"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: The association's texts and board as the code had them on 2026-12-13 — frozen here.
ABOUT = {
    "founded": {"en": "15 March 2014, Hamburg", "de": "15. März 2014, Hamburg"},
    "history": {
        "en": "The Deutsche Segel-Bundesliga was started on 7 April 2013 by 17 founding "
        "clubs; the association followed on 15 March 2014 and has run the league "
        "on behalf of the Deutscher Segler-Verband since May 2014. It unites all "
        "36 clubs of the 1. and 2. Liga.",
        "de": "Die Deutsche Segel-Bundesliga wurde am 7. April 2013 von 17 "
        "Gründungsvereinen ins Leben gerufen; der Verein folgte am 15. März 2014 "
        "und richtet die Liga seit Mai 2014 im Auftrag des Deutschen "
        "Segler-Verbands aus. Er vereint alle 36 Vereine der 1. und 2. Liga.",
    },
    "record": {
        "en": "Record champion: Norddeutscher Regatta Verein, eight titles (2013, 2014, "
        "2017, 2018, 2020, 2022, 2023, 2025).",
        "de": "Rekordmeister: Norddeutscher Regatta Verein, acht Titel (2013, 2014, 2017, "
        "2018, 2020, 2022, 2023, 2025).",
    },
    "service": {
        "en": "Pairing lists, results, live tracking, waivers and expense claims — the "
        "association's service for every club that runs its own regatta.",
        "de": "Pairing-Listen, Ergebnisse, Live-Tracking, Haftungsausschlüsse und "
        "Auslagen — der Service des Vereins für jeden Club, der seine eigene "
        "Regatta ausrichtet.",
    },
    "board": [
        {
            "name": "Peter Weichsel",
            "role": {"en": "Chair", "de": "Vorsitzender"},
            "photo": {
                "src": "/media/DSF4018-2.webp",
                "srcset": "/media/DSF4018-2-480.webp 320w, /media/DSF4018-2.webp 683w",
            },
        },
        {
            "name": "Markus Westerwalbesloh",
            "role": {"en": "Vice chair", "de": "Stellv. Vorsitzender"},
            "photo": {
                "src": "/media/DSF3979.webp",
                "srcset": "/media/DSF3979-480.webp 320w, /media/DSF3979.webp 683w",
            },
        },
        {
            "name": "Tom Lukas Voigt",
            "role": {"en": "Treasurer", "de": "Schatzmeister"},
            "photo": {
                "src": "/media/DSF4037.webp",
                "srcset": "/media/DSF4037-480.webp 320w, /media/DSF4037.webp 683w",
            },
        },
    ],
}

#: Each league's intro and facts as the code had them on 2026-12-22, by the league's slug.
LEAGUE_ABOUT = {
    "1-liga": {
        "intro": {
            "en": "The top of German club sailing since 2013: the best sailors of "
            "18 clubs — Olympians, seasoned professionals and rising talents "
            "— race side by side for their club, on J/70s the league provides "
            "and rotates after every race.",
            "de": "Die Spitze des deutschen Vereinssegelns seit 2013: Die besten "
            "Seglerinnen und Segler aus 18 Vereinen — Olympioniken, erfahrene "
            "Profis und junge Talente — segeln Seite an Seite für ihren Club, "
            "auf J/70, die die Liga stellt und nach jeder Wettfahrt tauscht.",
        },
        "facts": [
            {
                "en": "18 clubs, 6 matchdays, the German championship plate and "
                "SAILING Champions League places.",
                "de": "18 Vereine, 6 Spieltage, die Meisterschale und Startplätze in "
                "der SAILING Champions League.",
            },
            {
                "en": "The last four must requalify at the DSL-Pokal.",
                "de": "Die letzten vier müssen sich beim DSL-Pokal neu "
                "qualifizieren.",
            },
        ],
    },
    "2-liga": {
        "intro": {
            "en": "The second division of German club sailing: 18 clubs race the "
            "league's format — J/70, fleet race — at the same venues and "
            "weekends as the 1. Liga, for four places in it.",
            "de": "Die zweite Liga des deutschen Vereinssegelns: 18 Vereine segeln "
            "im Format der Liga — J/70, Fleet Race — an denselben Orten und "
            "Wochenenden wie die 1. Liga, um vier Plätze in ihr.",
        },
        "facts": [
            {
                "en": "18 clubs, 5 matchdays, sailed alongside the 1. Liga's events.",
                "de": "18 Vereine, 5 Spieltage, gesegelt bei den Events der 1. Liga.",
            },
            {
                "en": "The first four go up to the 1. Liga.",
                "de": "Die ersten vier steigen in die 1. Liga auf.",
            },
            {
                "en": "Places 13–18 must requalify at the DSL-Pokal.",
                "de": "Die Plätze 13–18 müssen sich beim DSL-Pokal neu qualifizieren.",
            },
        ],
    },
    "junioren-liga": {
        "intro": {
            "en": "The talent school of German club sailing since 2016: "
            "sailors from AK16 up to and including AK23 race the "
            "league's format — J/70, fleet race — with a real path "
            "upwards. The year of birth counts: in 2027, everyone born "
            "in 2004 or later. Under the "
            "patronage of the Deutsche Segel-Liga e.V.; the Heinz "
            "Nixdorf Verein provides the boats.",
            "de": "Die Talentschmiede des deutschen Vereinssegelns seit "
            "2016: Seglerinnen und Segler von AK16 bis einschließlich "
            "AK23 segeln im Format der Liga — J/70, Fleet Race — mit "
            "einem echten Weg nach oben. Es zählt der Jahrgang: 2027 "
            "alle Jahrgänge 2004 und jünger. Unter der Schirmherrschaft der Deutschen "
            "Segel-Liga e.V.; die Boote stellt der Heinz Nixdorf "
            "Verein.",
        },
        "facts": [
            {
                "en": "Open to youth teams of every German sailing club.",
                "de": "Offen für Jugendteams aller deutschen Segelvereine.",
            },
            {
                "en": "The best teams qualify for the DSL-Pokal and the Youth "
                "SAILING Champions League.",
                "de": "Die besten Teams qualifizieren sich für den DSL-Pokal "
                "und die Youth SAILING Champions League.",
            },
            {
                "en": "Each act is organised by the club that hosts it.",
                "de": "Jeder Act wird vom ausrichtenden Verein organisiert.",
            },
        ],
    },
    "dsl-pokal": {
        "intro": {
            "en": "Where amateur meets professional, since 2017: one compact "
            "weekend in autumn, after the league season, in which clubs "
            "from every level race each other — and the way into the 2. "
            "Liga.",
            "de": "Wo Amateure auf Profis treffen, seit 2017: ein kompaktes "
            "Wochenende im Herbst, nach der Ligasaison, an dem Vereine "
            "aller Ebenen gegeneinander segeln — und der Weg in die 2. "
            "Liga.",
        },
        "facts": [
            {
                "en": "Who starts: the best of the 1. Liga, the top and the "
                "threatened of the 2. Liga, the best junior teams, and clubs "
                "that qualify by pre-entry.",
                "de": "Am Start: die Besten der 1. Liga, die Spitze und die "
                "Gefährdeten der 2. Liga, die besten Juniorenteams und "
                "Vereine aus der Vorqualifikation.",
            },
            {
                "en": "The best teams not yet in a Bundesliga earn a place in next "
                "season's 2. Liga.",
                "de": "Die besten Teams, die noch in keiner Bundesliga segeln, "
                "erhalten einen Platz in der 2. Liga der nächsten Saison.",
            },
            {
                "en": "A trophy of its own — coveted by established league teams too.",
                "de": "Ein eigener Pokal — begehrt auch bei etablierten Ligateams.",
            },
        ],
    },
}


def upgrade() -> None:
    op.add_column("league", sa.Column("about", sa.JSON(), nullable=True))
    op.add_column("site_settings", sa.Column("about", sa.JSON(), nullable=True))

    settings = sa.table("site_settings", sa.column("id"), sa.column("about", sa.JSON()))
    league = sa.table("league", sa.column("slug"), sa.column("about", sa.JSON()))
    # Only where the texts ran: an installation with the association's leagues — its row
    # (if it has one) and those leagues. A club's installation has none of them.
    known = sa.select(league.c.slug).where(league.c.slug.in_(list(LEAGUE_ABOUT)))
    if op.get_bind().execute(sa.select(sa.exists(known))).scalar() is not True:
        return
    op.execute(settings.update().where(settings.c.id == 1).values(about=ABOUT))
    for slug, about in LEAGUE_ABOUT.items():
        op.execute(league.update().where(league.c.slug == slug).values(about=about))


def downgrade() -> None:
    op.drop_column("site_settings", "about")
    op.drop_column("league", "about")
