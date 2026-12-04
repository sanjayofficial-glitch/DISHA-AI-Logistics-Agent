"""UI contract tests — the guarantees the redesigned frontend depends on.

Covers three Phase-1 corrections found in the UI audit:
  1.1  GET /metrics must not 500 (regression: payload_summary column missing)
  1.2  GET /approvals must expose the pending payload (owner-scoped)
  1.3  status_explained must never surface a raw placeholder timestamp
"""
from __future__ import annotations

import json

from .conftest import auth_headers, demo_token


def _stream(resp) -> list[dict]:
    return [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]


def _create_pending(client, tok: str) -> str:
    r = client.post(
        "/chat",
        json={
            "message": (
                "Create a request: from Rourkela to Ranchi, 8 tonnes, "
                "industrial goods, tomorrow, budget 40000"
            )
        },
        headers=auth_headers(tok),
    )
    done = next(m for m in _stream(r) if m["type"] == "done")
    assert done["status"] == "approval_required"
    return done["thread_id"]


def test_metrics_does_not_500(client):
    # dedicated user: the chat rate limiter (30/min, in-memory) is shared per
    # user across tests, so contract tests must not consume other tests' budget.
    tok = demo_token("ui-contract-metrics")
    # produce at least one event row so the aggregate query actually runs
    _create_pending(client, tok)
    r = client.get("/metrics", headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    for key in (
        "request_to_match_seconds",
        "eligible_trucks_found",
        "offers_sent",
        "acceptance_rate",
        "time_to_booking_confirmation_seconds",
        "match_success_rate",
    ):
        assert key in body
    assert body["is_demo"] is True
    assert body["source"] == "synthetic_seed_data"


def test_metrics_reports_null_instead_of_inventing(client):
    tok = demo_token("demo-shipper-02")
    r = client.get("/metrics", headers=auth_headers(tok))
    assert r.status_code == 200
    body = r.json()
    # A value that cannot be computed must be None — never a guessed number.
    assert body["eligible_trucks_found"] is None


def test_approvals_expose_payload(client):
    tok = demo_token("ui-contract-payload")
    tid = _create_pending(client, tok)
    r = client.get("/approvals", headers=auth_headers(tok))
    assert r.status_code == 200
    row = next(a for a in r.json()["approvals"] if a["thread_id"] == tid)
    payload = row["payload"]
    assert payload["origin"]
    assert payload["destination"]
    assert payload["weight_tonnes"] == 8.0


def test_approvals_payload_is_owner_scoped(client):
    owner = demo_token("ui-contract-owner")
    other = demo_token("ui-contract-other")
    tid = _create_pending(client, owner)
    r = client.get("/approvals", headers=auth_headers(other))
    assert r.status_code == 200
    assert all(a["thread_id"] != tid for a in r.json()["approvals"])


def test_status_explained_has_no_placeholder_timestamp(client):
    tok = demo_token("demo-shipper-01")
    r = client.get("/portal/shipper/requests", headers=auth_headers(tok))
    assert r.status_code == 200
    for row in r.json()["requests"]:
        explained = row.get("status_explained") or ""
        assert "Recorded -" not in explained
        assert "Recorded None" not in explained
