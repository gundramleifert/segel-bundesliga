"""Story A-16: a site names itself from its row — its mails, its home texts, its press
contact — never from the code (`test_rules.py::test_the_code_names_no_site`).

The shared seeded database is the association's installation; a club's is the same row
with a club's values, written in a session and rolled back again.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from app import mail
from app.db import SessionLocal
from app.services import site as site_service

#: One sample of every mail's values — every template is rendered for both sites.
SAMPLES: dict[str, dict[str, object]] = {
    "login_code": {"code": "123456", "minutes": 10},
    "invitation": {"club": "KYC", "inviter": "Ina", "first_name": "Ben", "link": "L", "days": 14},
    "jury_invitation": {"name": "J", "organizer": "O", "events": ["E"], "note": None, "link": "L"},
    "jury_approved": {"name": "J", "organizer": "O", "event": "E", "link": "L"},
    "jury_message": {"name": "J", "organizer": "O", "subject": "S", "text": "T", "event": None},
    "feedback": {
        "category": "bug",
        "message": "M",
        "link": "L",
        "sender": "S",
        "sender_email": "s@example.com",
        "sent_at": "now",
        "locale_shown": "de",
        "app_version": "1",
        "viewport": "1x1",
        "user_agent": "UA",
    },
}

CLUB = {
    "name": "Practice Sailing Club e. V.",
    "short_name": "PSC",
    "address": "Practice Sailing Club e. V.\nHarbour Road 1\n00000 Example Town",
    "contact_email": "board@example.com",
}


def _every_mail(sender: mail.Sender) -> list[mail.Mail]:
    return [
        mail.render_mail(name, locale, by=sender, **values)
        for name, values in SAMPLES.items()
        for locale in ("de", "en")
    ]


class TestMailsNameTheSite:
    """A-16: every mail's sender, footer and the sentences naming the site come from the
    site's row."""

    async def test_the_association_s_mails_say_what_they_said(self, seeded):
        """A-16: the association's installation — its footer word for word as the code
        wrote it until now, its name in the subject."""
        async with SessionLocal() as session:
            sender = await mail.site_sender(session)

        assert sender.from_name == "Deutsche Segel-Liga"
        login = mail.render_mail("login_code", by=sender, code="123456", minutes=10)
        assert login.subject == "Ihr Anmeldecode für Deutsche Segel-Liga"
        _, _, footer = login.body.partition("\n-- \n")
        assert footer.startswith(
            "Deutsche Segel-Liga e.V.\n"
            "c/o Düsseldorfer Yacht-Club · Rotterdamer Straße 30 · 40474 Düsseldorf\n"
        )
        assert "eine Person erreichen Sie unter vorstand@deutsche-segelliga.de" in footer
        invitation = mail.render_mail("invitation", by=sender, **SAMPLES["invitation"])
        assert invitation.subject == "KYC lädt Sie auf die Website „Deutsche Segel-Liga“ ein"
        jury = mail.render_mail("jury_message", "en", by=sender, **SAMPLES["jury_message"])
        assert "you are in the pool of judges of Deutsche Segel-Liga" in jury.body

    async def test_a_club_s_installation_names_the_club_never_the_association(self, seeded):
        """A-16: the same code with a club's row — every mail in both languages names the
        club, and none the association."""
        async with SessionLocal() as session:
            row = await site_service.settings(session)
            for field, value in CLUB.items():
                setattr(row, field, value)
            await session.flush()
            sender = await mail.site_sender(session)
            await session.rollback()

        assert sender.from_name == "PSC"
        for written in _every_mail(sender):
            whole = f"{written.subject}\n{written.body}"
            assert "Segel-Liga" not in whole and "Düsseldorf" not in whole, whole
            assert "Practice Sailing Club e. V.\nHarbour Road 1 · 00000 Example Town" in whole
            assert "board@example.com" in whole
        login = mail.render_mail("login_code", "en", by=sender, **SAMPLES["login_code"])
        assert login.subject == "Your login code for PSC"


class TestTheHomeTextsAreData:
    """A-16: the association's home texts, its board and the leagues' texts are rows."""

    async def test_the_association_s_texts_and_board_come_from_its_row(self, client):
        """A-16: what `web/src/content/` held until now, word for word."""
        site = (await client.get("/api/site")).json()

        about = site["about"]
        assert about["founded"] == {"en": "15 March 2014, Hamburg", "de": "15. März 2014, Hamburg"}
        assert about["history"]["de"].startswith(
            "Die Deutsche Segel-Bundesliga wurde am 7. April 2013 von 17 Gründungsvereinen"
        )
        assert about["record"]["en"].startswith("Record champion: Norddeutscher Regatta Verein")
        assert about["service"]["de"].endswith("der seine eigene Regatta ausrichtet.")
        assert [(b["name"], b["role"]["de"]) for b in about["board"]] == [
            ("Peter Weichsel", "Vorsitzender"),
            ("Markus Westerwalbesloh", "Stellv. Vorsitzender"),
            ("Tom Lukas Voigt", "Schatzmeister"),
        ]
        assert about["board"][0]["photo"] == {
            "src": "/media/DSF4018-2.webp",
            "srcset": "/media/DSF4018-2-480.webp 320w, /media/DSF4018-2.webp 683w",
        }
        assert site["press_email"] == "presse@deutsche-segelliga.de"

    async def test_what_a_league_is_comes_from_the_league(self, client):
        """A-16: each league's intro and what is at stake, in both languages."""
        leagues = {lg["slug"]: lg for lg in (await client.get("/api/leagues")).json()}

        junioren = leagues["junioren-liga"]["about"]
        assert "Unter der Schirmherrschaft der Deutschen Segel-Liga e.V." in junioren["intro"]["de"]
        assert "Under the patronage of the Deutsche Segel-Liga e.V." in junioren["intro"]["en"]
        assert [len(leagues[s]["about"]["facts"]) for s in ("1-liga", "2-liga", "dsl-pokal")] == [
            2,
            3,
            3,
        ]
        assert leagues["1-liga"]["about"]["facts"][1] == {
            "en": "The last four must requalify at the DSL-Pokal.",
            "de": "Die letzten vier müssen sich beim DSL-Pokal neu qualifizieren.",
        }


async def test_the_migration_adds_the_texts_where_they_ran(empty_database, monkeypatch):
    """A-16: migration `0013_site_about` writes the home texts where they ran — the row the
    running site has, its leagues by their slugs — and nothing on a fresh installation or a
    league it does not know."""
    from alembic.config import Config

    from alembic import command
    from app.config import settings

    monkeypatch.setattr(settings, "database_url", empty_database)
    config = Config(str(Path(__file__).parents[2] / "alembic.ini"))
    config.set_main_option("script_location", str(Path(__file__).parents[2] / "alembic"))
    config.set_main_option("sqlalchemy.url", empty_database)
    config.attributes["configure_logger"] = False
    engine = create_async_engine(empty_database)
    insert = (
        "INSERT INTO league (slug, short_name, name, position, event_term, created_at,"
        " updated_at) VALUES (:slug, :slug, :slug, 1, 'matchday', now(), now())"
    )
    try:
        await asyncio.to_thread(command.upgrade, config, "0011_personal_token")
        async with engine.begin() as connection:
            for slug in ("junioren-liga", "own-league"):
                await connection.execute(text(insert), {"slug": slug})
        await asyncio.to_thread(command.upgrade, config, "head")
        async with engine.connect() as connection:
            about = (await connection.execute(text("SELECT about FROM site_settings"))).scalar()
            leagues = dict((await connection.execute(text("SELECT slug, about FROM league"))).all())
        assert about["board"][2]["name"] == "Tom Lukas Voigt"
        assert leagues["junioren-liga"]["intro"]["en"].startswith("The talent school")
        assert leagues["own-league"] is None, "a league the association never had gets none"

        await asyncio.to_thread(command.downgrade, config, "0011_personal_token")
        async with engine.begin() as connection:
            await connection.execute(text("DELETE FROM league"))
        await asyncio.to_thread(command.upgrade, config, "head")
        async with engine.connect() as connection:
            assert (
                await connection.execute(text("SELECT count(*) FROM site_settings"))
            ).scalar() == 0
    finally:
        await engine.dispose()
