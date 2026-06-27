from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict

from app.models.snapshot import SnapshotKind


class MarketSnapshotRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    symbol: str
    kind: SnapshotKind
    payload: dict[str, Any]
    fetched_at: datetime
