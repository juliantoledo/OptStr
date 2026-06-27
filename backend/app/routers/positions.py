from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db import get_db
from app.models.position import OptionPosition
from app.models.user import User
from app.schemas.position import (
    AssignRequest,
    BuyToCloseRequest,
    ExpireRequest,
    OptionPositionCreate,
    OptionPositionRead,
    RollRequest,
    RollResponse,
)
from app.services import pnl

router = APIRouter(prefix="/api/positions", tags=["positions"])


async def _get_position(db: AsyncSession, position_id: int, user_id: int) -> OptionPosition:
    result = await db.execute(
        select(OptionPosition).where(
            OptionPosition.id == position_id,
            OptionPosition.user_id == user_id,
        )
    )
    pos = result.scalar_one_or_none()
    if not pos:
        raise HTTPException(status_code=404, detail="Position not found")
    return pos


@router.get("", response_model=list[OptionPositionRead])
async def list_positions(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[OptionPosition]:
    result = await db.execute(
        select(OptionPosition).where(OptionPosition.user_id == current_user.id)
    )
    return list(result.scalars().all())


@router.post("", response_model=OptionPositionRead, status_code=201)
async def create_position(
    data: OptionPositionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OptionPosition:
    return await pnl.open_position(db, current_user.id, data)


@router.get("/{position_id}", response_model=OptionPositionRead)
async def get_position(
    position_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OptionPosition:
    return await _get_position(db, position_id, current_user.id)


@router.post("/{position_id}/buy-to-close", response_model=OptionPositionRead)
async def buy_to_close(
    position_id: int,
    data: BuyToCloseRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OptionPosition:
    pos = await _get_position(db, position_id, current_user.id)
    try:
        return await pnl.buy_to_close(db, pos, data.close_cost, data.fees, data.close_date)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{position_id}/expire", response_model=OptionPositionRead)
async def expire(
    position_id: int,
    data: ExpireRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OptionPosition:
    pos = await _get_position(db, position_id, current_user.id)
    try:
        return await pnl.mark_expired(db, pos, data.close_date)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{position_id}/assign", response_model=OptionPositionRead)
async def assign(
    position_id: int,
    data: AssignRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> OptionPosition:
    pos = await _get_position(db, position_id, current_user.id)
    try:
        return await pnl.mark_assigned(db, pos, data.close_date, data.avg_cost_basis)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{position_id}/roll", response_model=RollResponse)
async def roll(
    position_id: int,
    data: RollRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> RollResponse:
    pos = await _get_position(db, position_id, current_user.id)
    try:
        closed, new = await pnl.roll(
            db,
            pos,
            close_cost=data.close_cost,
            close_fees=data.close_fees,
            close_date=data.close_date,
            new_strike=data.new_strike,
            new_expiration=data.new_expiration,
            new_premium_received=data.new_premium_received,
            new_fees=data.new_fees,
            new_notes=data.new_notes,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return RollResponse(
        closed=OptionPositionRead.model_validate(closed),
        new=OptionPositionRead.model_validate(new),
    )
