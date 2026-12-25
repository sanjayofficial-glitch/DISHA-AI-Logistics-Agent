"""Shipper role workflows — create load, review bids, accept quote.

These are self-contained workflow nodes that operate on a `DishaState`
(no HTTP globals). Write actions always stage a `pending_action` and stop at
the approval gate — nothing is written without explicit human approval.
"""
from __future__ import annotations

from ..database import get_store
from ..state import DishaState
from ._shared import _emit, bi, current_token_ctx, current_user_id_ctx, utcnow


def _stage_pending_action(state: DishaState, tool: str, payload: dict, summary: str) -> DishaState:
    state["pending_action"] = {
        "type": tool,
        "payload": payload,
        "summary": summary,
        "created_at": utcnow(),
    }
    state["approval_required"] = True
    state["status"] = "approval_required"
    state["reply"] = bi(state,
        f"I'm ready to {summary}. "
        "Nothing has been written yet — approve to continue, or reject to cancel.",
        f"Mai taiyaar hu: {summary}. "
        "Abhi kuch likha nahi gaya hai. Aage badhne ke liye approve kijiye, "
        "ya cancel karne ke liye reject kijiye.")
    return state


def shipper_create_load(state: DishaState) -> DishaState:
    """Stage a `create_shipment_request` pending action for approval.

    Reads the (already extracted) intent: origin, destination, goods, weight,
    vehicle type, pickup date, budget.
    """
    intent = state.get("intent") or {}
    weight = intent.get("weight_tonnes")
    if weight is None:
        weight = intent.get("weight_tons")
    if not intent.get("origin") or not intent.get("destination") or weight is None:
        state["status"] = "needs_input"
        state["reply"] = "I need the pickup city, delivery city, and weight in tonnes before I can prepare that load."
        state["pending_action"] = None
        state["approval_required"] = False
        return state
    if not (intent.get("goods") or intent.get("material")):
        state["status"] = "needs_input"
        state["reply"] = "What goods are you sending? For example, steel or cement."
        state["pending_action"] = None
        state["approval_required"] = False
        return state
    if not intent.get("pickup_date"):
        state["status"] = "needs_input"
        state["reply"] = "When do you need pickup? Tomorrow, or a date like 15 December."
        state["pending_action"] = None
        state["approval_required"] = False
        return state
    payload = {
        "origin": intent.get("origin") or "",
        "destination": intent.get("destination") or "",
        "goods": intent.get("goods") or intent.get("material") or "",
        # Never invent a weight. The approval gate must not stage a load
        # whose tonnage the shipper did not state.
        "weight_tonnes": weight,
        "vehicle_type": intent.get("vehicle_type") or intent.get("truck_type") or "",
        "pickup_date": intent.get("pickup_date") or "",
        "budget_inr": intent.get("budget_inr"),
    }
    summary = (
        f"create a PENDING shipment request {payload['origin']} → "
        f"{payload['destination']} ({payload['weight_tonnes']}t)"
    )
    _emit(state["thread_id"], state.get("user_id") or current_user_id_ctx(),
          "shipper_create_load", "approval_required", summary,
          llm_provider=state.get("llm_provider"), demo_mode=state.get("demo_mode"))
    return _stage_pending_action(state, "create_shipment_request", payload, summary)


def shipper_review_bids(state: DishaState) -> DishaState:
    """Read-only: list the offers (bids) placed on this shipper's requests."""
    store = get_store(current_token_ctx())
    user_id = state.get("user_id") or current_user_id_ctx()
    requests = store.get_user_requests(user_id)
    bids = []
    for req in requests[:10]:
        offers = store.get_request_offers(req["id"])
        if offers:
            bids.append({
                "request_id": req["id"],
                "origin": req.get("origin_city"),
                "destination": req.get("destination_city"),
                "offers": offers,
            })
    state["bids"] = bids
    if not bids:
        state["reply"] = "You have no bids yet."
    else:
        lines = []
        for b in bids:
            lines.append(f"Request {b['request_id']} ({b['origin']} → {b['destination']}):")
            for o in b["offers"]:
                lines.append(f"  {o['id']} — ₹{int(o.get('price_inr') or 0):,} ({o.get('status')})")
        state["reply"] = "\n".join(lines)
    state["status"] = "ok"
    _emit(state["thread_id"], user_id, "shipper_review_bids", "done",
          f"{sum(len(b['offers']) for b in bids)} bids")
    return state


def shipper_accept_quote(state: DishaState) -> DishaState:
    """Stage an `accept_offer` pending action for approval (accept a quote)."""
    intent = state.get("intent") or {}
    offer_id = (intent.get("offer_id") or "").strip()
    if not offer_id:
        state["status"] = "needs_input"
        state["reply"] = "Which offer should I accept? Please give the offer id (e.g. OFF-XXXX)."
        return state
    summary = f"accept offer {offer_id}"
    _emit(state["thread_id"], state.get("user_id") or current_user_id_ctx(),
          "shipper_accept_quote", "approval_required", summary,
          llm_provider=state.get("llm_provider"), demo_mode=state.get("demo_mode"))
    return _stage_pending_action(state, "accept_offer", {"offer_id": offer_id}, summary)
