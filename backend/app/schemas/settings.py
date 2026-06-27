from decimal import Decimal

from pydantic import BaseModel, ConfigDict, field_validator


class UserSettingsRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    default_fee_per_contract: Decimal
    display_currency: str


class UserSettingsUpdate(BaseModel):
    default_fee_per_contract: Decimal | None = None
    display_currency: str | None = None

    @field_validator("display_currency")
    @classmethod
    def currency_upper(cls, v: str | None) -> str | None:
        return v.upper() if v else v
