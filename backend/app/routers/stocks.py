from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db import get_db
from app.models.stock import Stock
from app.models.user import User
from app.schemas.stock import StockCreate, StockRead, StockUpdate

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


async def _get_stock(db: AsyncSession, stock_id: int, user_id: int) -> Stock:
    result = await db.execute(
        select(Stock).where(Stock.id == stock_id, Stock.user_id == user_id)
    )
    stock = result.scalar_one_or_none()
    if not stock:
        raise HTTPException(status_code=404, detail="Stock not found")
    return stock


@router.get("", response_model=list[StockRead])
async def list_stocks(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Stock]:
    result = await db.execute(select(Stock).where(Stock.user_id == current_user.id))
    return list(result.scalars().all())


@router.post("", response_model=StockRead, status_code=201)
async def create_stock(
    data: StockCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Stock:
    stock = Stock(
        user_id=current_user.id,
        symbol=data.symbol.upper(),
        shares_owned=data.shares_owned,
        avg_cost_basis=data.avg_cost_basis,
        cash_reserved_for_puts=data.cash_reserved_for_puts,
        notes=data.notes,
    )
    db.add(stock)
    await db.commit()
    await db.refresh(stock)
    return stock


@router.get("/{stock_id}", response_model=StockRead)
async def get_stock(
    stock_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Stock:
    return await _get_stock(db, stock_id, current_user.id)


@router.patch("/{stock_id}", response_model=StockRead)
async def update_stock(
    stock_id: int,
    data: StockUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Stock:
    stock = await _get_stock(db, stock_id, current_user.id)
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "symbol" and value is not None:
            value = value.upper()
        setattr(stock, field, value)
    await db.commit()
    await db.refresh(stock)
    return stock


@router.delete("/{stock_id}", status_code=204)
async def delete_stock(
    stock_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    stock = await _get_stock(db, stock_id, current_user.id)
    await db.delete(stock)
    await db.commit()
