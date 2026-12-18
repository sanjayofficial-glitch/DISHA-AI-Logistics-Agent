"""LoadSaathi frontend compatibility routes (/api/disha/*).

The service layer is mocked (same monkeypatch style as the other suites);
auth uses the real demo tokens/fixtures from conftest.
"""
from __future__ import annotations

import json

import app.main as main
from .conftest import auth_headers, demo_token


def _done_payload(response):
    """POST /api/disha/chat streams NDJSON chunks plus a final done object;
    the widget merges them, tests assert on the final done payload."""
    lines = [ln for ln in response.text.strip().splitlines() if ln.strip()]
    return json.loads(lines[-1])


# ---------------------------------------------------------------------------
# GET /api/disha/auth/verify
# ---------------------------------------------------------------------------
def test_verify_without_token_returns_authenticated_false(client):
    r = client.get("/api/disha/auth/verify")
    assert r.status_code == 200
    assert r.json() == {"authenticated": False, "user_id": None, "role": None}


def test_verify_with_invalid_token_returns_authenticated_false(client):
    r = client.get("/api/disha/auth/verify", headers=auth_headers("not.a.jwt"))
    assert r.status_code == 200
    assert r.json() == {"authenticated": False, "user_id": None, "role": None}


def test_verify_with_valid_user_returns_user_id_and_role(client, monkeypatch):
    monkeypatch.setattr(
        main._user_store, "get_profile",
        lambda user_id: {"user_id": user_id, "role": "shipper"} if user_id == "user-verify-1" else None,
    )
    tok = demo_token("user-verify-1")
    r = client.get("/api/disha/auth/verify", headers=auth_headers(tok))
    assert r.status_code == 200
    assert r.json() == {"authenticated": True, "user_id": "user-verify-1", "role": "shipper"}


def test_verify_role_from_user_type_and_never_trusts_client_role(client, monkeypatch):
    monkeypatch.setattr(
        main._user_store, "get_profile",
        lambda user_id: {"user_id": user_id, "user_type": "trucker"},
    )
    tok = demo_token("user-verify-2")
    # a client-sent role must be ignored; the profile wins
    r = client.get("/api/disha/auth/verify", params={"role": "shipper"}, headers=auth_headers(tok))
    assert r.status_code == 200
    assert r.json() == {"authenticated": True, "user_id": "user-verify-2", "role": "trucker"}


def test_verify_valid_user_without_profile_has_null_role(client):
    r = client.get("/api/disha/auth/verify", headers=auth_headers(demo_token("user-no-profile")))
    assert r.status_code == 200
    assert r.json() == {"authenticated": True, "user_id": "user-no-profile", "role": None}


# ---------------------------------------------------------------------------
# POST /api/disha/chat
# ---------------------------------------------------------------------------
def test_disha_chat_maps_trip_candidates_to_loads(client, monkeypatch):
    calls = {}

    def fake_chat(token, message, thread_id=None, lang=None, role_hint=None):
        calls.update(token=token, message=message, thread_id=thread_id)
        return {
            "thread_id": "thr-42",
            "status": "ok",
            "reply": "Found trucks for you.",
            "approval_required": False,
            "pending_action": None,
            "search_mode": "find_truck",
            "candidates": [{
                "id": "TRIP-1",
                "source_table": "trips",
                "origin_city": "rourkela",
                "destination_city": "ranchi",
                "extra": {
                    "transporter_user_id": "user_trucker_001",
                    "departure_date": "2026-12-13",
                    "capacity_tonnes": 20.0,
                    "price_per_tonne": 4500.0,
                    "vehicle_type": "12_wheeler",
                    "reliability_score": 0.92,
                    "note": "internal note must be dropped",
                },
            }],
        }

    monkeypatch.setattr(main.service, "chat", fake_chat)
    tok = demo_token("disha-chat-shipper")
    r = client.post(
        "/api/disha/chat",
        json={
            "message": "Rourkela se Ranchi, 8 ton",
            "sessionId": "sess-123",
            "history": [{"role": "user", "content": "old"}],
            "lang": "hi",
            "pathname": "/loads",
        },
        headers=auth_headers(tok),
    )
    assert r.status_code == 200
    # thin wrapper: same token/message, sessionId mapped to thread_id
    assert calls == {"token": tok, "message": "Rourkela se Ranchi, 8 ton", "thread_id": "sess-123"}

    body = _done_payload(r)
    assert body["ok"] is True
    assert body["message"] == "Found trucks for you."
    assert body["requestId"] == "thr-42"
    assert body["approval_required"] is False
    assert body["pending_action"] is None
    assert body["shipments"] == []
    assert len(body["loads"]) == 1
    load = body["loads"][0]
    assert load["id"] == "TRIP-1"
    assert load["origin_city"] == "rourkela"
    assert load["destination_city"] == "ranchi"
    assert load["departure_date"] == "2026-12-13"
    assert load["available_capacity_tonnes"] == 20.0
    assert load["price_per_tonne"] == 4500.0
    assert load["vehicle_type"] == "12_wheeler"
    assert load["trucker"] == {}
    assert "note" not in load
    assert "extra" not in load


def test_disha_chat_maps_shipment_candidates_to_shipments(client, monkeypatch):
    def fake_chat(token, message, thread_id=None, lang=None, role_hint=None):
        return {
            "thread_id": "thr-43",
            "status": "ok",
            "reply": "Here are matching loads.",
            "approval_required": False,
            "pending_action": None,
            "search_mode": "find_load",
            "candidates": [{
                "id": "REQ-1",
                "source_table": "shipments",
                "origin_city": "rourkela",
                "destination_city": "ranchi",
                "extra": {
                    "shipper_user_id": "user_shipper_001",
                    "pickup_date": "2026-12-14",
                    "weight_tonnes": 8.0,
                    "goods": "Cement bags",
                    "budget_inr": 4900.0,
                    "shipper": {"full_name": "Anita Shipper", "rating": 4.6, "is_verified": True},
                },
            }],
        }

    monkeypatch.setattr(main.service, "chat", fake_chat)
    r = client.post(
        "/api/disha/chat",
        json={"message": "loads from Rourkela to Ranchi"},
        headers=auth_headers(demo_token("disha-chat-trucker")),
    )
    assert r.status_code == 200
    body = _done_payload(r)
    assert body["loads"] == []
    assert len(body["shipments"]) == 1
    shipment = body["shipments"][0]
    assert shipment["id"] == "REQ-1"
    assert shipment["departure_date"] == "2026-12-14"
    assert shipment["weight_tonnes"] == 8.0
    assert shipment["budget_per_tonne"] == 4900.0
    assert shipment["goods_description"] == "Cement bags"
    assert shipment["shipper"] == {"full_name": "Anita Shipper", "rating": 4.6, "is_verified": True}


def test_disha_chat_maps_pending_action_when_approval_required(client, monkeypatch):
    payload = {
        "origin": "rourkela",
        "destination": "ranchi",
        "goods": "steel",
        "weight_tonnes": 8.0,
        "budget_inr": 40000,
    }

    def fake_chat(token, message, thread_id=None, lang=None, role_hint=None):
        return {
            "thread_id": "thr-44",
            "status": "approval_required",
            "reply": "I'm ready to create a request.",
            "approval_required": True,
            "pending_action": {
                "type": "create_shipment_request",
                "summary": "create a PENDING shipment request rourkela → ranchi (8.0t)",
                "payload": payload,
            },
            "candidates": [],
        }

    monkeypatch.setattr(main.service, "chat", fake_chat)
    r = client.post(
        "/api/disha/chat",
        json={"message": "Create a request: Rourkela to Ranchi, 8 tonnes"},
        headers=auth_headers(demo_token("disha-chat-pending")),
    )
    assert r.status_code == 200
    body = _done_payload(r)
    assert body["approval_required"] is True
    assert body["requestId"] == "thr-44"
    assert body["pending_action"]["type"] == "post_load"
    assert body["pending_action"]["actionId"] == "thr-44"
    assert body["pending_action"]["summary"].startswith("create a PENDING shipment request")
    assert body["pending_action"]["details"] == payload


def test_disha_chat_maps_offer_pending_action_to_post_trip(client, monkeypatch):
    def fake_chat(token, message, thread_id=None, lang=None, role_hint=None):
        return {
            "thread_id": "thr-45",
            "status": "approval_required",
            "reply": "Ready to send offer.",
            "approval_required": True,
            "pending_action": {
                "type": "create_transporter_offer",
                "summary": "send a PENDING offer on request REQ-9",
                "payload": {"request_id": "REQ-9", "price_inr": 38000},
            },
            "candidates": [],
        }

    monkeypatch.setattr(main.service, "chat", fake_chat)
    r = client.post(
        "/api/disha/chat",
        json={"message": "send offer for REQ-9 at 38000"},
        headers=auth_headers(demo_token("disha-chat-offer")),
    )
    assert r.status_code == 200
    body = _done_payload(r)
    assert body["pending_action"]["type"] == "post_trip"
    assert body["pending_action"]["actionId"] == "thr-45"


def test_disha_chat_without_token_is_401(client):
    r = client.post("/api/disha/chat", json={"message": "hi"})
    assert r.status_code == 401


def test_disha_chat_service_failure_is_500_json_error(client, monkeypatch):
    def boom(token, message, thread_id=None, lang=None, role_hint=None):
        raise RuntimeError("boom-service")

    monkeypatch.setattr(main.service, "chat", boom)
    r = client.post(
        "/api/disha/chat",
        json={"message": "hi"},
        headers=auth_headers(demo_token("disha-chat-boom")),
    )
    assert r.status_code == 500
    # Internal exception text is logged server-side, never returned to clients.
    assert r.json()["error"] == "service failure"
    assert "boom-service" not in r.text


def test_disha_chat_rate_limit_is_429(client, monkeypatch):
    monkeypatch.setattr(main.settings, "chat_rate_limit_per_min", 1)
    monkeypatch.setattr(
        main.service, "chat",
        lambda token, message, thread_id=None, lang=None, role_hint=None: {
            "thread_id": "thr-rl", "status": "ok", "reply": "ok",
            "approval_required": False, "pending_action": None, "candidates": [],
        },
    )
    headers = auth_headers(demo_token("disha-chat-ratelimit"))
    assert client.post("/api/disha/chat", json={"message": "one"}, headers=headers).status_code == 200
    assert client.post("/api/disha/chat", json={"message": "two"}, headers=headers).status_code == 429


# ---------------------------------------------------------------------------
# POST /api/disha/approve
# ---------------------------------------------------------------------------
def test_disha_approve_true_calls_service_approve(client, monkeypatch):
    calls = {}

    def fake_approve(token, thread_id):
        calls.update(token=token, thread_id=thread_id)
        return {"thread_id": thread_id, "status": "done", "reply": "Done."}

    monkeypatch.setattr(main.service, "approve", fake_approve)
    tok = demo_token("disha-approve-user")
    r = client.post(
        "/api/disha/approve",
        json={"actionId": "thr-1", "approve": True, "requestId": "thr-1"},
        headers=auth_headers(tok),
    )
    assert r.status_code == 200
    assert calls == {"token": tok, "thread_id": "thr-1"}
    body = _done_payload(r)
    assert body["approved"] is True
    assert body["result"]["status"] == "done"


def test_disha_approve_false_calls_service_reject(client, monkeypatch):
    calls = {}

    def fake_reject(token, thread_id):
        calls.update(token=token, thread_id=thread_id)
        return {"thread_id": thread_id, "status": "done", "reply": "Action rejected."}

    monkeypatch.setattr(main.service, "reject", fake_reject)
    tok = demo_token("disha-reject-user")
    r = client.post(
        "/api/disha/approve",
        json={"thread_id": "thr-2", "approve": False},
        headers=auth_headers(tok),
    )
    assert r.status_code == 200
    assert calls == {"token": tok, "thread_id": "thr-2"}
    assert r.json()["approved"] is False
    assert r.json()["result"]["status"] == "done"


def test_disha_approve_forbidden_is_403(client, monkeypatch):
    monkeypatch.setattr(
        main.service, "approve",
        lambda token, thread_id: {"status": "forbidden", "error": "forbidden: not your thread"},
    )
    r = client.post(
        "/api/disha/approve",
        json={"actionId": "thr-3", "approve": True},
        headers=auth_headers(demo_token("disha-approve-other")),
    )
    assert r.status_code == 403


def test_disha_approve_not_found_is_404(client, monkeypatch):
    monkeypatch.setattr(
        main.service, "approve",
        lambda token, thread_id: {"status": "error", "error": "thread not found"},
    )
    r = client.post(
        "/api/disha/approve",
        json={"actionId": "thr-missing", "approve": True},
        headers=auth_headers(demo_token("disha-approve-missing")),
    )
    assert r.status_code == 404
    assert r.json()["error"] == "thread not found"


def test_disha_approve_without_token_is_401(client):
    r = client.post("/api/disha/approve", json={"actionId": "thr-1", "approve": True})
    assert r.status_code == 401
