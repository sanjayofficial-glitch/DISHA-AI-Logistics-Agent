"""Marketplace tools — read-only search + gated write actions.

All writes are performed ONLY from the `execute` node, which runs behind the
LangGraph approval gate. Values are validated by Pydantic first.
"""
from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from ..context import current_user_id
from ..tools.negotiation import compute_offer_expiry, NegotiationError
from .matching import rank_candidates
from .registry import Tool, register

# Strict city cleaning: keep Unicode letters, digits and spaces only. This
# both normalizes and eliminates any SQL/PostgREST injection attempt (quotes,
# semicolons, comment markers etc. are stripped). Devanagari city names must
# survive: the previous ASCII-only pattern blanked every Hindi city typed
# through the direct/portal paths.
_CITY_CLEAN = re.compile(r"[^\w ]", flags=re.UNICODE)


def clean_city(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = _CITY_CLEAN.sub("", value.strip().lower()).replace("_", " ")
    return re.sub(r"\s+", " ", cleaned).strip()[:100]


# ---------------------------------------------------------------------------
# Read-only tools
# ---------------------------------------------------------------------------
class SearchTripsArgs(BaseModel):
    # Empty means "any" (browse mode: trucker gives only truck location,
    # or asks to see whatever is available right now).
    origin: str = Field(default="", max_length=100)
    destination: str = Field(default="", max_length=100)


def _search_trips(store, args: dict) -> dict:
    origin, destination = clean_city(args["origin"]), clean_city(args["destination"])
    rows = store.search_trips(origin, destination)
    return {"count": len(rows), "rows": rows}


class SearchShipmentsArgs(BaseModel):
    # Empty means "any" (browse / origin-only trucker search).
    origin: str = Field(default="", max_length=100)
    destination: str = Field(default="", max_length=100)


def _search_shipments(store, args: dict) -> dict:
    origin, destination = clean_city(args["origin"]), clean_city(args["destination"])
    rows = store.search_shipments(origin, destination)
    return {"count": len(rows), "rows": rows}


class MarketStatsArgs(BaseModel):
    pass


def _market_stats(store, args: dict) -> dict:
    return store.get_market_stats()


def rank_rows(store, rows: list[dict], intent: dict, mode: str) -> list[dict]:
    return rank_candidates(rows, intent, mode)


# ---------------------------------------------------------------------------
# Write tools (gated — executed only after approval)
# ---------------------------------------------------------------------------
class CreateShipmentRequestArgs(BaseModel):
    origin: str = Field(min_length=1, max_length=100)
    destination: str = Field(min_length=1, max_length=100)
    goods: str = Field(default="", max_length=200)
    weight_tonnes: float = Field(gt=0, le=1000)
    vehicle_type: str = Field(default="", max_length=50)
    pickup_date: str = Field(default="", max_length=10)
    budget_inr: float | None = Field(default=None, gt=0)
    idempotency_key: str | None = Field(default=None, max_length=128)


def _create_shipment_request(store, args: dict) -> dict:
    idempotency_key = args.get("idempotency_key")
    payload = dict(args)
    payload.pop("idempotency_key", None)
    payload["origin"] = clean_city(args["origin"])
    payload["destination"] = clean_city(args["destination"])
    payload["shipper_user_id"] = current_user_id()

    # Duplicate prevention: check for existing pending request from same user
    # on same route with same goods and weight
    existing = store.find_duplicate_request(
        shipper_user_id=payload["shipper_user_id"],
        origin=payload["origin"],
        destination=payload["destination"],
        goods=payload["goods"],
        weight_tonnes=payload["weight_tonnes"],
        status="pending",
    )
    if existing:
        return {
            "request_id": existing["id"],
            "status": existing["status"],
            "row": existing,
            "duplicate": True,
            "message": "A pending request with the same route and cargo already exists.",
        }

    row = store.create_shipment_request(payload)
    return {"request_id": row["id"], "status": row["status"], "row": row, "duplicate": False}


class CreateTripArgs(BaseModel):
    origin: str = Field(min_length=1, max_length=100)
    destination: str = Field(min_length=1, max_length=100)
    vehicle_type: str = Field(default="", max_length=50)
    capacity_tonnes: float | None = Field(default=None, gt=0, le=1000)
    departure_date: str = Field(default="", max_length=10)
    price_per_tonne: float | None = Field(default=None, gt=0)


def _create_trip(store, args: dict) -> dict:
    payload = dict(args)
    payload["origin"] = clean_city(args["origin"])
    payload["destination"] = clean_city(args["destination"])
    payload["transporter_user_id"] = current_user_id()
    row = store.create_trip(payload)
    return {"trip_id": row["id"], "status": row.get("status", "active"), "row": row}


class CreateTransporterOfferArgs(BaseModel):
    request_id: str = Field(min_length=4, max_length=32)
    price_inr: float | None = Field(default=None, gt=0)
    trip_id: str | None = Field(default=None, max_length=32)


def _create_transporter_offer(store, args: dict) -> dict:
    caller = current_user_id()
    request_id = args["request_id"].strip().upper()
    # The offer must point at a real, still-open load. Marketplace search
    # reads `shipments` (SHP- ids) while chat-created loads live in
    # `requests` (REQ- ids); shipment_requests.request_id has no FK, so an
    # offer may target either, but never a non-existent id.
    request = None
    if hasattr(store, "get_request"):
        request = store.get_request(request_id)
    if request is None and hasattr(store, "get_shipment"):
        request = store.get_shipment(request_id)
    if request is None:
        raise ValueError("request not found")
    if str(request.get("status") or "").lower() != "pending":
        raise ValueError("this request is no longer open for offers")
    trip_id = (args.get("trip_id") or "").strip().upper() or None
    if trip_id and hasattr(store, "get_trip"):
        trip = store.get_trip(trip_id)
        if trip is None:
            raise ValueError("trip not found")
        if trip.get("transporter_user_id") not in (None, caller):
            raise ValueError("trip does not belong to you")
    payload = {
        "request_id": request_id,
        "transporter_user_id": caller,
        "trip_id": trip_id,
        "price_inr": args.get("price_inr"),
    }
    row = store.create_transporter_offer(payload)
    return {"offer_id": row["id"], "status": row["status"], "row": row}


class AcceptOfferArgs(BaseModel):
    offer_id: str = Field(min_length=4, max_length=32)


def _accept_offer(store, args: dict) -> dict:
    # Ownership is enforced here, in the tool layer, so no caller (chat,
    # voice, direct API) can accept an offer on someone else's request.
    offer_id = args["offer_id"].strip().upper()
    offer = store.get_offer(offer_id) if hasattr(store, "get_offer") else None
    if offer is None:
        raise ValueError("offer not found")
    request = None
    if offer.get("request_id"):
        if hasattr(store, "get_request"):
            request = store.get_request(offer["request_id"])
        if request is None and hasattr(store, "get_shipment"):
            request = store.get_shipment(offer["request_id"])
    caller = current_user_id()
    # Either party to the offer may accept it: the shipper accepting a
    # quote, or the transporter committing to their own offer. A third
    # party (any other authenticated user) is rejected.
    if request is None or caller not in (
        request.get("shipper_user_id"),
        offer.get("transporter_user_id"),
    ):
        raise ValueError("you can only accept offers you are part of")
    row = store.accept_offer(offer_id)
    return {"offer_id": row["id"], "status": row["status"], "row": row}


class ConfirmRequestArgs(BaseModel):
    request_id: str = Field(min_length=4, max_length=32)


def _confirm_request(store, args: dict) -> dict:
    request_id = args["request_id"].strip().upper()
    request = store.get_request(request_id) if hasattr(store, "get_request") else None
    if request is None:
        raise ValueError("request not found")
    if request.get("shipper_user_id") != current_user_id():
        raise ValueError("you can only confirm your own requests")
    row = store.confirm_request(request_id)
    return {"request_id": row["id"], "status": row["status"], "row": row}


class SendNotificationArgs(BaseModel):
    type: str = Field(max_length=50)
    title: str = Field(max_length=200)
    body: str = Field(max_length=2000)


def _send_notification(store, args: dict) -> dict:
    row = store.send_notification(
        current_user_id(), args["type"], args["title"], args["body"]
    )
    return {"notification_id": row["id"]}


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
MAKERS = [
    ("search_trips", "Search active trips for an origin/destination pair.", SearchTripsArgs, _search_trips, True),
    ("search_shipments", "Search pending shipments for an origin/destination pair.", SearchShipmentsArgs, _search_shipments, True),
    ("get_market_stats", "Counts of active trips and pending shipments visible to the caller.", MarketStatsArgs, _market_stats, True),
    ("create_shipment_request", "Shipper asks for a truck: inserts a PENDING request.", CreateShipmentRequestArgs, _create_shipment_request, False),
    ("create_transporter_offer", "Transporter offers on a shipment: inserts a PENDING offer.", CreateTransporterOfferArgs, _create_transporter_offer, False),
    ("create_trip", "Trucker posts an available trip: inserts an active trip.", CreateTripArgs, _create_trip, False),
    ("accept_offer", "Transporter accepts a pending offer.", AcceptOfferArgs, _accept_offer, False),
    ("confirm_request", "Shipper confirms a pending request (booking confirmed).", ConfirmRequestArgs, _confirm_request, False),
    ("send_notification", "Insert a notification row.", SendNotificationArgs, _send_notification, False),
]

for _name, _desc, _schema, _handler, _ro in MAKERS:
    register(Tool(_name, _desc, _schema, _handler, read_only=_ro))
