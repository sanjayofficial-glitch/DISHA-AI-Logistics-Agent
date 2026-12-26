"""Domain models / DTOs and the `MarketplaceStore` interface.

The store abstraction keeps the rest of DISHA independent of the concrete
persistence backend (local SQLite demo store vs optional Supabase). All
implementations must return plain dicts with the same shape.
"""
from __future__ import annotations

import datetime as dt
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


def utcnow() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


#: Internal owner identifiers that must never leave the server in responses
#: shown to the counterparty (search candidates, portal listings). Covers
#: both DISHA/SQLite key shapes (``shipper_user_id``) and production
#: Supabase column shapes kept by the adapters (``shipper_id``,
#: ``trucker_id``). Authorization code keeps using the internal rows; only
#: serialized responses are stripped.
OWNER_ID_KEYS = frozenset({"shipper_id", "trucker_id", "transporter_id", "driver_id"})


def is_owner_identifier(key: str) -> bool:
    k = str(key)
    return k in OWNER_ID_KEYS or k.endswith("_user_id")


def strip_owner_identifiers(row: dict) -> dict:
    """Return a response-safe copy of a store row without owner identifiers."""
    return {k: v for k, v in dict(row).items() if not is_owner_identifier(k)}


def _norm_city(city: str | None) -> str:
    """Strict, safe normalization. Anything non-text becomes '' (never SQL)."""
    if not city or not isinstance(city, str):
        return ""
    return city.strip().lower()


# ---------------------------------------------------------------------------
# DTOs
# ---------------------------------------------------------------------------


@dataclass
class ShipmentRequestInput:
    """Structured input for creating a (pending) shipment request."""

    origin: str
    destination: str
    goods: str = ""
    weight_tonnes: float = 1.0
    vehicle_type: str = ""
    pickup_date: str = ""
    budget_inr: float | None = None
    shipper_user_id: str = ""

    def to_payload(self) -> dict[str, Any]:
        return {
            "origin": self.origin,
            "destination": self.destination,
            "goods": self.goods,
            "weight_tonnes": self.weight_tonnes,
            "vehicle_type": self.vehicle_type,
            "pickup_date": self.pickup_date,
            "budget_inr": self.budget_inr,
            "shipper_user_id": self.shipper_user_id,
        }


@dataclass
class TransporterOfferInput:
    """Structured input for creating a (pending) transporter offer."""

    request_id: str
    transporter_user_id: str = ""
    trip_id: str | None = None
    price_inr: float | None = None

    def to_payload(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id,
            "transporter_user_id": self.transporter_user_id,
            "trip_id": self.trip_id,
            "price_inr": self.price_inr,
        }


@dataclass
class MilestoneRecord:
    """A transit milestone logged for a trip (trucker status update)."""

    trip_id: str
    user_id: str
    milestone: str
    note: str = ""
    created_at: str = field(default_factory=utcnow)


# ---------------------------------------------------------------------------
# Store interface
# ---------------------------------------------------------------------------


class MarketplaceStore(ABC):
    """Abstract marketplace store contract (SQLite default, Supabase optional)."""

    #: True when every row comes from local synthetic seed data. The HTTP layer
    #: uses this (not just LLM demo mode) to label responses honestly, because a
    #: keyless run against the SQLite store is still demo data.
    is_demo_store: bool = True

    # -- reads ------------------------------------------------------------
    @abstractmethod
    def search_trips(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        ...

    @abstractmethod
    def search_shipments(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        ...

    @abstractmethod
    def search_pending_requests(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        ...

    @abstractmethod
    def find_duplicate_request(
        self,
        shipper_user_id: str,
        origin: str,
        destination: str,
        goods: str,
        weight_tonnes: float,
        status: str = "pending",
    ) -> dict | None:
        """Find an existing pending request from the same user on the same route
        with the same cargo — used for duplicate prevention."""

    @abstractmethod
    def get_market_stats(self) -> dict:
        ...

    @abstractmethod
    def get_user_requests(self, user_id: str) -> list[dict]:
        ...

    @abstractmethod
    def get_user_offers(self, user_id: str) -> list[dict]:
        ...

    @abstractmethod
    def get_pending_shipments(self) -> list[dict]:
        ...

    @abstractmethod
    def get_shipment(self, shipment_id: str) -> dict | None:
        ...

    @abstractmethod
    def get_trip(self, trip_id: str) -> dict | None:
        ...

    @abstractmethod
    def get_request(self, request_id: str) -> dict | None:
        ...

    @abstractmethod
    def get_offer(self, offer_id: str) -> dict | None:
        ...

    @abstractmethod
    def get_request_offers(self, request_id: str) -> list[dict]:
        """Offers (bids) placed on a specific request."""

    # -- writes -----------------------------------------------------------
    @abstractmethod
    def create_shipment_request(self, payload: dict) -> dict:
        ...

    @abstractmethod
    def create_transporter_offer(self, payload: dict) -> dict:
        ...

    @abstractmethod
    def create_trip(self, payload: dict) -> dict:
        """Trucker posts an available trip (vehicle + route + capacity)."""

    @abstractmethod
    def send_notification(self, user_id: str, type_: str, title: str, body: str) -> dict:
        ...

    @abstractmethod
    def accept_offer(self, offer_id: str) -> dict:
        ...

    @abstractmethod
    def reject_offer(self, offer_id: str) -> dict:
        ...

    @abstractmethod
    def counter_offer(self, offer_id: str, price_inr: float) -> dict:
        """Shipper counters a pending offer: price changes, still pending
        a final accept/reject decision by the shipper."""
        ...

    def get_user_shipments(self, user_id: str) -> list[dict]:
        """Shipments (seed/demo browse rows) owned by a shipper. Default: none.

        Demo SQLite keeps seeded browse rows in a separate ``shipments`` table
        from chat-created ``requests``; portal offer listing needs both so an
        offer placed on a seeded shipment is visible to its shipper.
        """
        return []

    def get_idempotent_request(self, user_id: str, idempotency_key: str) -> dict | None:
        """Return the request previously created for this idempotency key."""
        return None

    def record_idempotency(self, user_id: str, idempotency_key: str, request_id: str) -> bool:
        """Persist user+key -> request_id. Returns False when unsupported."""
        return False

    def get_latest_gps(self, trip_id: str | None = None, driver_id: str | None = None) -> dict | None:
        """Latest driver GPS row for a trip/driver, when a live source exists.

        Default: no GPS source (demo store). Live implementations read
        LoadSaathi ``driver_locations`` and must only return rows the
        caller's JWT is allowed to see (RLS stays the boundary).
        """
        return None

    @abstractmethod
    def confirm_request(self, request_id: str) -> dict:
        ...

    @abstractmethod
    def get_vehicle_options(self) -> list[dict]:
        """Return real seeded vehicle options (type, label, typical capacity, description)."""

    @abstractmethod
    def finish_shipment(self, trip_id: str, user_id: str, summary: str, note: str = "") -> dict:
        """Mark a trucker's trip as completed with a delivery summary (finish shipment)."""

    @abstractmethod
    def reject_own_offer(self, offer_id: str, user_id: str) -> dict:
        """Let a trucker withdraw / reject their own pending offer."""

    @abstractmethod
    def record_milestone(self, trip_id: str, user_id: str, milestone: str, note: str = "") -> dict:
        """Record a transit milestone for a trip (trucker status update)."""

    @abstractmethod
    def get_milestones(self, trip_id: str) -> list[dict]:
        """Get all milestones for a trip, ordered by created_at."""

    @abstractmethod
    def get_request_status(self, request_id: str) -> dict | None:
        """Get the current status of a shipment request for tracking."""

    @abstractmethod
    def create_support_ticket(
        self,
        user_id: str,
        subject: str,
        description: str,
        priority: str = "medium",
    ) -> dict:
        """Create a support ticket for a user."""

    @abstractmethod
    def get_user_support_tickets(self, user_id: str) -> list[dict]:
        """List all support tickets for a user."""

    def get_user_notifications(self, user_id: str) -> list[dict]:
        """List a user's notifications. Default: none (stores override)."""
        return []


