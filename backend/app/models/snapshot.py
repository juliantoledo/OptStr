import enum
from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Enum, Index, String, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SnapshotKind(str, enum.Enum):
    QUOTE = "QUOTE"
    OPTION = "OPTION"
    HISTORY = "HISTORY"


class MarketSnapshot(Base):
    __tablename__ = "market_snapshots"
    __table_args__ = (Index("ix_market_snapshots_symbol_kind", "symbol", "kind"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20))
    kind: Mapped[SnapshotKind] = mapped_column(Enum(SnapshotKind, name="snapshot_kind_enum"))
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
