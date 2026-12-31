"""Orchestration nodes — supervisor, understand, coordinate, execute.

These are the "command plane" of the graph: intent classification, chat
handling, and the approval-gated write execution.
"""
from __future__ import annotations

import re

from ..geo import find_cities_in_text
from ..providers import DemoProvider, complete_with_waterfall
from .lifecycle import _money_in_message, _requested_count, _selection_index, ls04_quote_agent
from ..state import DishaState
from ._shared import (
    SYSTEM_PROMPT,
    _emit,
    bi,
    _memory,
    _run_tool,
    apply_profile_defaults,
    current_provider,
    current_token_ctx,
    current_user_id_ctx,
    profile_autofill_note,
    profile_prompt_block,
    utcnow,
)

INTENT_PROMPT = """Extract a structured intent from the user's freight request.
Return ONLY a JSON object with these fields:
{"action": "find_truck"|"find_load"|"create_request"|"create_trip"|"send_offer"|"accept_offer"|"reject_offer"|"counter_offer"|"confirm_request"|"update_milestone"|"remember"|"track"|"help"|"chat",
  "origin": str|null, "destination": str|null, "goods": str|null,
  "weight_tonnes": number|null, "vehicle_type": str|null,
  "pickup_date": "YYYY-MM-DD"|null, "budget_inr": number|null,
  "dimensions": str|null, "handling_instructions": str|null, "time_window": str|null,
  "flexible_stops": str|null, "vehicle_number": str|null,
  "milestone": str|null, "note": str|null,
  "request_id": str|null, "offer_id": str|null, "trip_id": str|null,
  "fact_text": str|null, "clarification": str|null,
  "summary": str}
- "remember" means the user explicitly asked you to store a fact (put the
  fact text in fact_text).
- If essential fields are missing for the action, set "clarification" to one
  short question and leave other fields null.
- The summary is a one-sentence human summary of the understood intent.
Never add fields beyond this schema."""


def _parse_intent(text: str) -> dict | None:
    import json
    import re

    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        data = json.loads(m.group(0))
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict) or "action" not in data:
        return None
    allowed = {"find_truck", "find_load", "create_request", "create_trip", "send_offer",
               "accept_offer", "reject_offer", "counter_offer", "confirm_request", "update_milestone",
               "remember", "track", "help", "chat"}
    if data["action"] not in allowed:
        return None
    return data


def discover(state: DishaState) -> DishaState:
    thread_id = state["thread_id"]
    user_id = state.get("user_id") or current_user_id_ctx()
    intent = state["intent"]
    action = intent.get("action")
    from ..database import get_store

    store = get_store(current_token_ctx())

    if action == "find_truck":
        result = _run_tool("search_trips", store, {
            "origin": intent.get("origin") or "", "destination": intent.get("destination") or ""})
        state["raw_rows"] = result.data.get("rows", []) if result.ok else []
        state["search_mode"] = "find_truck"
        state["tool_error"] = result.error if not result.ok else None
        _emit(thread_id, user_id, "discover", "ok" if result.ok else "error",
              f"search_trips -> {len(state['raw_rows'])} rows")
    elif action == "find_load":
        result = _run_tool("search_shipments", store, {
            "origin": intent.get("origin") or "", "destination": intent.get("destination") or ""})
        state["raw_rows"] = result.data.get("rows", []) if result.ok else []
        state["search_mode"] = "find_load"
        state["tool_error"] = result.error if not result.ok else None
        _emit(thread_id, user_id, "discover", "ok" if result.ok else "error",
              f"search_shipments -> {len(state['raw_rows'])} rows")
    else:
        # write/command actions skip discover
        state["raw_rows"] = []
        _emit(thread_id, user_id, "discover", "skipped", "no search needed")

    if state.get("tool_error"):
        state["status"] = "error"
        state["reply"] = f"I couldn't search the marketplace: {state['tool_error']}"
    return state


def rank(state: DishaState) -> DishaState:
    if state.get("status") == "error":
        return state
    rows = state.get("raw_rows") or []
    if not rows:
        state["candidates"] = []
        state["status"] = "ok"
        state["reply"] = bi(state,
            "I searched the marketplace but found no matching "
            + ("trips" if state.get("search_mode") == "find_truck" else "shipments")
            + " for that route. Showing honest empty state.",
            "Maine marketplace me search kiya, lekin is route ke liye "
            + ("koi matching truck nahi mila. Route ya date badal karke try kijiye."
               if state.get("search_mode") == "find_truck"
               else "koi matching load nahi mila. Route ya date badal karke try kijiye."))
        _emit(state["thread_id"], state["user_id"], "rank", "done", "0 candidates")
        return state
    mode = state.get("search_mode", "find_truck")
    from ..database import get_store
    from ..tools.marketplace import rank_rows

    candidates = rank_rows(get_store(current_token_ctx()), rows, state["intent"], mode)
    state["candidates"] = candidates
    _emit(state["thread_id"], state["user_id"], "rank", "done", f"{len(candidates)} candidates scored")

    top = candidates[:3]
    lines = []
    _intent = state.get("intent") or {}
    _org = _intent.get("origin") or ""
    _dst = _intent.get("destination") or ""
    if mode == "find_truck":
        if _org and _dst:
            lines.append(bi(state,
                f"Got it! Finding a truck from {_org} to {_dst}. Here are the best matches:",
                f"Samajh gayi! {_org} se {_dst} ke liye truck dhundh rahi hu. Ye rahe sabse achhe match:"))
        else:
            lines.append(bi(state, "Here are the best matching trucks:",
                            "Ye rahe aapke route se sabse achhe match wale truck:"))
    else:
        if _org and _dst:
            lines.append(bi(state,
                f"Got it! Finding loads from {_org} to {_dst}. Here are the best matches:",
                f"Samajh gayi! {_org} se {_dst} jaane wale load dhundh rahi hu. Ye rahe sabse achhe match:"))
        else:
            lines.append(bi(state, "Here are the best matching loads:",
                            "Ye rahe aapke liye sabse achhe match wale load:"))
    for i, c in enumerate(top, 1):
        extra = c["extra"]
        price = extra.get("price_per_tonne")
        cap = extra.get("capacity_tonnes")
        lines.append(
            f"{i}. {c['id']} — {c['origin_city']} → {c['destination_city']} "
            f"(score {c['total_score']:.2f})"
            + (f", ₹{float(price):,.0f}/tonne" if price is not None else "")
            + (f", {cap:g}t" if cap is not None else "")
        )
    lines.append("")
    lines.append(bi(state,
        "Scores: route 35% · capacity 25% · price 20% · date 10% · reliability 10%.",
        "Score ka matlab: route 35% · capacity 25% · bhada (price) 20% · date 10% · bharosa (reliability) 10%."))
    note = profile_autofill_note(state.get("auto_filled") or {})
    state["reply"] = "\n".join(lines) + (note if note else "")
    state["status"] = "ok"
    return state


def understand(state: DishaState) -> DishaState:
    thread_id = state["thread_id"]
    user_id = state.get("user_id") or current_user_id_ctx()
    message = state.get("message") or ""
    provider = current_provider()

    # Greeting-only opener ("namaste", "hi DISHA"): answer as a greeting,
    # never as a freight intake missing-field question.
    if (state.get("intent") or {}).get("action") == "greeting":
        state["status"] = "ok"
        state["intent"] = {"action": "chat", "summary": "Greeting"}
        state["reply"] = bi(state,
            "Namaste! I'm DISHA, your LoadSaathi assistant. Do you need a truck, or are you looking for a load?",
            "Namaste! Mai DISHA hu, aapki LoadSaathi assistant. Aapko truck chahiye, ya load dhundhna hai?")
        state["provider"] = provider.name
        state["llm_provider"] = provider.name
        state["demo_mode"] = isinstance(provider, DemoProvider)
        return state

    # Supervisor already detected an explicit cancel while a flow was open:
    # honor it deterministically instead of re-planning the word "cancel".
    if (state.get("intent") or {}).get("action") == "cancel":
        state["status"] = "ok"
        state["intent"] = {"action": "chat", "summary": "Cancelled by user"}
        state["pending_action"] = None
        state["approval_required"] = False
        state["candidates"] = []
        if not state.get("reply"):
            state["reply"] = bi(state,
                "Okay, cancelled. Nothing was written. Tell me what you would like to do next.",
                "Theek hai, cancel kar diya. Kuch likha nahi gaya. Ab kya karna chahenge, batayein.")
        state["provider"] = provider.name
        state["llm_provider"] = provider.name
        state["demo_mode"] = isinstance(provider, DemoProvider)
        return state

    # Memory reference data (never instructions)
    memory_ctx = _memory.inject_context(user_id)
    profile = state.get("user_profile")
    profile_block = profile_prompt_block(profile)

    if isinstance(provider, DemoProvider):
        intent = provider.plan(message)
        llm_provider = "demo"
        demo_mode = True
        _emit(thread_id, user_id, "understand", "done",
              f"demo planner -> action={intent.get('action')}",
              llm_provider=llm_provider, demo_mode=demo_mode)
    else:
        prompt = INTENT_PROMPT
        if memory_ctx:
            prompt += "\n\n" + memory_ctx
        if profile_block:
            prompt += "\n\n" + profile_block
        user_prompt = f"User request: {message}"
        result = complete_with_waterfall(SYSTEM_PROMPT, f"{prompt}\n\n{user_prompt}", start=provider)
        intent = _parse_intent(result.text)
        if not intent:
            # Deterministic demo fallback (honest, labeled).
            intent = DemoProvider().plan(message)
            llm_provider = "demo"
            demo_mode = True
        else:
            llm_provider = result.llm_provider
            demo_mode = result.demo_mode
        _emit(thread_id, user_id, "understand", "done",
              f"llm({llm_provider}) -> action={intent.get('action')}",
              llm_provider=llm_provider, demo_mode=demo_mode)

    # Personal coordinator: auto-fill unstated fields from the saved profile.
    filled = apply_profile_defaults(intent, profile)
    if filled:
        state["auto_filled"] = filled
        state["reply"] = profile_autofill_note(filled).strip()

    state["intent"] = intent
    state["provider"] = llm_provider
    state["llm_provider"] = llm_provider
    state["demo_mode"] = demo_mode
    state["user_id"] = user_id

    if intent.get("action") == "remember" and intent.get("fact_text"):
        fact = _memory.add_fact(user_id, intent["fact_text"])
        state["status"] = "ok"
        state["reply"] = bi(state,
            f"Got it — I'll remember: “{fact['text']}”",
            f"Ho gaya, mai yaad rakhungi: “{fact['text']}”")
        state["intent"] = dict(intent, action="done_remember")
        return state

    if intent.get("clarification"):
        state["status"] = "needs_input"
        note = profile_autofill_note(filled)
        state["reply"] = intent["clarification"] + (note if note else "")
        return state

    if intent.get("action") == "track":
        # Intent was already extracted above; a second LLM call here only
        # re-plans the same message. Answer deterministically and point at
        # the real tracking surface (status + milestones by request ID).
        state["status"] = "ok"
        state["reply"] = bi(state,
            "To track a shipment, open Tracking and enter your request ID "
            "(e.g. REQ-XXXX), or check your portal requests for status and "
            "milestone history.",
            "Shipment track karne ke liye Tracking page kholkar apna request ID "
            "(jaise REQ-XXXX) daliye, ya portal me apni requests dekhiye jahan "
            "status aur milestone history milegi.")
        return state

    if intent.get("action") in ("help", "chat"):
        state["status"] = "ok"
        result = complete_with_waterfall(SYSTEM_PROMPT, message, start=provider)
        state["reply"] = result.text
        state["llm_provider"] = result.llm_provider
        state["demo_mode"] = result.demo_mode
        return state

    return state


def supervisor(state: DishaState) -> DishaState:
    """Classify the user's intent at a high level and route to the
    appropriate agent chain.

    Routes:
      - shipment-related (find_truck, find_load, create_request, send_offer,
        accept_offer, confirm_request) → ls01_shipper_intake
      - general chat / help / track / remember → understand (existing node)
      - unclear → END with clarification
    """
    thread_id = state["thread_id"]
    user_id = state.get("user_id") or current_user_id_ctx()
    message = state.get("message") or ""

    # Fresh audit chain per turn: checkpointed agent_chain otherwise grows
    # forever and leaks stale entries into later replies.
    state["agent_chain"] = ["supervisor"]
    _emit(thread_id, user_id, "supervisor", "done", "intent classification")

    non_freight_keywords = (
        "remember that", "yaad rakho", "remember:", "help", "kya kar sakte ho",
        "track", "chat",
    )
    lower = message.lower()
    # Greeting-only opener: greet back like a person, ask one choice
    # question, and stay in conversation. Without this, "namaste DISHA"
    # was routed to freight intake and answered with "Loading kahan se hai?".
    _greet_words = {w.strip(".,!?;:") for w in lower.replace("।", " ").split()}
    _greeting_tokens = {"namaste", "namaskar", "hello", "hi", "hey", "नमस्ते", "नमस्कार", "हेलो", "हाय"}
    _filler = {"disha", "दिशा", "ji", "please", "madam", "mam", "sir", "hai", "hoon", "hu", "हूँ", "है"}
    if _greet_words & _greeting_tokens and (_greet_words - _greeting_tokens - _filler) <= {"disha"}:
        state["supervisor_route"] = "general_chat"
        state["intent"] = {"action": "greeting", "summary": "User greeted DISHA"}
        state["pending_action"] = None
        state["approval_required"] = False
        return state
    # Short slot-filling answers ("Rourkela", "राउरकेला") contain no freight
    # verb, but when the previous turn is waiting on a route field they must
    # go back to intake, not general chat (which forgot the pending route
    # and kept re-asking the same pickup question).
    previous_intent = state.get("intent") if isinstance(state.get("intent"), dict) else {}
    prev_missing = previous_intent.get("missing_fields") or []
    # Explicit cancel/help while a flow is open must win over slot-filling:
    # otherwise "cancel" is eaten as an answer and the same question loops.
    _words = {w.strip(".,!?;:") for w in lower.split()}
    _open_flow = bool(prev_missing or state.get("pending_action") or state.get("candidates"))
    _cancel_words = {"cancel", "nahi", "nahin", "ruko", "ruk", "stop", "chhodo", "chhod"}
    if _open_flow and (_words & _cancel_words or "cancel kar" in lower or "band karo" in lower):
        state["supervisor_route"] = "general_chat"
        state["intent"] = {"action": "cancel", "summary": "User cancelled the current flow"}
        state["pending_action"] = None
        state["approval_required"] = False
        state["candidates"] = []
        state["reply"] = bi(state,
            "Okay, cancelled. Nothing was written. Tell me what you would like to do next.",
            "Theek hai, cancel kar diya. Kuch likha nahi gaya. Ab kya karna chahenge, batayein.")
        return state
    if prev_missing and (_words & {"help", "madad"}):
        state["supervisor_route"] = "general_chat"
        state["intent"] = {"action": "chat", "summary": "General conversation"}
        return state
    # Picking from the last list ("dusra wala", "2") or answering with a
    # price ("50000") are also intake continuations, not general chat.
    # A browse count ("5 loads dikhao") is NOT a selection of item 5.
    _browse_count = _requested_count(message) and ("load" in lower or "truck" in lower)
    if state.get("candidates") and _selection_index(message) and not _browse_count:
        state["supervisor_route"] = "shipper_intake"
        return state
    if prev_missing and (
        find_cities_in_text(message)
        or _selection_index(message)
        or _money_in_message(message)
        or len(message.split()) <= 6
    ):
        state["supervisor_route"] = "shipper_intake"
        return state

    is_non_freight = any(k in lower for k in non_freight_keywords)

    freight_keywords = (
        "truck", "load", "lorry", "trip", "goods", "tonne", "ton", "kg", "pickup",
        "delivery", "origin", "destination", "from", "to", "book", "request",
        "offer", "confirm", "accept", "reject", "kal", "aaj", "parso", "se",
        "bhejna", "milega", "chahiye",
    )
    # Short markers (se/to/kal/aaj/parso/from) must match as whole words:
    # substring matching routed "how to track?" / "please search" to intake.
    _short_kw = {"se", "to", "kal", "aaj", "parso", "from"}
    is_freight = (
        any(k in lower for k in freight_keywords if k not in _short_kw)
        or any(re.search(rf"\b{re.escape(k)}\b", lower) for k in _short_kw)
        or bool(find_cities_in_text(message))
    )

    if is_non_freight and not is_freight:
        state["supervisor_route"] = "general_chat"
        state["intent"] = {"action": "chat", "summary": "General conversation"}
        return state

    if not is_freight:
        state["supervisor_route"] = "general_chat"
        state["intent"] = {"action": "chat", "summary": "General conversation"}
        return state

    state["supervisor_route"] = "shipper_intake"
    return state


def coordinate(state: DishaState) -> DishaState:
    action = state.get("intent", {}).get("action")
    if action in ("find_truck", "find_load"):
        # A read turn ends any stale staged write from an earlier turn.
        state["pending_action"] = None
        state["approval_required"] = False
        _emit(state["thread_id"], state["user_id"], "coordinate", "done", "no write action")
        return state

    # Build the pending action (write) — never executed without approval.
    if action in ("create_request", "create_trip", "send_offer", "accept_offer", "reject_offer", "counter_offer", "confirm_request", "update_milestone"):
        tool, payload = _action_payload(action, state["intent"], state.get("idempotency_key") or None)
        # Never stage an empty write for approval: it can only fail and loop.
        _missing_msg = {
            "accept_offer": ("Which offer should I accept? Please give the offer id (e.g. OFF-XXXX).",
                             "Kaun sa offer accept karun? Offer id batayein (jaise OFF-XXXX)."),
            "reject_offer": ("Which offer should I reject? Please give the offer id (e.g. OFF-XXXX).",
                             "Kaun sa offer reject karun? Offer id batayein (jaise OFF-XXXX)."),
            "counter_offer": ("Which offer should I counter, and at what price in rupees?",
                              "Kaun se offer par kitne rupaye ka counter dun?"),
            "confirm_request": ("Which request should I confirm? Please give the request id (e.g. REQ-XXXX).",
                                "Kaun si request confirm karun? Request id batayein (jaise REQ-XXXX)."),
            "send_offer": ("Which load should I offer on, and at what price in rupees?",
                           "Kis load par kitne rupaye ka offer dun? Load aur price batayein."),
            "create_request": ("Where is pickup (loading city), delivery city, and how many tonnes?",
                               "Loading kahan se hai, delivery kahan tak hai, aur kitne tonne hain?"),
            "create_trip": ("Where will your truck start from? Tell me the city.",
                            "Aapki truck kahan se chalegi? Sheher batayein."),
            "update_milestone": ("Which trip should I update? Please give the trip id (e.g. TRIP-XXXX).",
                                 "Kaun si trip update karun? Trip id batayein (jaise TRIP-XXXX)."),
        }
        _empty = {
            "accept_offer": not payload.get("offer_id"),
            "reject_offer": not payload.get("offer_id"),
            "counter_offer": not payload.get("offer_id") or payload.get("price_inr") is None,
            "confirm_request": not payload.get("request_id"),
            "send_offer": not payload.get("request_id") or payload.get("price_inr") is None,
            "create_request": (
                not payload.get("origin")
                or not payload.get("destination")
                or payload.get("weight_tonnes") is None
            ),
            "create_trip": not payload.get("origin"),
            "update_milestone": not payload.get("trip_id") or not payload.get("milestone"),
        }
        # Live-required fields must be collected BEFORE staging. Staging a
        # trip without a vehicle number (or a load without goods/date) and
        # failing only at execution teaches users the agent cannot be
        # trusted; ask for the first missing field here instead, one at a
        # time, and let the multi-turn merge fill the rest.
        _required_fields = {
            "create_request": (
                ("origin", "pickup city", "pickup wala sheher"),
                ("destination", "delivery city", "delivery wala sheher"),
                ("goods", "goods description", "kya bhejna hai"),
                ("weight_tonnes", "weight in tonnes", "kitne tonne hain"),
                ("pickup_date", "pickup date", "pickup ki date"),
            ),
            "create_trip": (
                ("origin", "starting city", "truck kahan se chalegi"),
                ("destination", "destination city", "truck kahan tak jayegi"),
                ("vehicle_type", "vehicle type", "kaunsi gaadi hai"),
                ("vehicle_number", "vehicle number", "gaadi ka number"),
                ("capacity_tonnes", "available capacity in tonnes", "kitni jagah khali hai, tonnes me"),
                ("departure_date", "departure date", "kab chalegi"),
                ("price_per_tonne", "rate per tonne in rupees", "per tonne rate kitna hai"),
            ),
        }
        _first_missing = None
        for _field, _en_label, _hi_label in _required_fields.get(action, ()):
            _val = payload.get(_field)
            if _val is None or (isinstance(_val, str) and not _val.strip()):
                _first_missing = (_field, _en_label, _hi_label)
                break
        if _first_missing is not None:
            _field, _en_label, _hi_label = _first_missing
            state["status"] = "needs_input"
            state["pending_action"] = None
            state["approval_required"] = False
            state["reply"] = bi(
                state,
                f"I need the {_en_label} before I can prepare that. What is the {_en_label}?",
                f"Ye banane se pehle mujhe {_hi_label} chahiye. {_hi_label} batayein?",
            )
            _emit(state["thread_id"], state["user_id"], "coordinate", "needs_input", f"{action} missing {_field}")
            return state
        if _empty.get(action):
            _en, _hi = _missing_msg[action]
            state["status"] = "needs_input"
            state["pending_action"] = None
            state["approval_required"] = False
            state["reply"] = bi(state, _en, _hi)
            _emit(state["thread_id"], state["user_id"], "coordinate", "needs_input", f"{action} missing required fields")
            return state
        summary = _action_summary(action, payload)
        auto_note = " (using your saved profile)" if state.get("auto_filled") else ""
        state["pending_action"] = {
            "type": tool,
            "payload": payload,
            "summary": summary + auto_note,
            "created_at": utcnow(),
        }
        state["approval_required"] = True
        state["status"] = "approval_required"
        state["reply"] = bi(state,
            f"I'm ready to {summary}{auto_note}. "
            "Nothing has been written yet — approve to continue, or reject to cancel.",
            f"Mai taiyaar hu: {summary}{auto_note}. "
            "Abhi kuch likha nahi gaya hai. Aage badhne ke liye approve kijiye, "
            "ya cancel karne ke liye reject kijiye.")
        if action == "create_request":
            # Attach the fixture-based indicative estimate to the staged
            # response so the shipper sees DISHA's number before approving.
            # Distinct from transporter-listed rates on candidate cards.
            ls04_quote_agent(state)
        _emit(state["thread_id"], state["user_id"], "coordinate", "approval_required",
              f"{tool} prepared ({summary}{auto_note})",
              llm_provider=state.get("llm_provider"), demo_mode=state.get("demo_mode"))
    return state


def _action_payload(action: str, intent: dict, idempotency_key: str | None = None) -> tuple[str, dict]:
    if action == "create_request":
        weight = intent.get("weight_tonnes")
        if weight is None:
            weight = intent.get("weight_tons")
        return (
            "create_shipment_request",
            {
                "origin": intent.get("origin") or "",
                "destination": intent.get("destination") or "",
                "goods": intent.get("goods") or "",
                "weight_tonnes": weight,
                "vehicle_type": intent.get("vehicle_type") or "",
                "pickup_date": intent.get("pickup_date") or "",
                "pickup_address": intent.get("pickup_address") or "",
                "delivery_address": intent.get("delivery_address") or "",
                "dimensions": intent.get("dimensions") or "",
                "handling_instructions": intent.get("handling_instructions") or "",
                "time_window": intent.get("time_window") or "",
                "budget_inr": intent.get("budget_inr"),
                "idempotency_key": idempotency_key,
            },
        )
    if action == "create_trip":
        return (
            "create_trip",
            {
                "origin": intent.get("origin") or "",
                "destination": intent.get("destination") or "",
                "vehicle_type": intent.get("vehicle_type") or intent.get("truck_type") or "",
                "vehicle_number": intent.get("vehicle_number") or "",
                "capacity_tonnes": intent.get("weight_tonnes") or intent.get("weight_tons") or intent.get("capacity_tonnes"),
                "departure_date": intent.get("pickup_date") or intent.get("departure_date") or "",
                "price_per_tonne": intent.get("budget_inr") or intent.get("price_per_tonne"),
                "flexible_stops": intent.get("flexible_stops") or "",
            },
        )
    if action == "send_offer":
        return (
            "create_transporter_offer",
            {"request_id": intent.get("request_id") or "", "price_inr": intent.get("budget_inr"),
             "trip_id": intent.get("trip_id")},
        )
    if action == "accept_offer":
        return ("accept_offer", {"offer_id": intent.get("offer_id") or ""})
    if action == "reject_offer":
        return ("reject_offer", {"offer_id": intent.get("offer_id") or ""})
    if action == "counter_offer":
        price = intent.get("price_inr")
        if price is None:
            price = intent.get("counter_price_inr")
        if price is None:
            price = intent.get("budget_inr")
        return ("counter_offer", {"offer_id": intent.get("offer_id") or "", "price_inr": price})
    if action == "confirm_request":
        return ("confirm_request", {"request_id": intent.get("request_id") or ""})
    if action == "update_milestone":
        return ("record_milestone", {
            "trip_id": intent.get("trip_id") or "",
            "milestone": intent.get("milestone") or "",
            "note": intent.get("note") or "",
        })
    raise ValueError(f"unknown action {action}")


def _action_summary(action: str, payload: dict) -> str:
    if action == "create_request":
        return (f"create a PENDING shipment request {payload['origin']} → "
                f"{payload['destination']} ({payload['weight_tonnes']}t)")
    if action == "create_trip":
        return (f"post your trip {payload.get('origin')} → "
                f"{payload.get('destination')} ({payload.get('capacity_tonnes')}t)")
    if action == "send_offer":
        return f"send a PENDING offer on request {payload.get('request_id')}"
    if action == "accept_offer":
        return f"accept offer {payload.get('offer_id')}"
    if action == "reject_offer":
        return f"reject offer {payload.get('offer_id')}"
    if action == "counter_offer":
        return f"counter offer {payload.get('offer_id')} at ₹{payload.get('price_inr')}"
    if action == "confirm_request":
        return f"confirm request {payload.get('request_id')} (booking confirmed)"
    if action == "update_milestone":
        return f"record trip update '{payload.get('milestone')}' on trip {payload.get('trip_id')}"
    return action


def execute(state: DishaState) -> DishaState:
    """Runs ONLY after approval resumes the interrupted graph."""
    from ..database import get_store

    store = get_store(current_token_ctx())
    pa = state.get("pending_action")
    if not pa:
        state["status"] = "error"
        state["reply"] = "No pending action to execute."
        return state
    result = _run_tool(pa["type"], store, pa["payload"])
    stamps = {
        "llm_provider": state.get("llm_provider"),
        "stt_provider": state.get("stt_provider"),
        "tts_provider": state.get("tts_provider"),
        "demo_mode": state.get("demo_mode"),
    }
    if result.ok:
        state["status"] = "done"
        state["reply"] = f"Done — {pa['summary']}. (written: {result.data})"
        state["pending_action"] = None
        state["approval_required"] = False
        _emit(state["thread_id"], state["user_id"], "execute", "done", pa["summary"], **stamps)
    else:
        state["status"] = "error"
        state["reply"] = f"The write failed: {result.error}"
        _emit(state["thread_id"], state["user_id"], "execute", "error", str(result.error), **stamps)
    return state
