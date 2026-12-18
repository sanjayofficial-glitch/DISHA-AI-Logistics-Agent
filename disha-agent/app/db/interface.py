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
    def confirm_request(self, request_id: str) -> dict:
        ...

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


