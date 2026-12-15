"""LangGraph nodes for DISHA.

Package layout (community-zero decoupling):
  - orchestration.py — understand / supervisor / coordinate / execute
  - lifecycle.py     — LS-01..LS-06 agents + the Cargo Compatibility Engine
  - shipper.py       — shipper role workflows (create load, review bids, accept quote)
  - trucker.py       — trucker role workflows (search loads, place bid, milestone)

This module re-exports every node and shared helper for backward compatibility
with the graph builder, tests, and external imports (e.g. `from app.nodes
import ls01_shipper_intake`). The `get_provider` / `get_fallback_provider`
symbols are intentionally re-exported here so tests can patch
`app.nodes.get_provider` and every node module honors the patch.
"""
from __future__ import annotations

from ..providers import ProviderError, get_fallback_provider, get_provider
from ._shared import (
    SYSTEM_PROMPT,
    _emit,
    _load_cities,
    _normalize_city_name,
    current_token_ctx,
    utcnow,
)
from .lifecycle import (
    cargo_compatibility,
    ls01_shipper_intake,
    ls03_address_normalization,
    ls04_quote_agent,
    ls05_matchmaker,
    ls06_booking_confirmation,
)
from .orchestration import coordinate, discover, execute, rank, supervisor, understand
from .shipper import shipper_accept_quote, shipper_create_load, shipper_review_bids
from .trucker import (
    trucker_place_bid,
    trucker_search_loads,
    trucker_update_milestone,
)

# Side-effect: importing the marketplace module registers its tools with the
# registry (previous behavior — `app.nodes` used to import it at module top).
from ..tools import marketplace as _marketplace  # noqa: F401,E402

__all__ = [
    # orchestration
    "understand",
    "supervisor",
    "coordinate",
    "discover",
    "rank",
    "execute",
    # lifecycle
    "ls01_shipper_intake",
    "ls03_address_normalization",
    "ls04_quote_agent",
    "ls05_matchmaker",
    "ls06_booking_confirmation",
    "cargo_compatibility",
    # role workflows
    "shipper_create_load",
    "shipper_review_bids",
    "shipper_accept_quote",
    "trucker_search_loads",
    "trucker_place_bid",
    "trucker_update_milestone",
    # shared helpers (patched by tests / used by graph)
    "get_provider",
    "get_fallback_provider",
    "ProviderError",
    "SYSTEM_PROMPT",
    "_emit",
    "_load_cities",
    "_normalize_city_name",
    "current_token_ctx",
    "utcnow",
]
