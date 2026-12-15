"""Negotiation module — controlled counteroffer workflow.

AI may recommend a counteroffer but must NOT independently commit a commercial
agreement. All negotiation actions route through the approval gate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from enum import Enum
from typing import Any


class OfferStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    COUNTERED = "countered"
    EXPIRED = "expired"


@dataclass
class NegotiationRound:
    round_number: int
    offeror: str  # "shipper" or "transporter"
    price_inr: float
    status: OfferStatus
    created_at: datetime
    expires_at: datetime | None = None
    counter_of: int | None = None  # which round this counters
    message: str | None = None


@dataclass
class NegotiationContext:
    request_id: str
    shipper_user_id: str
    transporter_user_id: str
    rounds: list[NegotiationRound] = field(default_factory=list)
    current_price_inr: float | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: datetime | None = None

    def latest_round(self) -> NegotiationRound | None:
        return self.rounds[-1] if self.rounds else None

    def is_expired(self) -> bool:
        if self.expires_at is None:
            return False
        return datetime.now(timezone.utc) > self.expires_at

    def can_counter(self, user_role: str) -> bool:
        """Check if the given user can make a counteroffer."""
        if self.is_expired():
            return False
        latest = self.latest_round()
        if latest is None:
            # No rounds yet — shipper can open
            return user_role == "shipper"
        # Alternating: if latest was by shipper, transporter can counter, and vice versa
        return latest.offeror != user_role


class NegotiationError(Exception):
    """Raised when a negotiation action is invalid."""


def suggest_counteroffer(
    current_price: float,
    target_role: str,
    acceptance_threshold_pct: float = 0.05,
    max_counter_pct: float = 0.15,
) -> dict[str, Any]:
    """Suggest a counteroffer price based on current price and role.

    Does NOT commit anything — returns a recommendation only.
    """
    if target_role == "transporter":
        # Transporter wants MORE money — counter above current
        suggested = current_price * (1 + acceptance_threshold_pct)
        direction = "increase"
    else:
        # Shipper wants LESS money — counter below current
        suggested = current_price * (1 - acceptance_threshold_pct)
        direction = "decrease"

    max_change = current_price * max_counter_pct
    if direction == "increase":
        suggested = min(suggested, current_price + max_change)
    else:
        suggested = max(suggested, current_price - max_change)

    return {
        "suggested_price_inr": round(suggested, 2),
        "current_price_inr": round(current_price, 2),
        "direction": direction,
        "acceptance_threshold_pct": acceptance_threshold_pct,
        "max_counter_pct": max_counter_pct,
        "requires_approval": True,
        "note": "AI recommendation only — human approval required before commitment.",
    }


def validate_offer_transition(
    current_status: OfferStatus,
    new_status: OfferStatus,
) -> bool:
    """Validate that a state transition is allowed."""
    allowed = {
        OfferStatus.PENDING: {OfferStatus.ACCEPTED, OfferStatus.REJECTED, OfferStatus.COUNTERED, OfferStatus.EXPIRED},
        OfferStatus.COUNTERED: {OfferStatus.ACCEPTED, OfferStatus.REJECTED, OfferStatus.COUNTERED, OfferStatus.EXPIRED},
        OfferStatus.ACCEPTED: set(),  # terminal
        OfferStatus.REJECTED: set(),  # terminal
        OfferStatus.EXPIRED: set(),   # terminal
    }
    return new_status in allowed.get(current_status, set())


def compute_offer_expiry(hours: int = 24) -> datetime:
    """Compute an expiry timestamp for an offer."""
    return datetime.now(timezone.utc) + timedelta(hours=hours)
