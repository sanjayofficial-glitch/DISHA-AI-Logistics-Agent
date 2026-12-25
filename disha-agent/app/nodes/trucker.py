"""Trucker role workflows — search loads, place bid, update transit milestone.

Self-contained workflow nodes operating on a `DishaState` (no HTTP
globals). Write actions stage a `pending_action` and stop at the approval
gate.
"""
from __future__ import annotations

from ..database import get_store
from ..state import DishaState
from ._shared import _emit, current_token_ctx, current_user_id_ctx, utcnow


def _stage_pending_action(state: DishaState, tool: str, payload: dict, summary: str) -> DishaState:
    state["pending_action"] = {
        "type": tool,
        "payload": payload,
        "summary": summary,
        "created_at": utcnow(),
    }
    state["approval_required"] = True
    state["status"] = "approval_required"
    state["reply"] = (
        f"I'm ready to {summary}. "
        "Nothing has been written yet — approve to continue, or reject to cancel."
    )
    return state


def trucker_search_loads(state: DishaState) -> DishaState:
    """Read-only: search + rank pending loads for a route."""
    store = get_store(current_token_ctx())
    intent = state.get("intent") or {}
    origin = state.get("normalized_origin") or intent.get("origin") or ""
    destination = state.get("normalized_destination") or intent.get("destination") or ""

    # `intent` here carries the raw (un-normalized) fields; normalize for the
    # query like LS-03 does.
    from ._shared import _normalize_city_name

    origin = _normalize_city_name(origin) or origin
    destination = _normalize_city_name(destination) or destination

    rows = store.search_pending_requests(origin, destination)
    from ..tools.matching import rank_candidates

    candidates = rank_candidates(rows, intent, "find_load",
                                 is_demo=getattr(store, "is_demo_store", True))
    state["candidates"] = candidates
    state["search_mode"] = "find_load"
    state["raw_rows"] = rows
    state["status"] = "ok"

    if candidates:
        lines = ["Here are the best matching loads:"]
        for i, c in enumerate(candidates[:5], 1):
            extra = c.get("extra", {})
            lines.append(
                f"{i}. {c['id']} — {c['origin_city']} → {c['destination_city']} "
                f"(score {c['total_score']:.2f})"
                + (f", ₹{float(extra['price_inr']):,.0f}" if extra.get("price_inr") else "")
            )
        state["reply"] = "\n".join(lines)
    else:
        state["reply"] = "I searched the marketplace but found no matching loads for that route."

    _emit(state["thread_id"], state.get("user_id") or current_user_id_ctx(),
          "trucker_search_loads", "done", f"{len(candidates)} candidates scored")
    return state


def trucker_place_bid(state: DishaState) -> DishaState:
    """Stage a `create_transporter_offer` pending action for approval."""
    intent = state.get("intent") or {}
    request_id = (intent.get("request_id") or "").strip().upper()
    price = intent.get("budget_inr")
    if price is None:
        price = intent.get("offered_rate_inr")
    if not request_id:
        state["status"] = "needs_input"
        state["reply"] = "Which load should I bid on? Please give the load/request id (e.g. REQ-XXXX)."
        return state
    if price is None:
        state["status"] = "needs_input"
        state["reply"] = "What price would you like to offer, in rupees?"
        return state
    payload = {
        "request_id": request_id,
        "price_inr": float(price),
        "trip_id": (intent.get("trip_id") or "").strip().upper() or None,
    }
    summary = f"send a PENDING offer on request {request_id} at ₹{int(price):,}"
    _emit(state["thread_id"], state.get("user_id") or current_user_id_ctx(),
          "trucker_place_bid", "approval_required", summary,
          llm_provider=state.get("llm_provider"), demo_mode=state.get("demo_mode"))
    return _stage_pending_action(state, "create_transporter_offer", payload, summary)


def trucker_update_milestone(state: DishaState) -> DishaState:
    """Stage a `record_milestone` pending action for approval.

    A milestone changes the shipment record, so like every other write it
    must not execute until the trucker approves the read-back. The tool
    itself re-checks trucker role and trip ownership at execution time.
    """
    intent = state.get("intent") or {}
    trip_id = (intent.get("trip_id") or "").strip().upper()
    milestone = (intent.get("milestone") or "").strip()
    user_id = state.get("user_id") or current_user_id_ctx()

    if not trip_id:
        state["status"] = "needs_input"
        state["reply"] = "Which trip should I update? Please give the trip id (e.g. TRIP-XXXX)."
        return state
    if not milestone:
        state["status"] = "needs_input"
        state["reply"] = "What update should I record for that trip, for example loaded, picked up, or delivered?"
        return state

    summary = f"record the trip update '{milestone}' on trip {trip_id}"
    _emit(state["thread_id"], user_id, "trucker_update_milestone", "approval_required",
          summary, llm_provider=state.get("llm_provider"), demo_mode=state.get("demo_mode"))
    return _stage_pending_action(
        state, "record_milestone",
        {"trip_id": trip_id, "milestone": milestone, "note": intent.get("note") or ""},
        summary,
    )
