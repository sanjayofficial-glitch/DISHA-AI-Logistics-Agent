"""Fix-all hardening tests: transporter alerts on new loads, milestone
resolution through the accepted offer's trip, and chat-level idempotency.
Temporary SQLite test DB only (see conftest)."""
from __future__ import annotations

import json

from .conftest import auth_headers, demo_token


def _tool(user_id: str, tool: str, args: dict):
    from app.config import settings
    from app.context import clear_request_context, set_request_context
    from app.database import SQLiteStore
    from app.tools.registry import get_tool as registry_get_tool

    set_request_context(user_id, "test-token")
    try:
        return registry_get_tool(tool).run(SQLiteStore(settings.db_path), args)
    finally:
        clear_request_context()


def _store():
    from app.config import settings
    from app.database import SQLiteStore

    return SQLiteStore(settings.db_path)


def test_new_request_notifies_matching_transporter():
    created = _tool("demo-shipper-01", "create_shipment_request", {
        "origin": "Rourkela", "destination": "Ranchi", "goods": "steel",
        "weight_tonnes": 8, "pickup_date": "2099-03-01", "budget_inr": 40000,
    })
    assert created.ok, created.error
    notes = _store().get_user_notifications("demo-transporter-01")
    assert any(
        n.get("type") == "new_load_matching_you" or n.get("title") == "New load matches your trip"
        for n in notes
    ), notes


def test_tracking_milestones_resolve_via_accepted_offer_trip(client):
    trip = _tool("demo-transporter-01", "create_trip", {
        "origin": "Rourkela", "destination": "Ranchi", "vehicle_type": "open_body",
        "vehicle_number": "OD02XY9999", "capacity_tonnes": 12,
        "departure_date": "2099-03-02", "price_per_tonne": 3000,
    })
    assert trip.ok, trip.error
    trip_id = trip.data["trip_id"]

    created = _tool("demo-shipper-01", "create_shipment_request", {
        "origin": "Rourkela", "destination": "Ranchi", "goods": "steel",
        "weight_tonnes": 8, "pickup_date": "2099-03-02", "budget_inr": 40000,
    })
    assert created.ok, created.error
    request_id = created.data["request_id"]

    offer = _tool("demo-transporter-01", "create_transporter_offer", {
        "request_id": request_id, "price_inr": 38000, "trip_id": trip_id,
    })
    assert offer.ok, offer.error
    assert _tool("demo-shipper-01", "accept_offer", {"offer_id": offer.data["offer_id"]}).ok
    assert _tool("demo-shipper-01", "confirm_request", {"request_id": request_id}).ok

    milestone = _tool("demo-transporter-01", "record_milestone", {
        "trip_id": trip_id, "milestone": "picked_up",
    })
    assert milestone.ok, milestone.error

    shipper = auth_headers(demo_token("demo-shipper-01"))
    r = client.get(f"/api/tracking/{request_id}/milestones", headers=shipper)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["trip_id"] == trip_id
    assert [m["milestone"] for m in body["milestones"]] == ["picked_up"]

    outsider = auth_headers(demo_token("demo-transporter-02"))
    r2 = client.get(f"/api/tracking/{request_id}/milestones", headers=outsider)
    assert r2.status_code == 403


def test_chat_idempotency_key_prevents_duplicate(client):
    shipper = auth_headers(demo_token("demo-shipper-01"))
    message = "Create a request: from Ranchi to Patna, 5 tonnes, rice, tomorrow, budget 28000"
    for _ in range(2):
        r = client.post("/chat", json={"message": message, "idempotency_key": "fixall-chat-key-1"}, headers=shipper)
        msgs = [json.loads(x) for x in r.text.strip().splitlines() if x.strip()]
        done = [m for m in msgs if m["type"] == "done"][0]
        assert done["status"] == "approval_required", done
        r2 = client.post("/approve", json={"thread_id": done["thread_id"]}, headers=shipper)
        assert r2.status_code == 200 and r2.json()["status"] == "done", r2.text

    reqs = client.get("/portal/shipper/requests", headers=shipper).json()["requests"]
    matching = [
        x for x in reqs
        if x["origin_city"] == "ranchi" and x["destination_city"] == "patna"
        and str(x["goods"]).lower() == "rice" and x["status"] == "pending"
    ]
    assert len(matching) == 1, matching
