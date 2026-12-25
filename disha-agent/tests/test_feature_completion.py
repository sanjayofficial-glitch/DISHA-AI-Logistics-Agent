"""Feature-completion tests: counteroffer, counterparty notifications,
portal actions, staging gate, place disambiguation, GPS tracking, voice
detail fields, and parallel matchmaker/market-context execution."""
from __future__ import annotations

import json

from .conftest import auth_headers, demo_token


def _tool_call(user_id: str, tool: str, args: dict):
    from app.config import settings
    from app.context import clear_request_context, set_request_context
    from app.database import SQLiteStore
    from app.tools.registry import get_tool as registry_get_tool

    set_request_context(user_id, "test-token")
    try:
        return registry_get_tool(tool).run(SQLiteStore(settings.db_path), args)
    finally:
        clear_request_context()


def _notifications_for(user_id: str) -> list[dict]:
    from app.config import settings
    from app.database import SQLiteStore

    return SQLiteStore(settings.db_path).get_user_notifications(user_id)


def test_shipper_counter_offer_updates_price_and_notifies_transporter():
    result = _tool_call("demo-shipper-01", "counter_offer", {
        "offer_id": "OFF-HIST4", "price_inr": 40000,
    })
    assert result.ok is True
    assert result.data["row"]["price_inr"] == 40000
    assert result.data["row"]["status"] == "pending"
    titles = [n.get("title") for n in _notifications_for("demo-transporter-01")]
    assert "Counteroffer on your offer" in titles


def test_transporter_cannot_counter_offer():
    result = _tool_call("demo-transporter-01", "counter_offer", {
        "offer_id": "OFF-HIST4", "price_inr": 40000,
    })
    assert result.ok is False
    assert "shipper" in (result.error or "").lower()


def test_offer_creation_notifies_shipper():
    result = _tool_call("demo-transporter-01", "create_transporter_offer", {
        "request_id": "REQ-HIST3", "price_inr": 51000,
    })
    assert result.ok is True
    notes = _notifications_for("demo-shipper-01")
    assert any(n.get("title") == "New offer on your load" for n in notes)


def test_accept_offer_notifies_transporter():
    result = _tool_call("demo-shipper-01", "accept_offer", {"offer_id": "OFF-HIST4"})
    assert result.ok is True
    titles = [n.get("title") for n in _notifications_for("demo-transporter-01")]
    assert "Your offer was accepted" in titles


def test_portal_shipper_offer_actions(client):
    shipper = auth_headers(demo_token("demo-shipper-01"))
    r = client.get("/portal/shipper/offers", headers=shipper)
    assert r.status_code == 200
    offers = r.json()["offers"]
    assert any(o["id"] == "OFF-HIST4" for o in offers)
    assert all("transporter_user_id" not in o for o in offers)

    r = client.post("/portal/offers/OFF-HIST4/counter", json={"price_inr": 42000}, headers=shipper)
    assert r.status_code == 200, r.text
    assert r.json()["result"]["row"]["price_inr"] == 42000

    r = client.post("/portal/offers/OFF-HIST4/accept", headers=shipper)
    assert r.status_code == 200, r.text
    assert r.json()["result"]["row"]["status"] == "accepted"

    trucker = auth_headers(demo_token("demo-transporter-01"))
    r = client.post("/portal/offers/OFF-HIST4/reject", headers=trucker)
    assert r.status_code == 403


def test_coordinate_gate_asks_vehicle_number_before_staging_trip():
    from app.nodes.orchestration import coordinate

    state = {
        "thread_id": "thr-gate-trip",
        "user_id": "demo-transporter-01",
        "intent": {
            "action": "create_trip",
            "origin": "Rourkela", "destination": "Ranchi",
            "vehicle_type": "open_body",
            "weight_tonnes": 10, "pickup_date": "2026-12-30", "budget_inr": 3000,
        },
    }
    result = coordinate(state)
    assert result["status"] == "needs_input"
    assert result["pending_action"] is None
    assert "vehicle number" in result["reply"].lower()


def test_coordinate_gate_asks_goods_before_staging_load():
    from app.nodes.orchestration import coordinate

    state = {
        "thread_id": "thr-gate-load",
        "user_id": "demo-shipper-01",
        "intent": {
            "action": "create_request",
            "origin": "Rourkela", "destination": "Ranchi",
            "weight_tonnes": 8, "pickup_date": "2026-12-30",
        },
    }
    result = coordinate(state)
    assert result["status"] == "needs_input"
    assert "goods" in result["reply"].lower()


def test_ambiguous_city_asks_which_state():
    from app.nodes.lifecycle import ls03_address_normalization

    state = {
        "thread_id": "thr-amb-1",
        "user_id": "demo-shipper-01",
        "message": "Aurangabad se Patna steel bhejna hai",
        "intent": {"action": "create_request", "origin": "Aurangabad", "destination": "Patna"},
    }
    result = ls03_address_normalization(state)
    assert result["status"] == "needs_input"
    assert "Bihar" in result["reply"] and "Maharashtra" in result["reply"]


def test_ambiguous_city_resolved_by_state_word():
    from app.nodes.lifecycle import ls03_address_normalization

    state = {
        "thread_id": "thr-amb-2",
        "user_id": "demo-shipper-01",
        "message": "Aurangabad Bihar se Patna steel bhejna hai",
        "intent": {"action": "create_request", "origin": "Aurangabad", "destination": "Patna"},
    }
    result = ls03_address_normalization(state)
    assert result.get("status") != "needs_input"
    assert result["intent"]["origin_state"] == "Bihar"


class _GpsStubStore:
    is_demo_store = False

    def get_request(self, request_id):
        return {"id": request_id, "shipper_user_id": "shipper-1", "status": "in_transit",
                "origin_city": "Rourkela", "destination_city": "Ranchi", "trip_id": "trip-1"}

    def get_shipment(self, shipment_id):
        return None

    def get_request_offers(self, request_id):
        return [{"transporter_user_id": "trucker-1", "trip_id": "trip-1", "status": "accepted"}]

    def get_milestones(self, trip_id):
        return [{"milestone": "loaded", "created_at": "2026-12-22T10:00:00+00:00"}]

    def get_latest_gps(self, trip_id=None, driver_id=None):
        assert trip_id == "trip-1"
        return {"lat": 22.25, "lng": 84.85, "heading": 90.0, "speed": 42.0,
                "updated_at": "2026-12-22T11:00:00+00:00"}


def test_tracking_agent_reports_live_gps_when_shared(monkeypatch):
    import app.agents as agents
    from app.context import clear_request_context, set_request_context

    monkeypatch.setattr(agents, "_store", lambda: _GpsStubStore())
    set_request_context("shipper-1", "test-token")
    try:
        state = {
            "user_id": "shipper-1",
            "intent": {"action": "track", "request_id": "REQ-1"},
        }
        result = agents.tracking_agent(state)
    finally:
        clear_request_context()
    assert result["tracking"]["source"] == "gps+manual_updates"
    assert result["tracking"]["gps"]["lat"] == 22.25
    assert "Live GPS" in result["reply"]


def test_voice_extracts_detail_fields_from_speech():
    from app.voice import extract_slots

    out = extract_slots(
        "Rourkela se Sambalpur steel 8 tonne kal, 12 foot coils, "
        "crane se unloading, morning 8 to 11 pickup",
        "shipper", language="en",
    )
    assert out.get("dimensions") == "12 foot coils"
    assert "crane" in (out.get("handling_instructions") or "")
    assert out.get("time_window") == "morning 8 to 11"


def test_parallel_matchmaker_trace_has_both_agents_once(client):
    tok = demo_token("demo-shipper-01")
    r = client.post("/chat", json={
        "message": "Rourkela se Ranchi, 8 ton industrial goods, kal"},
        headers=auth_headers(tok))
    assert r.status_code == 200
    done = [json.loads(line) for line in r.text.strip().splitlines() if line.strip()][-1]
    run = done["agents_run"]
    assert run.count("ls05_matchmaker") == 1
    assert run.count("market_context_agent") == 1
    assert run.count("cargo_compatibility") == 1
    assert all(t["contract_violations"] == [] for t in done["agent_trace"])


def test_counter_offer_via_chat_stages_for_approval(client):
    import json as _json

    tok = demo_token("demo-shipper-01")
    r = client.post("/chat", json={
        "message": "counter offer OFF-HIST4 at 40000 rupees"},
        headers=auth_headers(tok))
    done = [_json.loads(line) for line in r.text.strip().splitlines() if line.strip()][-1]
    assert done["status"] == "approval_required"
    assert done["pending_action"]["type"] == "counter_offer"
    assert done["pending_action"]["payload"]["price_inr"] == 40000
    assert "negotiation_agent" in done["agents_run"]
