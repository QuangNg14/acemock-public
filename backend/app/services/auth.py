"""Clerk authentication via JWKS-verified session tokens.

With ENVIRONMENT=development and no Clerk config, every request uses one shared local
user. In production, requests without a valid Clerk token are unauthenticated.
"""

import logging

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.config import get_settings
from app.db import get_db
from app.models.user import User

logger = logging.getLogger(__name__)
settings = get_settings()

_DEV_CLERK_ID = "dev-anonymous"
_jwks_client = None


def clerk_configured() -> bool:
    return bool(settings.clerk_jwks_url and settings.clerk_issuer)


def _get_jwks_client():
    global _jwks_client
    if _jwks_client is None:
        import jwt

        _jwks_client = jwt.PyJWKClient(settings.clerk_jwks_url)
    return _jwks_client


def _verify_token(token: str) -> dict:
    import jwt

    signing_key = _get_jwks_client().get_signing_key_from_jwt(token)
    claims = jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        issuer=settings.clerk_issuer,
        # Clerk session tokens carry no "aud"; "azp" below names the requesting origin.
        options={"verify_aud": False, "require": ["exp", "iss", "sub"]},
    )
    azp = claims.get("azp")
    if azp and azp.rstrip("/") != settings.frontend_origin.rstrip("/"):
        raise jwt.InvalidTokenError(f"token was issued to another origin: {azp}")
    return claims


async def _upsert_user(db: AsyncSession, clerk_id: str, email: str | None = None) -> User:
    user = (
        await db.execute(select(User).where(User.clerk_id == clerk_id))
    ).scalar_one_or_none()
    if user is None:
        user = User(clerk_id=clerk_id, email=email)
        db.add(user)
        await db.commit()
        await db.refresh(user)
    return user


async def current_user_optional(
    authorization: str | None = Header(None),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    if not clerk_configured():
        if settings.environment == "development":
            return await _upsert_user(db, _DEV_CLERK_ID, "dev@acemock.local")
        return None
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    token = authorization.split(" ", 1)[1].strip()
    try:
        # The first call per key fetches the JWKS over the network.
        claims = await run_in_threadpool(_verify_token, token)
    except Exception as exc:  # noqa: BLE001 - any verification failure means unauthenticated
        logger.warning("Clerk token verification failed: %s", exc)
        return None
    return await _upsert_user(db, claims["sub"], claims.get("email"))


async def require_user(user: User | None = Depends(current_user_optional)) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="authentication required")
    return user


async def require_pro(user: User = Depends(require_user)) -> User:
    if not user.is_pro:
        raise HTTPException(status_code=402, detail="Pro subscription required")
    return user
