"""Phase 8 — Ledger list, yearly summary, and CSV/Excel export."""
import csv
import io
from collections import defaultdict
from decimal import Decimal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth.dependencies import get_current_user
from app.db import get_db
from app.models.ledger import EntryType, LedgerEntry
from app.models.position import PositionStatus, Strategy
from app.models.user import User
from app.schemas.ledger import LedgerEntryRead, YearlySummary

router = APIRouter(prefix="/api/ledger", tags=["ledger"])

_TERMINAL = {
    PositionStatus.CLOSED_EXPIRED,
    PositionStatus.CLOSED_BOUGHT_BACK,
    PositionStatus.ASSIGNED,
}
_INCOME = {EntryType.PREMIUM_IN, EntryType.STOCK_PNL, EntryType.DIVIDEND}
_COST = {EntryType.BUYBACK_OUT, EntryType.FEE}

_CSV_HEADERS = [
    "id", "date", "entry_type", "symbol", "strategy",
    "position_status", "amount", "currency", "memo",
]


def _signed(entry: LedgerEntry) -> Decimal:
    if entry.entry_type in _INCOME:
        return entry.amount
    if entry.entry_type in _COST:
        return -entry.amount
    if entry.entry_type == EntryType.ADJUSTMENT:
        return entry.amount
    return Decimal("0")


def _to_read(entry: LedgerEntry) -> LedgerEntryRead:
    pos = entry.position
    return LedgerEntryRead(
        id=entry.id,
        user_id=entry.user_id,
        position_id=entry.position_id,
        entry_type=entry.entry_type,
        amount=entry.amount,
        currency=entry.currency,
        occurred_on=entry.occurred_on,
        created_at=entry.created_at,
        memo=entry.memo,
        symbol=pos.symbol if pos else None,
        strategy=pos.strategy if pos else None,
        position_status=pos.status if pos else None,
    )


def _csv_row(r: LedgerEntryRead) -> list:
    return [
        r.id,
        r.occurred_on.isoformat(),
        r.entry_type.value,
        r.symbol or "",
        r.strategy.value if r.strategy else "",
        r.position_status.value if r.position_status else "",
        str(r.amount),
        r.currency,
        r.memo or "",
    ]


async def _fetch(
    db: AsyncSession,
    user_id: int,
    year: int | None,
    symbol: str | None,
    entry_type: EntryType | None,
    strategy: Strategy | None,
) -> list[LedgerEntry]:
    stmt = (
        select(LedgerEntry)
        .options(joinedload(LedgerEntry.position))
        .where(LedgerEntry.user_id == user_id)
        .order_by(LedgerEntry.occurred_on, LedgerEntry.id)
    )
    result = await db.execute(stmt)
    entries = list(result.unique().scalars())

    if year is not None:
        entries = [e for e in entries if e.occurred_on.year == year]
    if entry_type is not None:
        entries = [e for e in entries if e.entry_type == entry_type]
    if symbol is not None:
        s = symbol.upper()
        entries = [e for e in entries if e.position and e.position.symbol == s]
    if strategy is not None:
        entries = [e for e in entries if e.position and e.position.strategy == strategy]

    return entries


def _export_filename(year: int | None, symbol: str | None, ext: str) -> str:
    parts = ["optstr_ledger"]
    if symbol:
        parts.append(symbol.upper())
    if year:
        parts.append(str(year))
    return "_".join(parts) + f".{ext}"


@router.get("", response_model=list[LedgerEntryRead])
async def list_entries(
    year: int | None = Query(default=None),
    symbol: str | None = Query(default=None),
    entry_type: EntryType | None = Query(default=None),
    strategy: Strategy | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[LedgerEntryRead]:
    entries = await _fetch(db, current_user.id, year, symbol, entry_type, strategy)
    return [_to_read(e) for e in entries]


@router.get("/summary", response_model=list[YearlySummary])
async def yearly_summary(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[YearlySummary]:
    entries = await _fetch(db, current_user.id, None, None, None, None)

    # Default dicts keyed by year
    zero = lambda: Decimal("0")  # noqa: E731
    premiums: dict[int, Decimal] = defaultdict(zero)
    buybacks: dict[int, Decimal] = defaultdict(zero)
    fees: dict[int, Decimal] = defaultdict(zero)
    stock_pnl: dict[int, Decimal] = defaultdict(zero)
    dividends: dict[int, Decimal] = defaultdict(zero)
    adjustments: dict[int, Decimal] = defaultdict(zero)
    realized: dict[int, Decimal] = defaultdict(zero)

    for e in entries:
        if e.entry_type == EntryType.ASSIGNMENT:
            continue
        yr = e.occurred_on.year
        if e.entry_type == EntryType.PREMIUM_IN:
            premiums[yr] += e.amount
        elif e.entry_type == EntryType.BUYBACK_OUT:
            buybacks[yr] += e.amount
        elif e.entry_type == EntryType.FEE:
            fees[yr] += e.amount
        elif e.entry_type == EntryType.STOCK_PNL:
            stock_pnl[yr] += e.amount
        elif e.entry_type == EntryType.DIVIDEND:
            dividends[yr] += e.amount
        elif e.entry_type == EntryType.ADJUSTMENT:
            adjustments[yr] += e.amount

        if e.position and e.position.status in _TERMINAL:
            realized[yr] += _signed(e)

    all_years = sorted(
        set(premiums) | set(buybacks) | set(fees) |
        set(stock_pnl) | set(dividends) | set(adjustments)
    )
    return [
        YearlySummary(
            year=yr,
            realized_pnl=realized[yr],
            premium_in=premiums[yr],
            buybacks=buybacks[yr],
            fees=fees[yr],
            stock_pnl=stock_pnl[yr],
            dividends=dividends[yr],
            adjustments=adjustments[yr],
        )
        for yr in all_years
    ]


@router.get("/export/csv")
async def export_csv(
    year: int | None = Query(default=None),
    symbol: str | None = Query(default=None),
    entry_type: EntryType | None = Query(default=None),
    strategy: Strategy | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    entries = await _fetch(db, current_user.id, year, symbol, entry_type, strategy)
    reads = [_to_read(e) for e in entries]

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(_CSV_HEADERS)
    for r in reads:
        writer.writerow(_csv_row(r))

    buf.seek(0)
    filename = _export_filename(year, symbol, "csv")
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/export/xlsx")
async def export_xlsx(
    year: int | None = Query(default=None),
    symbol: str | None = Query(default=None),
    entry_type: EntryType | None = Query(default=None),
    strategy: Strategy | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    import openpyxl
    from openpyxl.styles import Font

    entries = await _fetch(db, current_user.id, year, symbol, entry_type, strategy)
    reads = [_to_read(e) for e in entries]

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Ledger"  # type: ignore[union-attr]
    ws.append(_CSV_HEADERS)  # type: ignore[union-attr]
    for cell in ws[1]:  # type: ignore[index]
        cell.font = Font(bold=True)
    for r in reads:
        ws.append(_csv_row(r))  # type: ignore[union-attr]

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    filename = _export_filename(year, symbol, "xlsx")
    return Response(
        content=buf.getvalue(),
        media_type=(
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ),
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
