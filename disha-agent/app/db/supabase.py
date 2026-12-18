"""Optional Supabase store — talks to the real LoadSaathi Supabase tables
with the caller's JWT (apikey + Authorization: Bearer) so existing RLS stays
the authorization boundary. Activated when SUPABASE_URL + SUPABASE_ANON_KEY
are set.
"""
from __future__ import annotations

import httpx

from ..config import settings
from .interface import MarketplaceStore, _norm_city, utcnow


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

    def search_trips(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        return self._search_optional("trips", "active", "departure_date", origin, destination, limit)

    def search_shipments(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        return self._search_optional("shipments", "pending", "pickup_date", origin, destination, limit)

    def search_pending_requests(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        return self._search_optional("requests", "pending", "created_at.desc", origin, destination, limit)

    def find_duplicate_request(
        self,
        shipper_user_id: str,
        origin: str,
        destination: str,
        goods: str,
        weight_tonnes: float,
        status: str = "pending",
    ) -> dict | None:
        rows = self._rest("requests", {
            "shipper_user_id": f"eq.{shipper_user_id}",
            "origin_city": f"eq.{_norm_city(origin)}",
            "destination_city": f"eq.{_norm_city(destination)}",
            "goods": f"eq.{_norm_city(goods)}",
            "weight_tonnes": f"eq.{weight_tonnes}",
            "status": f"eq.{status}",
            "order": "created_at.desc",
            "limit": "1",
        })
        return rows[0] if rows else None

    def get_market_stats(self) -> dict:
        return {
            "active_trips": len(self._rest("trips", {"status": "eq.active", "select": "id", "limit": "1000"})),
            "pending_shipments": len(self._rest("shipments", {"status": "eq.pending", "select": "id", "limit": "1000"})),
            "pending_requests": len(self._rest("requests", {"status": "eq.pending", "select": "id", "limit": "1000"})),
            "is_demo": False,
            "source": "loadsaathi_supabase",
        }

    def get_user_requests(self, user_id: str) -> list[dict]:
        return self._rest("requests", {"shipper_user_id": f"eq.{user_id}", "order": "created_at.desc"})

    def get_user_offers(self, user_id: str) -> list[dict]:
        return self._rest("shipment_requests", {"transporter_user_id": f"eq.{user_id}", "order": "created_at.desc"})

    def get_pending_shipments(self) -> list[dict]:
        return self._rest("shipments", {"status": "eq.pending", "order": "pickup_date"})

    def get_shipment(self, shipment_id: str) -> dict | None:
        rows = self._rest("shipments", {"id": f"eq.{shipment_id}"})
        return rows[0] if rows else None

    def get_trip(self, trip_id: str) -> dict | None:
        rows = self._rest("trips", {"id": f"eq.{trip_id}"})
        return rows[0] if rows else None

    def get_request(self, request_id: str) -> dict | None:
        rows = self._rest("requests", {"id": f"eq.{request_id}"})
        return rows[0] if rows else None

    def get_offer(self, offer_id: str) -> dict | None:
        rows = self._rest("shipment_requests", {"id": f"eq.{offer_id}"})
        return rows[0] if rows else None

    def get_request_offers(self, request_id: str) -> list[dict]:
        return self._rest("shipment_requests", {"request_id": f"eq.{request_id}", "order": "created_at.desc"})

    def create_shipment_request(self, payload: dict) -> dict:
        return self._insert("requests", {
            "shipper_user_id": payload["shipper_user_id"],
            "origin_city": _norm_city(payload.get("origin")),
            "destination_city": _norm_city(payload.get("destination")),
            "goods": str(payload.get("goods") or ""),
            "weight_tonnes": payload.get("weight_tonnes"),
            "vehicle_type": str(payload.get("vehicle_type") or ""),
            "pickup_date": str(payload.get("pickup_date") or ""),
            "budget_inr": payload.get("budget_inr"),
            "status": "pending",
            "created_at": utcnow(),
        })

    def create_trip(self, payload: dict) -> dict:
        return self._insert("trips", {
            "transporter_user_id": payload["transporter_user_id"],
            "origin_city": _norm_city(payload.get("origin")),
            "destination_city": _norm_city(payload.get("destination")),
            "departure_date": str(payload.get("departure_date") or "") or None,
            "capacity_tonnes": payload.get("capacity_tonnes") or payload.get("weight_tonnes"),
            "price_per_tonne": payload.get("price_per_tonne") or payload.get("budget_inr"),
            "vehicle_type": str(payload.get("vehicle_type") or ""),
            "status": "active",
        })

    def create_transporter_offer(self, payload: dict) -> dict:
        return self._insert("shipment_requests", {
            "request_id": payload["request_id"],
            "transporter_user_id": payload["transporter_user_id"],
            "trip_id": payload.get("trip_id"),
            "price_inr": payload.get("price_inr"),
            "status": "pending",
            "created_at": utcnow(),
        })

    def send_notification(self, user_id: str, type_: str, title: str, body: str) -> dict:
        return self._insert("notifications", {
            "user_id": user_id, "type": type_, "title": title,
            "body": body, "read": False, "created_at": utcnow(),
        })

    def accept_offer(self, offer_id: str) -> dict:
        offer = self.get_offer(offer_id)
        if offer is None:
            raise KeyError("offer not found")
        if str(offer.get("status") or "").lower() != "pending":
            raise ValueError("only pending offers can be accepted")
        return self._update("shipment_requests", offer_id, {"status": "accepted", "decided_at": utcnow()})

    def confirm_request(self, request_id: str) -> dict:
        request = self.get_request(request_id)
        if request is None:
            raise KeyError("request not found")
        if str(request.get("status") or "").lower() != "pending":
            raise ValueError("only pending requests can be confirmed")
        return self._update("requests", request_id, {"status": "confirmed", "confirmed_at": utcnow()})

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
        rows = self._rest("requests", {"id": f"eq.{request_id}"})
        if not rows:
            return None
        row = rows[0]
        return {
            "id": row["id"],
            "shipper_user_id": row.get("shipper_user_id"),
            "status": row["status"],
            "origin_city": row["origin_city"],
            "destination_city": row["destination_city"],
            "goods": row["goods"],
            "weight_tonnes": row["weight_tonnes"],
            "pickup_date": row["pickup_date"],
            "budget_inr": row["budget_inr"],
            "created_at": row["created_at"],
            "confirmed_at": row["confirmed_at"],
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
        return self._rest("notifications", {"user_id": f"eq.{user_id}", "order": "created_at.desc", "limit": "50"})
