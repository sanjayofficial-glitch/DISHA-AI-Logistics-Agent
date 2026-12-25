"""JWT authentication — Clerk->Supabase JWT contract.

The existing LoadSaathi edge functions verify Clerk-Supabase JWTs with
HS256 against SUPABASE_JWT_SECRET, expected issuer/audience, expiry, and
role=authenticated. DISHA implements the same contract server-side. User id
always comes from the verified token `sub` claim — never from the request
body.
"""
from __future__ import annotations

import datetime as dt
import uuid

import jwt
from fastapi import Depends, Header, HTTPException, Request
from jwt import InvalidTokenError

from .config import settings
from .logging_config import get_logger

logger = get_logger(__name__)


class TokenClaims:
    def __init__(self, sub: str, role: str, iss: str | None, aud: str | None):
        self.sub = sub
        self.role = role
        self.iss = iss
        self.aud = aud


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _reject(reason: str) -> None:
    """Log the rejection reason (never the token) and raise 401."""
    logger.warning("auth_rejected", extra={"reason": reason})
    raise HTTPException(status_code=401, detail=reason)


def create_dev_token(user_id: str, role: str = "authenticated", ttl_minutes: int = 60) -> str:
    """Mint a dev JWT for demo logins (only allowed when demo_login_enabled)."""
    if not settings.demo_login_enabled:
        raise HTTPException(status_code=403, detail="demo login disabled")
    now = _now()
    payload = {
        "sub": user_id,
        "role": role,
        "iss": settings.clerk_expected_issuer or "disha-demo",
        "aud": settings.clerk_expected_audience or "authenticated",
        "iat": now,
        "exp": now + dt.timedelta(minutes=ttl_minutes),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def verify_token(token: str) -> TokenClaims:
    """Verify a Clerk->Supabase JWT. Raises HTTPException 401 on any failure."""
    if not token:
        _reject("missing bearer token")
    # Defense in depth: production must never degrade to signature-only
    # verification if settings were mutated after startup validation.
    if settings.environment == "production" and (
        not (settings.clerk_expected_issuer or "").strip()
        or not (settings.clerk_expected_audience or "").strip()
    ):
        _reject("production issuer/audience not configured")
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=["HS256"],
            audience=settings.clerk_expected_audience,
            options={
                "verify_exp": True,
                "verify_iss": bool(settings.clerk_expected_issuer),
                "verify_aud": bool(settings.clerk_expected_audience),
                # exp and sub are mandatory claims: a token without expiry
                # must never authenticate anywhere.
                "require": ["exp", "sub"],
            },
        )
    except InvalidTokenError:
        _reject("invalid or expired token")

    if settings.clerk_expected_issuer and payload.get("iss") != settings.clerk_expected_issuer:
        _reject("unexpected issuer")
    if settings.clerk_expected_audience and payload.get("aud") != settings.clerk_expected_audience:
        _reject("unexpected audience")
    if payload.get("role") != "authenticated":
        _reject("role=authenticated required")

    sub = payload.get("sub")
    if not sub:
        _reject("missing sub claim")
    return TokenClaims(sub=str(sub), role="authenticated", iss=payload.get("iss"), aud=payload.get("aud"))


def require_user(authorization: str | None = Header(default=None)) -> str:
    """FastAPI dependency -> verified user id (sub)."""
    if not authorization or not authorization.lower().startswith("bearer "):
        _reject("missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    claims = verify_token(token)
    return claims.sub


def require_token(authorization: str | None = Header(default=None)) -> tuple[str, str]:
    """FastAPI dependency -> (user_id, raw_jwt) so tool calls can forward the
    caller's JWT for RLS. The raw token is request-scoped and never stored."""
    if not authorization or not authorization.lower().startswith("bearer "):
        _reject("missing bearer token")
    token = authorization.split(" ", 1)[1].strip()
    claims = verify_token(token)
    return claims.sub, token
