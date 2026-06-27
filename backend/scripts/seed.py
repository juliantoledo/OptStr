#!/usr/bin/env python3
"""Seed the database with one demo user, two stocks, a CC, and a CSP."""
import asyncio
import sys
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings
from app.models import LedgerEntry, OptionPosition, Stock, User
from app.models.ledger import EntryType
from app.models.position import PositionStatus, Strategy


async def main() -> None:
    engine = create_async_engine(settings.database_url, echo=False)
    session_maker = async_sessionmaker(engine, expire_on_commit=False)

    async with session_maker() as session:
        result = await session.execute(
            select(User).where(User.google_sub == "demo_google_sub_001")
        )
        if result.scalar_one_or_none():
            print("Demo data already present — skipping.")
            await engine.dispose()
            return

        now = datetime.now(timezone.utc)
        today = date.today()

        user = User(
            google_sub="demo_google_sub_001",
            email="demo@example.com",
            name="Demo User",
            created_at=now,
        )
        session.add(user)
        await session.flush()

        aapl = Stock(
            user_id=user.id,
            symbol="AAPL",
            shares_owned=Decimal("200"),
            avg_cost_basis=Decimal("150.00"),
            cash_reserved_for_puts=Decimal("0"),
        )
        tsla = Stock(
            user_id=user.id,
            symbol="TSLA",
            shares_owned=Decimal("0"),
            avg_cost_basis=None,
            cash_reserved_for_puts=Decimal("20000.00"),
            notes="Waiting to buy below $200",
        )
        session.add_all([aapl, tsla])
        await session.flush()

        # Covered call on AAPL — 2 contracts, $185 strike, expires next month
        cc = OptionPosition(
            user_id=user.id,
            stock_id=aapl.id,
            strategy=Strategy.COVERED_CALL,
            status=PositionStatus.OPEN,
            symbol="AAPL",
            contracts=2,
            strike=Decimal("185.00"),
            expiration=date(today.year, today.month + 1 if today.month < 12 else 1, 21),
            open_date=today,
            premium_received=Decimal("360.00"),  # $1.80/share × 200 shares total
            fees=Decimal("2.60"),
        )
        # Cash-secured put on TSLA — 1 contract, $195 strike
        csp = OptionPosition(
            user_id=user.id,
            stock_id=tsla.id,
            strategy=Strategy.CASH_SECURED_PUT,
            status=PositionStatus.OPEN,
            symbol="TSLA",
            contracts=1,
            strike=Decimal("195.00"),
            expiration=date(today.year, today.month + 1 if today.month < 12 else 1, 21),
            open_date=today,
            premium_received=Decimal("410.00"),  # $4.10/share × 100 shares
            fees=Decimal("1.30"),
        )
        session.add_all([cc, csp])
        await session.flush()

        # Ledger entries for both opens
        session.add_all([
            LedgerEntry(
                user_id=user.id,
                position_id=cc.id,
                entry_type=EntryType.PREMIUM_IN,
                amount=Decimal("360.00"),
                currency="USD",
                occurred_on=today,
                memo="AAPL CC open — $1.80 × 200 shares",
            ),
            LedgerEntry(
                user_id=user.id,
                position_id=cc.id,
                entry_type=EntryType.FEE,
                amount=Decimal("-2.60"),
                currency="USD",
                occurred_on=today,
                memo="AAPL CC commission",
            ),
            LedgerEntry(
                user_id=user.id,
                position_id=csp.id,
                entry_type=EntryType.PREMIUM_IN,
                amount=Decimal("410.00"),
                currency="USD",
                occurred_on=today,
                memo="TSLA CSP open — $4.10 × 100 shares",
            ),
            LedgerEntry(
                user_id=user.id,
                position_id=csp.id,
                entry_type=EntryType.FEE,
                amount=Decimal("-1.30"),
                currency="USD",
                occurred_on=today,
                memo="TSLA CSP commission",
            ),
        ])

        await session.commit()
        print(f"Seeded: user={user.id}, stocks=[{aapl.id},{tsla.id}], "
              f"cc={cc.id}, csp={csp.id}")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
