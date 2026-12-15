"""Auth contract tests — HS256, issuer/audience, expiry, role required."""
from __future__ import annotations

import datetime as dt

import jwt

from app.auth import verify_token
from app.config import settings
from .conftest import auth_headers, demo_token


def _make_token(overrides: dict | None = None, secret: str | None = None) -> str:
    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "sub": "demo-shipper-01",
        "role": "authenticated",
        "iss": settings.clerk_expected_issuer or "disha-demo",
        "aud": settings.clerk_expected_audience or "authenticated",
        "iat": now,
        "exp": now + dt.timedelta(minutes=30),
    }
    if overrides:
        payload.update(overrides)
    return jwt.encode(payload, secret or settings.jwt_secret, algorithm="HS256")


def test_verify_token_ok():
    claims = verify_token(_make_token())
    assert claims.sub == "demo-shipper-01"
    assert claims.role == "authenticated"


def test_expired_token_rejected():
    token = _make_token({"exp": dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=5)})
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        verify_token(token)
    assert exc.value.status_code == 401


def test_wrong_signature_rejected():
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        verify_token(_make_token(secret="wrong-secret"))
    assert exc.value.status_code == 401


def test_missing_role_rejected():
    import pytest
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        verify_token(_make_token({"role": "anonymous"}))
    assert exc.value.status_code == 401


def test_endpoint_rejects_bad_token(client):
    r = client.get("/threads", headers=auth_headers("not.a.jwt"))
    assert r.status_code == 401


def test_endpoint_accepts_valid_token(client):
    r = client.get("/threads", headers=auth_headers(demo_token()))
    assert r.status_code == 200


def test_chat_missing_token_still_rejected(client):
    r = client.post("/chat", json={"message": "hi"})
    assert r.status_code == 401


def test_chat_invalid_token_still_rejected(client):
    r = client.post("/chat", json={"message": "Find trucks from Rourkela to Ranchi"},
                    headers=auth_headers("invalid-token"))
    assert r.status_code == 401


def test_chat_bearer_none_is_anonymous_public_info_only(client):
    import json
    # Signed-out clients that stringify a missing token get public info
    # only: no candidates, no pending action, no service search.
    r = client.post("/chat", json={"message": "What does LoadSaathi do?"},
                    headers={"Authorization": "Bearer None"})
    assert r.status_code == 200
    msgs = [json.loads(line) for line in r.text.strip().splitlines() if line.strip()]
    done = [m for m in msgs if m["type"] == "done"][0]
    reply = "".join(m.get("text", "") for m in msgs if m["type"] == "chunk")
    assert done["authenticated"] is False
    assert done["candidates"] == []
    assert done["pending_action"] is None
    assert done["approval_required"] is False
    assert "LoadSaathi" in reply
    assert "sign in" in reply.lower()


def test_chat_valid_token_done_is_authenticated(client):
    import json
    r = client.post("/chat", json={"message": "hi"},
                    headers=auth_headers(demo_token("chat-authenticated-01")))
    assert r.status_code == 200
    msgs = [json.loads(line) for line in r.text.strip().splitlines() if line.strip()]
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["authenticated"] is True
