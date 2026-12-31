"""Sending the site's emails — login codes and club invitations.

Intentionally behind a narrow interface: in development the code goes to the log, in
production it goes via SMTP. Anyone trying the application locally should be able to log in
without setting up a mail server.
"""

from __future__ import annotations

import asyncio
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from typing import NamedTuple

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.i18n import Locale
from app.models import SiteSettings

logger = logging.getLogger(__name__)


class MailError(Exception):
    """The message could not be handed to the mail server — wraps the underlying
    smtplib/network error so callers don't need to know smtplib's exception zoo."""


# Mails go out in **German** unless the caller knows the reader's language (decided
# 2026-10-28): the site's readers are German clubs and sailors, and a mail — unlike a page —
# has no language switcher. English is the second variant, from the same catalog.
MAIL_LOCALE: Locale = "de"

# A mail is a Jinja2 template per language, `app/templates/mail/<lang>/<name>.txt`
# (decided 2026-10-28 — what Python mail code commonly does; short sentences stay in the
# `app/locales/` catalogs). Each extends its language's `_base.txt`, which is the footer
# every mail ends with, and fills the blocks `subject`, `reason` (completing "You receive
# this email because …") and `body`. Plain text, so nothing is escaped; an undefined
# value raises rather than leaving a hole in a mail. `tests/unit/test_mail.py` holds both
# languages to the same templates and the same variables.
TEMPLATES = Path(__file__).parent / "templates" / "mail"
_env = Environment(
    loader=FileSystemLoader(TEMPLATES),
    undefined=StrictUndefined,
    autoescape=False,
    trim_blocks=True,
    keep_trailing_newline=True,
)


class Mail(NamedTuple):
    subject: str
    body: str
    #: The name a mail program shows for the sender — the site's (`Sender.from_name`).
    from_name: str = ""


class Sender(NamedTuple):
    """Who a mail comes from — the site's settings row (Story A-16), so the same code
    sends the association's mails and a club's. Never a name in a template."""

    #: The row's full name — the footer's first line.
    name: str
    #: The row's short name — the site in a sentence (*Ihr Anmeldecode für …*).
    short_name: str
    #: The postal address after the name, one line: ``c/o … · Street 1 · 12345 Town``.
    address: str
    #: Where a reader writes to a person.
    contact: str
    #: The name a mail program shows for the sending address.
    from_name: str


def sender_of(row: SiteSettings) -> Sender:
    """The row as a mail's sender. A site without a row yet — a fresh installation — is
    named by its address (`SBL_SITE_URL`'s host) until its admin writes one."""
    host = settings.site_host
    name = row.name or row.short_name or host
    short_name = row.short_name or name
    lines = [line.strip() for line in (row.address or "").splitlines() if line.strip()]
    # The address usually starts with the name the footer's first line already says.
    if lines and lines[0] == name:
        lines = lines[1:]
    return Sender(
        name=name,
        short_name=short_name,
        address=" · ".join(lines),
        contact=settings.mail_contact or row.contact_email or settings.mail_sender,
        from_name=settings.mail_from_name or short_name,
    )


async def site_sender(session: AsyncSession | None = None) -> Sender:
    """The site's sender, read from its settings row — in ``session``, or in one of its
    own (a mail is sent after the request's work is done)."""
    from app.services import site

    if session is not None:
        return sender_of(await site.settings(session))
    from app.db import SessionLocal

    async with SessionLocal() as own:
        return sender_of(await site.settings(own))


def render_mail(
    name: str, locale: Locale = MAIL_LOCALE, /, *, by: Sender, **values: object
) -> Mail:
    """Mail ``name`` in ``locale``, filled with ``values`` and the footer's own: who sends
    it (``by``), the contact address, the site's address."""
    template = _env.get_template(f"{locale}/{name}.txt")
    context = template.new_context(
        {
            "contact": by.contact,
            "site": settings.site_url,
            "site_name": by.short_name,
            "sender_name": by.name,
            "sender_address": by.address,
            **values,
        }
    )
    subject = "".join(template.blocks["subject"](context)).strip()
    return Mail(subject, template.render(context.get_all()), by.from_name)


async def _render(name: str, locale: Locale, /, **values: object) -> Mail:
    return render_mail(name, locale, by=await site_sender(), **values)


async def send_login_code(email: str, code: str, locale: Locale = MAIL_LOCALE) -> None:
    mail = await _render("login_code", locale, code=code, minutes=settings.otp_lifetime_minutes)
    await _deliver(email, mail, what="login code", secret=code)


async def send_invitation(
    email: str,
    *,
    club: str,
    inviter: str,
    first_name: str,
    link: str,
    locale: Locale = MAIL_LOCALE,
) -> None:
    """Story V-16: the club's invitation to an account — the link creates it and makes
    the reader a member of ``club``. Names the club and who invited, as the story asks."""
    mail = await _render(
        "invitation",
        locale,
        club=club,
        inviter=inviter,
        first_name=first_name,
        link=link,
        days=settings.invitation_lifetime_days,
    )
    await _deliver(email, mail, what="invitation link", secret=link)


def jury_invitation(
    email: str,
    *,
    name: str,
    organizer: str,
    events: list[str],
    note: str | None,
    link: str,
    locale: Locale = MAIL_LOCALE,
    by: Sender,
) -> Outgoing:
    """Story JU-3: one mail per judge, naming every event newly asked — sent with the
    others of the same step by :func:`send_all`; ``by`` is the site (:func:`site_sender`,
    read once for the batch)."""
    mail = render_mail(
        "jury_invitation",
        locale,
        by=by,
        name=name,
        organizer=organizer,
        events=events,
        note=note,
        link=link,
    )
    return Outgoing(email, mail, what="jury request", secret=link)


async def send_jury_approval(
    email: str, *, name: str, organizer: str, event: str, link: str, locale: Locale = MAIL_LOCALE
) -> None:
    """Story JU-5: the judge is on the event's jury."""
    mail = await _render(
        "jury_approved", locale, name=name, organizer=organizer, event=event, link=link
    )
    await _deliver(email, mail, what="jury approval", secret=link)


def jury_message(
    email: str,
    *,
    name: str,
    organizer: str,
    subject: str,
    text: str,
    event: str | None = None,
    locale: Locale = MAIL_LOCALE,
    by: Sender,
) -> Outgoing:
    """Stories JU-3, JU-6: the jury organizer writes to a judge — as one of the pool, or,
    naming ``event``, as one of that event's jury; sent with the others by
    :func:`send_all`; ``by`` is the site (:func:`site_sender`)."""
    mail = render_mail(
        "jury_message",
        locale,
        by=by,
        name=name,
        organizer=organizer,
        subject=subject,
        text=text,
        event=event,
    )
    return Outgoing(email, mail, what="jury message", secret=subject)


async def send_feedback(
    email: str,
    *,
    category: str,
    message: str,
    link: str,
    sender: str,
    sender_email: str,
    sent_at: str,
    locale_shown: str,
    app_version: str,
    viewport: str,
    user_agent: str,
    locale: Locale = MAIL_LOCALE,
) -> None:
    """Story A-15: a new feedback, to each of the site's ``feedback_receiver``s."""
    mail = await _render(
        "feedback",
        locale,
        category=category,
        message=message,
        link=link,
        sender=sender,
        sender_email=sender_email,
        sent_at=sent_at,
        locale_shown=locale_shown,
        app_version=app_version,
        viewport=viewport,
        user_agent=user_agent,
    )
    await _deliver(email, mail, what="feedback", secret=link)


class Outgoing(NamedTuple):
    """One rendered mail and its addressee — what :func:`send_all` sends. ``what`` names
    it in the log; ``secret`` (the code, the link) is logged instead without a server."""

    email: str
    mail: Mail
    what: str
    secret: str


async def _deliver(email: str, mail: Mail, *, what: str, secret: str) -> None:
    """Hands one mail to SBL_SMTP_HOST — :func:`send_all` with one."""
    await send_all([Outgoing(email, mail, what, secret)])


async def send_all(outgoing: list[Outgoing]) -> None:
    """Hands the mails of one action to SBL_SMTP_HOST over **one** connection, in one
    thread — asking twenty judges opened twenty before, 10–20 s inside the request.
    Without a server each ``secret`` is logged instead, so the site works locally; it is
    the log record's last argument, which is what the tests read.

    One mail refused does not stop the others: each outcome is logged, and a
    :class:`MailError` is raised after the batch when any failed (a connection that
    cannot be opened fails them all)."""
    if not outgoing:
        return
    if not settings.smtp_host:
        # No mail server configured: the secret goes to the log instead. Intended for
        # development — in production SBL_SMTP_HOST must be set.
        for out in outgoing:
            logger.warning(
                "No SMTP configured. The %s for %s is: %s", out.what, out.email, out.secret
            )
        return

    messages = []
    for out in outgoing:
        message = EmailMessage()
        message["Subject"] = out.mail.subject
        message["From"] = formataddr((out.mail.from_name, settings.mail_sender))
        message["To"] = out.email
        message.set_content(out.mail.body)
        messages.append(message)

    # Silent on success and on failure alike before this: there was no way to tell, short
    # of reading someone's inbox, whether SBL_SMTP_* actually works. Log both outcomes —
    # this is what "did the mail go out?" is checked against (`compose.sh logs api`).
    try:
        # smtplib is blocking; run in a thread to keep the event loop free.
        failures = await asyncio.to_thread(_send, messages)
    except Exception as exc:
        failures = [exc] * len(messages)
    where = (settings.smtp_host, settings.smtp_port)
    for out, failure in zip(outgoing, failures, strict=True):
        if failure is None:
            logger.info("The %s email was sent to %s via %s:%s", out.what, out.email, *where)
        else:
            logger.error(
                "Sending the %s email to %s via %s:%s failed: %s",
                out.what,
                out.email,
                *where,
                failure,
            )
    if failed := [f for f in failures if f is not None]:
        raise MailError(str(failed[0])) from failed[0]


def _connect() -> smtplib.SMTP:
    """A connection to SBL_SMTP_HOST, encrypted and signed in — what a send starts with."""
    # Implicit TLS (smtp_ssl, typically port 465) encrypts from the first byte and needs
    # its own connection class; STARTTLS (typically port 587) upgrades a plaintext one.
    # Passing an explicit `ssl.create_default_context()` rather than smtplib's own default
    # ensures certificate and hostname verification actually happen.
    if settings.smtp_ssl:
        context = ssl.create_default_context()
        smtp: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=15, context=context
        )
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
    try:
        if settings.smtp_starttls and not settings.smtp_ssl:
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
    except Exception:
        smtp.close()
        raise
    return smtp


def _send(messages: list[EmailMessage]) -> list[Exception | None]:
    """Sends each over one connection; what each one's sending raised, or ``None``."""
    failures: list[Exception | None] = []
    with _connect() as smtp:
        for message in messages:
            try:
                smtp.send_message(message)
                failures.append(None)
            except smtplib.SMTPServerDisconnected as exc:  # the rest cannot go either
                failures += [exc] * (len(messages) - len(failures))
                break
            except Exception as exc:  # one address refused — the others still go
                failures.append(exc)
    return failures


def main() -> None:
    """Test the mail settings: connect, encrypt and sign in, then stop — or, with
    `--send`, also send a login mail with the code 000000.

        python -m app.mail                       # connection test, sends nothing
        python -m app.mail --send you@example.com
        deploy/compose/compose.sh exec api python -m app.mail
    """
    import argparse

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--send", metavar="ADDRESS", help="also send a test login mail there")
    args = parser.parse_args()
    if not settings.smtp_host:
        raise SystemExit("SBL_SMTP_HOST is not set: login codes go to the log.")
    where = f"{settings.smtp_host}:{settings.smtp_port} as {settings.smtp_user or '(no login)'}"
    try:
        _connect().quit()
    except Exception as exc:
        raise SystemExit(f"Connection to {where} failed: {exc}") from exc
    print(f"Connected to {where}: encrypted and signed in.")
    if args.send:
        asyncio.run(send_login_code(args.send, "000000"))
        print(f"Test mail sent from {settings.mail_sender} to {args.send}.")


if __name__ == "__main__":
    main()
