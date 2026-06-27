import secrets
from datetime import datetime, timezone
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.requests import Request

from app.auth.dependencies import get_current_user
from app.auth.jwt_utils import (
    create_access_token,
    create_state_token,
    decode_state_token,
)
from app.config import settings
from app.db import get_db
from app.models.user import User
from app.schemas.user import UserRead

_GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/auth"
_GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
_GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.get("/login")
async def login(request: Request) -> RedirectResponse:
    state = secrets.token_urlsafe(16)
    state_token = create_state_token(state)

    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
    }
    auth_url = _GOOGLE_AUTH_URL + "?" + urlencode(params)
    response = RedirectResponse(url=auth_url)
    response.set_cookie(
        key="oauth_state",
        value=state_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=300,
    )
    return response


@router.get("/callback", name="auth_callback")
async def callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    if error or not code or not state:
        raise HTTPException(status_code=400, detail=error or "OAuth error")

    state_cookie = request.cookies.get("oauth_state")
    if not state_cookie:
        raise HTTPException(status_code=400, detail="Missing state cookie")
    try:
        expected_state = decode_state_token(state_cookie)
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=400, detail="Invalid or expired state")
    if expected_state != state:
        raise HTTPException(status_code=400, detail="State mismatch")

    async with httpx.AsyncClient() as client:
        token_resp = await client.post(
            _GOOGLE_TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        token_resp.raise_for_status()
        google_access_token = token_resp.json()["access_token"]

        userinfo_resp = await client.get(
            _GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {google_access_token}"},
        )
        userinfo_resp.raise_for_status()
        userinfo = userinfo_resp.json()

    google_sub = userinfo.get("sub")
    if not google_sub:
        raise HTTPException(status_code=400, detail="Missing Google subject")

    result = await db.execute(select(User).where(User.google_sub == google_sub))
    user = result.scalar_one_or_none()
    now = datetime.now(timezone.utc)
    if user is None:
        user = User(
            google_sub=google_sub,
            email=userinfo.get("email", ""),
            name=userinfo.get("name", ""),
            avatar_url=userinfo.get("picture"),
            created_at=now,
        )
        db.add(user)
    user.last_login = now
    await db.commit()
    await db.refresh(user)

    access_token = create_access_token(user.id)
    response = RedirectResponse(url=settings.frontend_url)
    response.set_cookie(
        key="access_token",
        value=access_token,
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
        max_age=7 * 24 * 3600,
    )
    response.delete_cookie("oauth_state")
    return response


@router.get("/logout")
async def logout() -> RedirectResponse:
    response = RedirectResponse(url=settings.frontend_url)
    response.delete_cookie("access_token")
    return response


@router.get("/me", response_model=UserRead)
async def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
