"""Every mail the site sends is a template per language, ends with the same footer, and
is German by default (`app/mail.py`)."""

import pytest
from jinja2 import meta

from app.config import settings
from app.i18n import DEFAULT_LOCALE, LOCALES
from app.mail import TEMPLATES, Sender, _env, render_mail, sender_of
from app.models import SiteSettings

#: A site's sender as its settings row gives it (`app/mail.py::sender_of`).
SENDER = Sender(
    name="Example Sailing Club e. V.",
    short_name="ESC",
    address="Harbour Road 1 · 00000 Example Town",
    contact="board@example.com",
    from_name="ESC",
)

MAILS = sorted(p.stem for p in (TEMPLATES / DEFAULT_LOCALE).glob("*.txt"))


def _variables(locale: str, name: str) -> set[str]:
    source = (TEMPLATES / locale / f"{name}.txt").read_text("utf-8")
    return meta.find_undeclared_variables(_env.parse(source))


def test_the_footer_says_who_sends_why_and_where_to_write():
    mail = render_mail("login_code", by=SENDER, code="123456", minutes=10)
    assert mail.subject == "Ihr Anmeldecode für ESC"
    body, _, footer = mail.body.partition("\n-- \n")
    assert body.startswith("Hallo,\n") and "123456" in body
    assert body.endswith("nichts.\n"), "the signature delimiter is `-- ` on a line of its own"
    assert footer.startswith("Example Sailing Club e. V.\nHarbour Road 1 · 00000 Example Town\n")
    assert "Sie erhalten diese E-Mail, weil auf unserer Website ein Anmeldecode" in footer
    assert "board@example.com" in footer
    assert f"{settings.site_url}/privacy" in footer
    assert f"{settings.site_url}/legal-notice" in footer


def test_english_when_the_caller_knows_the_reader_reads_english():
    mail = render_mail("login_code", "en", by=SENDER, code="123456", minutes=10)
    assert "You receive this email because a login code" in mail.body
    assert "Legal notice" in mail.body


@pytest.mark.parametrize("locale", [loc for loc in LOCALES if loc != DEFAULT_LOCALE])
def test_every_mail_exists_in_every_language_with_the_same_variables(locale):
    translated = sorted(p.stem for p in (TEMPLATES / locale).glob("*.txt"))
    assert translated == MAILS
    for name in MAILS:
        assert _variables(locale, name) == _variables(DEFAULT_LOCALE, name), name


def test_a_missing_value_raises_rather_than_leaving_a_hole():
    with pytest.raises(Exception, match="link"):
        render_mail("invitation", by=SENDER, club="KYC", inviter="A", first_name="B", days=14)


def test_the_sender_is_the_site_s_row_unless_configured(monkeypatch):
    """A-16: the footer and the sender's name are the row's; the configuration only
    overrides them, and names no site of its own."""
    row = SiteSettings(
        name="Example Sailing Club e. V.",
        short_name="ESC",
        address="Example Sailing Club e. V.\nHarbour Road 1\n00000 Example Town",
        contact_email="board@example.com",
    )
    monkeypatch.setattr(settings, "mail_from_name", "")
    monkeypatch.setattr(settings, "mail_contact", "")
    assert sender_of(row) == SENDER, "the address's first line is the name, said once"
    monkeypatch.setattr(settings, "mail_from_name", "Configured")
    assert sender_of(row).from_name == "Configured"
    # A fresh installation without a row is named by its address.
    monkeypatch.setattr(settings, "site_url", "https://www.example.org")
    assert sender_of(SiteSettings(name="", short_name="")).name == "example.org"


def test_the_sending_address_is_the_site_s_host_unless_configured(monkeypatch):
    """A-16: `config.py` names no site — the sending address follows `SBL_SITE_URL`."""
    monkeypatch.setattr(settings, "mail_from", "")
    monkeypatch.setattr(settings, "site_url", "https://www.example.org")
    assert settings.mail_sender == "website@example.org"
    monkeypatch.setattr(settings, "site_url", "http://localhost:5173")
    assert settings.mail_sender == "website@localhost"
    monkeypatch.setattr(settings, "mail_from", "post@example.org")
    assert settings.mail_sender == "post@example.org"
