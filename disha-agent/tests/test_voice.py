"""Voice intake endpoint + session state machine tests (demo provider)."""
import pytest

from .conftest import auth_headers, demo_token

from app.voice import extract_slots


def _start(client, token, role="shipper", mode="guided", language="en"):
    r = client.post(
        "/voice/intake/start",
        json={"role": role, "mode": mode, "language": language},
        headers=auth_headers(token),
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] in ("collecting", "confirming")
    assert body["session_id"]
    assert body["ask"]
    assert body["language"] == language
    return body


def _turn(client, token, session_id, transcript="", confirm=False):
    return client.post(
        "/voice/intake/turn",
        json={"session_id": session_id, "transcript": transcript, "confirm": confirm},
        headers=auth_headers(token),
    )


# ---------------------------------------------------------------------------
# Extraction unit tests
# ---------------------------------------------------------------------------

def test_extract_slots_full_sentence():
    slots = extract_slots("I want to ship 5 tonnes of steel from Kolkata to Patna tomorrow", "shipper")
    assert slots.get("origin") == "Kolkata"
    assert slots.get("destination") == "Patna"
    assert slots.get("weight_tonnes") == 5.0
    assert slots.get("goods") == "Steel"
    assert slots.get("pickup_date")


def test_extract_slots_budget_and_vehicle():
    slots = extract_slots("create request: 8 tons cement Rourkela to Ranchi, container, budget 15000", "shipper")
    assert slots.get("weight_tonnes") == 8.0
    assert slots.get("vehicle_type") == "container"
    assert slots.get("budget_inr") == 15000.0


# ---------------------------------------------------------------------------
# Guided shipper flow
# ---------------------------------------------------------------------------

def test_guided_shipper_start_asks_goods(client):
    tok = demo_token("demo-shipper-01")
    body = _start(client, tok)
    assert body["role"] == "shipper"
    assert body["status"] == "collecting"
    assert body["field"] == "goods"
    assert "shipping" in body["ask"].lower()


def test_guided_shipper_full_flow(client):
    tok = demo_token("demo-shipper-01")
    s = _start(client, tok)
    sid = s["session_id"]

    r = _turn(client, tok, sid, "I want to ship steel")
    assert r.status_code == 200
    assert r.json()["field"] == "origin"

    r = _turn(client, tok, sid, "from Kolkata")
    assert r.json()["field"] == "destination"

    r = _turn(client, tok, sid, "to Patna")
    assert r.json()["field"] == "weight_tonnes"

    r = _turn(client, tok, sid, "5 tonnes")
    assert r.json()["field"] == "pickup_date"

    r = _turn(client, tok, sid, "tomorrow")
    body = r.json()
    assert body["status"] == "confirming"
    assert body["summary"]
    assert body["filled"]["origin"] == "Kolkata"
    assert body["filled"]["destination"] == "Patna"
    assert body["filled"]["weight_tonnes"] == 5.0
    assert body["filled"]["goods"] == "Steel"

    # spoken confirmation
    r = _turn(client, tok, sid, "haan, confirm")
    body = r.json()
    assert body["status"] == "done"
    assert body["result"]["type"] == "request_created"
    req_id = body["result"]["request"]["id"]
    assert req_id.startswith("REQ-")

    # posted to the portal for the same user
    r = client.get("/portal/shipper/requests", headers=auth_headers(tok))
    assert any(x["id"] == req_id for x in r.json()["requests"])


def test_confirm_button_flag(client):
    tok = demo_token("demo-shipper-01")
    s = _start(client, tok)
    sid = s["session_id"]
    for transcript in ("steel", "kolkata", "patna", "4 tons", "tomorrow"):
        _turn(client, tok, sid, transcript)
    r = _turn(client, tok, sid, confirm=True)
    assert r.json()["status"] == "done"


def test_no_word_restarts_collection(client):
    tok = demo_token("demo-shipper-01")
    s = _start(client, tok)
    sid = s["session_id"]
    for transcript in ("steel", "kolkata", "patna", "4 tons", "tomorrow"):
        _turn(client, tok, sid, transcript)
    r = _turn(client, tok, sid, "no, nahi")
    body = r.json()
    assert body["status"] == "collecting"
    assert body["filled"] == {}
    assert body["ask"]


# ---------------------------------------------------------------------------
# Freeform mode
# ---------------------------------------------------------------------------

def test_freeform_shipper_one_shot(client):
    tok = demo_token("demo-shipper-01")
    s = _start(client, tok, mode="freeform")
    sid = s["session_id"]

    r = _turn(client, tok, sid, "I want to ship 8 tonnes of cement from Rourkela to Ranchi tomorrow")
    body = r.json()
    assert body["status"] == "confirming"
    assert body["filled"].get("origin") == "Rourkela"
    assert body["filled"].get("destination") == "Ranchi"

    r = _turn(client, tok, sid, "confirm")
    assert r.json()["status"] == "done"


def test_freeform_missing_fields_clarifies(client):
    tok = demo_token("demo-shipper-01")
    s = _start(client, tok, mode="freeform")
    sid = s["session_id"]

    r = _turn(client, tok, sid, "just steel, 3 tonnes")
    body = r.json()
    assert body["status"] == "collecting"
    assert "origin" in body["missing"] and "destination" in body["missing"]
    assert "need" in body["ask"].lower()


# ---------------------------------------------------------------------------
# Trucker flow
# ---------------------------------------------------------------------------

def test_trucker_guided_search(client):
    tok = demo_token("demo-transporter-01")
    s = _start(client, tok, role="trucker")
    sid = s["session_id"]
    assert s["field"] == "origin"

    r = _turn(client, tok, sid, "my truck is in Bokaro")
    assert r.json()["field"] == "destination"

    r = _turn(client, tok, sid, "I want to go to Kolkata")
    body = r.json()
    assert body["status"] == "confirming"

    r = _turn(client, tok, sid, "haan")
    body = r.json()
    assert body["status"] == "done"
    assert body["result"]["type"] == "load_search"
    assert isinstance(body["result"]["candidates"], list)
    assert isinstance(body["result"]["count"], int)


# ---------------------------------------------------------------------------
# Isolation & errors
# ---------------------------------------------------------------------------

def test_session_isolation_across_users(client):
    tok_a = demo_token("demo-shipper-01")
    tok_b = demo_token("demo-shipper-02")
    s = _start(client, tok_a)
    sid = s["session_id"]
    r = _turn(client, tok_b, sid, "steel")
    assert r.status_code == 404


def test_unknown_session_404(client):
    tok = demo_token("demo-shipper-01")
    r = _turn(client, tok, "vsi-doesnotexist", "steel")
    assert r.status_code == 404


def test_empty_transcript_rejected(client):
    tok = demo_token("empty-check-user-42")
    s = _start(client, tok)
    r = _turn(client, tok, s["session_id"], transcript="")
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# Hindi / Hinglish
# ---------------------------------------------------------------------------

def test_hindi_extraction_direction_and_alias():
    slots = extract_slots("Kolkata se Patna tak ispat bhejna hai", "shipper", language="hi")
    assert slots.get("origin") == "Kolkata"
    assert slots.get("destination") == "Patna"
    assert slots.get("goods") == "Steel"


def test_hindi_rupaye_budget():
    slots = extract_slots("rupaye 15000", "trucker", language="hi")
    assert slots.get("budget_inr") == 15000.0


def test_hindi_guided_shipper_flow(client):
    tok = demo_token("demo-shipper-01")
    s = _start(client, tok, language="hi")
    assert s["field"] == "goods"
    assert "bhejna" in s["ask"].lower()

    sid = s["session_id"]
    r = _turn(client, tok, sid, "main ispat bhejna chahta hoon")
    assert r.json()["field"] == "origin"

    r = _turn(client, tok, sid, "Kolkata se")
    assert r.json()["field"] == "destination"

    r = _turn(client, tok, sid, "Patna tak")
    assert r.json()["field"] == "weight_tonnes"

    r = _turn(client, tok, sid, "5 ton")
    assert r.json()["field"] == "pickup_date"

    r = _turn(client, tok, sid, "kal")
    body = r.json()
    assert body["status"] == "confirming"
    assert body["filled"]["origin"] == "Kolkata"
    assert body["filled"]["destination"] == "Patna"
    assert body["filled"]["goods"] == "Steel"

    r = _turn(client, tok, sid, "haan ji")
    body = r.json()
    assert body["status"] == "done"
    assert body["result"]["type"] == "request_created"


def test_hindi_no_restarts(client):
    tok = demo_token("demo-shipper-01")
    s = _start(client, tok, language="hi")
    sid = s["session_id"]
    for transcript in ("ispat", "kolkata se", "patna tak", "5 ton", "kal"):
        _turn(client, tok, sid, transcript)
    r = _turn(client, tok, sid, "nahi")
    body = r.json()
    assert body["status"] == "collecting"
    assert body["filled"] == {}


# ---------------------------------------------------------------------------
# Trucker spoken offers
# ---------------------------------------------------------------------------

def test_trucker_offer_flow(client):
    tok = demo_token("demo-transporter-01")
    s = _start(client, tok, role="trucker")
    sid = s["session_id"]

    _turn(client, tok, sid, "my truck is in Kolkata")
    r = _turn(client, tok, sid, "I want to go to Rourkela")
    body = r.json()
    assert body["status"] == "confirming"

    r = _turn(client, tok, sid, "haan")
    body = r.json()
    assert body["status"] == "done"
    assert body["result"]["type"] == "load_search"
    assert body["result"]["count"] >= 1
    assert body["offer_prompt"]

    # pick load number 1 by voice
    r = _turn(client, tok, sid, "load one")
    body = r.json()
    assert body["phase"] == "offer"
    assert body["status"] == "collecting"
    assert "price" in body["ask"].lower() or "rupees" in body["ask"].lower()

    # speak a price
    r = _turn(client, tok, sid, "15000 rupees")
    body = r.json()
    assert body["status"] == "confirming"
    assert "15000" in body["summary"].replace(",", "")

    # confirm
    r = _turn(client, tok, sid, "haan")
    body = r.json()
    assert body["status"] == "done"
    assert body["result"]["type"] == "offer_created"
    offer_id = body["result"]["offer"]["id"]
    assert offer_id.startswith("OFF-")

    # offer appears in the trucker's portal
    r = client.get("/portal/trucker/offers", headers=auth_headers(tok))
    assert any(x["id"] == offer_id for x in r.json()["offers"])


def test_trucker_offer_by_request_id(client):
    tok = demo_token("demo-transporter-01")
    s = _start(client, tok, role="trucker")
    sid = s["session_id"]
    _turn(client, tok, sid, "my truck is in Kolkata")
    _turn(client, tok, sid, "I want to go to Rourkela")
    _turn(client, tok, sid, "haan")

    r = _turn(client, tok, sid, "offer on REQ-HIST3")
    assert r.json()["phase"] == "offer"

    r = _turn(client, tok, sid, "20000")
    body = r.json()
    assert body["status"] == "confirming"

    r = _turn(client, tok, sid, confirm=True)
    assert r.json()["result"]["type"] == "offer_created"


def test_trucker_offer_cancel_keeps_search(client):
    tok = demo_token("demo-transporter-01")
    s = _start(client, tok, role="trucker")
    sid = s["session_id"]
    _turn(client, tok, sid, "my truck is in Kolkata")
    _turn(client, tok, sid, "I want to go to Rourkela")
    _turn(client, tok, sid, "haan")

    r = _turn(client, tok, sid, "nahi")
    body = r.json()
    assert body["status"] == "done"
    assert body["result"]["type"] == "load_search"
    assert body["result"].get("offer") is None


def test_trucker_offer_invalid_index_asks_again(client):
    tok = demo_token("demo-transporter-01")
    s = _start(client, tok, role="trucker")
    sid = s["session_id"]
    _turn(client, tok, sid, "my truck is in Kolkata")
    _turn(client, tok, sid, "I want to go to Rourkela")
    _turn(client, tok, sid, "haan")

    r = _turn(client, tok, sid, "load nine")
    body = r.json()
    assert body["status"] == "done"
    assert "load number" in body["ask"].lower()
