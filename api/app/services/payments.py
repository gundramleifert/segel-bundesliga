"""Paying through the bank (Stories F-7, F-4): a club's account, the payment run that
turns approved claims into one SEPA file, the bank's answer, and the spreadsheets.

The site never talks to the bank. The file goes *to* the bank through the treasurer's own
online banking, which asks for its TAN as for any batch — no bank login is stored here.
The libraries do the formats: ``sepaxml`` writes pain.001.001.09 and validates it against
the XSD, ``schwifty`` checks IBANs and finds BICs, ``openpyxl`` writes the spreadsheets.
"""

from __future__ import annotations

import asyncio
import io
import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal

import segno.helpers
from openpyxl import Workbook
from openpyxl.utils import get_column_letter
from schwifty import IBAN
from schwifty.exceptions import SchwiftyException
from sepaxml import SepaTransfer
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import authz
from app.models import (
    ClaimStatus,
    ClubBankAccount,
    ExpenseClaim,
    Payment,
    PaymentClaim,
    PaymentMethod,
    PaymentRun,
    PaymentStatus,
)
from app.models.auth import ObjectType, Relation, User
from app.problems import Problem
from app.services.audit import EntityType, audit
from app.services.expenses import may_pay_for, own_claim, require_decider

#: The format German banks take since the SEPA 2025 changes (DK data format 3.7+).
SEPA_SCHEMA = "pain.001.001.09"
#: SEPA's remittance line: at most 140 characters.
REMITTANCE_MAX = 140


# ---------------------------------------------------------------------- who


def require_pay_for(user: User, club_id: int) -> None:
    if not may_pay_for(user, club_id):
        raise Problem(
            403,
            "club-money-forbidden",
            "Only the club's treasurer handles its account and payments.",
        )


# ---------------------------------------------------------------------- reading


async def club_account(session: AsyncSession, club_id: int) -> ClubBankAccount | None:
    return (
        await session.execute(select(ClubBankAccount).where(ClubBankAccount.club_id == club_id))
    ).scalar_one_or_none()


async def load_run(session: AsyncSession, run_id: int) -> PaymentRun:
    run = (
        await session.execute(
            select(PaymentRun)
            .where(PaymentRun.id == run_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if run is None:
        raise Problem(404, "payment-run-not-found", "No such payment run.")
    return run


async def open_runs(session: AsyncSession, user: User) -> list[PaymentRun]:
    """Runs still waiting for the bank, of every club this person pays for."""
    stmt = select(PaymentRun).order_by(PaymentRun.id.desc())
    if not authz.check(user, Relation.ADMIN):
        # The clubs whose treasurer (or admin) this person is — the site's admin pays for
        # every club. `may_pay_for` still has the last word.
        clubs = authz.list_objects(user, Relation.TREASURER, ObjectType.CLUB)
        if not clubs:
            return []
        stmt = stmt.where(PaymentRun.payer_club_id.in_(clubs))
    runs = (await session.execute(stmt)).scalars().all()
    return [run for run in runs if run.open and may_pay_for(user, run.payer_club_id)]


async def open_runs_by_club(session: AsyncSession, club_ids: list[int]) -> dict[int, int]:
    """How many runs of each of these clubs hold a payment still issued — the file went to
    the bank, the statement has not booked it (F-7): a run that is ``open``."""
    if not club_ids:
        return {}
    rows = await session.execute(
        select(PaymentRun.payer_club_id, func.count(func.distinct(PaymentRun.id)))
        .join(Payment, Payment.run_id == PaymentRun.id)
        .where(PaymentRun.payer_club_id.in_(club_ids), Payment.status == PaymentStatus.ISSUED)
        .group_by(PaymentRun.payer_club_id)
    )
    return {club_id: count for club_id, count in rows.all()}


async def claims_of(session: AsyncSession, claim_ids: set[int]) -> dict[int, ExpenseClaim]:
    if not claim_ids:
        return {}
    rows = (
        await session.execute(select(ExpenseClaim).where(ExpenseClaim.id.in_(claim_ids)))
    ).scalars()
    return {claim.id: claim for claim in rows}


# ---------------------------------------------------------------------- the run


async def create_run(
    session: AsyncSession,
    user: User,
    club_id: int,
    *,
    claim_ids: list[int] | None,
    execution_date: date | None,
) -> PaymentRun:
    """One run over the chosen approved claims — by default every one with something
    open — and one ``issued`` payment per payee and IBAN."""
    require_pay_for(user, club_id)
    account = await club_account(session, club_id)
    if account is None:
        raise Problem(
            409,
            "club-bank-account-missing",
            "Save the account the club pays from first.",
        )

    if claim_ids is None:
        candidates = (
            (
                await session.execute(
                    select(ExpenseClaim)
                    .where(
                        ExpenseClaim.payer_club_id == club_id,
                        ExpenseClaim.status == ClaimStatus.APPROVED,
                    )
                    .order_by(ExpenseClaim.id)
                )
            )
            .scalars()
            .all()
        )
        # Left to choose, the run leaves out what this person may not pay themselves.
        chosen = [c for c in candidates if c.open_cents > 0 and c.claimant_user_id != user.id]
    else:
        found = await claims_of(session, set(claim_ids))
        chosen = []
        for claim_id in dict.fromkeys(claim_ids):
            claim = found.get(claim_id)
            if claim is None or claim.payer_club_id != club_id or claim.open_cents <= 0:
                raise Problem(
                    422,
                    "claim-not-payable",
                    "Only an approved claim of this club with something left open is paid.",
                    claim_id=claim_id,
                )
            if claim.claimant_user_id == user.id:
                raise own_claim()
            chosen.append(claim)
    if not chosen:
        raise Problem(422, "payment-run-empty", "There is nothing to pay.")

    day = execution_date or date.today()
    run = PaymentRun(
        payer_club_id=club_id,
        created_by_user_id=user.id,
        execution_date=day,
        message_id=f"SBL-{uuid.uuid4().hex[:28]}",
        debtor_name=account.holder,
        debtor_iban=account.iban,
        debtor_bic=account.bic,
    )
    session.add(run)

    by_payee: dict[tuple[int | None, str], list[ExpenseClaim]] = defaultdict(list)
    for claim in chosen:
        assert claim.iban is not None  # copied at submission (Story F-2)
        by_payee[(claim.claimant_user_id, claim.iban)].append(claim)
    for (payee_id, iban), claims in by_payee.items():
        payment = Payment(
            payer_club_id=club_id,
            payee_user_id=payee_id,
            payee_name=claims[0].payee_name or claims[0].claimant_name,
            iban=iban,
            amount_cents=sum(claim.approved_cents for claim in claims),
            status=PaymentStatus.ISSUED,
            method=PaymentMethod.SEPA_FILE,
            reference=remittance(claims),
            issued_by_user_id=user.id,
            issued_on=day,
        )
        for claim in claims:
            payment.links.append(PaymentClaim(claim=claim))
            audit(session, EntityType.EXPENSE_CLAIM, claim.id, "issued", user)
        run.payments.append(payment)
    await flush_payment(session)
    # The file is made once and kept: what the bank got is what a download gives later.
    run.sepa_xml = await sepa_file(run)
    audit(session, EntityType.PAYMENT_RUN, run.id, "created", user, claims=len(chosen))
    return run


def remittance(claims: list[ExpenseClaim]) -> str:
    """The line the payee reads on their statement: every claim's number first — so a
    long list still names them all — then the first title."""
    ids = " ".join(f"C-{c.id}" for c in claims)
    return f"{ids} {claims[0].title}"[:REMITTANCE_MAX].strip()


class _RunTransfer(SepaTransfer):
    """``SepaTransfer`` with the run's message id instead of a fresh random one.

    The library writes the group header — message id included — inside its constructor,
    so assigning ``msg_id`` afterwards changes nothing in the file (docs/gotchas). The id
    is set here, just before the header is written.
    """

    def __init__(self, config: dict, message_id: str) -> None:
        self._message_id = message_id
        super().__init__(config, schema=SEPA_SCHEMA, clean=True)

    def _create_header(self) -> None:
        self.msg_id = self._message_id
        super()._create_header()


async def sepa_file(run: PaymentRun) -> bytes:
    """The run as pain.001.001.09, validated against its XSD by ``sepaxml``. Every
    payment the run issued is in it, whatever became of it since: the file is what was
    sent, and its message id is the run's, so a bank refuses it a second time.

    The rows are read here; writing and validating the XML is CPU work and runs in a
    thread on plain dicts, never on the session."""
    config = {
        "name": run.debtor_name,
        "IBAN": run.debtor_iban,
        "batch": True,
        "currency": "EUR",
    }
    if run.debtor_bic:
        config["BIC"] = run.debtor_bic
    transfers = []
    for payment in run.payments:
        assert payment.iban is not None
        transfers.append(
            {
                "name": payment.payee_name,
                "IBAN": payment.iban,
                "amount": payment.amount_cents,
                "execution_date": run.execution_date,
                "description": payment.reference or "",
                "endtoend_id": f"SBL-P-{payment.id}",
            }
        )
    return await asyncio.to_thread(_export_sepa, config, run.message_id, transfers)


def _export_sepa(config: dict, message_id: str, transfers: list[dict]) -> bytes:
    transfer = _RunTransfer(config, message_id)
    for entry in transfers:
        transfer.add_payment(entry)
    return transfer.export(validate=True)


# ---------------------------------------------------------------------- one claim by phone


async def girocode_svg(session: AsyncSession, user: User, claim: ExpenseClaim) -> bytes:
    """One claim as a GiroCode — the EPC QR code a banking app turns into a filled-in
    transfer (Story F-8), drawn by ``segno``. The bank data are the claim's copy of the
    claimant's account; amount and line are the claim's, the same line a run writes.

    Handing it out **issues** the transfer (decided 2026-11-11): the claim leaves the
    next run, so a code scanned and paid while nobody marked it paid is not paid a second
    time by the SEPA file. "Mark as paid" confirms it, "Not paid" takes it back. Asked
    again, the same code comes back."""
    if claim.claimant_user_id == user.id:
        raise own_claim()
    payment = claim.unconfirmed_payment
    if payment is None:
        if claim.open_cents <= 0 or claim.iban is None:
            raise Problem(
                422,
                "claim-not-payable",
                "Only an approved claim with something left open is paid.",
                claim_id=claim.id,
            )
        payment = issue(
            claim,
            user,
            status=PaymentStatus.ISSUED,
            method=PaymentMethod.TRANSFER,
            reference=remittance([claim]),
            on=date.today(),
        )
        session.add(payment)
        await flush_payment(session)
        audit(session, EntityType.EXPENSE_CLAIM, claim.id, "issued", user, method="girocode")
    assert payment.iban is not None
    qr = segno.helpers.make_epc_qr(
        name=payment.payee_name,
        iban=payment.iban,
        amount=Decimal(payment.amount_cents) / 100,
        text=payment.reference or "",
        bic=_bic(payment.iban),
        encoding=1,  # UTF-8: a payee called Jürgen stays Jürgen
    )
    out = io.BytesIO()
    qr.save(out, kind="svg", scale=4, border=2)
    return out.getvalue()


# ---------------------------------------------------------------------- one claim by hand


async def pay(
    session: AsyncSession,
    user: User,
    claim: ExpenseClaim,
    *,
    paid_on: date | None,
    reference: str | None,
    method: PaymentMethod,
) -> Payment:
    """ "Mark as paid" (Story F-4): the transfer the decider made in their own banking. A
    GiroCode handed out for it is that transfer, now settled; otherwise one settled
    payment over the approved total."""
    require_decider(user, claim)
    if claim.status != ClaimStatus.APPROVED:
        raise Problem(409, "claim-not-approved", "Only an approved claim is paid.")
    day = paid_on or date.today()
    pending = claim.unconfirmed_payment
    if pending is not None:
        pending.status = PaymentStatus.SETTLED
        pending.settled_on = day
        if reference:
            pending.reference = reference
        audit(
            session,
            EntityType.EXPENSE_CLAIM,
            claim.id,
            "paid",
            user,
            amount_cents=pending.amount_cents,
        )
        return pending
    payment = issue(
        claim,
        user,
        status=PaymentStatus.SETTLED,
        method=method,
        reference=reference or claim.title[:140],
        on=day,
    )
    payment.settled_on = day
    session.add(payment)
    await flush_payment(session)
    audit(
        session, EntityType.EXPENSE_CLAIM, claim.id, "paid", user, amount_cents=payment.amount_cents
    )
    return payment


def issue(
    claim: ExpenseClaim,
    user: User,
    *,
    status: PaymentStatus,
    method: PaymentMethod,
    reference: str,
    on: date,
) -> Payment:
    """A payment over one claim's approved total — refused when one is already live."""
    if claim.open_cents <= 0:
        raise Problem(409, "claim-already-paid", "Nothing is left to pay on this claim.")
    assert claim.payer_club_id is not None
    payment = Payment(
        payer_club_id=claim.payer_club_id,
        payee_user_id=claim.claimant_user_id,
        payee_name=claim.payee_name or claim.claimant_name,
        iban=claim.iban,
        amount_cents=claim.approved_cents,
        status=status,
        method=method,
        reference=reference,
        issued_by_user_id=user.id,
        issued_on=on,
    )
    payment.links.append(PaymentClaim(claim=claim))
    return payment


async def flush_payment(session: AsyncSession) -> None:
    """Writes a new payment now, so a second live payment of the same claim — two
    screens, a double click, a run made meanwhile — is the database's refusal, answered
    as one."""
    try:
        await session.flush()
    except IntegrityError as error:
        await session.rollback()
        raise Problem(409, "claim-already-paid", "Nothing is left to pay on this claim.") from error


async def unpay(session: AsyncSession, user: User, claim: ExpenseClaim, reason: str) -> Payment:
    """Takes back a payment made outside a run — a "Mark as paid" in error, a GiroCode
    nobody transferred (Story F-4). The payment is kept as ``failed``, audited, and the
    claim is open again. A run's payment comes back through the run (`fail`)."""
    require_decider(user, claim)
    payment = claim.payment
    if payment is None:
        raise Problem(409, "claim-not-paid", "The claim has no payment to take back.")
    if payment.run_id is not None:
        raise Problem(
            409,
            "payment-in-run",
            "A payment in a SEPA run comes back through the run.",
            run_id=payment.run_id,
        )
    await fail(session, user, payment, reason)
    audit(session, EntityType.EXPENSE_CLAIM, claim.id, "unpaid", user, reason=reason)
    return payment


async def fail(session: AsyncSession, user: User, payment: Payment, reason: str) -> None:
    """The one way a payment ends that is not settlement: the bank refused or returned
    it, or it was never made. Kept as it is; its claims are open again."""
    if payment.status not in (PaymentStatus.ISSUED, PaymentStatus.SETTLED):
        raise Problem(
            409,
            "payment-not-failable",
            "Only an issued or booked payment can come back.",
            detail=f"The payment is {payment.status}.",
        )
    payment.status = PaymentStatus.FAILED
    payment.failure_reason = reason
    # Loaded here: reached through a claim, the payment's own links are not.
    await session.refresh(payment, attribute_names=["links"])
    for link in payment.links:
        link.active = False
    audit(session, EntityType.PAYMENT, payment.id, "failed", user, reason=reason)


# ---------------------------------------------------------------------- the bank's answer


def settle_run(session: AsyncSession, user: User, run: PaymentRun, on: date | None) -> None:
    """ "Booked": every payment of the run still ``issued`` is ``settled``."""
    require_pay_for(user, run.payer_club_id)
    day = on or date.today()
    for payment in run.payments:
        if payment.status == PaymentStatus.ISSUED:
            payment.status = PaymentStatus.SETTLED
            payment.settled_on = day
    audit(session, EntityType.PAYMENT_RUN, run.id, "settled", user)


async def fail_payment(session: AsyncSession, user: User, payment: Payment, reason: str) -> None:
    """A transfer the bank refused or returned — also after it was booked. Kept as it
    is; its claims are open again and go into the next run (Story F-4)."""
    require_pay_for(user, payment.payer_club_id)
    await fail(session, user, payment, reason)


# ---------------------------------------------------------------------- spreadsheets

RUN_COLUMNS = [
    "Payment", "Claim", "Title", "Event / club", "Claimant", "Payee", "IBAN", "BIC",
    "Amount (EUR)", "Remittance", "Execution date", "Status",
]  # fmt: skip

BOOK_COLUMNS = [
    "Claim", "Submitted", "Claimant", "Event / club", "Title", "Date", "Until", "Kind",
    "Description", "km", "Amount (EUR)", "Status", "Decided",
    "Note", "Payment state", "Paid (EUR)",
]  # fmt: skip


async def run_workbook(session: AsyncSession, run: PaymentRun) -> bytes:
    """The run, one row per claim — for the books, or a bank that takes no XML."""
    # Loaded here, not through ``link.claim``: that relationship is lazy, and a lazy
    # load in async code fails outright (MissingGreenlet) instead of querying.
    claims = await claims_of(session, {c for p in run.payments for c in p.claim_ids})
    rows = []
    for payment in run.payments:
        for claim_id in payment.claim_ids:
            claim = claims[claim_id]
            rows.append([
                f"P-{payment.id}", f"C-{claim.id}", claim.title, _target(claim),
                claim.claimant_name, payment.payee_name, payment.iban, _bic(payment.iban),
                claim.approved_cents / 100, payment.reference, run.execution_date,
                payment.status,
            ])  # fmt: skip
    return await asyncio.to_thread(
        _workbook, "Payment run", RUN_COLUMNS, rows, money={"Amount (EUR)"}
    )


async def book_workbook(claims: list[ExpenseClaim]) -> bytes:
    """A year's claims of a club, one row per item — what a cash audit asks for."""
    rows = []
    for claim in claims:
        for item in claim.items:
            rows.append([
                f"C-{claim.id}", _day(claim.submitted_at), claim.claimant_name,
                _target(claim), claim.title, item.incurred_on, item.incurred_until, item.kind,
                item.description, item.distance_km, item.amount_cents / 100,
                claim.status, _day(claim.decided_at), claim.decision_note,
                claim.payment_state, None,
            ])  # fmt: skip
        if rows and claim.items:
            # The paid total belongs to the claim, not to an item: on its first row.
            rows[-len(claim.items)][-1] = claim.paid_cents / 100
    money = {"Amount (EUR)", "Paid (EUR)"}
    return await asyncio.to_thread(_workbook, "Claims", BOOK_COLUMNS, rows, money=money)


async def claims_for_books(session: AsyncSession, club_id: int, year: int) -> list[ExpenseClaim]:
    """Every claim the club pays that was submitted in this year. A draft has no payer
    yet and is the claimant's own, so it is never in the books."""
    return list(
        (
            await session.execute(
                select(ExpenseClaim)
                .where(
                    ExpenseClaim.payer_club_id == club_id,
                    # A claim changed after submission is a draft again, its payer and
                    # submission date still set (`expenses.changed`) — not yet the books'.
                    ExpenseClaim.status != ClaimStatus.DRAFT,
                    ExpenseClaim.submitted_at >= datetime(year, 1, 1, tzinfo=UTC),
                    ExpenseClaim.submitted_at < datetime(year + 1, 1, 1, tzinfo=UTC),
                )
                .order_by(ExpenseClaim.submitted_at, ExpenseClaim.id)
            )
        ).scalars()
    )


def _workbook(title: str, columns: list[str], rows: list[list], *, money: set[str]) -> bytes:
    """openpyxl on plain values — CPU work, run in a thread by its callers."""
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    sheet.title = title
    sheet.append(columns)
    for row in rows:
        sheet.append([str(v) if hasattr(v, "value") else v for v in row])
    for index, name in enumerate(columns, start=1):
        letter = get_column_letter(index)
        sheet.column_dimensions[letter].width = max(12, len(name) + 2)
        if name in money:
            for cell in sheet[letter][1:]:
                cell.number_format = "#,##0.00"
    sheet.freeze_panes = "A2"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _target(claim: ExpenseClaim) -> str:
    if claim.event is not None:
        return claim.event.title
    return claim.club.name if claim.club is not None else ""


def _bic(iban: str | None) -> str | None:
    """Not stored on a claim — derived from the IBAN where the bank register knows it."""
    if not iban:
        return None
    try:
        bic = IBAN(iban).bic
    except SchwiftyException:
        return None
    return str(bic) if bic is not None else None


def _day(moment: datetime | None) -> date | None:
    return moment.date() if moment is not None else None
