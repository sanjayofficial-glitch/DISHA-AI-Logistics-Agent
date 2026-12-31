"""Regression tests for write safety and truthful defaults."""
from __future__ import annotations

import pytest

from app.config import settings
from app.context import clear_request_context, set_request_context
from app.db.supabase import SupabaseStore
from app.nodes.orchestration import _action_payload, coordinate
from app.nodes.shipper import shipper_create_load
from app.state import DishaState
from app.tools.registry import get_tool as registry_get_tool
from app.database import SQLiteStore


def _tool_call(user_id: str, tool: str, args: dict):
    set_request_context(user_id, "test-token")
    try:
        return registry_get_tool(tool).run(SQLiteStore(settings.db_path), args)
    finally:
        clear_request_context()


def test_create_request_does_not_invent_weight():
    tool, payload = _action_payload("create_request", {
        "origin": "Rourkela",
        "destination": "Ranchi",
    })
    assert tool == "create_shipment_request"
    assert payload["weight_tonnes"] is None


def test_coordinate_asks_for_missing_weight_instead_of_staging():
    state: DishaState = {
        "thread_id": "thr-safety-1",
        "user_id": "demo-shipper-01",
        "intent": {
            "action": "create_request",
            "origin": "Rourkela",
            "destination": "Ranchi",
        },
    }
    result = coordinate(state)
    assert result["status"] == "needs_input"
    assert result["pending_action"] is None


def test_shipper_create_load_requires_weight():
    state: DishaState = {
        "thread_id": "thr-safety-2",
        "user_id": "demo-shipper-01",
        "intent": {"action": "create_request", "origin": "Rourkela", "destination": "Ranchi"},
    }
    result = shipper_create_load(state)
    assert result["status"] == "needs_input"
    assert result.get("pending_action") is None


def test_role_gate_blocks_unprofiled_signed_in_user():
    """Unprofiled signed-in user is blocked on create_shipment_request (fail closed)."""
    result = _tool_call("unprofiled-writer", "create_shipment_request", {
        "origin": "Rourkela",
        "destination": "Ranchi",
        "goods": "Steel",
        "weight_tonnes": 8,
        "pickup_date": "2026-12-30",
    })
    assert result.ok is False
    assert "requires a completed shipper profile" in (result.error or "").lower()


def test_trucker_cannot_create_shipment_request():
    result = _tool_call("demo-transporter-01", "create_shipment_request", {
        "origin": "Rourkela",
        "destination": "Ranchi",
        "goods": "Steel",
        "weight_tonnes": 8,
        "pickup_date": "2026-12-30",
    })
    assert result.ok is False
    assert "requires a completed shipper profile" in (result.error or "").lower()


def test_trucker_cannot_accept_offer():
    result = _tool_call("demo-transporter-01", "accept_offer", {"offer_id": "OFF-HIST4"})
    assert result.ok is False
    assert "requires a completed shipper profile" in (result.error or "").lower()


def test_trucker_cannot_confirm_request():
    result = _tool_call("demo-transporter-01", "confirm_request", {"request_id": "REQ-HIST3"})
    assert result.ok is False
    assert "requires a completed shipper profile" in (result.error or "").lower()


def test_shipper_cannot_create_trip():
    result = _tool_call("demo-shipper-01", "create_trip", {
        "origin": "Rourkela",
        "destination": "Ranchi",
        "vehicle_type": "open_body",
        "vehicle_number": "OD-02-XY-9999",
        "capacity_tonnes": 9,
        "departure_date": "2026-12-30",
        "price_per_tonne": 3100,
    })
    assert result.ok is False
    assert "requires a completed trucker profile" in (result.error or "").lower()


def test_shipper_cannot_create_transporter_offer():
    result = _tool_call("demo-shipper-01", "create_transporter_offer", {
        "request_id": "REQ-HIST3",
        "price_inr": 50000,
    })
    assert result.ok is False
    assert "requires a completed trucker profile" in (result.error or "").lower()


def test_transporter_cannot_accept_own_offer():
    result = _tool_call("demo-transporter-01", "accept_offer", {"offer_id": "OFF-HIST4"})
    assert result.ok is False
    assert "shipper" in (result.error or "").lower()


def test_shipper_can_accept_offer():
    result = _tool_call("demo-shipper-01", "accept_offer", {"offer_id": "OFF-HIST4"})
    assert result.ok is True
    assert result.data["status"] == "accepted"


def test_shipper_can_reject_offer():
    result = _tool_call("demo-shipper-01", "reject_offer", {"offer_id": "OFF-HIST5"})
    assert result.ok is True
    assert result.data["status"] == "rejected"


def test_transporter_cannot_reject_offer():
    result = _tool_call("demo-transporter-01", "reject_offer", {"offer_id": "OFF-HIST4"})
    assert result.ok is False
    assert "shipper" in (result.error or "").lower()


def test_shipper_cannot_record_milestone():
    result = _tool_call("demo-shipper-01", "record_milestone", {
        "trip_id": "TRIP-0001", "milestone": "loaded",
    })
    assert result.ok is False
    # Role error (not only trip-ownership): shipper profile fails trucker gate first.
    assert "requires a completed trucker profile" in (result.error or "").lower()


def test_trucker_can_record_milestone_on_own_trip():
    result = _tool_call("demo-transporter-01", "record_milestone", {
        "trip_id": "TRIP-0001", "milestone": "loaded", "note": "loading done",
    })
    assert result.ok is True
    assert result.data["milestone"]["trip_id"] == "TRIP-0001"
    assert result.data["milestone"]["milestone"] == "loaded"


def test_picked_up_milestone_advances_accepted_request_to_in_transit():
    # TRIP-0001 is linked to REQ-HIST1 via ACCEPTED offer OFF-HIST1 only.
    result = _tool_call("demo-transporter-01", "record_milestone", {
        "trip_id": "TRIP-0001", "milestone": "picked_up", "note": "picked up",
    })
    assert result.ok is True
    store = SQLiteStore(settings.db_path)
    assert store.get_request("REQ-HIST1")["status"] == "in_transit"


def test_create_request_stores_stated_load_details():
    result = _tool_call("demo-shipper-01", "create_shipment_request", {
        "origin": "Rourkela",
        "destination": "Sambalpur",
        "goods": "SafetyTest steel coils",
        "weight_tonnes": 7.77,
        "pickup_date": "2026-12-30",
        "dimensions": "12 ft coils",
        "handling_instructions": "Crane unloading at gate 2",
        "time_window": "morning 8-11",
    })
    assert result.ok is True
    row = result.data["row"]
    assert row["dimensions"] == "12 ft coils"
    assert row["handling_instructions"] == "Crane unloading at gate 2"
    assert row["time_window"] == "morning 8-11"


def test_create_trip_stores_flexible_stops():
    result = _tool_call("demo-transporter-01", "create_trip", {
        "origin": "Rourkela",
        "destination": "Ranchi",
        "vehicle_type": "open_body",
        "vehicle_number": "OD-02-XY-9999",
        "capacity_tonnes": 9.5,
        "departure_date": "2026-12-30",
        "price_per_tonne": 3100,
        "flexible_stops": "Jharsuguda, Sundargarh",
    })
    assert result.ok is True
    assert result.data["row"]["flexible_stops"] == "Jharsuguda, Sundargarh"


def test_coordinate_stages_milestone_for_approval():
    state: DishaState = {
        "thread_id": "thr-safety-milestone",
        "user_id": "demo-transporter-01",
        "intent": {
            "action": "update_milestone",
            "trip_id": "TRIP-0001",
            "milestone": "loaded",
        },
    }
    result = coordinate(state)
    assert result["status"] == "approval_required"
    assert result["pending_action"]["type"] == "record_milestone"
    assert result["pending_action"]["payload"]["trip_id"] == "TRIP-0001"


def test_supabase_shipment_requires_pickup_date_and_goods():
    store = SupabaseStore("https://example.invalid", "anon", "token")
    with pytest.raises(ValueError, match="pickup_date"):
        store.create_shipment_request({
            "shipper_user_id": "s1",
            "origin": "Rourkela",
            "destination": "Ranchi",
            "goods": "Steel",
            "weight_tonnes": 8,
        })
    with pytest.raises(ValueError, match="goods"):
        store.create_shipment_request({
            "shipper_user_id": "s1",
            "origin": "Rourkela",
            "destination": "Ranchi",
            "goods": "",
            "weight_tonnes": 8,
            "pickup_date": "2026-12-30",
        })


def test_supabase_trip_requires_vehicle_number():
    store = SupabaseStore("https://example.invalid", "anon", "token")
    with pytest.raises(ValueError, match="vehicle_number"):
        store.create_trip({
            "transporter_user_id": "t1",
            "origin": "Rourkela",
            "destination": "Ranchi",
            "capacity_tonnes": 10,
            "price_per_tonne": 3000,
            "departure_date": "2026-12-30",
            "vehicle_type": "open_body",
        })


def test_supabase_trip_does_not_invent_vehicle_type():
    store = SupabaseStore("https://example.invalid", "anon", "token")
    with pytest.raises(ValueError, match="vehicle_type"):
        store.create_trip({
            "transporter_user_id": "t1",
            "origin": "Rourkela",
            "destination": "Ranchi",
            "capacity_tonnes": 10,
            "price_per_tonne": 3000,
            "departure_date": "2026-12-30",
            "vehicle_number": "OD-01-AB-1234",
        })


def test_store_flags_demo_data_truthfully():
    """A keyless SQLite run must not label its rows as live."""
    from app.tools.matching import rank_candidates

    assert SQLiteStore(settings.db_path).is_demo_store is True
    assert SupabaseStore.is_demo_store is False
    rows = [{"id": "t1", "origin_city": "rourkela", "destination_city": "ranchi",
             "capacity_tonnes": 10, "price_per_tonne": 3000}]
    intent = {"origin": "Rourkela", "destination": "Ranchi"}
    demo = rank_candidates(rows, intent, "find_truck", is_demo=True)[0]
    live = rank_candidates(rows, intent, "find_truck", is_demo=False)[0]
    assert demo["is_demo"] is True and demo["source"] == "synthetic_seed_data"
    assert live["is_demo"] is False and live["source"] == "live"
