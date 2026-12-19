"""Live Supabase store — talks to the real LoadSaathi Supabase tables with
the caller's JWT (apikey + Authorization: Bearer) so existing RLS stays
the authorization boundary. Activated when SUPABASE_URL + SUPABASE_ANON_KEY
are set.

Schema reality (production LoadSaathi baseline, 20250601):
- DISHA "trips" (trucker availability)      -> public.trips
    trucker_id (not transporter_user_id), available_capacity_tonnes,
    vehicle_number NOT NULL, price_per_tonne NOT NULL.
- DISHA "requests" (shipper loads)          -> public.shipments
    shipper_id, goods_description, departure_date (not pickup_date),
    pickup_address/delivery_address NOT NULL, budget_per_tonne (not a
    total budget_inr). DISHA "confirm" maps to shipments.status='matched'
    (prod has no 'confirmed' status); mapped back to 'confirmed' for
    DISHA consumers.
- DISHA "offers"                            -> public.shipment_requests
    shipment_id (not request_id), trucker_id, shipper_id,
    proposed_price_per_tonne (not a total price_inr); no trip_id column.
- notifications: message text column (not title/body/read).

Every public method returns DISHA-shaped rows (aliases added), so nodes,
tools, and the frontend see one contract regardless of backend store.
`milestones` / `support_tickets` tables do not exist in the production
project yet (see supabase/schema.sql); those methods will error live
until the tables are created there.
"""
from __future__ import annotations

import datetime as _dt

import httpx

from ..config import settings
from .interface import MarketplaceStore, _norm_city, utcnow


def _num(v) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _tomorrow() -> str:
    return (_dt.date.today() + _dt.timedelta(days=1)).isoformat()


def _map_trip(row: dict) -> dict:
    out = dict(row)
    out["transporter_user_id"] = row.get("trucker_id")
    out["capacity_tonnes"] = row.get("available_capacity_tonnes")
    return out


def _map_shipment(row: dict) -> dict:
    out = dict(row)
    out["shipper_user_id"] = row.get("shipper_id")
    out["goods"] = row.get("goods_description")
    out["pickup_date"] = row.get("departure_date")
    weight = _num(row.get("weight_tonnes"))
    per_tonne = _num(row.get("budget_per_tonne"))
    out["budget_inr"] = (
        per_tonne * weight if per_tonne is not None and weight is not None else per_tonne
    )
    if str(row.get("status") or "").lower() == "matched":
        out["status"] = "confirmed"
    return out


def _map_offer(row: dict, weight: float | None = None) -> dict:
    out = dict(row)
    out["request_id"] = row.get("shipment_id")
    out["transporter_user_id"] = row.get("trucker_id")
    proposed = _num(row.get("proposed_price_per_tonne"))
    out["price_inr"] = proposed * weight if proposed is not None and weight is not None else proposed
    out["trip_id"] = row.get("trip_id")
    return out


class SupabaseStore(MarketplaceStore):
    """Read/write against the real LoadSaathi Supabase tables with the
    caller's JWT. `user_token` is supplied per request (never stored).
    """

    def __init__(self, url: str, anon_key: str, user_token: str):
        self.url = url.rstrip("/")
        self.anon_key = anon_key
        self.token = user_token
        self._client = httpx.Client(
            base_url=self.url,
            headers={
                "apikey": self.anon_key,
                "Authorization": f"Bearer {self.token}",
                "Content-Type": "application/json",
            },
            timeout=settings.provider_timeout_s,
        )

    def _rest(self, table: str, params: dict | None = None) -> list[dict]:
        resp = self._client.get(f"/rest/v1/{table}", params=params)
        resp.raise_for_status()
        return resp.json()

    def _insert(self, table: str, row: dict) -> dict:
        resp = self._client.post(f"/rest/v1/{table}", json=row, params={"return": "representation", "prefer": "return=representation"})
        resp.raise_for_status()
        return resp.json()[0]

    def _update(self, table: str, row_id: str, updates: dict) -> dict:
        resp = self._client.patch(
            f"/rest/v1/{table}", json=updates, params={"id": f"eq.{row_id}", "return": "representation", "prefer": "return=representation"}
        )
        resp.raise_for_status()
        return resp.json()[0]

    def _search_optional(self, table: str, status: str, order: str, origin: str, destination: str, limit: int | None) -> list[dict]:
        """Route search with OPTIONAL origin/destination (empty = any)."""
        limit = limit or settings.search_limit
        params: dict[str, str] = {"status": f"eq.{status}", "order": order, "limit": str(limit)}
        if _norm_city(origin):
            params["origin_city"] = f"eq.{_norm_city(origin)}"
        if _norm_city(destination):
            params["destination_city"] = f"eq.{_norm_city(destination)}"
        return self._rest(table, params)

    def _raw_shipment(self, shipment_id: str) -> dict | None:
        rows = self._rest("shipments", {"id": f"eq.{shipment_id}"})
        return rows[0] if rows else None

    def _shipment_weight(self, shipment_id: str | None, cache: dict) -> float | None:
        if not shipment_id:
            return None
        if shipment_id not in cache:
            raw = self._raw_shipment(shipment_id)
            cache[shipment_id] = _num(raw.get("weight_tonnes")) if raw else None
        return cache[shipment_id]

    # -- searches ---------------------------------------------------------
    def search_trips(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        rows = self._search_optional("trips", "active", "departure_date", origin, destination, limit)
        return [_map_trip(r) for r in rows]

    def search_shipments(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        rows = self._search_optional("shipments", "pending", "departure_date", origin, destination, limit)
        return [_map_shipment(r) for r in rows]

    def search_pending_requests(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        # DISHA "load requests" are production shipments.
        return self.search_shipments(origin, destination, limit)

    def find_duplicate_request(
        self,
        shipper_user_id: str,
        origin: str,
        destination: str,
        goods: str,
        weight_tonnes: float,
        status: str = "pending",
    ) -> dict | None:
        rows = self._rest("shipments", {
            "shipper_id": f"eq.{shipper_user_id}",
            "origin_city": f"eq.{_norm_city(origin)}",
            "destination_city": f"eq.{_norm_city(destination)}",
            "weight_tonnes": f"eq.{weight_tonnes}",
            "status": f"eq.{status}",
            "order": "created_at.desc",
            "limit": "1",
        })
        if not rows:
            return None
        mapped = _map_shipment(rows[0])
        # Case-insensitive goods comparison in Python (PostgREST ilike with
        # unescaped user text is a filter-injection risk).
        if _norm_city(goods) and _norm_city(str(mapped.get("goods") or "")) != _norm_city(goods):
            return None
        return mapped

    def get_market_stats(self) -> dict:
        return {
            "active_trips": len(self._rest("trips", {"status": "eq.active", "select": "id", "limit": "1000"})),
            "pending_shipments": len(self._rest("shipments", {"status": "eq.pending", "select": "id", "limit": "1000"})),
            "pending_requests": len(self._rest("shipment_requests", {"status": "eq.pending", "select": "id", "limit": "1000"})),
            "is_demo": False,
            "source": "loadsaathi_supabase",
        }

    def get_user_requests(self, user_id: str) -> list[dict]:
        rows = self._rest("shipments", {"shipper_id": f"eq.{user_id}", "order": "created_at.desc"})
        return [_map_shipment(r) for r in rows]

    def get_user_offers(self, user_id: str) -> list[dict]:
        rows = self._rest("shipment_requests", {"trucker_id": f"eq.{user_id}", "order": "created_at.desc"})
        cache: dict = {}
        return [_map_offer(r, self._shipment_weight(r.get("shipment_id"), cache)) for r in rows]

    def get_pending_shipments(self) -> list[dict]:
        rows = self._rest("shipments", {"status": "eq.pending", "order": "departure_date"})
        return [_map_shipment(r) for r in rows]

    def get_shipment(self, shipment_id: str) -> dict | None:
        raw = self._raw_shipment(shipment_id)
        return _map_shipment(raw) if raw else None

    def get_trip(self, trip_id: str) -> dict | None:
        rows = self._rest("trips", {"id": f"eq.{trip_id}"})
        return _map_trip(rows[0]) if rows else None

    def get_request(self, request_id: str) -> dict | None:
        # DISHA load requests live in production `shipments`.
        return self.get_shipment(request_id)

    def get_offer(self, offer_id: str) -> dict | None:
        rows = self._rest("shipment_requests", {"id": f"eq.{offer_id}"})
        if not rows:
            return None
        return _map_offer(rows[0], self._shipment_weight(rows[0].get("shipment_id"), {}))

    def get_request_offers(self, request_id: str) -> list[dict]:
        rows = self._rest("shipment_requests", {"shipment_id": f"eq.{request_id}", "order": "created_at.desc"})
        weight = self._shipment_weight(request_id, {})
        return [_map_offer(r, weight) for r in rows]

    # -- writes -----------------------------------------------------------
    def create_shipment_request(self, payload: dict) -> dict:
        weight = _num(payload.get("weight_tonnes"))
        budget_total = _num(payload.get("budget_inr"))
        budget_per_tonne = (
            budget_total / weight
            if budget_total is not None and weight not in (None, 0)
            else budget_total
        )
        origin = _norm_city(payload.get("origin"))
        destination = _norm_city(payload.get("destination"))
        row = self._insert("shipments", {
            "shipper_id": payload["shipper_user_id"],
            "origin_city": origin,
            "destination_city": destination,
            "departure_date": str(payload.get("pickup_date") or "") or _tomorrow(),
            "goods_description": str(payload.get("goods") or "Goods"),
            "weight_tonnes": weight,
            "pickup_address": str(payload.get("pickup_address") or origin or "Pickup location"),
            "delivery_address": str(payload.get("delivery_address") or destination or "Delivery location"),
            "budget_per_tonne": budget_per_tonne,
            "status": "pending",
            "created_at": utcnow(),
        })
        return _map_shipment(row)

    def create_trip(self, payload: dict) -> dict:
        capacity = payload.get("capacity_tonnes") or payload.get("weight_tonnes")
        price = payload.get("price_per_tonne")
        if price is None and payload.get("budget_inr") is not None and capacity:
            # DISHA trip payloads carry the budget as a total when no
            # per-tonne rate was quoted.
            try:
                price = float(payload["budget_inr"]) / float(capacity)
            except (TypeError, ValueError, ZeroDivisionError):
                price = None
        row = self._insert("trips", {
            "trucker_id": payload["transporter_user_id"],
            "origin_city": _norm_city(payload.get("origin")),
            "destination_city": _norm_city(payload.get("destination")),
            "departure_date": str(payload.get("departure_date") or payload.get("pickup_date") or "") or _tomorrow(),
            "available_capacity_tonnes": capacity,
            "price_per_tonne": price,
            "vehicle_type": str(payload.get("vehicle_type") or "open_body"),
            # DISHA chat does not collect a registration number; the
            # production column is NOT NULL, so record an explicit unknown
            # instead of failing the insert.
            "vehicle_number": str(payload.get("vehicle_number") or "UNKNOWN"),
            "status": "active",
            "created_at": utcnow(),
        })
        return _map_trip(row)

    def create_transporter_offer(self, payload: dict) -> dict:
        shipment = self._raw_shipment(payload["request_id"])
        if shipment is None:
            raise KeyError("request not found")
        weight = _num(shipment.get("weight_tonnes"))
        price_total = _num(payload.get("price_inr"))
        proposed = (
            price_total / weight
            if price_total is not None and weight not in (None, 0)
            else price_total
        )
        row = self._insert("shipment_requests", {
            "shipment_id": payload["request_id"],
            "trucker_id": payload["transporter_user_id"],
            "shipper_id": shipment.get("shipper_id"),
            "proposed_price_per_tonne": proposed,
            "message": str(payload.get("message") or ""),
            "status": "pending",
            "created_at": utcnow(),
        })
        return _map_offer(row, weight)

    def send_notification(self, user_id: str, type_: str, title: str, body: str) -> dict:
        message = f"{title}: {body}" if title and body else (title or body)
        return self._insert("notifications", {
            "user_id": user_id, "type": type_, "message": message,
            "is_read": False, "created_at": utcnow(),
        })

    def accept_offer(self, offer_id: str) -> dict:
        rows = self._rest("shipment_requests", {"id": f"eq.{offer_id}"})
        if not rows:
            raise KeyError("offer not found")
        if str(rows[0].get("status") or "").lower() != "pending":
            raise ValueError("only pending offers can be accepted")
        updated = self._update("shipment_requests", offer_id, {"status": "accepted", "updated_at": utcnow()})
        return _map_offer(updated, self._shipment_weight(updated.get("shipment_id"), {}))

    def confirm_request(self, request_id: str) -> dict:
        raw = self._raw_shipment(request_id)
        if raw is None:
            raise KeyError("request not found")
        if str(raw.get("status") or "").lower() != "pending":
            raise ValueError("only pending requests can be confirmed")
        # Production shipments have no 'confirmed' status; 'matched' is the
        # booked state. _map_shipment presents it back as 'confirmed'.
        updated = self._update("shipments", request_id, {"status": "matched"})
        return _map_shipment(updated)

    def record_milestone(self, trip_id: str, user_id: str, milestone: str, note: str = "") -> dict:
        return self._insert("milestones", {
            "trip_id": trip_id,
            "user_id": user_id,
            "milestone": milestone,
            "note": note,
            "created_at": utcnow(),
        })

    def get_milestones(self, trip_id: str) -> list[dict]:
        return self._rest("milestones", {"trip_id": f"eq.{trip_id}", "order": "created_at"})

    def get_request_status(self, request_id: str) -> dict | None:
        mapped = self.get_shipment(request_id)
        if mapped is None:
            return None
        return {
            "id": mapped["id"],
            # Internal only: the HTTP layer strips this from responses.
            "shipper_user_id": mapped.get("shipper_user_id"),
            "status": mapped["status"],
            "origin_city": mapped["origin_city"],
            "destination_city": mapped["destination_city"],
            "goods": mapped.get("goods"),
            "weight_tonnes": mapped["weight_tonnes"],
            "pickup_date": mapped.get("pickup_date"),
            "budget_inr": mapped.get("budget_inr"),
            "created_at": mapped.get("created_at"),
            "confirmed_at": mapped.get("updated_at") if mapped.get("status") == "confirmed" else None,
        }

    def create_support_ticket(
        self,
        user_id: str,
        subject: str,
        description: str,
        priority: str = "medium",
    ) -> dict:
        return self._insert("support_tickets", {
            "user_id": user_id,
            "subject": subject,
            "description": description,
            "status": "open",
            "priority": priority,
            "created_at": utcnow(),
            "updated_at": utcnow(),
        })

    def get_user_support_tickets(self, user_id: str) -> list[dict]:
        return self._rest("support_tickets", {"user_id": f"eq.{user_id}", "order": "created_at.desc"})

    def get_user_notifications(self, user_id: str) -> list[dict]:
        rows = self._rest("notifications", {"user_id": f"eq.{user_id}", "order": "created_at.desc", "limit": "50"})
        out = []
        for row in rows:
            mapped = dict(row)
            message = str(row.get("message") or "")
            mapped["title"] = message.split(":", 1)[0] if ":" in message else ""
            mapped["body"] = message
            mapped["read"] = 1 if row.get("is_read") else 0
            out.append(mapped)
        return out
