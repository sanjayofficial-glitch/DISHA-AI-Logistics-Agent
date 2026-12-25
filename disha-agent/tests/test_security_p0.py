"""P0 security remediation tests (temporary SQLite + synthetic identities).

Covers: mandatory production issuer/audience configuration and token
verification, counterparty identifier leakage in ranking/portal responses
with realistic Supabase-shaped rows, notification failure observability,
and invalid booking transitions. SQLite evidence only; nothing here
proves Supabase concurrency safety.
"""
from __future__ import annotations

import datetime as dt

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

import app.main as main
from app import notifications as notifications_mod
from app.auth import create_dev_token, verify_token
from app.config import Settings, settings
from app.db.interface import OWNER_ID_KEYS, is_owner_identifier, strip_owner_identifiers
from .conftest import auth_headers, demo_token

SECRET = "s" * 40
ISSUER = "https://expected.clerk.accounts.dev"


# ---------------------------------------------------------------------------
# P0-1: mandatory production JWT verification configuration
# ---------------------------------------------------------------------------

def test_production_requires_issuer():
    with pytest.raises(ValidationError, match="CLERK_EXPECTED_ISSUER"):
        Settings(
            _env_file=None,
            environment="production",
            supabase_jwt_secret=SECRET,
            clerk_expected_audience="authenticated",
        )


def test_production_requires_audience():
    with pytest.raises(ValidationError, match="CLERK_EXPECTED_AUDIENCE"):
        Settings(
            _env_file=None,
            environment="production",
            supabase_jwt_secret=SECRET,
            clerk_expected_issuer=ISSUER,
        )


def test_production_rejects_invalid_issuer_format():
    with pytest.raises(ValidationError, match="https"):
        Settings(
            _env_file=None,
            environment="production",
            supabase_jwt_secret=SECRET,
            clerk_expected_issuer="clerk.example.com",
            clerk_expected_audience="authenticated",
        )


def _prod_settings(monkeypatch):
    monkeypatch.setattr(settings, "environment", "production")
    monkeypatch.setattr(settings, "supabase_jwt_secret", SECRET)
    monkeypatch.setattr(settings, "clerk_expected_issuer", ISSUER)
    monkeypatch.setattr(settings, "clerk_expected_audience", "authenticated")


def _mint(iss: str, aud: str) -> str:
    import jwt as pyjwt

    now = dt.datetime.now(dt.timezone.utc)
    return pyjwt.encode(
        {
            "sub": "user-1", "role": "authenticated", "iss": iss, "aud": aud,
            "iat": now, "exp": now + dt.timedelta(minutes=5), "jti": "p0-test",
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def test_production_valid_token_accepted(monkeypatch):
    _prod_settings(monkeypatch)
    claims = verify_token(_mint(ISSUER, "authenticated"))
    assert claims.sub == "user-1"


def test_production_incorrect_issuer_rejected(monkeypatch):
    _prod_settings(monkeypatch)
    with pytest.raises(HTTPException) as exc:
        verify_token(_mint("https://wrong.clerk.accounts.dev", "authenticated"))
    assert exc.value.status_code == 401


def test_production_incorrect_audience_rejected(monkeypatch):
    _prod_settings(monkeypatch)
    with pytest.raises(HTTPException) as exc:
        verify_token(_mint(ISSUER, "some-other-audience"))
    assert exc.value.status_code == 401


def test_development_token_behavior_preserved():
    token = create_dev_token("demo-shipper-01")
    assert verify_token(token).sub == "demo-shipper-01"


# ---------------------------------------------------------------------------
# P0-2: counterparty identifier leakage (Supabase-shaped rows)
# ---------------------------------------------------------------------------

SUPABASE_ROW = {
    "id": "row-1",
    "origin_city": "rourkela",
    "destination_city": "ranchi",
    "shipper_id": "shipper-uuid-1",
    "trucker_id": "trucker-uuid-1",
    "transporter_id": "transporter-uuid-1",
    "driver_id": "driver-uuid-1",
    "shipper_user_id": "shipper-uuid-1",
    "transporter_user_id": "trucker-uuid-1",
    "goods_description": "steel",
    "weight_tonnes": 8.0,
    "departure_date": "2099-01-01",
    "budget_per_tonne": 5000.0,
    "capacity_tonnes": 12.0,
    "price_per_tonne": 3200.0,
    "vehicle_type": "open_body",
}


def _assert_no_owner_keys(payload: dict):
    for key in payload:
        assert not is_owner_identifier(key), f"owner identifier leaked: {key}"
        assert key not in OWNER_ID_KEYS


def test_strip_owner_identifiers_covers_both_key_shapes():
    stripped = strip_owner_identifiers(dict(SUPABASE_ROW))
    _assert_no_owner_keys(stripped)
    assert stripped["origin_city"] == "rourkela"
    assert stripped["id"] == "row-1"


def test_rank_candidates_strips_owner_ids_both_modes():
    from app.tools.matching import rank_candidates

    intent = {"origin": "Rourkela", "destination": "Ranchi"}
    for mode in ("find_truck", "find_load"):
        ranked = rank_candidates([dict(SUPABASE_ROW)], intent, mode, is_demo=False)
        assert ranked
        _assert_no_owner_keys(ranked[0]["extra"])
        assert ranked[0]["id"] == "row-1"


class _FakePortalStore:
    """Minimal store double returning Supabase-shaped rows with raw ids."""

    is_demo_store = False

    def get_pending_shipments(self):
        return [dict(SUPABASE_ROW)]

    def get_user_offers(self, user_id):
        row = dict(SUPABASE_ROW)
        row.update({"request_id": "req-1", "status": "pending", "price_inr": 38000})
        return [row]

    def get_user_requests(self, user_id):
        return [{"id": "req-1", "origin_city": "rourkela", "destination_city": "ranchi", "goods": "steel"}]

    def get_user_shipments(self, user_id):
        return []

    def get_request_offers(self, request_id):
        return [dict(SUPABASE_ROW, id="off-1", request_id=request_id, status="pending", price_inr=38000)]


def test_portal_responses_strip_owner_ids(client, monkeypatch):
    monkeypatch.setattr(main, "get_store", lambda *a, **k: _FakePortalStore())

    trucker = auth_headers(demo_token("demo-transporter-01"))
    board = client.get("/portal/trucker/shipments", headers=trucker)
    assert board.status_code == 200, board.text
    for item in board.json()["shipments"]:
        _assert_no_owner_keys(item)

    offers = client.get("/portal/trucker/offers", headers=trucker)
    assert offers.status_code == 200, offers.text
    for item in offers.json()["offers"]:
        # Counterparty (shipper) identifiers must be gone; the caller's own
        # transporter_user_id is self-data and remains part of the contract.
        assert "shipper_id" not in item
        assert "shipper_user_id" not in item

    shipper = auth_headers(demo_token("demo-shipper-01"))
    shipper_offers = client.get("/portal/shipper/offers", headers=shipper)
    assert shipper_offers.status_code == 200, shipper_offers.text
    for item in shipper_offers.json()["offers"]:
        _assert_no_owner_keys(item)


# ---------------------------------------------------------------------------
# P0-3: notification failure handling and observability
# ---------------------------------------------------------------------------

class _FailingStore:
    def send_notification(self, *args):
        raise RuntimeError("db exploded with sensitive detail that must not be logged")


def test_notification_row_failure_counted_and_swallowed():
    before = notifications_mod.get_notification_stats()
    result = notifications_mod.notify_counterparty(_FailingStore(), "user-1", "t", "Title", "Body")
    assert result is None
    after = notifications_mod.get_notification_stats()
    assert after["row_failed"] == before["row_failed"] + 1
    assert after["delivered"] == before["delivered"]


def test_notification_webhook_failure_counted_not_fatal(monkeypatch):
    class _OkStore:
        def send_notification(self, *args):
            return {"id": "NOTIF-1"}

    monkeypatch.setattr(notifications_mod.settings, "notification_webhook_url", "https://127.0.0.1:9/hook")
    before = notifications_mod.get_notification_stats()
    row = notifications_mod.notify_counterparty(_OkStore(), "user-1", "t", "Title", "Body")
    assert row == {"id": "NOTIF-1"}
    after = notifications_mod.get_notification_stats()
    assert after["delivered"] == before["delivered"] + 1
    assert after["webhook_failed"] == before["webhook_failed"] + 1


# ---------------------------------------------------------------------------
# P0-4: invalid booking transitions (SQLite tool layer)
# ---------------------------------------------------------------------------

def _tool(user_id: str, tool: str, args: dict):
    from app.context import clear_request_context, set_request_context
    from app.database import SQLiteStore
    from app.tools.registry import get_tool as registry_get_tool

    set_request_context(user_id, "test-token")
    try:
        return registry_get_tool(tool).run(SQLiteStore(settings.db_path), args)
    finally:
        from app.context import clear_request_context as _clear

        _clear()


def test_invalid_transitions_after_accept_and_reject():
    created = _tool("demo-shipper-01", "create_shipment_request", {
        "origin": "Rourkela", "destination": "Kolkata", "goods": "cement",
        "weight_tonnes": 9, "pickup_date": "2099-04-01", "budget_inr": 41000,
    })
    assert created.ok, created.error
    request_id = created.data["request_id"]

    offer1 = _tool("demo-transporter-01", "create_transporter_offer", {"request_id": request_id, "price_inr": 39000})
    offer2 = _tool("demo-transporter-02", "create_transporter_offer", {"request_id": request_id, "price_inr": 39500})
    assert offer1.ok and offer2.ok
    o1, o2 = offer1.data["offer_id"], offer2.data["offer_id"]

    assert _tool("demo-shipper-01", "accept_offer", {"offer_id": o1}).ok
    # Accepted is terminal: reject and counter must both fail.
    assert not _tool("demo-shipper-01", "reject_offer", {"offer_id": o1}).ok
    assert not _tool("demo-shipper-01", "counter_offer", {"offer_id": o1, "price_inr": 37000}).ok

    # Rejected is terminal: accept afterwards must fail.
    assert _tool("demo-shipper-01", "reject_offer", {"offer_id": o2}).ok
    assert not _tool("demo-shipper-01", "accept_offer", {"offer_id": o2}).ok
