from datetime import datetime

from pydantic import BaseModel, ConfigDict


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    google_sub: str
    email: str
    name: str
    avatar_url: str | None
    created_at: datetime
    last_login: datetime | None
