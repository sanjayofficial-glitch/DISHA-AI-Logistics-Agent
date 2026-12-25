"""Role workflow node tests — shipper review bids / accept quote, trucker
search loads / place bid / milestone updates. All offline (demo store)."""
from __future__ import annotations

from app.nodes.shipper import shipper_accept_quote, shipper_create_load, shipper_review_bids
from app.nodes.trucker import (
    trucker_place_bid,
    trucker_search_loads,
    trucker_update_milestone,
)
from app.state import DishaState


def _state(user_id="demo-shipper-01", **extra) -> DishaState:
    state: DishaState = {"thread_id": "thr-role-1", "user_id": user_id}
    state.update(extra)
    return state


def test_shipper_create_load_stages_pending_action():
    state = _state(intent={
        "action": "create_load",
        "origin": "Rourkela",
        "destination": "Ranchi",
        "material": "Steel",
        "weight_tons": 15,
        "pickup_date": "2026-12-30",
    })
    result = shipper_create_load(state)
    assert result["status"] == "approval_required"
    assert result["approval_required"] is True
    pa = result["pending_action"]
    assert pa["type"] == "create_shipment_request"
    assert pa["payload"]["origin"] == "Rourkela"
    assert pa["payload"]["weight_tonnes"] == 15
    assert pa["payload"]["goods"] == "Steel"


def test_shipper_review_bids_lists_offers():
    state = _state("demo-shipper-01")
    result = shipper_review_bids(state)
    assert result["status"] == "ok"
    assert result["bids"]
    bids = result["bids"]
    assert any(b["request_id"] == "REQ-HIST3" and len(b["offers"]) >= 1 for b in bids)


def test_shipper_accept_quote_requires_offer_id():
    state = _state(intent={"action": "accept_quote"})
    result = shipper_accept_quote(state)
    assert result["status"] == "needs_input"


def test_shipper_accept_quote_stages_pending_action():
    state = _state(intent={"action": "accept_quote", "offer_id": "OFF-HIST4"})
    result = shipper_accept_quote(state)
    assert result["status"] == "approval_required"
    assert result["pending_action"]["type"] == "accept_offer"
    assert result["pending_action"]["payload"]["offer_id"] == "OFF-HIST4"


def test_trucker_search_loads_returns_candidates():
    state = _state("demo-transporter-01", intent={
        "action": "find_loads",
        "origin": "Kolkata",
        "destination": "Rourkela",
    })
    result = trucker_search_loads(state)
    assert result["status"] == "ok"
    assert result["search_mode"] == "find_load"
    assert result["candidates"]
    assert result["reply"]


def test_trucker_place_bid_requires_rate():
    state = _state("demo-transporter-01", intent={"action": "place_bid", "request_id": "REQ-HIST3"})
    result = trucker_place_bid(state)
    assert result["status"] == "needs_input"


def test_trucker_place_bid_stages_pending_action():
    state = _state("demo-transporter-01", intent={
        "action": "place_bid",
        "request_id": "REQ-HIST3",
        "offered_rate_inr": 22000,
    })
    result = trucker_place_bid(state)
    assert result["status"] == "approval_required"
    pa = result["pending_action"]
    assert pa["type"] == "create_transporter_offer"
    assert pa["payload"]["request_id"] == "REQ-HIST3"
    assert pa["payload"]["price_inr"] == 22000


def test_trucker_update_milestone_records():
    # A milestone changes the shipment record, so it stages a pending action
    # for approval instead of writing immediately.
    state = _state("demo-transporter-01", intent={
        "action": "update_milestone",
        "trip_id": "TRIP-0001",
        "milestone": "loaded",
    })
    result = trucker_update_milestone(state)
    assert result["status"] == "approval_required"
    pa = result["pending_action"]
    assert pa["type"] == "record_milestone"
    assert pa["payload"]["trip_id"] == "TRIP-0001"
    assert pa["payload"]["milestone"] == "loaded"


def test_trucker_update_milestone_requires_trip():
    state = _state("demo-transporter-01", intent={"action": "update_milestone"})
    result = trucker_update_milestone(state)
    assert result["status"] == "needs_input"
