from datetime import datetime, timedelta, timezone

import jwt

from app.config import settings

_ALGORITHM = "HS256"
_ACCESS_TOKEN_EXPIRE_DAYS = 7
_STATE_TOKEN_EXPIRE_SECONDS = 300


def create_access_token(user_id: int) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=_ACCESS_TOKEN_EXPIRE_DAYS)
    return jwt.encode(
        {"sub": str(user_id), "exp": expire},
        settings.secret_key,
        algorithm=_ALGORITHM,
    )


def decode_access_token(token: str) -> dict:
    return jwt.decode(token, settings.secret_key, algorithms=[_ALGORITHM])


def create_state_token(state: str) -> str:
    """Short-lived signed token for CSRF state in the OAuth flow."""
    expire = datetime.now(timezone.utc) + timedelta(seconds=_STATE_TOKEN_EXPIRE_SECONDS)
    return jwt.encode(
        {"state": state, "exp": expire},
        settings.secret_key,
        algorithm=_ALGORITHM,
    )


def decode_state_token(token: str) -> str:
    payload = jwt.decode(token, settings.secret_key, algorithms=[_ALGORITHM])
    return payload["state"]
