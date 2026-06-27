from decimal import Decimal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.db import get_db
from app.models.settings import UserSettings
from app.models.user import User
from app.schemas.settings import UserSettingsRead, UserSettingsUpdate

router = APIRouter(prefix="/api/settings", tags=["settings"])

_DEFAULT_FEE = Decimal("0.65")
_DEFAULT_CURRENCY = "USD"


async def _get_or_create(db: AsyncSession, user_id: int) -> UserSettings:
    result = await db.execute(
        select(UserSettings).where(UserSettings.user_id == user_id)
    )
    s = result.scalar_one_or_none()
    if s is None:
        s = UserSettings(
            user_id=user_id,
            default_fee_per_contract=_DEFAULT_FEE,
            display_currency=_DEFAULT_CURRENCY,
        )
        db.add(s)
        await db.commit()
        await db.refresh(s)
    return s


@router.get("", response_model=UserSettingsRead)
async def get_settings(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserSettings:
    return await _get_or_create(db, current_user.id)


@router.put("", response_model=UserSettingsRead)
async def update_settings(
    data: UserSettingsUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserSettings:
    s = await _get_or_create(db, current_user.id)
    if data.default_fee_per_contract is not None:
        s.default_fee_per_contract = data.default_fee_per_contract
    if data.display_currency is not None:
        s.display_currency = data.display_currency
    await db.commit()
    await db.refresh(s)
    return s
