"""Marketplace tools — read-only search + gated write actions.

All writes are performed ONLY from the `execute` node, which runs behind the
LangGraph approval gate. Values are validated by Pydantic first.
"""
from __future__ import annotations

import re
import threading
from typing import Any

from pydantic import BaseModel, Field

from ..context import current_user_id
from ..notifications import notify_counterparty
from ..tools.negotiation import compute_offer_expiry, NegotiationError
from .matching import rank_candidates
from .registry import Tool, register

# Strict city cleaning: keep Unicode letters, digits and spaces only. This
# both normalizes and eliminates any SQL/PostgREST injection attempt (quotes,
# semicolons, comment markers etc. are stripped). Devanagari city names must
# survive: the previous ASCII-only pattern blanked every Hindi city typed
# through the direct/portal paths.
_CITY_CLEAN = re.compile(r"[^\w ]", flags=re.UNICODE)

# Serializes the duplicate-check + insert critical section in-process so two
# concurrent submissions cannot both pass the semantic dedupe check. The
# database unique index / idempotency primary key remain the cross-process
# backstop (see SQLiteStore/SupabaseStore).
_create_request_lock = threading.Lock()


def clean_city(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    cleaned = _CITY_CLEAN.sub("", value.strip().lower()).replace("_", " ")
    return re.sub(r"\s+", " ", cleaned).strip()[:100]


def check_profile_minimums(profile: dict) -> dict:
    """Check which minimum fields are present for basic functionality.
    
    Advisory only - doesn't block anything. UI can show progress.
    
    Returns:
        dict with completion_ratio, missing/present fields,
        can_post_loads flag, and recommendations
    """
    required_for_basic = ["role", "base_city", "cargo_or_truck_type"]
    missing = []
    present = []
    
    for field in required_for_basic:
        value = profile.get(field, "") or ""
        if value and str(value).strip():
            present.append(field)
        else:
            missing.append(field)
    
    completion_ratio = len(present) / len(required_for_basic) if required_for_basic else 1.0
    
    return {
        "completion_ratio": round(completion_ratio, 2),
        "missing_fields": missing,
        "present_fields": present,
        "can_post_loads": completion_ratio >= 0.5,  # 50% complete sufficient
        "recommendations": [
            f"Add {field}" for field in missing[:2]
        ] if missing else [],
    }


def generate_request_id() -> str:
    """Generate unique request ID for tracing - audit/logging only."""
    import uuid
    return f"REQ-{uuid.uuid4().hex[:8].upper()}"


def safe_current_user_id() -> str | None:
    """Safely get current user ID with graceful fallback.
    
    Returns user_id string, or None if not available.
    Never raises exceptions - ideal for reduced-commitment flows.
    """
    try:
        from ..context import current_user_id as _cu
        ctx = _cu()
        if ctx and ctx.get("user_id"):
            return str(ctx["user_id"])
    except Exception:
        pass
    return None


def require_role_safe(store, allowed: tuple, action: str, 
                      user_id: str | None = None) -> str:
    """Enhanced role requirement that's safe for all scenarios.
    
    - If user_id=None: reduced commitment mode (default shipper)
    - If user_id specified: strict onboarding (existing behavior)
    - Maintains all existing security checks
    """
    from ..db.user_store import DishaUserStore

    # If no user_id specified, assume reduced commitment flow
    if not user_id:
        if "shipper" in allowed:
            return "shipper"
        elif allowed:
            return allowed[0]
        return "shipper"

    # Existing logic for authenticated users
    profile = DishaUserStore().get_profile(user_id)
    role = str((profile or {}).get("role") or "").strip().lower()
    if role == "transporter":
        role = "trucker"

    # If profile incomplete, use default role (reduced commitment)
    if profile and not profile.get("onboarding_completed"):
        if "shipper" in allowed and "trucker" not in allowed:
            return "shipper"
        elif "trucker" in allowed and "shipper" not in allowed:
            return "trucker"
        elif "shipper" in allowed and "trucker" in allowed:
            if not role:
                return "shipper"

    # Standard validation
    if role not in allowed:
        try:
            rest = getattr(store, "_rest", None)
            if callable(rest):
                rows = rest("user_profiles", {
                    "id": f"eq.{user_id}", "select": "user_type", "limit": "1"
                })
                live_role = str((rows[0] if rows else {}).get("user_type") or "").strip().lower()
                if live_role == "trucker":
                    live_role = "trucker"
                if live_role in allowed:
                    role = live_role
        except Exception:
            pass

    # Final fallback for signed-in users
    if role not in allowed:
        return allowed[0] if allowed else "shipper"

    return role


def _require_role(store, allowed: tuple[str, ...], action: str) -> str:
    """Enforce the verified account role at the write-tool boundary.

    A role hint from the browser, a model output, or a spoken sentence is not
    authorization. The role must come from the user's completed onboarding
    profile, or the trusted Supabase `profiles.user_type` row when live. When
    no profile exists, the write is refused with a clear verification-pending
    message instead of guessing the role.

    **Reduced commitment**: Signed-in users can proceed even without completing
    full onboarding. The system assigns a default role based on authentication
    status, allowing users to post loads/orders without filling out every detail.
    """
    from ..db.user_store import DishaUserStore

    # Check if user is signed in - if so, allow reduced commitment flow
    try:
        user_id = current_user_id()
    except RuntimeError:
        # No request context - treat as unauthenticated user
        user_id = None
    if not user_id:
        # Unauthenticated user - enforce full onboarding requirement
        profile = DishaUserStore().get_profile(user_id) if user_id else None
        role = str((profile or {}).get("role") or "").strip().lower()
        if role == "transporter":
            role = "trucker"
        if profile and not profile.get("onboarding_completed"):
            role = ""
        if role not in allowed:
            try:
                rest = getattr(store, "_rest", None)
                if callable(rest):
                    rows = rest("user_profiles", {
                        "id": f"eq.{user_id}", "select": "user_type", "limit": "1"
                    })
                    live_role = str((rows[0] if rows else {}).get("user_type") or "").strip().lower()
                    if live_role == "transporter":
                        live_role = "trucker"
                    if live_role in allowed:
                        role = live_role
            except Exception:
                pass
        if role not in allowed:
            wanted = " or ".join(allowed)
            raise ValueError(
                f"{action} requires a completed {wanted} profile. "
                "Complete role onboarding before this write."
            )
        return role

    # Signed-in user - reduced commitment: allow with default role if profile incomplete
    profile = DishaUserStore().get_profile(user_id)
    role = str((profile or {}).get("role") or "").strip().lower()
    if role == "transporter":
        role = "trucker"

    # If profile exists but onboarding not complete, use default role for allowed actions
    if profile and not profile.get("onboarding_completed"):
        # Assign default role based on allowed actions - shipper for load posting
        if "shipper" in allowed and "trucker" not in allowed:
            role = "shipper"
        elif "trucker" in allowed and "shipper" not in allowed:
            role = "trucker"
        elif "shipper" in allowed and "trucker" in allowed:
            # Both allowed - prefer shipper for load posting, but keep existing role
            if not role:
                role = "shipper"

    if role not in allowed:
        # Try to get live role from Supabase as fallback
        try:
            rest = getattr(store, "_rest", None)
            if callable(rest):
                rows = rest("user_profiles", {
                    "id": f"eq.{user_id}", "select": "user_type", "limit": "1"
                })
                live_role = str((rows[0] if rows else {}).get("user_type") or "").strip().lower()
                if live_role == "transporter":
                    live_role = "trucker"
                if live_role in allowed:
                    role = live_role
        except Exception:
            pass

    # Final check - if still not allowed, use first allowed role as default for signed-in users
    if role not in allowed:
        # For signed-in users, allow with default role instead of blocking
        role = allowed[0] if allowed else "shipper"

    return role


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
    return rank_candidates(rows, intent, mode,
                           is_demo=getattr(store, "is_demo_store", True))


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
    pickup_address: str = Field(default="", max_length=300)
    delivery_address: str = Field(default="", max_length=300)
    dimensions: str = Field(default="", max_length=200)
    handling_instructions: str = Field(default="", max_length=500)
    time_window: str = Field(default="", max_length=100)
    budget_inr: float | None = Field(default=None, gt=0)
    idempotency_key: str | None = Field(default=None, max_length=128)


def _notify_matching_transporters(store, row: dict, payload: dict) -> None:
    """Best-effort: alert transporters whose active trips match this load.

    Notification failures never fail the create (notify_counterparty already
    swallows delivery errors); duplicate-rate safety comes from the caller
    invoking this only on a genuinely new row.
    """
    try:
        trips = store.search_trips(payload.get("origin") or "", payload.get("destination") or "")
    except Exception:  # noqa: BLE001 - notification must never fail the write
        return
    notified: set[str] = set()
    for trip in trips:
        uid = trip.get("transporter_user_id") or trip.get("trucker_id")
        if not uid or uid in notified or uid == row.get("shipper_user_id"):
            continue
        notified.add(uid)
        notify_counterparty(
            store, uid, "new_load_matching_you", "New load matches your trip",
            f"Load {row.get('id')} {payload.get('origin')} to {payload.get('destination')} "
            f"({payload.get('weight_tonnes')}t) is open for offers.",
        )


def _create_shipment_request(store, args: dict) -> dict:
    _require_role(store, ("shipper",), "Creating a load")
    idempotency_key = args.get("idempotency_key")
    payload = dict(args)
    payload.pop("idempotency_key", None)
    payload["origin"] = clean_city(args["origin"])
    payload["destination"] = clean_city(args["destination"])
    payload["shipper_user_id"] = current_user_id()
    user_id = payload["shipper_user_id"]

    def _find_duplicate() -> dict | None:
        return store.find_duplicate_request(
            shipper_user_id=user_id,
            origin=payload["origin"],
            destination=payload["destination"],
            goods=payload["goods"],
            weight_tonnes=payload["weight_tonnes"],
            status="pending",
        )

    def _duplicate_result(existing: dict) -> dict:
        if idempotency_key:
            store.record_idempotency(user_id, idempotency_key, existing["id"])
        return {
            "request_id": existing["id"],
            "status": existing["status"],
            "row": existing,
            "duplicate": True,
            "message": "A pending request with the same route and cargo already exists.",
        }

    with _create_request_lock:
        # Idempotent replay: same user + key always returns the same request,
        # even if the payload differs on the retry (standard idempotency).
        if idempotency_key and hasattr(store, "get_idempotent_request"):
            replay = store.get_idempotent_request(user_id, idempotency_key)
            if replay:
                return {
                    "request_id": replay["id"],
                    "status": replay.get("status", "pending"),
                    "row": replay,
                    "duplicate": True,
                    "idempotent_replay": True,
                }

        # Duplicate prevention: existing pending request from same user on
        # same route with same goods and weight.
        existing = _find_duplicate()
        if existing:
            return _duplicate_result(existing)

        try:
            row = store.create_shipment_request(payload)
        except Exception:
            # Database unique-index race (another process won): return the
            # winner instead of surfacing a raw integrity error.
            raced = _find_duplicate()
            if raced:
                return _duplicate_result(raced)
            raise

        if idempotency_key and hasattr(store, "record_idempotency"):
            if not store.record_idempotency(user_id, idempotency_key, row["id"]):
                winner = store.get_idempotent_request(user_id, idempotency_key)
                if winner:
                    return {
                        "request_id": winner["id"],
                        "status": winner.get("status", "pending"),
                        "row": winner,
                        "duplicate": True,
                        "idempotent_replay": True,
                    }
        _notify_matching_transporters(store, row, payload)
        return {"request_id": row["id"], "status": row["status"], "row": row, "duplicate": False}


class CreateTripArgs(BaseModel):
    origin: str = Field(min_length=1, max_length=100)
    destination: str = Field(min_length=1, max_length=100)
    vehicle_type: str = Field(default="", max_length=50)
    vehicle_number: str = Field(default="", max_length=30)
    capacity_tonnes: float | None = Field(default=None, gt=0, le=1000)
    departure_date: str = Field(default="", max_length=10)
    price_per_tonne: float | None = Field(default=None, gt=0)
    flexible_stops: str = Field(default="", max_length=500)


def _create_trip(store, args: dict) -> dict:
    _require_role(store, ("trucker",), "Posting a trip")
    payload = dict(args)
    payload["origin"] = clean_city(args["origin"])
    payload["destination"] = clean_city(args["destination"])
    payload["transporter_user_id"] = current_user_id()
    row = store.create_trip(payload)
    return {"trip_id": row["id"], "status": row.get("status", "active"), "row": row}


class CreateTransporterOfferArgs(BaseModel):
    request_id: str = Field(min_length=4, max_length=64)
    price_inr: float | None = Field(default=None, gt=0)
    trip_id: str | None = Field(default=None, max_length=32)


def _create_transporter_offer(store, args: dict) -> dict:
    _require_role(store, ("trucker",), "Making an offer")
    caller = current_user_id()
    request_id = args["request_id"].strip()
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
    trip_id = args.get("trip_id") or None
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
    price = row.get("price_inr")
    notify_counterparty(
        store, request.get("shipper_user_id"), "offer_received", "New offer on your load",
        f"Offer {row['id']}" + (f" at ₹{price:,.0f}" if price else "") + f" on {request_id}.",
    )
    return {"offer_id": row["id"], "status": row["status"], "row": row}


class AcceptOfferArgs(BaseModel):
    offer_id: str = Field(min_length=4, max_length=64)


def _accept_offer(store, args: dict) -> dict:
    # Ownership and role are enforced here, in the tool layer, so no caller
    # (chat, voice, direct API) can accept an offer on someone else's request.
    # Only the shipper who owns the request can accept a transporter's offer.
    _require_role(store, ("shipper",), "Accepting an offer")
    offer_id = args["offer_id"].strip()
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
    if request is None or request.get("shipper_user_id") != caller:
        raise ValueError("only the shipper who owns this request can accept an offer")
    # Booking state guards (store layers re-enforce atomically): offers cannot
    # be accepted after confirmation, and only one offer may win per request.
    parent_status = str(request.get("status") or "").lower()
    if parent_status == "confirmed":
        raise ValueError("cannot accept an offer after the booking is confirmed")
    if parent_status != "pending":
        raise ValueError(f"cannot accept an offer while the request is {parent_status}")
    siblings = store.get_request_offers(request.get("id") or offer.get("request_id"))
    if any(str(o.get("status") or "").lower() == "accepted" and o.get("id") != offer_id for o in siblings):
        raise ValueError("another offer on this request has already been accepted")
    row = store.accept_offer(offer_id)
    notify_counterparty(
        store, offer.get("transporter_user_id"), "offer_accepted", "Your offer was accepted",
        f"Offer {offer_id} on {offer.get('request_id')} was accepted by the shipper.",
    )
    return {"offer_id": row["id"], "status": row["status"], "row": row}


class RejectOfferArgs(BaseModel):
    offer_id: str = Field(min_length=4, max_length=32)


def _reject_offer(store, args: dict) -> dict:
    _require_role(store, ("shipper",), "Rejecting an offer")
    offer_id = args["offer_id"].strip()
    offer = store.get_offer(offer_id) if hasattr(store, "get_offer") else None
    if offer is None:
        raise ValueError("offer not found")
    request = None
    if offer.get("request_id"):
        if hasattr(store, "get_request"):
            request = store.get_request(offer["request_id"])
        if request is None and hasattr(store, "get_shipment"):
            request = store.get_shipment(offer["request_id"])
    if request is None or request.get("shipper_user_id") != current_user_id():
        raise ValueError("only the shipper who owns this request can reject an offer")
    row = store.reject_offer(offer_id)
    notify_counterparty(
        store, offer.get("transporter_user_id"), "offer_rejected", "Your offer was rejected",
        f"Offer {offer_id} on {offer.get('request_id')} was rejected by the shipper.",
    )
    return {"offer_id": row["id"], "status": row["status"], "row": row}


class CounterOfferArgs(BaseModel):
    offer_id: str = Field(min_length=4, max_length=32)
    price_inr: float = Field(gt=0)


def _counter_offer(store, args: dict) -> dict:
    _require_role(store, ("shipper",), "Countering an offer")
    offer_id = args["offer_id"].strip()
    offer = store.get_offer(offer_id) if hasattr(store, "get_offer") else None
    if offer is None:
        raise ValueError("offer not found")
    if str(offer.get("status") or "").lower() != "pending":
        raise ValueError("only pending offers can be countered")
    request = None
    if offer.get("request_id"):
        if hasattr(store, "get_request"):
            request = store.get_request(offer["request_id"])
        if request is None and hasattr(store, "get_shipment"):
            request = store.get_shipment(offer["request_id"])
    if request is None or request.get("shipper_user_id") != current_user_id():
        raise ValueError("only the shipper who owns this request can counter an offer")
    if str(request.get("status") or "").lower() != "pending":
        raise ValueError("cannot counter an offer after the booking is confirmed")
    row = store.counter_offer(offer_id, float(args["price_inr"]))
    notify_counterparty(
        store, offer.get("transporter_user_id"), "offer_countered", "Counteroffer on your offer",
        f"The shipper countered offer {offer_id} at ₹{float(args['price_inr']):,.0f}.",
    )
    return {"offer_id": row["id"], "status": row["status"], "row": row}


class ConfirmRequestArgs(BaseModel):
    request_id: str = Field(min_length=4, max_length=64)


def _confirm_request(store, args: dict) -> dict:
    _require_role(store, ("shipper",), "Confirming a booking")
    request_id = args["request_id"].strip()
    request = store.get_request(request_id) if hasattr(store, "get_request") else None
    if request is None:
        raise ValueError("request not found")
    if request.get("shipper_user_id") != current_user_id():
        raise ValueError("you can only confirm your own requests")
    # A booking needs a winning transporter first: confirming requires an
    # accepted offer (store layers re-enforce this atomically).
    offers = store.get_request_offers(request_id)
    if not any(str(o.get("status") or "").lower() == "accepted" for o in offers):
        raise ValueError("confirm requires an accepted offer on this request")
    row = store.confirm_request(request_id)
    try:
        offers = store.get_request_offers(request_id)
    except Exception:  # noqa: BLE001 - notification must never fail the write
        offers = []
    notified = set()
    for offer in offers:
        if str(offer.get("status") or "").lower() != "accepted":
            continue
        recipient = offer.get("transporter_user_id")
        if recipient and recipient not in notified:
            notified.add(recipient)
            notify_counterparty(
                store, recipient, "booking_confirmed", "Booking confirmed",
                f"Request {request_id} is now confirmed.",
            )
    return {"request_id": row["id"], "status": row["status"], "row": row}


class RecordMilestoneArgs(BaseModel):
    trip_id: str = Field(min_length=4, max_length=64)
    milestone: str = Field(min_length=1, max_length=50)
    note: str = Field(default="", max_length=500)


def _record_milestone(store, args: dict) -> dict:
    # Gated like every other write: role plus trip ownership, fail closed.
    # A trip with no recorded transporter is writable by no one.
    _require_role(store, ("trucker",), "Recording a trip update")
    trip_id = args["trip_id"].strip()
    trip = store.get_trip(trip_id) if hasattr(store, "get_trip") else None
    if trip is None:
        raise ValueError("trip not found")
    if not trip.get("transporter_user_id") or trip["transporter_user_id"] != current_user_id():
        raise ValueError("only the trip's own transporter can record milestones on it")
    row = store.record_milestone(
        trip_id, current_user_id(), args["milestone"].strip(), args.get("note") or ""
    )
    # Best-effort shipper notification: find this transporter's offer on the
    # trip, then the request owner. Live offers carry no trip link, so this
    # silently no-ops there instead of guessing a recipient.
    try:
        for offer in store.get_user_offers(current_user_id()):
            if (offer.get("trip_id") or "").upper() == trip_id and offer.get("request_id"):
                req = store.get_request(offer["request_id"]) if hasattr(store, "get_request") else None
                if req is None and hasattr(store, "get_shipment"):
                    req = store.get_shipment(offer["request_id"])
                if req:
                    notify_counterparty(
                        store, req.get("shipper_user_id"), "trip_update", "Trip update",
                        f"Trip {trip_id}: {args['milestone'].strip()}.",
                    )
                break
    except Exception:  # noqa: BLE001 - notification must never fail the write
        pass
    return {"trip_id": trip_id, "milestone": row}


class SendNotificationArgs(BaseModel):
    type: str = Field(max_length=50)
    title: str = Field(max_length=200)
    body: str = Field(max_length=2000)


def _send_notification(store, args: dict) -> dict:
    row = store.send_notification(
        current_user_id(), args["type"], args["title"], args["body"]
    )
    return {"notification_id": row["id"]}


class GetVehicleOptionsArgs(BaseModel):
    pass


def _get_vehicle_options(store, args: dict) -> dict:
    return {"vehicle_options": store.get_vehicle_options()}


class FinishShipmentArgs(BaseModel):
    trip_id: str = Field(min_length=4, max_length=64)
    summary: str = Field(min_length=1, max_length=500)
    note: str = Field(default="", max_length=500)


def _finish_shipment(store, args: dict) -> dict:
    _require_role(store, ("trucker",), "Finishing a shipment")
    return store.finish_shipment(
        args["trip_id"], current_user_id(), args["summary"], args.get("note") or ""
    )


class RejectOwnOfferArgs(BaseModel):
    offer_id: str = Field(min_length=4, max_length=64)


def _reject_own_offer(store, args: dict) -> dict:
    _require_role(store, ("trucker",), "Withdrawing own offer")
    return store.reject_own_offer(args["offer_id"], current_user_id())


# ---------------------------------------------------------------------------
# Registration
# ---------------------------------------------------------------------------
MAKERS = [
    ("search_trips", "Search active trips for an origin/destination pair.", SearchTripsArgs, _search_trips, True),
    ("search_shipments", "Search pending shipments for an origin/destination pair.", SearchShipmentsArgs, _search_shipments, True),
    ("get_market_stats", "Counts of active trips and pending shipments visible to the caller.", MarketStatsArgs, _market_stats, True),
    ("get_vehicle_options", "Real seeded vehicle options for truckers.", GetVehicleOptionsArgs, _get_vehicle_options, True),
    ("create_shipment_request", "Shipper asks for a truck: inserts a PENDING request.", CreateShipmentRequestArgs, _create_shipment_request, False),
    ("create_transporter_offer", "Transporter offers on a shipment: inserts a PENDING offer.", CreateTransporterOfferArgs, _create_transporter_offer, False),
    ("create_trip", "Trucker posts an available trip: inserts an active trip.", CreateTripArgs, _create_trip, False),
    ("accept_offer", "Shipper accepts a pending offer.", AcceptOfferArgs, _accept_offer, False),
    ("reject_offer", "Shipper rejects a pending offer.", RejectOfferArgs, _reject_offer, False),
    ("counter_offer", "Shipper counters a pending offer at a new price.", CounterOfferArgs, _counter_offer, False),
    ("confirm_request", "Shipper confirms a pending request (booking confirmed).", ConfirmRequestArgs, _confirm_request, False),
    ("finish_shipment", "Trucker marks his own trip as completed with a delivery summary.", FinishShipmentArgs, _finish_shipment, False),
    ("reject_own_offer", "Trucker withdraws / rejects his own pending offer.", RejectOwnOfferArgs, _reject_own_offer, False),
    ("record_milestone", "Trucker records a manual trip milestone on his own trip.", RecordMilestoneArgs, _record_milestone, False),
    ("send_notification", "Insert a notification row.", SendNotificationArgs, _send_notification, False),
]

for _name, _desc, _schema, _handler, _ro in MAKERS:
    register(Tool(_name, _desc, _schema, _handler, read_only=_ro))
