"""LangGraph workflow — multi-agent orchestration with approval gate.

Pipeline options:
  • Shipment flow: supervisor → LS-01 intake → LS-03 normalization →
    LS-05 matchmaker → Cargo Compatibility → coordinate → END
    (pending action staged at coordinate; executed manually via service.approve())
  • General chat: supervisor → understand → END

Compiled with SQLite checkpointer and NO interrupt_before — the approval gate
is enforced in service.approve() which manually executes pending actions after
explicit human approval. The `execute` node exists in the graph but is never
reached by the conditional edges (coordinate always ends); it is retained for
documentation parity with the pipeline diagram above.
"""
from __future__ import annotations

import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph

from .config import settings
from .nodes import (
    cargo_compatibility,
    coordinate,
    discover,
    execute,
    ls01_shipper_intake,
    ls03_address_normalization,
    ls04_quote_agent,
    ls05_matchmaker,
    ls06_booking_confirmation,
    rank,
    supervisor,
    understand,
)
from .agents import negotiation_agent_node, parallel_matchmaker_node, tracking_agent_node, wrap_node
from .state import DishaState

_saver: SqliteSaver | None = None


def _get_saver() -> SqliteSaver:
    """Persistent checkpointer — the connection lives for the process lifetime
    so conversations survive restarts of the API worker (SQLite file)."""
    global _saver
    if _saver is None:
        conn = sqlite3.connect(str(settings.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        _saver = SqliteSaver(conn)
    return _saver


def _build_graph(checkpointer):
    g = StateGraph(DishaState)
    # Every node runs as an independent agent under its declared state
    # contract (app/agents.py); the wrapper records the supervisor trace.
    g.add_node("supervisor", wrap_node("supervisor", supervisor))
    g.add_node("ls01_shipper_intake", wrap_node("ls01_shipper_intake", ls01_shipper_intake))
    g.add_node("ls03_address_normalization", wrap_node("ls03_address_normalization", ls03_address_normalization))
    g.add_node("ls05_matchmaker", parallel_matchmaker_node)
    g.add_node("ls04_quote_agent", wrap_node("ls04_quote_agent", ls04_quote_agent))
    g.add_node("ls06_booking_confirmation", wrap_node("ls06_booking_confirmation", ls06_booking_confirmation))
    g.add_node("cargo_compatibility", wrap_node("cargo_compatibility", cargo_compatibility))
    g.add_node("tracking_agent", tracking_agent_node)
    g.add_node("negotiation_agent", negotiation_agent_node)
    # Existing nodes retained for general-chat fallback and backward compat
    g.add_node("understand", wrap_node("understand", understand))
    g.add_node("discover", wrap_node("discover", discover))
    g.add_node("rank", wrap_node("rank", rank))
    g.add_node("coordinate", wrap_node("coordinate", coordinate))
    g.add_node("execute", wrap_node("execute", execute))

    g.add_edge(START, "supervisor")

    def route_from_supervisor(state):
        route = state.get("supervisor_route", "general_chat")
        if route == "shipper_intake":
            return "ls01_shipper_intake"
        return "understand"

    g.add_conditional_edges("supervisor", route_from_supervisor, {
        "ls01_shipper_intake": "ls01_shipper_intake",
        "understand": "understand",
    })

    def route_from_intake(state):
        intent = state.get("intent", {})
        action = intent.get("action")
        if state.get("status") == "needs_input":
            return END
        if action in ("find_truck", "find_load"):
            return "ls03_address_normalization"
        if action in ("create_request", "create_trip", "send_offer", "accept_offer", "reject_offer", "counter_offer", "confirm_request", "update_milestone"):
            return "ls03_address_normalization"
        if action == "track":
            return "tracking_agent"
        return END

    g.add_conditional_edges("ls01_shipper_intake", route_from_intake, {
        "ls03_address_normalization": "ls03_address_normalization",
        "tracking_agent": "tracking_agent",
        END: END,
    })

    def route_from_normalization(state):
        intent = state.get("intent", {})
        action = intent.get("action")
        if state.get("status") == "needs_input":
            return END
        if action in ("find_truck", "find_load"):
            return "ls05_matchmaker"
        if action == "confirm_request":
            return "ls06_booking_confirmation"
        if action in ("send_offer", "accept_offer", "counter_offer"):
            return "negotiation_agent"
        if action == "track":
            return "tracking_agent"
        if action in ("create_request", "create_trip", "reject_offer", "update_milestone"):
            return "coordinate"
        return END

    g.add_conditional_edges("ls03_address_normalization", route_from_normalization, {
        "ls05_matchmaker": "ls05_matchmaker",
        "ls06_booking_confirmation": "ls06_booking_confirmation",
        "negotiation_agent": "negotiation_agent",
        "tracking_agent": "tracking_agent",
        "coordinate": "coordinate",
        END: END,
    })
    g.add_edge("negotiation_agent", "coordinate")
    g.add_edge("tracking_agent", END)

    # Matchmaker + market context run in parallel inside
    # parallel_matchmaker_node (app/agents.py); cargo follows after the join.
    g.add_edge("ls05_matchmaker", "cargo_compatibility")

    def route_from_compatibility(state):
        if state.get("status") == "error":
            return END
        intent = state.get("intent", {})
        action = intent.get("action")
        if action in ("find_truck", "find_load"):
            return "ls04_quote_agent"
        return "coordinate"

    g.add_conditional_edges("cargo_compatibility", route_from_compatibility, {
        "ls04_quote_agent": "ls04_quote_agent",
        "coordinate": "coordinate",
        END: END,
    })
    g.add_edge("ls04_quote_agent", END)

    def route_from_ls06(state):
        # A failed booking validation must END here: coordinate would
        # otherwise re-stage an empty confirm_request for approval.
        if state.get("status") == "error":
            return END
        return "coordinate"

    g.add_conditional_edges("ls06_booking_confirmation", route_from_ls06, {
        "coordinate": "coordinate",
        END: END,
    })

    # Existing understand node flow (general chat fallback)
    def after_understand(state):
        if state.get("status") in ("needs_input", "error"):
            return END
        action = state.get("intent", {}).get("action")
        if action in ("find_truck", "find_load"):
            return "discover"
        if action == "track":
            return "tracking_agent"
        if action in ("send_offer", "accept_offer", "counter_offer"):
            return "negotiation_agent"
        if action in ("create_request", "create_trip", "reject_offer", "confirm_request", "update_milestone"):
            return "coordinate"
        return END

    g.add_conditional_edges("understand", after_understand, {
        "discover": "discover",
        "negotiation_agent": "negotiation_agent",
        "tracking_agent": "tracking_agent",
        "coordinate": "coordinate",
        END: END,
    })
    g.add_edge("discover", "rank")
    g.add_edge("rank", "coordinate")

    def after_coordinate(state):
        # Coordinate stages the pending action and ends. Approval gate is
        # enforced in service.approve() which manually executes pending
        # actions — never auto-execute via LangGraph interrupts.
        return END

    g.add_conditional_edges("coordinate", after_coordinate, {
        END: END,
    })
    g.add_edge("execute", END)

    return g.compile(checkpointer=checkpointer)  # no interrupt_before — approval enforced in code


def create_graph():
    """Return a compiled graph with a SQLite checkpointer."""
    return _build_graph(_get_saver())
