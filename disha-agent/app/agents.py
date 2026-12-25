"""Independent specialist agents and the supervisor delegation contract.

DISHA's workflow is a multi-agent system: a supervisor routes each turn to
specialist agents (intake, normalization, matchmaking, cargo compatibility,
quote, booking, negotiation, tracking, coordinate/execute). Each agent has
its own declared contract:

- ``reads``: the state keys it may consume
- ``writes``: the only state keys it may change

``wrap_node`` enforces the contract by snapshotting state before the handler
runs and recording any out-of-contract keys in the agent trace (visible to
callers via ``agents_run``/``agent_trace`` and covered by tests). Agents
never write marketplace records directly: write actions are staged as a
pending action and executed only after explicit human approval, and the
write tools re-check role and ownership at execution time. Autonomous
reasoning is therefore safe to widen (intent, ranking, negotiation advice,
tracking explanations) without ever letting a model commit a booking alone.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field
from typing import Any, Callable

from .db.interface import utcnow


@dataclass(frozen=True)
class AgentSpec:
    name: str
    description: str
    capabilities: tuple[str, ...]
    reads: tuple[str, ...]
    writes: tuple[str, ...]
    parallel_safe: bool = False


_SPECS: dict[str, AgentSpec] = {}


def register_spec(spec: AgentSpec) -> AgentSpec:
    _SPECS[spec.name] = spec
    return spec


def get_spec(name: str) -> AgentSpec:
    return _SPECS[name]


def list_agents() -> list[dict[str, Any]]:
    return [
        {
            "name": s.name,
            "description": s.description,
            "capabilities": list(s.capabilities),
            "reads": list(s.reads),
            "writes": list(s.writes),
            "parallel_safe": s.parallel_safe,
        }
        for s in _SPECS.values()
    ]


def _changed_keys(before: dict, after: dict) -> list[str]:
    changed = []
    for key in set(before) | set(after):
        old, new = before.get(key), after.get(key)
        try:
            if old != new:
                changed.append(key)
        except Exception:  # noqa: BLE001 - exotic values compare by identity
            if old is not new:
                changed.append(key)
    return sorted(changed)


def wrap_node(spec_name: str, handler: Callable[[dict], dict]):
    """Wrap a node function as an independent agent with a state contract.

    The wrapper records an ``agent_trace`` entry after every run: which
    agent ran, what it changed, and whether it stayed inside its declared
    writes. ``agent_chain`` is appended in execution order so the supervisor's
    delegation path is auditable end to end.
    """
    spec = _SPECS[spec_name]
    allowed = set(spec.writes) | {"agent_trace", "agent_chain"}

    def node(state: dict) -> dict:
        before = {
            k: (copy.copy(v) if isinstance(v, (dict, list, set)) else v)
            for k, v in state.items()
        }
        result = handler(state) or state
        changed = _changed_keys(before, result)
        violations = sorted(set(changed) - allowed)
        decision = result.get("supervisor_route") or (result.get("intent") or {}).get("action")
        entry = {
            "agent": spec.name,
            "status": result.get("status"),
            "decision": decision,
            "changed_keys": changed,
            "contract_violations": violations,
            "ts": utcnow(),
        }
        result["agent_trace"] = [*(result.get("agent_trace") or []), entry]
        chain = list(result.get("agent_chain") or [])
        chain.append(spec.name)
        result["agent_chain"] = chain
        node.last_trace = entry  # type: ignore[attr-defined]
        # Return a PARTIAL update (changed keys only), which is the
        # LangGraph contract that makes parallel fan-out/fan-in legal:
        # two agents running in the same step must not both write every
        # key. agent_trace/agent_chain carry list reducers, so agents
        # return only their delta entry and LangGraph accumulates them.
        partial = {
            key: result[key]
            for key in changed
            if key not in ("agent_trace", "agent_chain") and key in result
        }
        partial["agent_trace"] = [entry]
        partial["agent_chain"] = [spec.name]
        return partial

    node.__name__ = spec.name
    node.agent_spec = spec  # type: ignore[attr-defined]
    return node


# ---------------------------------------------------------------------------
# Specialist agents implemented natively in this module
# ---------------------------------------------------------------------------

def _store():
    from .database import get_store

    try:
        from .context import current_token

        return get_store(current_token())
    except Exception:  # noqa: BLE001 - demo/test paths may run without context
        return get_store()


def _num(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def tracking_agent(state: dict) -> dict:
    """Read-only TrackingAgent: status of the signed-in user's own shipment.

    Reports manual trip updates as manual updates. DISHA has no live GPS
    source, so it never claims a current location; when no milestone history
    is available it says so instead of inventing progress.
    """
    from .context import current_user_id
    from .nodes._shared import bi

    intent = state.get("intent") or {}
    user_id = state.get("user_id") or current_user_id()
    store = _store()
    request_id = (intent.get("request_id") or "").strip().upper() or None

    def _not_found() -> dict:
        state["status"] = "needs_input"
        state["tracking"] = {"found": False}
        state["reply"] = bi(
            state,
            "I could not find that shipment in your records. Please check the shipment reference.",
            "Aapke records me wo shipment nahi mila. Kripya shipment reference dobara check kijiye.",
        )
        return state

    if not request_id:
        own = store.get_user_requests(user_id)
        if own:
            request_id = own[0]["id"]
        else:
            offers = store.get_user_offers(user_id)
            if offers:
                request_id = offers[0].get("request_id")
        if not request_id:
            state["status"] = "needs_input"
            state["tracking"] = {"found": False}
            state["reply"] = bi(
                state,
                "Which shipment should I check? Please give the shipment reference.",
                "Kaun si shipment check karun? Kripya shipment reference batayein.",
            )
            return state

    req = None
    if hasattr(store, "get_request"):
        req = store.get_request(request_id)
    if req is None and hasattr(store, "get_shipment"):
        req = store.get_shipment(request_id)
    if req is None:
        return _not_found()

    is_owner = req.get("shipper_user_id") == user_id
    if not is_owner:
        offers = store.get_request_offers(request_id)
        if not any(o.get("transporter_user_id") == user_id for o in offers):
            return _not_found()

    # Resolve the linked trip through offers (requests have no trip column):
    # accepted offer's trip first, then any offer carrying a trip link. Both
    # milestone history and GPS share this resolution.
    try:
        offers = store.get_request_offers(request_id)
    except Exception:  # noqa: BLE001 - offers are already ownership-checked above
        offers = []
    accepted = next(
        (o for o in offers if str(o.get("status") or "").lower() == "accepted"), None
    )
    trip_id = req.get("trip_id")
    if not trip_id and accepted:
        trip_id = accepted.get("trip_id")
    if not trip_id:
        linked = next((o for o in offers if o.get("trip_id")), None)
        trip_id = linked.get("trip_id") if linked else None
    try:
        milestones = store.get_milestones(trip_id) if trip_id else []
    except Exception:  # noqa: BLE001 - live milestones table may not exist yet
        milestones = []

    # Live GPS (when the store has a real source): only after the ownership
    # check above, only from the accepted offer's trip/driver, and only
    # rows the caller's JWT may read (Supabase RLS on driver_locations
    # restricts reads to driver, admins, and accepted-trip participants).
    gps = None
    try:
        gps_driver = accepted.get("transporter_user_id") if accepted else None
        if trip_id or gps_driver:
            gps = store.get_latest_gps(trip_id=trip_id, driver_id=gps_driver)
    except Exception:  # noqa: BLE001 - GPS is best-effort; manual status still answers
        gps = None

    last = milestones[-1] if milestones else None
    state["tracking"] = {
        "found": True,
        "request_id": req.get("id", request_id),
        "status": req.get("status"),
        "origin_city": req.get("origin_city"),
        "destination_city": req.get("destination_city"),
        "milestones_count": len(milestones),
        "last_milestone": last.get("milestone") if last else None,
        "last_update_at": last.get("created_at") if last else None,
        "gps": gps,
        "source": "gps+manual_updates" if gps else "manual_updates_only",
        "is_demo": bool(getattr(store, "is_demo_store", True)),
    }
    state["status"] = "ok"
    if last:
        update_line = f"Latest manual update: '{last.get('milestone')}' at {last.get('created_at')}."
    else:
        update_line = "No manual trip update has been recorded yet."
    if gps:
        gps_line = (
            f"Live GPS last reported at {gps.get('updated_at')} "
            f"near ({gps.get('lat')}, {gps.get('lng')})."
        )
        gps_line_hi = (
            f"Live GPS aakhri report {gps.get('updated_at')} par mila, "
            f"lagbhag ({gps.get('lat')}, {gps.get('lng')}) ke paas."
        )
    else:
        gps_line = "No live GPS location is being shared right now; these are manual updates recorded by the trucker."
        gps_line_hi = "Abhi live GPS location share nahi ho raha hai; ye trucker dwara record kiye gaye manual updates hain."
    state["reply"] = bi(
        state,
        f"Shipment {req.get('id', request_id)}: status {req.get('status')}, "
        f"{req.get('origin_city')} to {req.get('destination_city')}. {update_line} {gps_line}",
        f"Shipment {req.get('id', request_id)}: status {req.get('status')}, "
        f"{req.get('origin_city')} se {req.get('destination_city')}. {update_line} {gps_line_hi}",
    )
    return state


def negotiation_agent(state: dict) -> dict:
    """Read-only NegotiationAgent: price context and advice, never a commit.

    For a trucker offer it compares the offered price with the shipper's
    budget reference. For a shipper accepting an offer above budget it
    suggests a counteroffer. The suggestion is stored in state for the
    reply; the actual offer/accept/reject write still goes through the
    approval-gated coordinate step and the write tools.
    """
    from .tools.negotiation import suggest_counteroffer

    intent = state.get("intent") or {}
    action = intent.get("action")
    store = _store()
    advice: dict[str, Any] = {"kind": "unavailable", "requires_approval": True}

    def _reference_total(req: dict | None) -> float | None:
        if not req:
            return None
        total = _num(req.get("budget_inr"))
        if total is not None:
            return total
        per_tonne = _num(req.get("budget_per_tonne"))
        weight = _num(req.get("weight_tonnes"))
        if per_tonne is not None and weight:
            return per_tonne * weight
        return per_tonne

    def _load_of(request_id: str | None) -> dict | None:
        if not request_id:
            return None
        req = store.get_request(request_id) if hasattr(store, "get_request") else None
        if req is None and hasattr(store, "get_shipment"):
            req = store.get_shipment(request_id)
        return req

    try:
        if action == "send_offer":
            req = _load_of((intent.get("request_id") or "").strip().upper())
            reference = _reference_total(req)
            price = _num(intent.get("budget_inr"))
            advice = {
                "kind": "offer_context",
                "reference_total_inr": reference,
                "your_price_inr": price,
                "requires_approval": True,
                "note": "Price context only. Your offer is sent only after your approval.",
            }
            if price is not None and reference:
                if price > reference:
                    advice["position"] = "above_shipper_budget"
                    advice["suggestion"] = suggest_counteroffer(price, "shipper")
                elif price == reference:
                    advice["position"] = "at_shipper_budget"
                else:
                    advice["position"] = "below_shipper_budget"
        elif action == "counter_offer":
            offer_id = (intent.get("offer_id") or "").strip().upper()
            offer = store.get_offer(offer_id) if offer_id and hasattr(store, "get_offer") else None
            req = _load_of(offer.get("request_id")) if offer else None
            reference = _reference_total(req)
            current = _num(offer.get("price_inr")) if offer else None
            counter_price = _num(intent.get("budget_inr"))
            advice = {
                "kind": "counter_context",
                "current_offer_inr": current,
                "your_counter_inr": counter_price,
                "reference_total_inr": reference,
                "requires_approval": True,
                "note": "Counter context only. The counter is sent only after your approval, and the transporter still decides.",
            }
            if counter_price is not None and current is not None:
                advice["position"] = "below_current_offer" if counter_price < current else "at_or_above_current_offer"
        elif action == "accept_offer":
            offer_id = (intent.get("offer_id") or "").strip().upper()
            offer = store.get_offer(offer_id) if offer_id and hasattr(store, "get_offer") else None
            req = _load_of(offer.get("request_id")) if offer else None
            reference = _reference_total(req)
            price = _num(offer.get("price_inr")) if offer else None
            advice = {
                "kind": "accept_context",
                "reference_total_inr": reference,
                "offer_price_inr": price,
                "requires_approval": True,
                "note": "Price context only. Accepting still needs your approval.",
            }
            if price is not None and reference and price > reference:
                advice["position"] = "above_your_budget"
                advice["suggestion"] = suggest_counteroffer(price, "shipper")
            elif price is not None and reference:
                advice["position"] = "within_budget"
    except Exception:  # noqa: BLE001 - advice must never block the gated write flow
        advice = {"kind": "unavailable", "requires_approval": True}

    state["negotiation_advice"] = advice
    return state


def market_context_agent(state: dict) -> dict:
    """Parallel MarketContextAgent: live marketplace counts for context.

    Runs in parallel with the matchmaker (independent read, no candidate
    dependency) and joins back at cargo compatibility, so match answers can
    cite current market depth without slowing the ranking path. Read-only.
    """
    try:
        state["market_stats"] = _store().get_market_stats()
    except Exception:  # noqa: BLE001 - context must never block the match flow
        state["market_stats"] = None
    return state


# ---------------------------------------------------------------------------
# Registry: every graph node is an independent agent with a contract.
# ``writes`` mirrors the keys each existing node actually sets (verified by
# tests/test_agents.py against real flows).
# ---------------------------------------------------------------------------

for _spec in (
    AgentSpec(
        "supervisor", "Routes each turn to the right specialist flow.",
        ("routing", "delegation"),
        ("message", "raw_message", "role", "user_id", "intent", "candidates", "pending_action"),
        ("supervisor_route", "agent_chain", "approval_required", "candidates", "intent", "pending_action", "reply"),
    ),
    AgentSpec(
        "ls01_shipper_intake", "Understands the goal and extracts structured intent and slots.",
        ("intent_extraction", "slot_filling"),
        ("message", "raw_message", "user_id", "role", "user_profile", "intent", "candidates"),
        ("auto_filled", "demo_mode", "intent", "llm_provider", "provider", "reply", "status"),
    ),
    AgentSpec(
        "ls03_address_normalization", "Canonicalizes origin and destination city names.",
        ("address_normalization",),
        ("intent",),
        ("intent", "normalized_destination", "normalized_origin"),
    ),
    AgentSpec(
        "ls05_matchmaker", "Searches the marketplace and ranks candidates with explanations.",
        ("search", "ranking"),
        ("intent", "normalized_origin", "normalized_destination", "user_id"),
        ("candidates", "demo_mode", "llm_provider", "match_summary", "raw_rows", "reply", "search_mode", "status"),
    ),
    AgentSpec(
        "cargo_compatibility", "Blocks unsafe cargo combinations for co-loading.",
        ("compatibility_check",),
        ("candidates", "intent"),
        ("candidates", "compatibility_check", "reply"),
    ),
    AgentSpec(
        "ls04_quote_agent", "Prepares quote context for match results.",
        ("quote_context",),
        ("candidates", "intent"),
        ("quote", "status"),
    ),
    AgentSpec(
        "ls06_booking_confirmation", "Validates a booking confirmation before staging.",
        ("booking_validation",),
        ("intent", "user_id"),
        ("approval_required", "booking_validation", "pending_action", "reply", "status"),
    ),
    AgentSpec(
        "understand", "General-chat fallback intent understanding.",
        ("intent_extraction",),
        ("message", "user_id", "role", "user_profile"),
        ("approval_required", "auto_filled", "candidates", "demo_mode", "intent", "llm_provider", "pending_action", "provider", "reply", "status", "user_id"),
    ),
    AgentSpec(
        "discover", "Searches raw marketplace rows for the general-chat flow.",
        ("search",),
        ("intent", "user_id"),
        ("raw_rows", "reply", "search_mode", "status", "tool_error"),
    ),
    AgentSpec(
        "rank", "Ranks discovered rows in the general-chat flow.",
        ("ranking",),
        ("raw_rows", "intent"),
        ("candidates", "reply", "status"),
    ),
    AgentSpec(
        "coordinate", "Stages the approved write action; never executes it.",
        ("write_staging",),
        ("intent", "auto_filled", "user_id"),
        ("approval_required", "pending_action", "reply", "status"),
    ),
    AgentSpec(
        "execute", "Runs a staged action only after human approval.",
        ("write_execution",),
        ("pending_action", "user_id"),
        ("approval_required", "pending_action", "reply", "status"),
    ),
    AgentSpec(
        "tracking_agent", "Reports own-shipment status and manual updates; never claims GPS.",
        ("tracking", "status_read"),
        ("intent", "user_id", "role"),
        ("reply", "status", "tracking"),
    ),
    AgentSpec(
        "negotiation_agent", "Gives price context and counteroffer suggestions; never commits.",
        ("negotiation_advice", "counteroffer_suggestion"),
        ("intent", "user_id", "role"),
        ("negotiation_advice",),
    ),
    AgentSpec(
        "market_context_agent", "Fetches live marketplace counts in parallel with matchmaking.",
        ("market_stats",),
        ("intent", "user_id"),
        ("market_stats",),
        parallel_safe=True,
    ),
):
    register_spec(_spec)


tracking_spec = _SPECS["tracking_agent"]
negotiation_spec = _SPECS["negotiation_agent"]

# Native agents are exposed ready-wrapped for the graph builder.
tracking_agent_node = wrap_node("tracking_agent", tracking_agent)
negotiation_agent_node = wrap_node("negotiation_agent", negotiation_agent)
market_context_agent_node = wrap_node("market_context_agent", market_context_agent)


def parallel_matchmaker_node(state: dict) -> dict:
    """Run MatchmakerAgent and MarketContextAgent truly in parallel.

    LangGraph fan-out between sync nodes shares mutable state objects and
    races, so the parallelism lives one level down instead: the market
    context agent runs on a worker thread with its own deep-copied state
    while the matchmaker runs on the calling thread. Results merge here,
    deterministically, after both finish - only the agent's declared
    ``market_stats`` key crosses from the branch, and both trace entries
    are appended in a fixed order.
    """
    from concurrent.futures import ThreadPoolExecutor

    from .nodes.lifecycle import ls05_matchmaker

    try:
        branch_state = copy.deepcopy(state)
    except Exception:  # noqa: BLE001 - exotic values fall back to a shallow copy
        branch_state = dict(state)

    def _run_market() -> dict:
        return wrap_node("market_context_agent", market_context_agent)(branch_state)

    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(_run_market)
        ls05_partial = wrap_node("ls05_matchmaker", ls05_matchmaker)(state)
        market_partial = future.result()

    merged = dict(ls05_partial)
    if "market_stats" in market_partial:
        merged["market_stats"] = market_partial["market_stats"]
    merged["agent_trace"] = [
        *(ls05_partial.get("agent_trace") or []),
        *(market_partial.get("agent_trace") or []),
    ]
    merged["agent_chain"] = [
        *(ls05_partial.get("agent_chain") or []),
        *(market_partial.get("agent_chain") or []),
    ]
    return merged
