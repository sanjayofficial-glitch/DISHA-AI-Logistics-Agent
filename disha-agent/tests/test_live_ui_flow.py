"""End-to-end integration checks against a LIVE DISHA API.

These mirror exactly what the redesigned frontend calls, in the order it calls
them, so a red test means a broken screen.

Run with the API up:
    DISHA_BASE=http://127.0.0.1:5173/api pytest tests/test_live_ui_flow.py -q

Skipped automatically when no server is reachable.
"""
from __future__ import annotations

import json
import os

import httpx
import pytest

BASE = os.environ.get("DISHA_BASE", "http://127.0.0.1:8000")


def _server_up() -> bool:
    try:
        return httpx.get(f"{BASE}/health", timeout=2.0).status_code == 200
    except Exception:
        return False


pytestmark = pytest.mark.skipif(not _server_up(), reason="live DISHA API not reachable")


def _client() -> httpx.Client:
    return httpx.Client(base_url=BASE, timeout=20.0)


def _token(client: httpx.Client, user_id: str) -> str:
    r = client.post("/auth/demo-login", json={"user_id": user_id, "display_name": user_id})
    assert r.status_code == 200, r.text
    return r.json()["token"]


def _stream(text: str) -> tuple[str, dict]:
    """Reproduce the frontend's NDJSON handling: join chunks, keep the done event."""
    chunks: list[str] = []
    done: dict | None = None
    for line in text.strip().splitlines():
        if not line.strip():
            continue
        obj = json.loads(line)
        if obj["type"] == "chunk":
            chunks.append(obj["text"])
        elif obj["type"] == "done":
            done = obj
    assert done is not None, "stream ended without a done event"
    return "".join(chunks), done


@pytest.fixture()
def client():
    with _client() as c:
        yield c


def test_health_shape(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["database"] == "reachable"


def test_login_and_owner_isolation(client):
    tok_a = _token(client, "live-shipper-a")
    tok_b = _token(client, "live-shipper-b")
    assert tok_a != tok_b
    r = client.get("/approvals", headers={"Authorization": f"Bearer {tok_a}"})
    assert r.status_code == 200
    assert r.json()["approvals"] == []


def test_chat_stream_produces_visible_text_and_candidates(client):
    """Regression guard for the bug that made the chat look broken.

    The `done` event carries NO reply field at all — the visible answer exists
    only in the streamed `chunk` lines. A client that renders `done.reply`
    therefore shows an empty assistant bubble while the text is silently lost.
    """
    tok = _token(client, "live-search")
    r = client.post(
        "/chat",
        json={"message": "Find a suitable vehicle for 8 tonnes from Rourkela to Ranchi tomorrow"},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r.status_code == 200
    text, done = _stream(r.text)
    assert text.strip(), "the assistant produced no visible text for the user"
    assert done["status"] in ("ok", "needs_input")
    if done["status"] == "ok":
        assert len(done["candidates"]) > 0
        assert "reply" not in done or not done["reply"], (
            "backend now returns a reply — the client should still prefer chunks"
        )


def test_full_approval_lifecycle(client):
    """create → approval visible with payload → approve → executed."""
    tok = _token(client, "live-approval")
    headers = {"Authorization": f"Bearer {tok}"}

    r = client.post(
        "/chat",
        json={"message": "Create a request from Rourkela to Ranchi, 8 tonnes steel, tomorrow"},
        headers=headers,
    )
    _, done = _stream(r.text)
    assert done["status"] == "approval_required"
    thread_id = done["thread_id"]

    # The queue must expose WHAT will be written.
    queue = client.get("/approvals", headers=headers).json()["approvals"]
    row = next(a for a in queue if a["thread_id"] == thread_id)
    assert row["payload"]["origin"]
    assert row["payload"]["destination"]

    # Approving executes the write.
    ap = client.post("/approve", json={"thread_id": thread_id}, headers=headers)
    assert ap.status_code == 200
    assert ap.json()["status"] == "done"

    # It leaves the queue.
    after = client.get("/approvals", headers=headers).json()["approvals"]
    assert all(a["thread_id"] != thread_id for a in after)

    # And the run is recorded.
    events = client.get(f"/threads/{thread_id}/events", headers=headers).json()["events"]
    nodes = [e["node"] for e in events]
    assert "coordinate" in nodes
    assert "execute" in nodes


def test_reject_writes_nothing(client):
    tok = _token(client, "live-reject")
    headers = {"Authorization": f"Bearer {tok}"}
    r = client.post(
        "/chat",
        json={"message": "Create a request from Rourkela to Ranchi, 5 tonnes cotton, tomorrow"},
        headers=headers,
    )
    _, done = _stream(r.text)
    assert done["status"] == "approval_required"
    rej = client.post("/reject", json={"thread_id": done["thread_id"]}, headers=headers)
    assert rej.status_code == 200
    events = client.get(f"/threads/{done['thread_id']}/events", headers=headers).json()["events"]
    assert not any(e["node"] == "execute" and e["status"] == "done" for e in events)


def test_metrics_never_500s(client):
    tok = _token(client, "live-metrics")
    r = client.get("/metrics", headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert "acceptance_rate" in r.json()


def test_search_and_quote_are_consistent(client):
    tok = _token(client, "live-match")
    headers = {"Authorization": f"Bearer {tok}"}
    search = client.post(
        "/market/search/trips",
        json={"origin": "Rourkela", "destination": "Ranchi", "weight_tonnes": 8},
        headers=headers,
    )
    assert search.status_code == 200
    candidates = search.json()["candidates"]
    assert candidates
    scores = [c["total_score"] for c in candidates]
    assert scores == sorted(scores, reverse=True), "results must be ranked"
    for c in candidates:
        assert set(c["factors"]) == {"route", "capacity", "price", "date", "reliability"}

    quote = client.post(
        "/market/quote",
        json={"origin": "Rourkela", "destination": "Ranchi", "weight_tonnes": 8},
        headers=headers,
    )
    assert quote.status_code == 200
    assert quote.json()["quote"]["available"] is True
    assert quote.json()["quote"]["is_estimate"] is True


def test_unknown_corridor_returns_no_estimate(client):
    """DISHA must not invent a distance."""
    tok = _token(client, "live-quote")
    r = client.post(
        "/market/quote",
        json={"origin": "Atlantis", "destination": "El Dorado", "weight_tonnes": 3},
        headers={"Authorization": f"Bearer {tok}"},
    )
    assert r.status_code == 200
    assert r.json()["quote"]["available"] is False


def test_ptl_states_cargo_restrictions_not_assessed(client):
    tok = _token(client, "live-ptl")
    headers = {"Authorization": f"Bearer {tok}"}
    trips = client.get("/market/trips", headers=headers).json()["trips"]
    shipments = client.get("/portal/trucker/shipments", headers=headers).json()["shipments"]
    assert trips and shipments
    trip = trips[0]
    picks = [s for s in shipments if s["origin_city"] == trip["origin_city"][:0] or True][:2]
    r = client.post(
        "/market/ptl",
        json={"trip_id": trip["id"], "load_ids": [picks[0]["id"], picks[1]["id"]]},
        headers=headers,
    )
    assert r.status_code == 200
    ptl = r.json()["ptl"]
    if ptl.get("feasible"):
        assert "not assessed" in ptl["cargo_restrictions"].lower()


def test_rate_limit_is_reported_as_429(client):
    """The UI must be able to show a real 'slow down' state."""
    tok = _token(client, "live-ratelimit")
    headers = {"Authorization": f"Bearer {tok}"}
    codes = []
    for _ in range(32):
        r = client.post("/chat", json={"message": "hello"}, headers=headers)
        codes.append(r.status_code)
        if r.status_code == 429:
            break
    assert 429 in codes


def test_unauthorised_access_is_401(client):
    assert client.get("/market/trips").status_code == 401
    assert client.post("/chat", json={"message": "hi"}).status_code == 401
