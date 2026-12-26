"""P0 shipper request lifecycle regression tests (demo mode).

Covers the complete shipper journey:
  request -> discovery -> matching -> estimate -> approval -> persistent
  booking/request -> history,
  plus rejection, duplicate approval, cross-user permissions, and
  refresh persistence (data survives re-fetch / page reload).

Every path is exercised through the public HTTP API so the tests reflect
what a real user experiences end to end.

Note: seed data already contains demo-shipper-01 requests on the
rourkela->ranchi corridor, so these tests use Patna->Jamshedpur to avoid
colliding with pre-seeded rows.
"""

from __future__ import annotations

import json

from .conftest import auth_headers, demo_token


def parse_stream(resp) -> list[dict]:
    return [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]


# ---------------------------------------------------------------------------
# Helper: full shipper flow end to end
# ---------------------------------------------------------------------------

def _create_request_via_chat(client, tok, message=None):
    """Create a shipment request via chat. Returns (thread_id, pending_action)."""
    if message is None:
        message = ("Create a shipment request from Patna to Jamshedpur, "
                   "10 tonnes, steel, tomorrow, budget 40000")
    r = client.post("/chat", json={"message": message}, headers=auth_headers(tok))
    assert r.status_code == 200, r.text
    done = [m for m in parse_stream(r) if m["type"] == "done"][0]
    assert done["status"] == "approval_required", done
    assert done["pending_action"] is not None, done
    assert done["pending_action"]["type"] == "create_shipment_request", done
    return done["thread_id"], done["pending_action"]


def _shipper_requests(client, tok):
    r = client.get("/portal/shipper/requests", headers=auth_headers(tok))
    assert r.status_code == 200, r.text
    return r.json()["requests"]


def _find_request(reqs, origin="patna", destination="jamshedpur"):
    return next(
        (x for x in reqs
         if (x["origin_city"] or "").lower() == origin
         and (x["destination_city"] or "").lower() == destination),
        None,
    )


# ---------------------------------------------------------------------------
# 1. Shipper request -> discovery -> matching -> estimate -> approval ->
#    persistent booking/request -> history
# ---------------------------------------------------------------------------

def test_shipper_request_to_persistent_booking_history(client):
    """Full shipper journey: create request, approve, verify persistence + history."""
    tok = demo_token("demo-shipper-01")

    # --- Step 1: Discovery + matching + estimate (chat search returns quote) ---
    r = client.post("/chat", json={
        "message": "Patna se Jamshedpur, 10 ton steel, kal",
    }, headers=auth_headers(tok))
    msgs = parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    # Shipper posting a load = finding a truck (not finding a load)
    assert done["search_mode"] == "find_truck", done
    assert done.get("quote"), "expected a freight estimate in discovery"
    quote = done["quote"]
    assert quote["estimated_price_inr"] > 0
    assert quote["price_classification"] in ("estimate", "indicative")
    assert quote["price_classification"] != "verified"

    # --- Step 2: Create request via chat (approval_required) ---
    thread_id, pa = _create_request_via_chat(client, tok)
    assert pa["payload"]["origin"].lower() == "patna"
    assert pa["payload"]["destination"].lower() == "jamshedpur"
    assert pa["payload"]["weight_tonnes"] == 10
    assert pa["payload"]["goods"].lower() == "steel"

    # Nothing written yet: request not in history until approved.
    reqs_before = _shipper_requests(client, tok)
    assert _find_request(reqs_before) is None, "request must not persist before approval"

    # --- Step 3: Approve -> write executes ---
    r2 = client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(tok))
    assert r2.status_code == 200, r2.text
    assert r2.json()["status"] == "done", r2.text

    # --- Step 4: Persistent booking/request appears in history ---
    reqs_after = _shipper_requests(client, tok)
    created = _find_request(reqs_after)
    assert created is not None, "approved request must appear in shipper history"
    assert created["status"] == "pending", created
    assert created["origin_city"].lower() == "patna"
    assert created["destination_city"].lower() == "jamshedpur"
    request_id = created["id"]
    assert request_id.startswith("REQ-")

    # --- Step 5: Refresh persistence (re-fetch simulates page reload) ---
    reqs_again = _shipper_requests(client, tok)
    persisted = _find_request(reqs_again)
    assert persisted is not None, "request must survive re-fetch (refresh persistence)"
    assert persisted["id"] == request_id
    assert persisted["status"] == "pending"
    assert persisted["budget_inr"] == 40000

    # Events history recorded
    events = client.get(f"/threads/{thread_id}/events", headers=auth_headers(tok))
    assert events.status_code == 200, events.text
    evs = events.json()["events"]
    assert any(e["node"] == "execute" and e["status"] == "done" for e in evs), evs


# ---------------------------------------------------------------------------
# 2. Rejection -> writes nothing
# ---------------------------------------------------------------------------

def test_rejection_writes_nothing_and_stays_out_of_history(client):
    """Rejecting a pending action must not persist any request."""
    tok = demo_token("demo-shipper-01")
    thread_id, _ = _create_request_via_chat(client, tok)

    r = client.post("/reject", json={"thread_id": thread_id}, headers=auth_headers(tok))
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "done", r.text

    reqs = _shipper_requests(client, tok)
    assert _find_request(reqs) is None, "rejected request must not appear in history"


def test_rejected_then_recreate_still_works(client):
    """After rejection, the user can create the same request again successfully."""
    tok = demo_token("demo-shipper-01")
    thread_id, _ = _create_request_via_chat(client, tok)
    client.post("/reject", json={"thread_id": thread_id}, headers=auth_headers(tok))

    # Recreate the same request
    thread_id2, pa2 = _create_request_via_chat(client, tok)
    assert thread_id2 != thread_id
    r2 = client.post("/approve", json={"thread_id": thread_id2}, headers=auth_headers(tok))
    assert r2.status_code == 200 and r2.json()["status"] == "done"

    reqs = _shipper_requests(client, tok)
    assert _find_request(reqs) is not None


# ---------------------------------------------------------------------------
# 3. Duplicate approval -> second approval fails
# ---------------------------------------------------------------------------

def test_duplicate_approval_second_attempt_fails(client):
    """Approving the same pending action twice: only the first write executes."""
    tok = demo_token("demo-shipper-01")
    thread_id, _ = _create_request_via_chat(client, tok)

    # First approval succeeds
    r1 = client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(tok))
    assert r1.status_code == 200, r1.text
    assert r1.json()["status"] == "done"

    # Count requests after first approval
    reqs_after_first = _shipper_requests(client, tok)
    count_after_first = sum(1 for x in reqs_after_first if _find_request([x]) is not None)
    assert count_after_first == 1, f"expected 1 new request, got {count_after_first}"

    # Second approval on the same thread: pending_action was cleared, so nothing to approve
    r2 = client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(tok))
    assert r2.status_code in (404, 400), f"expected 404/400 for duplicate approval, got {r2.status_code}: {r2.text}"
    body = r2.json()
    assert body.get("detail") in ("nothing to approve", "thread not found"), body

    # No duplicate request written
    reqs_after_second = _shipper_requests(client, tok)
    count_after_second = sum(1 for x in reqs_after_second if _find_request([x]) is not None)
    assert count_after_second == count_after_first, "duplicate approval must not create a second request"


# ---------------------------------------------------------------------------
# 4. Permissions: cross-user, role mismatch, invalid token
# ---------------------------------------------------------------------------

def test_cross_user_approval_forbidden(client):
    """User B cannot approve User A's pending request (403)."""
    owner = demo_token("demo-shipper-01")
    other = demo_token("demo-shipper-02")
    thread_id, _ = _create_request_via_chat(client, owner)

    r = client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(other))
    assert r.status_code == 403, f"expected 403 for cross-user approval, got {r.status_code}: {r.text}"


def test_cross_user_reject_forbidden(client):
    """User B cannot reject User A's pending request (403)."""
    owner = demo_token("demo-shipper-01")
    other = demo_token("demo-shipper-02")
    thread_id, _ = _create_request_via_chat(client, owner)

    r = client.post("/reject", json={"thread_id": thread_id}, headers=auth_headers(other))
    assert r.status_code == 403, f"expected 403 for cross-user reject, got {r.status_code}: {r.text}"


def test_cross_user_cannot_see_history(client):
    """User B cannot see User A's requests in history (data isolation)."""
    owner = demo_token("demo-shipper-01")
    other = demo_token("demo-shipper-02")
    thread_id, _ = _create_request_via_chat(client, owner)
    client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(owner))

    owner_reqs = _shipper_requests(client, owner)
    other_reqs = _shipper_requests(client, other)

    owner_ids = {x["id"] for x in owner_reqs}
    other_ids = {x["id"] for x in other_reqs}
    assert not (owner_ids & other_ids), "users must not see each other's requests"


def test_shipper_cannot_place_bid_trucker_action(client):
    """Shipper attempting a trucker-only action (place bid) is rejected/redirected."""
    tok = demo_token("demo-shipper-01")
    r = client.post("/api/voice/command",
                    json={"transcript": "place bid on load REQ-00001 for 50000",
                          "role": "shipper"},
                    headers=auth_headers(tok))
    assert r.status_code == 200, r.text
    body = r.json()
    # Shipper should be told this is a trucker action / needs trucker role
    assert body["status"] in ("needs_input", "error"), body


def test_invalid_token_rejected(client):
    """Requests without a valid JWT are rejected."""
    r = client.post("/approve", json={"thread_id": "thr-000000000000"})
    assert r.status_code == 401, f"expected 401 for missing token, got {r.status_code}"


def test_expired_or_bad_token_rejected(client):
    """Malformed token is rejected."""
    r = client.post("/approve", json={"thread_id": "thr-000000000000"},
                    headers={"Authorization": "Bearer not-a-real-token"})
    assert r.status_code == 401, f"expected 401 for bad token, got {r.status_code}: {r.text}"


# ---------------------------------------------------------------------------
# 5. Refresh persistence: data stable across repeated fetches
# ---------------------------------------------------------------------------

def test_history_stable_across_repeated_fetches(client):
    """Re-fetching history returns the same requests (simulating page refresh)."""
    tok = demo_token("demo-shipper-01")
    thread_id, _ = _create_request_via_chat(client, tok)
    client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(tok))

    snapshots = []
    for _ in range(3):
        reqs = _shipper_requests(client, tok)
        snapshots.append([(x["id"], x["status"], x["origin_city"], x["destination_city"])
                          for x in reqs])

    assert all(s == snapshots[0] for s in snapshots), "history must be stable across re-fetches"
    assert any(s[0][1] == "pending" for s in snapshots), "approved request must be in history"


# ---------------------------------------------------------------------------
# 6. Offer lifecycle: create offer -> accept -> confirm -> confirmed booking
# ---------------------------------------------------------------------------

def test_shipper_offer_accept_confirm_confirmed_booking(client):
    """Shipper creates request, transporter offers, shipper accepts + confirms -> confirmed."""
    shipper = demo_token("demo-shipper-01")
    transporter = demo_token("demo-transporter-01")

    # Shipper creates + approves request
    thread_id, _ = _create_request_via_chat(client, shipper)
    client.post("/approve", json={"thread_id": thread_id}, headers=auth_headers(shipper))
    reqs = _shipper_requests(client, shipper)
    request_id = _find_request(reqs)["id"]

    # Transporter sends an offer via chat
    r = client.post("/chat", json={"message": f"send offer for {request_id} at 38000"},
                    headers=auth_headers(transporter))
    msgs = parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["status"] == "approval_required", done
    assert done["pending_action"]["type"] == "create_transporter_offer", done
    client.post("/approve", json={"thread_id": done["thread_id"]}, headers=auth_headers(transporter))

    # Offer appears pending for the transporter
    offers = client.get("/portal/trucker/offers", headers=auth_headers(transporter)).json()["offers"]
    offer = next(o for o in offers if o["request_id"] == request_id)
    assert offer["status"] == "pending"
    offer_id = offer["id"]

    # Shipper accepts the offer (needs approval)
    r = client.post("/chat", json={"message": f"accept offer {offer_id}"},
                    headers=auth_headers(shipper))
    msgs = parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["status"] == "approval_required", done
    client.post("/approve", json={"thread_id": done["thread_id"]}, headers=auth_headers(shipper))

    # Offer now accepted
    offers = client.get("/portal/trucker/offers", headers=auth_headers(transporter)).json()["offers"]
    assert next(o for o in offers if o["id"] == offer_id)["status"] == "accepted"

    # Shipper confirms the request -> confirmed booking
    r = client.post("/chat", json={"message": f"confirm request {request_id}"},
                    headers=auth_headers(shipper))
    msgs = parse_stream(r)
    done = [m for m in msgs if m["type"] == "done"][0]
    assert done["status"] == "approval_required", done
    client.post("/approve", json={"thread_id": done["thread_id"]}, headers=auth_headers(shipper))

    # Request is now confirmed in history
    reqs = _shipper_requests(client, shipper)
    confirmed = _find_request(reqs)
    assert confirmed is not None
    assert confirmed["status"] == "confirmed", confirmed
    assert confirmed.get("confirmed_at")
