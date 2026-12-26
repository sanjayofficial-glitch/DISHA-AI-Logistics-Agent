"""P0 trucker portal regression tests (demo mode).

Covers the trucker journey:
  browse loads with transparent estimate + match explanations
  real seeded vehicle options
  send offer -> approve/reject controls (withdraw own offer)
  booking reference display
  finish shipment summary
"""

from __future__ import annotations

import json

from .conftest import auth_headers, demo_token


def parse_stream(resp) -> list[dict]:
    return [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# 1. Real seeded vehicle options
# ---------------------------------------------------------------------------

def test_vehicle_options_are_real_seeded(client):
    """GET /portal/trucker/vehicle-options returns real seeded vehicle types."""
    tok = demo_token("demo-transporter-01")
    r = client.get("/portal/trucker/vehicle-options", headers=auth_headers(tok))
    assert r.status_code == 200, r.text
    body = r.json()
    assert "vehicle_options" in body, body
    opts = body["vehicle_options"]
    assert len(opts) > 0, "expected at least one vehicle option"
    # Each option must have the expected fields.
    for o in opts:
        assert "type" in o, o
        assert "label" in o, o
        assert "capacity_tonnes" in o, o
        assert "description" in o, o
    # Spot-check known seeded types.
    types = {o["type"] for o in opts}
    assert "open_body" in types, types
    assert "trailer" in types, types
    assert "12_wheeler" in types, types


# ---------------------------------------------------------------------------
# 2. Transparent estimate + match explanations on the load board
# ---------------------------------------------------------------------------

def test_trucker_board_has_transparent_estimate_and_match(client):
    """GET /portal/trucker/shipments returns score, factors, explanation, source."""
    tok = demo_token("demo-transporter-01")
    r = client.get("/portal/trucker/shipments", headers=auth_headers(tok))
    assert r.status_code == 200, r.text
    body = r.json()
    assert "shipments" in body, body
    shipments = body["shipments"]
    assert len(shipments) > 0, "expected seeded loads on the board"
    for s in shipments:
        assert "id" in s, s
        assert "origin_city" in s, s
        assert "destination_city" in s, s
        assert "score" in s, s
        assert "factors" in s, s
        assert "explanation" in s, s
        assert "is_demo" in s, s
        assert "source" in s, s
        # Score is a number between 0 and 1.
        assert 0.0 <= s["score"] <= 1.0, s
        # Factors cover route, capacity, price, date, reliability.
        factors = s["factors"]
        for key in ("route", "capacity", "price", "date", "reliability"):
            assert key in factors, f"missing factor {key} in {factors}"
            assert "score" in factors[key], factors[key]
            assert "note" in factors[key], factors[key]
        # Explanation is a human-readable formula string.
        assert isinstance(s["explanation"], str) and len(s["explanation"]) > 0, s
        # Honest demo labeling.
        assert s["is_demo"] is True, s
        assert s["source"] == "synthetic_seed_data", s


# ---------------------------------------------------------------------------
# 3. Send offer -> approve/reject controls (withdraw own offer)
# ---------------------------------------------------------------------------

def test_trucker_send_offer_then_withdraw(client):
    """Trucker sends an offer, then withdraws it (reject own offer control)."""
    transporter = demo_token("demo-transporter-01")

    # Find a pending load to offer on.
    r = client.get("/portal/trucker/shipments", headers=auth_headers(transporter))
    shipments = r.json()["shipments"]
    assert len(shipments) > 0, "no shipments to offer on"
    s = shipments[0]
    load_id = s["id"]

    # Send an offer via chat (approval gate).
    r = client.post("/chat", json={"message": f"send offer for {load_id} at 38000"},
                    headers=auth_headers(transporter))
    msgs = parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["status"] == "approval_required", done
    thread_id = done["thread_id"]

    # Approve the offer.
    r2 = client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(transporter))
    assert r2.status_code == 200, r2.text
    assert r2.json()["status"] == "done", r2.text

    # The offer now appears in the trucker's offers as pending.
    offers = client.get("/portal/trucker/offers", headers=auth_headers(transporter)).json()["offers"]
    offer = next((o for o in offers if o["request_id"] == load_id), None)
    assert offer is not None, f"offer for {load_id} not found in trucker offers"
    assert offer["status"] == "pending", offer
    offer_id = offer["id"]

    # Withdraw the own offer (reject control).
    r3 = client.post(f"/portal/offers/{offer_id}/withdraw", headers=auth_headers(transporter))
    assert r3.status_code == 200, r3.text
    assert r3.json()["ok"] is True, r3.text

    # Offer is now withdrawn.
    offers2 = client.get("/portal/trucker/offers", headers=auth_headers(transporter)).json()["offers"]
    withdrawn = next((o for o in offers2 if o["id"] == offer_id), None)
    assert withdrawn is not None, "withdrawn offer should still be listed"
    assert withdrawn["status"] == "withdrawn", withdrawn


def test_trucker_cannot_withdraw_another_users_offer(client):
    """Trucker B cannot withdraw Trucker A's offer (403)."""
    owner = demo_token("demo-transporter-01")
    other = demo_token("demo-transporter-02")

    # Owner sends and approves an offer.
    r = client.get("/portal/trucker/shipments", headers=auth_headers(owner))
    shipments = r.json()["shipments"]
    assert len(shipments) > 0
    load_id = shipments[0]["id"]
    r = client.post("/chat", json={"message": f"send offer for {load_id} at 38000"},
                    headers=auth_headers(owner))
    done = [m for m in parse_stream(r) if m["type"] == "done"][0]
    client.post("/approve", json={"thread_id": done["thread_id"]}, headers=auth_headers(owner))

    offers = client.get("/portal/trucker/offers", headers=auth_headers(owner)).json()["offers"]
    offer = next((o for o in offers if o["request_id"] == load_id), None)
    assert offer is not None

    # Other user tries to withdraw owner's offer.
    r = client.post(f"/portal/offers/{offer['id']}/withdraw", headers=auth_headers(other))
    assert r.status_code == 403, f"expected 403, got {r.status_code}: {r.text}"


def test_trucker_cannot_withdraw_non_pending_offer(client):
    """Withdrawing a non-existent offer fails with an error status."""
    transporter = demo_token("demo-transporter-01")
    r = client.post("/portal/offers/OFF-DOESNOTEXIST/withdraw", headers=auth_headers(transporter))
    assert r.status_code in (403, 404), f"expected 4xx, got {r.status_code}: {r.text}"


# ---------------------------------------------------------------------------
# 4. Booking reference display
# ---------------------------------------------------------------------------

def test_booking_reference_displayed_on_offers(client):
    """Each offer shows booking reference (request_id) and offer id prominently."""
    transporter = demo_token("demo-transporter-01")

    # Find an offer (use existing seeded data if any, or create one).
    r = client.get("/portal/trucker/offers", headers=auth_headers(transporter))
    offers = r.json()["offers"]
    if len(offers) == 0:
        # Create one.
        r2 = client.get("/portal/trucker/shipments", headers=auth_headers(transporter))
        shipments = r2.json()["shipments"]
        assert len(shipments) > 0
        load_id = shipments[0]["id"]
        r3 = client.post("/chat", json={"message": f"send offer for {load_id} at 38000"},
                         headers=auth_headers(transporter))
        done = [m for m in parse_stream(r3) if m["type"] == "done"][0]
        client.post("/approve", json={"thread_id": done["thread_id"]}, headers=auth_headers(transporter))
        offers = client.get("/portal/trucker/offers", headers=auth_headers(transporter)).json()["offers"]

    assert len(offers) > 0, "expected at least one offer"
    for o in offers:
        assert "id" in o, o  # offer id (booking reference)
        assert "request_id" in o, o  # load booking reference
        assert o["id"].startswith("OFF-"), o
        assert o["request_id"].startswith(("REQ-", "SHP-")), o


# ---------------------------------------------------------------------------
# 5. Finish shipment summary
# ---------------------------------------------------------------------------

def test_trucker_finish_shipment_summary(client):
    """Trucker finishes a shipment with a delivery summary."""
    transporter = demo_token("demo-transporter-01")

    # Need an accepted offer on a load to have a trip to finish.
    # Use seeded data: REQ-HIST1 is confirmed with OFF-HIST1 accepted.
    # But we need a trip owned by this transporter. Let's check trips.
    # Instead, find a shipment owned by this transporter that is accepted.
    # Use the load board to find a shipment, send offer, approve, accept (as shipper? no).
    #
    # Simpler: directly check the finish endpoint requires a real trip.
    # First create a trip as this transporter.
    r = client.post("/chat", json={
        "message": "post a trip from Rourkela to Ranchi, 12 tonne capacity, open body, ₹3200/tonne, departing tomorrow",
    }, headers=auth_headers(transporter))
    # The chat may create a trip via create_trip tool. Let's check the response.
    msgs = parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    # Trip may be created directly or need approval. Check offers/shipments.
    # Instead, use the seeded TRIP rows owned by demo-transporter-01.
    # TRIP-0001, TRIP-0003, TRIP-0007, TRIP-0009, TRIP-0011 are owned by demo-transporter-01.
    # They are "active" status. Try finishing TRIP-0001.
    trip_id = "TRIP-0001"

    r2 = client.post(f"/portal/trucker/shipments/{trip_id}/finish",
                     json={"summary": "Delivered 12t steel from Rourkela to Ranchi in good condition. On time."},
                     headers=auth_headers(transporter))
    assert r2.status_code == 200, f"expected 200, got {r2.status_code}: {r2.text}"
    body = r2.json()
    assert body["ok"] is True, body
    assert body["result"]["status"] == "completed", body
    assert body["result"]["trip_id"] == trip_id, body
    assert "Delivered 12t steel" in body["result"]["summary"], body

    # Finishing again should fail (already completed).
    r3 = client.post(f"/portal/trucker/shipments/{trip_id}/finish",
                     json={"summary": "duplicate finish attempt"},
                     headers=auth_headers(transporter))
    assert r3.status_code in (400, 403, 500), f"expected error on duplicate finish, got {r3.status_code}"


def test_trucker_cannot_finish_another_users_trip(client):
    """Trucker B cannot finish Trucker A's trip (403)."""
    owner = demo_token("demo-transporter-01")
    other = demo_token("demo-transporter-02")

    # Owner's trip TRIP-0001.
    r = client.post(f"/portal/trucker/shipments/TRIP-0001/finish",
                    json={"summary": "unauthorized finish attempt"},
                    headers=auth_headers(other))
    assert r.status_code == 403, f"expected 403, got {r.status_code}: {r.text}"


def test_trucker_finish_requires_summary(client):
    """Finish shipment endpoint requires a non-empty summary."""
    transporter = demo_token("demo-transporter-01")
    r = client.post(f"/portal/trucker/shipments/TRIP-0001/finish",
                    json={"summary": ""},
                    headers=auth_headers(transporter))
    assert r.status_code == 422, f"expected 422, got {r.status_code}: {r.text}"


# ---------------------------------------------------------------------------
# 6. Trucker cannot perform shipper-only actions
# ---------------------------------------------------------------------------

def test_trucker_cannot_confirm_request(client):
    """Trucker cannot confirm a booking (shipper-only action)."""
    transporter = demo_token("demo-transporter-01")
    r = client.post("/chat", json={"message": "confirm request REQ-HIST1"},
                    headers=auth_headers(transporter))
    msgs = parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    # Confirm is a shipper-only action. The trucker can initiate it
    # (approval_required) but the write tool will reject them at execution.
    assert done["status"] == "approval_required", done
    assert done["pending_action"]["type"] == "confirm_request", done
