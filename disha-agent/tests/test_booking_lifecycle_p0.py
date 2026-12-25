"""P0 booking lifecycle regression tests (temporary SQLite DB only).

Covers: unified transporter discovery, booking state-transition guards,
idempotent request creation (sequential + concurrent), quote delivery and
classification, and guided-voice writes going through marketplace tools.
"""
from __future__ import annotations

import json
import threading

from .conftest import auth_headers, demo_token


def _parse_done(resp):
    msgs = [json.loads(x) for x in resp.text.strip().splitlines() if x.strip()]
    return [m for m in msgs if m["type"] == "done"][0]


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


def _create_request_via_chat(client, shipper_tok):
    r = client.post("/chat", json={
        "message": "Create a request: from Rourkela to Ranchi, 8 tonnes, steel, tomorrow, budget 40000",
    }, headers=auth_headers(shipper_tok))
    done = _parse_done(r)
    assert done["status"] == "approval_required", done
    r2 = client.post("/approve", json={"thread_id": done["thread_id"]}, headers=auth_headers(shipper_tok))
    assert r2.status_code == 200 and r2.json()["status"] == "done", r2.text
    reqs = client.get("/portal/shipper/requests", headers=auth_headers(shipper_tok)).json()["requests"]
    created = next(
        x for x in reqs
        if x["origin_city"] == "rourkela" and x["destination_city"] == "ranchi" and x["status"] == "pending"
    )
    return created["id"]


def _make_request_offer_pair():
    """Tool-level fixture: one pending request with two pending offers."""
    created = _tool("demo-shipper-01", "create_shipment_request", {
        "origin": "Rourkela", "destination": "Ranchi", "goods": "steel",
        "weight_tonnes": 8, "pickup_date": "2099-01-01", "budget_inr": 40000,
    })
    assert created.ok, created.error
    request_id = created.data["request_id"]
    offers = []
    for user, price in (("demo-transporter-01", 38000), ("demo-transporter-02", 38500)):
        offer = _tool(user, "create_transporter_offer", {"request_id": request_id, "price_inr": price})
        assert offer.ok, offer.error
        offers.append(offer.data["offer_id"])
    return request_id, offers


# ---------------------------------------------------------------------------
# 1. Unified transporter discovery
# ---------------------------------------------------------------------------

def test_created_request_discoverable_by_transporter_chat_and_portal(client):
    shipper_tok = demo_token("demo-shipper-01")
    transporter_tok = demo_token("demo-transporter-01")
    request_id = _create_request_via_chat(client, shipper_tok)

    # Transporter chat search must surface the chat-created request.
    r = client.post("/chat", json={"message": "Find loads from Rourkela to Ranchi"},
                    headers=auth_headers(transporter_tok))
    done = _parse_done(r)
    assert done["search_mode"] == "find_load", done
    assert request_id in [c["id"] for c in done["candidates"]]

    # Trucker Portal board must surface it too (same source of truth).
    board = client.get("/portal/trucker/shipments", headers=auth_headers(transporter_tok)).json()["shipments"]
    assert request_id in [s["id"] for s in board]


# ---------------------------------------------------------------------------
# 2. Booking state transitions
# ---------------------------------------------------------------------------

def test_confirm_without_accepted_offer_rejected(client):
    shipper_tok = demo_token("demo-shipper-01")
    request_id = _create_request_via_chat(client, shipper_tok)

    # Tool layer: confirm requires an accepted offer.
    tool_result = _tool("demo-shipper-01", "confirm_request", {"request_id": request_id})
    assert tool_result.ok is False
    assert "accepted offer" in (tool_result.error or "").lower()

    # Chat layer: LS-06 validation stops staging and the request stays pending.
    r = client.post("/chat", json={"message": f"confirm request {request_id}"},
                    headers=auth_headers(shipper_tok))
    done = _parse_done(r)
    assert done["status"] == "error"
    assert "accepted" in (done["reply"] or "").lower()
    reqs = client.get("/portal/shipper/requests", headers=auth_headers(shipper_tok)).json()["requests"]
    assert next(x for x in reqs if x["id"] == request_id)["status"] == "pending"


def test_only_one_offer_accepted_and_no_accept_after_confirm():
    from app.config import settings
    from app.database import SQLiteStore

    request_id, (offer1, offer2) = _make_request_offer_pair()
    third = _tool("demo-transporter-01", "create_transporter_offer", {"request_id": request_id, "price_inr": 39000})
    assert third.ok, third.error
    offer3 = third.data["offer_id"]

    accepted = _tool("demo-shipper-01", "accept_offer", {"offer_id": offer1})
    assert accepted.ok, accepted.error

    # Second accept on the same request must lose.
    second = _tool("demo-shipper-01", "accept_offer", {"offer_id": offer2})
    assert second.ok is False
    assert "already been accepted" in (second.error or "").lower()

    # Confirm now succeeds (accepted offer exists), then no further accepts.
    confirmed = _tool("demo-shipper-01", "confirm_request", {"request_id": request_id})
    assert confirmed.ok, confirmed.error
    late = _tool("demo-shipper-01", "accept_offer", {"offer_id": offer3})
    assert late.ok is False

    store = SQLiteStore(settings.db_path)
    offers = store.get_request_offers(request_id)
    assert sum(1 for o in offers if o["status"] == "accepted") == 1
    assert store.get_request(request_id)["status"] == "confirmed"


def test_concurrent_accept_only_one_wins():
    from app.config import settings
    from app.context import clear_request_context, set_request_context
    from app.database import SQLiteStore
    from app.tools.registry import get_tool as registry_get_tool

    request_id, (offer1, offer2) = _make_request_offer_pair()
    barrier = threading.Barrier(2)
    results: list = []

    def _accept(offer_id):
        set_request_context("demo-shipper-01", "test-token")
        try:
            barrier.wait(timeout=10)
            results.append(registry_get_tool("accept_offer").run(SQLiteStore(settings.db_path), {"offer_id": offer_id}))
        finally:
            clear_request_context()

    threads = [threading.Thread(target=_accept, args=(oid,)) for oid in (offer1, offer2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(results) == 2
    assert sum(1 for r in results if r.ok) == 1, [r.error for r in results]
    store = SQLiteStore(settings.db_path)
    accepted = [o for o in store.get_request_offers(request_id) if o["status"] == "accepted"]
    assert len(accepted) == 1


# ---------------------------------------------------------------------------
# 3. Idempotency / duplicate submission
# ---------------------------------------------------------------------------

def test_idempotency_sequential_same_key_same_id():
    from app.config import settings
    from app.database import SQLiteStore

    args = {
        "origin": "Rourkela", "destination": "Kolkata", "goods": "cement",
        "weight_tonnes": 9, "pickup_date": "2099-01-02", "budget_inr": 41000,
        "idempotency_key": "p0-seq-key-1",
    }
    first = _tool("demo-shipper-01", "create_shipment_request", dict(args))
    assert first.ok, first.error
    second = _tool("demo-shipper-01", "create_shipment_request", dict(args))
    assert second.ok, second.error
    assert second.data["request_id"] == first.data["request_id"]
    assert second.data.get("idempotent_replay") is True

    store = SQLiteStore(settings.db_path)
    rows = [r for r in store.get_user_requests("demo-shipper-01")
            if r["destination_city"] == "kolkata" and r["goods"] == "cement" and r["status"] == "pending"]
    assert len(rows) == 1


def test_idempotency_concurrent_same_key_same_id():
    from app.config import settings
    from app.context import clear_request_context, set_request_context
    from app.database import SQLiteStore
    from app.tools.registry import get_tool as registry_get_tool

    args = {
        "origin": "Rourkela", "destination": "Patna", "goods": "rice",
        "weight_tonnes": 7, "pickup_date": "2099-01-03", "budget_inr": 33000,
        "idempotency_key": "p0-conc-key-1",
    }
    barrier = threading.Barrier(4)
    results: list = []

    def _create():
        set_request_context("demo-shipper-01", "test-token")
        try:
            barrier.wait(timeout=10)
            results.append(registry_get_tool("create_shipment_request").run(SQLiteStore(settings.db_path), dict(args)))
        finally:
            clear_request_context()

    threads = [threading.Thread(target=_create) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(results) == 4
    assert all(r.ok for r in results), [r.error for r in results]
    ids = {r.data["request_id"] for r in results}
    assert len(ids) == 1, ids

    store = SQLiteStore(settings.db_path)
    rows = [r for r in store.get_user_requests("demo-shipper-01")
            if r["destination_city"] == "patna" and r["goods"] == "rice" and r["status"] == "pending"]
    assert len(rows) == 1


def test_duplicate_submission_without_key_returns_same_id():
    args = {
        "origin": "Ranchi", "destination": "Kolkata", "goods": "paper",
        "weight_tonnes": 6, "pickup_date": "2099-01-04", "budget_inr": 36000,
    }
    first = _tool("demo-shipper-01", "create_shipment_request", dict(args))
    assert first.ok, first.error
    second = _tool("demo-shipper-01", "create_shipment_request", dict(args))
    assert second.ok, second.error
    assert second.data["request_id"] == first.data["request_id"]
    assert second.data.get("duplicate") is True


# ---------------------------------------------------------------------------
# 4. Freight estimate delivery + honest labelling
# ---------------------------------------------------------------------------

def test_quote_in_search_and_create_responses_not_verified(client):
    shipper_tok = demo_token("demo-shipper-01")

    r = client.post("/chat", json={"message": "Rourkela se Ranchi, 8 ton steel, kal"},
                    headers=auth_headers(shipper_tok))
    done = _parse_done(r)
    assert done.get("quote"), done
    assert done["quote"]["estimated_price_inr"] > 0
    assert done["quote"]["price_classification"] in ("estimate", "indicative")
    assert done["quote"]["price_classification"] != "verified"

    r2 = client.post("/chat", json={
        "message": "Create a request: from Rourkela to Ranchi, 8 tonnes, steel, tomorrow, budget 40000",
    }, headers=auth_headers(shipper_tok))
    done2 = _parse_done(r2)
    assert done2["status"] == "approval_required", done2
    assert done2.get("quote"), done2
    assert done2["quote"]["price_classification"] != "verified"
    assert "estimate" in (done2["quote"].get("label") or "").lower()


# ---------------------------------------------------------------------------
# 5. Guided voice writes go through validated tools
# ---------------------------------------------------------------------------

def test_voice_shipper_commit_creates_request_via_tool():
    from app.config import settings
    from app.database import SQLiteStore
    from app.voice import VoiceSession

    session = VoiceSession("vsi-p0-shipper", "demo-shipper-01", "shipper", "guided", "en", token=None)
    session.draft = {
        "goods": "steel", "origin": "Rourkela", "destination": "Ranchi",
        "weight_tonnes": 8, "pickup_date": "2099-01-05", "budget_inr": 40000,
    }
    resp = session.commit("demo")
    assert resp["status"] == "done", resp
    request = resp["result"]["request"]
    assert request["id"].startswith("REQ-")
    store = SQLiteStore(settings.db_path)
    assert store.get_request(request["id"]) is not None


def test_voice_offer_after_confirm_rejected_via_tool():
    from app.config import settings
    from app.database import SQLiteStore
    from app.voice import VoiceSession

    # Build a confirmed booking through the standard tools first.
    request_id, (offer1, _offer2) = _make_request_offer_pair()
    assert _tool("demo-shipper-01", "accept_offer", {"offer_id": offer1}).ok
    assert _tool("demo-shipper-01", "confirm_request", {"request_id": request_id}).ok

    session = VoiceSession("vsi-p0-trucker", "demo-transporter-01", "trucker", "guided", "en", token=None)
    session.offer_target = {"id": request_id}
    session.offer_price = 37000
    session.phase = "offer"
    before = len(SQLiteStore(settings.db_path).get_request_offers(request_id))
    resp = session.commit_offer("demo")
    assert resp.get("error") == "write_failed", resp
    after = len(SQLiteStore(settings.db_path).get_request_offers(request_id))
    assert after == before
