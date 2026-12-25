"""Multi-agent orchestration tests: registry, contracts, trace, new agents."""
from __future__ import annotations

import json

from .conftest import auth_headers, demo_token


def parse_stream(resp) -> list[dict]:
    return [json.loads(line) for line in resp.text.strip().splitlines() if line.strip()]


def _done(resp) -> dict:
    return [m for m in parse_stream(resp) if m["type"] == "done"][0]


def test_agent_catalog_lists_specialists_with_contracts(client):
    tok = demo_token("demo-shipper-01")
    r = client.get("/agents", headers=auth_headers(tok))
    assert r.status_code == 200
    agents = {a["name"]: a for a in r.json()["agents"]}
    for name in ("supervisor", "ls01_shipper_intake", "ls05_matchmaker",
                 "tracking_agent", "negotiation_agent", "coordinate"):
        assert name in agents, f"missing agent {name}"
        assert agents[name]["reads"]
        assert agents[name]["writes"]
        assert agents[name]["capabilities"]


def test_agents_endpoint_requires_auth(client):
    r = client.get("/agents")
    assert r.status_code == 401


def test_wrap_node_records_contract_violations():
    from app.agents import wrap_node

    def rogue(state):
        state["quote"] = {"x": 1}
        state["rogue_key"] = True
        return state

    node = wrap_node("ls04_quote_agent", rogue)
    result = node({})
    entry = result["agent_trace"][-1]
    assert entry["agent"] == "ls04_quote_agent"
    assert entry["contract_violations"] == ["rogue_key"]
    assert "agent_trace" not in entry["contract_violations"]


def test_wrap_node_clean_run_has_no_violations():
    from app.agents import wrap_node

    def clean(state):
        state["quote"] = {"total": 1}
        state["status"] = "ok"
        return state

    node = wrap_node("ls04_quote_agent", clean)
    result = node({})
    assert result["agent_trace"][-1]["contract_violations"] == []
    assert result["agent_chain"] == ["ls04_quote_agent"]


def test_chat_trace_shows_supervisor_delegation(client):
    tok = demo_token("demo-shipper-01")
    r = client.post("/chat", json={
        "message": "Rourkela se Ranchi, 8 ton industrial goods, kal"},
        headers=auth_headers(tok))
    done = _done(r)
    assert done["status"] == "ok"
    run = done["agents_run"]
    assert run[0] == "supervisor"
    assert "ls01_shipper_intake" in run
    assert "ls05_matchmaker" in run
    for entry in done["agent_trace"]:
        assert entry["contract_violations"] == [], entry


def test_tracking_agent_reports_own_shipment_honestly(client):
    tok = demo_token("demo-shipper-01")
    r = client.post("/chat", json={"message": "track my shipment"},
                    headers=auth_headers(tok))
    done = _done(r)
    assert "tracking_agent" in done["agents_run"]
    assert done["tracking"]["found"] is True
    assert done["tracking"]["source"] == "manual_updates_only"
    assert "GPS" in done["reply"]
    assert "manual" in done["reply"].lower()


def test_negotiation_agent_advises_but_never_commits(client):
    tok = demo_token("demo-transporter-01")
    r = client.post("/chat", json={
        "message": "send offer on REQ-HIST3 at 999999 rupees"},
        headers=auth_headers(tok))
    done = _done(r)
    assert "negotiation_agent" in done["agents_run"]
    advice = done["negotiation_advice"]
    assert advice["kind"] == "offer_context"
    assert advice["requires_approval"] is True
    # Advice only: the write is still staged for explicit approval.
    assert done["status"] == "approval_required"
    assert done["pending_action"]["type"] == "create_transporter_offer"
    run = done["agents_run"]
    assert run.index("negotiation_agent") < run.index("coordinate")
