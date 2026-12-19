"""Kueri dan perhitungan Buku Besar per akun."""

from decimal import Decimal
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.database.models.account import Account
from app.database.models.branch import Branch
from app.database.models.enums import JournalType, NormalBalance
from app.database.models.journal import POSTED_JOURNAL_FILTER, Journal, JournalDetail
from app.services.branches.schemas import BranchSummary
from app.services.ledger.schemas import (
    LedgerAccount,
    LedgerEntry,
    LedgerPagination,
    LedgerPeriod,
    LedgerQuery,
    LedgerResponse,
    LedgerSummary,
    amount,
)


class LedgerAccountNotFoundError(Exception):
    pass


def _net(debit: Decimal, credit: Decimal) -> Decimal:
    return (debit or Decimal("0")) - (credit or Decimal("0"))


def _display_balance(net: Decimal, normal: NormalBalance) -> tuple[Decimal, NormalBalance | None]:
    if net == 0:
        return Decimal("0.00"), None
    value = net if normal == NormalBalance.DEBIT else -net
    side = NormalBalance.DEBIT if value > 0 else NormalBalance.CREDIT
    return value, side


def _base_rows(account: Account):
    return (
        select(JournalDetail, Journal, Account)
        .join(Journal, and_(Journal.id == JournalDetail.journal_id, Journal.branch_id == JournalDetail.branch_id))
        .join(Account, and_(Account.id == JournalDetail.account_id, Account.branch_id == JournalDetail.branch_id))
        .where(
            JournalDetail.branch_id == account.branch_id,
            JournalDetail.account_id == account.id,
            POSTED_JOURNAL_FILTER,
        )
    )


def _opening_condition(query: LedgerQuery):
    return or_(
        Journal.tanggal < query.date_from,
        and_(Journal.tanggal == query.date_from, Journal.jenis_jurnal == JournalType.OPENING),
    )


def _mutation_condition(query: LedgerQuery):
    return and_(
        Journal.tanggal >= query.date_from,
        Journal.tanggal <= query.date_to,
        or_(
            Journal.tanggal > query.date_from,
            Journal.jenis_jurnal != JournalType.OPENING,
        ),
    )


def _order_columns():
    return (
        Journal.tanggal.asc(),
        case((Journal.jenis_jurnal == JournalType.OPENING, 0), else_=1).asc(),
        Journal.id.asc(),
        JournalDetail.line_no.asc(),
    )


def get_ledger(db: Session, query: LedgerQuery, branch: Branch, *, export_all: bool = False) -> LedgerResponse:
    # One read transaction is supplied by the request-scoped Session. All calculations
    # below use the same transaction snapshot on InnoDB's default isolation level.
    account = db.scalar(select(Account).where(
        Account.branch_id == branch.id, Account.kode_akun == query.account_code,
    ))
    if account is None:
        raise LedgerAccountNotFoundError("Akun tidak ditemukan.")

    opening_row = db.execute(
        _base_rows(account).where(_opening_condition(query)).with_only_columns(
            func.coalesce(func.sum(JournalDetail.debit - JournalDetail.kredit), 0)
        )
    ).scalar_one()
    opening_net = Decimal(str(opening_row or 0))

    mutation_filter = _mutation_condition(query)
    totals = db.execute(
        _base_rows(account).where(mutation_filter).with_only_columns(
            func.coalesce(func.sum(JournalDetail.debit), 0),
            func.coalesce(func.sum(JournalDetail.kredit), 0),
            func.count(JournalDetail.id),
        )
    ).one()
    total_debit = Decimal(str(totals[0] or 0))
    total_credit = Decimal(str(totals[1] or 0))
    total_items = int(totals[2] or 0)
    total_pages = (total_items + query.page_size - 1) // query.page_size if total_items else 0

    statement = (
        _base_rows(account)
        .where(mutation_filter)
        .order_by(*_order_columns())
    )
    if not export_all:
        statement = statement.offset((query.page - 1) * query.page_size).limit(query.page_size)
    rows = db.execute(statement).all()

    prior_net = Decimal("0.00")
    if rows and not export_all:
        first_detail, first_journal, _ = rows[0]
        first_priority = case(
            (Journal.jenis_jurnal == JournalType.OPENING, 0), else_=1
        )
        before_first = or_(
            Journal.tanggal < first_journal.tanggal,
            and_(Journal.tanggal == first_journal.tanggal, first_priority < (0 if first_journal.jenis_jurnal == JournalType.OPENING else 1)),
            and_(Journal.tanggal == first_journal.tanggal, first_priority == (0 if first_journal.jenis_jurnal == JournalType.OPENING else 1), Journal.id < first_journal.id),
            and_(Journal.tanggal == first_journal.tanggal, first_priority == (0 if first_journal.jenis_jurnal == JournalType.OPENING else 1), Journal.id == first_journal.id, JournalDetail.line_no < first_detail.line_no),
        )
        prior = db.execute(
            _base_rows(account).where(mutation_filter, before_first).with_only_columns(
                func.coalesce(func.sum(JournalDetail.debit - JournalDetail.kredit), 0)
            )
        ).scalar_one()
        prior_net = Decimal(str(prior or 0))

    running_net = opening_net + prior_net
    entries: list[LedgerEntry] = []
    for detail, journal, _ in rows:
        running_net += _net(detail.debit, detail.kredit)
        balance, side = _display_balance(running_net, account.saldo_normal)
        entries.append(
            LedgerEntry(
                id=detail.id,
                journal_id=journal.id,
                journal_code=journal.nomor_jurnal,
                journal_type=journal.jenis_jurnal,
                line_no=detail.line_no,
                transaction_date=journal.tanggal,
                description=journal.deskripsi,
                debit=amount(detail.debit),
                credit=amount(detail.kredit),
                running_balance=amount(balance),
                running_balance_side=side,
            )
        )

    opening_balance, opening_side = _display_balance(opening_net, account.saldo_normal)
    closing_balance, closing_side = _display_balance(
        opening_net + total_debit - total_credit, account.saldo_normal
    )
    return LedgerResponse(
        branch=BranchSummary.model_validate(branch),
        account=LedgerAccount(
            id=account.id,
            code=account.kode_akun,
            name=account.nama_akun,
            normal_balance=account.saldo_normal,
            status=account.status,
        ),
        period=LedgerPeriod(date_from=query.date_from, date_to=query.date_to),
        summary=LedgerSummary(
            opening_balance=amount(opening_balance),
            opening_balance_side=opening_side,
            total_debit=amount(total_debit),
            total_credit=amount(total_credit),
            closing_balance=amount(closing_balance),
            closing_balance_side=closing_side,
        ),
        entries=entries,
        pagination=LedgerPagination(
            page=query.page,
            page_size=query.page_size,
            total_items=total_items,
            total_pages=total_pages,
        ),
    )
