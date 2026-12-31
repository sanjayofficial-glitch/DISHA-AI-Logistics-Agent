"""Supabase adapter contract tests (mocked httpx, no network).

Pins the LoadSaathi-aligned payloads: offer decline/cancel statuses, no
`trips.note`, no `decided_at`, and notifications via RPC (never a direct
counterparty table insert).
"""
from __future__ import annotations

from app.db.supabase import SupabaseStore


class _FakeResponse:
    status_code = 200

    def __init__(self, data):
        self._data = data

    def json(self):
        return self._data

    def raise_for_status(self):
        return None


class _FakeClient:
    def __init__(self):
        self.calls: list[tuple] = []

    def get(self, url, params=None, **_kw):
        self.calls.append(("GET", url, None, params))
        if "delivery_proofs" in url:
            return _FakeResponse([{"id": "DP-1", "shipment_id": "SHP-1"}])
        if "shipment_requests" in url:
            return _FakeResponse([{
                "id": "OFF-1", "shipment_id": "SHP-1", "trucker_id": "t1",
                "shipper_id": "s1", "status": "pending",
                "proposed_price_per_tonne": 3000,
            }])
        if "shipments" in url:
            return _FakeResponse([{"id": "SHP-1", "weight_tonnes": 10, "status": "pending"}])
        if "trips" in url:
            return _FakeResponse([{
                "id": "TRIP-1", "trucker_id": "t1", "status": "active",
                "origin_city": "rourkela", "destination_city": "ranchi",
            }])
        return _FakeResponse([])

    def patch(self, url, json=None, params=None, headers=None, **_kw):
        self.calls.append(("PATCH", url, json, params))
        row = {"id": "OFF-1", "shipment_id": "SHP-1", "trucker_id": "t1", "status": (json or {}).get("status", "pending")}
        if "trips" in url:
            row = {"id": "TRIP-1", "trucker_id": "t1", "status": (json or {}).get("status", "completed")}
        return _FakeResponse([row])

    def post(self, url, json=None, params=None, headers=None, **_kw):
        self.calls.append(("POST", url, json, params))
        if "/rpc/" in url:
            return _FakeResponse({"id": "NOTIF-1", **(json or {})})
        return _FakeResponse([{"id": "ROW-1", **(json or {})}])


def _store_with_fake_client():
    store = SupabaseStore("https://example.invalid", "anon", "token")
    fake = _FakeClient()
    store._client = fake  # type: ignore[assignment]
    return store, fake


def _patches(fake, needle):
    return [c for c in fake.calls if c[0] == "PATCH" and needle in c[1]]


def test_reject_offer_writes_declined_not_rejected():
    store, fake = _store_with_fake_client()
    out = store.reject_offer("OFF-1")
    patches = _patches(fake, "shipment_requests")
    assert patches, "expected a shipment_requests PATCH"
    payload = patches[0][2]
    assert payload["status"] == "declined"
    assert set(payload) == {"status", "updated_at"}
    assert "rejected" not in str(fake.calls)
    assert out["status"] == "declined"


def test_reject_own_offer_writes_cancelled_not_withdrawn_or_decided_at():
    store, fake = _store_with_fake_client()
    store.reject_own_offer("OFF-1", "t1")
    patches = _patches(fake, "shipment_requests")
    assert patches, "expected a shipment_requests PATCH"
    payload = patches[0][2]
    assert payload["status"] == "cancelled"
    assert set(payload) == {"status", "updated_at"}
    assert "withdrawn" not in str(fake.calls)
    assert "decided_at" not in str(fake.calls)


def test_finish_shipment_trips_patch_has_no_note():
    store, fake = _store_with_fake_client()
    out = store.finish_shipment("TRIP-1", "t1", "delivered safely")
    patches = _patches(fake, "/trips")
    assert patches, "expected a trips PATCH"
    payload = patches[0][2]
    assert payload["status"] == "completed"
    assert "note" not in payload
    assert set(payload) == {"status", "updated_at"}
    assert out["status"] == "completed"


def test_send_notification_uses_rpc_not_direct_insert():
    store, fake = _store_with_fake_client()
    out = store.send_notification("s1", "offer_received", "New offer", "Offer OFF-1 arrived")
    posts = [c for c in fake.calls if c[0] == "POST"]
    assert posts, "expected an RPC POST"
    assert posts[0][1].rstrip("/").endswith("/rest/v1/rpc/create_notification")
    assert "/rest/v1/notifications" not in [c[1] for c in posts]
    # Exact verified RPC arg names (20261103120000 migration): p_user_id,
    # p_message, p_type, p_title (remaining args default server-side).
    payload = posts[0][2]
    assert set(payload) == {"p_user_id", "p_message", "p_type", "p_title"}
    assert payload["p_user_id"] == "s1"
    assert payload["p_type"] == "offer_received"
    assert payload["p_title"] == "New offer"
    assert payload["p_message"] == "New offer: Offer OFF-1 arrived"
    assert out["id"] == "NOTIF-1"


def test_get_delivery_proofs_reads_by_shipment_id():
    store, fake = _store_with_fake_client()
    rows = store.get_delivery_proofs("SHP-1", "TRIP-1")
    assert rows == [{"id": "DP-1", "shipment_id": "SHP-1"}]
    gets = [c for c in fake.calls if c[0] == "GET" and "delivery_proofs" in c[1]]
    assert gets and gets[0][3].get("shipment_id") == "eq.SHP-1"
