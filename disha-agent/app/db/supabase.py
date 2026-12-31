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
- notifications: user_id, message, is_read (default false), type, title;
  DISHA concatenates title + body into message.

Every public method returns DISHA-shaped rows (aliases added), so nodes,
tools, and the frontend see one contract regardless of backend store.
`milestones` / `support_tickets` tables do not exist in the production
project yet (see supabase/schema.sql); those methods will error live
until the tables are created there.

Verified LoadSaathi RPC signatures (LOAD-SAATHI-APP- migrations; DISHA
currently calls only `create_notification` — the rest are recorded here
so offer/lifecycle wiring can move to RPCs in staging without guessing):
  create_notification(p_user_id text, p_message text,
    p_type text DEFAULT 'info', p_title text DEFAULT NULL,
    p_action_url text DEFAULT NULL, p_related_trip_id uuid DEFAULT NULL,
    p_related_shipment_request_id uuid DEFAULT NULL) RETURNS void
    -- 20261103120000_security_remediation_audit_run1.sql:142
  decide_shipment_offer(p_shipment_request_id uuid, p_decision text)
    RETURNS jsonb  -- 20261219000003_unify_offer_lifecycle.sql:206
  insert_shipment_request(p_shipment_id uuid, p_trucker_id text,
    p_shipper_id text, p_price numeric, p_message text,
    p_trip_id uuid DEFAULT NULL, p_vehicle_type text DEFAULT NULL)
    RETURNS jsonb  -- 20261219000003:121
  update_shipment_lifecycle(p_shipment_id uuid, p_stage text)
    RETURNS jsonb  -- 20261219000003:319
  start_trip(p_trip_id uuid) RETURNS jsonb
    -- 20261219000002_capacity_and_guards.sql:626
  mark_trip_delivered(p_trip_id uuid, p_proof_id uuid) RETURNS jsonb
    -- 20261206_epod_security_fixes.sql:20 (proof_id mandatory)
  complete_trip(p_trip_id uuid) RETURNS jsonb
    -- 20261206_epod_security_fixes.sql:92
  create_delivery_proof(p_trip_id uuid, p_shipment_id uuid,
    p_photo_url text, p_geo jsonb, p_note text,
    p_paperwork_handed_over boolean) RETURNS jsonb
    -- 20261206_epod_security_fixes.sql:154
  shipper_accept_epod(p_proof_id uuid, p_otp text) RETURNS jsonb
    -- 20261201_delivery_proofs_and_epod.sql:530
  shipper_dispute_epod(p_proof_id uuid, p_reason text) RETURNS jsonb
    -- 20261201_delivery_proofs_and_epod.sql:630
"""
from __future__ import annotations

import httpx

from ..config import settings
from .interface import MarketplaceStore, _norm_city, utcnow


def _num(v) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _required_text(payload: dict, key: str, label: str) -> str:
    value = str(payload.get(key) or "").strip()
    if not value:
        raise ValueError(f"{label} is required before writing to Supabase")
    return value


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

    is_demo_store = False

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
        resp = self._client.post(
            f"/rest/v1/{table}",
            json=row,
            headers={"Prefer": "return=representation"},
        )
        resp.raise_for_status()
        return resp.json()[0]

    def _update(self, table: str, row_id: str, updates: dict) -> dict:
        resp = self._client.patch(
            f"/rest/v1/{table}",
            json=updates,
            params={"id": f"eq.{row_id}"},
            headers={"Prefer": "return=representation"},
        )
        resp.raise_for_status()
        return resp.json()[0]

    def _patch_pending(self, table: str, row_id: str, updates: dict) -> dict | None:
        """PATCH only when the row is still pending; None when it lost a race."""
        resp = self._client.patch(
            f"/rest/v1/{table}",
            json=updates,
            params={"id": f"eq.{row_id}", "status": "eq.pending"},
            headers={"Prefer": "return=representation"},
        )
        resp.raise_for_status()
        rows = resp.json()
        return rows[0] if rows else None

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
        out = []
        for r in rows:
            mapped = _map_offer(r, self._shipment_weight(r.get("shipment_id"), cache))
            # Attach route fields from the parent shipment so portal offer
            # cards render the actual corridor (SQLite joins requests here).
            raw = self._raw_shipment(r.get("shipment_id")) if r.get("shipment_id") else None
            if raw:
                mapped["origin_city"] = raw.get("origin_city")
                mapped["destination_city"] = raw.get("destination_city")
                mapped["goods"] = raw.get("goods_description")
                mapped["weight_tonnes"] = raw.get("weight_tonnes")
                mapped["pickup_date"] = raw.get("departure_date")
                mapped["request_status"] = _map_shipment(raw).get("status")
            out.append(mapped)
        return out

    def get_user_shipments(self, user_id: str) -> list[dict]:
        rows = self._rest("shipments", {"shipper_id": f"eq.{user_id}", "order": "departure_date"})
        return [_map_shipment(r) for r in rows]

    def get_idempotent_request(self, user_id: str, idempotency_key: str) -> dict | None:
        # Table is created by the additive migration in supabase/schema.sql;
        # until it exists live, degrade gracefully to semantic dedupe only.
        try:
            rows = self._rest("disha_idempotency_keys", {
                "user_id": f"eq.{user_id}", "idempotency_key": f"eq.{idempotency_key}", "limit": "1",
            })
        except Exception:
            return None
        if not rows:
            return None
        request_id = rows[0].get("request_id")
        return self.get_shipment(request_id) or {"id": request_id, "status": "pending"}

    def record_idempotency(self, user_id: str, idempotency_key: str, request_id: str) -> bool:
        try:
            self._insert("disha_idempotency_keys", {
                "user_id": user_id, "idempotency_key": idempotency_key,
                "request_id": request_id, "created_at": utcnow(),
            })
            return True
        except Exception:
            return False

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
        if weight is None or weight <= 0:
            raise ValueError("weight_tonnes is required before writing to Supabase")
        budget_total = _num(payload.get("budget_inr"))
        budget_per_tonne = (
            budget_total / weight
            if budget_total is not None
            else None
        )
        origin = _norm_city(payload.get("origin"))
        destination = _norm_city(payload.get("destination"))
        if not origin or not destination:
            raise ValueError("origin and destination are required before writing to Supabase")
        pickup_date = _required_text(payload, "pickup_date", "pickup_date")
        goods = _required_text(payload, "goods", "goods")
        # Address columns are NOT NULL in production. Use the user's city as
        # a city-level address only when no street address was supplied; do
        # not invent a street, landmark, date, or cargo value.
        pickup_address = str(payload.get("pickup_address") or "").strip() or origin
        delivery_address = str(payload.get("delivery_address") or "").strip() or destination
        row = self._insert("shipments", {
            "shipper_id": payload["shipper_user_id"],
            "origin_city": origin,
            "destination_city": destination,
            "departure_date": pickup_date,
            "goods_description": goods,
            "weight_tonnes": weight,
            "pickup_address": pickup_address,
            "delivery_address": delivery_address,
            "budget_per_tonne": budget_per_tonne,
            "status": "pending",
            "created_at": utcnow(),
        })
        return _map_shipment(row)

    def create_trip(self, payload: dict) -> dict:
        capacity = _num(payload.get("capacity_tonnes") or payload.get("weight_tonnes"))
        if capacity is None or capacity <= 0:
            raise ValueError("capacity_tonnes is required before writing to Supabase")
        price = _num(payload.get("price_per_tonne"))
        if price is None and payload.get("budget_inr") is not None:
            # DISHA trip payloads carry the budget as a total when no
            # per-tonne rate was quoted.
            try:
                price = float(payload["budget_inr"]) / capacity
            except (TypeError, ValueError, ZeroDivisionError):
                price = None
        if price is None or price <= 0:
            raise ValueError("price_per_tonne is required before writing to Supabase")
        origin = _norm_city(payload.get("origin"))
        destination = _norm_city(payload.get("destination"))
        if not origin or not destination:
            raise ValueError("origin and destination are required before writing to Supabase")
        departure_date = _required_text(payload, "departure_date", "departure_date")
        vehicle_type = _required_text(payload, "vehicle_type", "vehicle_type")
        vehicle_number = _required_text(payload, "vehicle_number", "vehicle_number")
        row = self._insert("trips", {
            "trucker_id": payload["transporter_user_id"],
            "origin_city": origin,
            "destination_city": destination,
            "departure_date": departure_date,
            "available_capacity_tonnes": capacity,
            "price_per_tonne": price,
            "vehicle_type": vehicle_type,
            "vehicle_number": vehicle_number,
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
        # LoadSaathi notifications are written via the SECURITY DEFINER
        # `create_notification` RPC (the app's own write path), not a direct
        # table insert: a cross-user direct INSERT is denied by own-row RLS
        # under the caller's JWT.
        # Verified signature (LOAD-SAATHI-APP- migrations
        # 20261019120001_fix_clerk_auth_rpcs.sql:213 /
        # 20261103120000_security_remediation_audit_run1.sql:142):
        #   create_notification(p_user_id text, p_message text,
        #     p_type text DEFAULT 'info', p_title text DEFAULT NULL,
        #     p_action_url text DEFAULT NULL, p_related_trip_id uuid DEFAULT NULL,
        #     p_related_shipment_request_id uuid DEFAULT NULL) RETURNS void
        message = f"{title}: {body}" if title and body else (title or body)
        resp = self._client.post(
            "/rest/v1/rpc/create_notification",
            json={
                "p_user_id": user_id,
                "p_message": message,
                "p_type": type_,
                "p_title": title or None,
            },
        )
        resp.raise_for_status()
        try:
            data = resp.json()
        except Exception:
            data = {}
        if isinstance(data, list):
            return data[0] if data else {}
        return data if isinstance(data, dict) else {"id": None, "user_id": user_id}

    def get_delivery_proofs(
        self, request_id: str | None = None, trip_id: str | None = None
    ) -> list[dict]:
        """Delivery-proof rows for ePOD (Supabase only).

        Verified against LOAD-SAATHI-APP- 20261201_delivery_proofs_and_epod.sql:
        `delivery_proofs(id, trip_id, shipment_id, photo_url, geo, note,
        paperwork_handed_over, status, otp_hash, otp_salt, otp_attempts,
        otp_locked_until, accepted_at, disputed_at, decided_by, created_at,
        updated_at)` with status CHECK in
        ('submitted','accepted','disputed','auto_accepted','rejected').
        Tries `shipment_id` first, then `trip_id`; degrades to [] (never
        raises) so ePOD can still fall back to milestone evidence.
        """
        attempts: list[dict[str, str]] = []
        if request_id:
            attempts.append({"shipment_id": f"eq.{request_id}", "order": "created_at"})
        if trip_id:
            attempts.append({"trip_id": f"eq.{trip_id}", "order": "created_at"})
        for params in attempts:
            try:
                return self._rest("delivery_proofs", params)
            except Exception:
                continue
        return []

    def accept_offer(self, offer_id: str) -> dict:
        rows = self._rest("shipment_requests", {"id": f"eq.{offer_id}"})
        if not rows:
            raise KeyError("offer not found")
        if str(rows[0].get("status") or "").lower() != "pending":
            raise ValueError("only pending offers can be accepted")
        shipment_id = rows[0].get("shipment_id")
        parent = self._raw_shipment(shipment_id) if shipment_id else None
        if parent and str(parent.get("status") or "").lower() in ("matched", "confirmed"):
            raise ValueError("cannot accept an offer after the booking is confirmed")
        if shipment_id:
            accepted = self._rest("shipment_requests", {
                "shipment_id": f"eq.{shipment_id}", "status": "eq.accepted",
                "id": f"neq.{offer_id}", "limit": "1",
            })
            if accepted:
                raise ValueError("another offer on this request has already been accepted")
        # Filtered PATCH: only a still-pending row can transition, so a
        # concurrent accept of the same offer loses cleanly with no rows back.
        # Invariant layers: tool checks (role/owner/parent status) -> this
        # filtered PATCH -> database partial unique index (one accepted per
        # shipment, additive migration, staging only). Without that index,
        # two concurrent accepts of DIFFERENT offers can both pass the
        # precheck above; closing that race needs the index or an atomic RPC
        # that locks the parent shipment row. SQLite tests do not prove
        # Supabase concurrency safety.
        resp = self._client.patch(
            "/rest/v1/shipment_requests",
            json={"status": "accepted", "updated_at": utcnow()},
            params={"id": f"eq.{offer_id}", "status": "eq.pending"},
            headers={"Prefer": "return=representation"},
        )
        resp.raise_for_status()
        updated_rows = resp.json()
        if not updated_rows:
            raise ValueError("only pending offers can be accepted")
        updated = updated_rows[0]
        return _map_offer(updated, self._shipment_weight(updated.get("shipment_id"), {}))

    def reject_offer(self, offer_id: str) -> dict:
        rows = self._rest("shipment_requests", {"id": f"eq.{offer_id}"})
        if not rows:
            raise KeyError("offer not found")
        if str(rows[0].get("status") or "").lower() != "pending":
            raise ValueError("only pending offers can be rejected")
        updated = self._patch_pending("shipment_requests", offer_id, {"status": "declined", "updated_at": utcnow()})
        if updated is None:
            raise ValueError("only pending offers can be rejected")
        return _map_offer(updated, self._shipment_weight(updated.get("shipment_id"), {}))

    def counter_offer(self, offer_id: str, price_inr: float) -> dict:
        rows = self._rest("shipment_requests", {"id": f"eq.{offer_id}"})
        if not rows:
            raise KeyError("offer not found")
        if str(rows[0].get("status") or "").lower() != "pending":
            raise ValueError("only pending offers can be countered")
        weight = self._shipment_weight(rows[0].get("shipment_id"), {}) or 0
        proposed = price_inr / weight if weight else price_inr
        # Status stays 'pending': the shipper still makes the final
        # accept/reject decision on the countered price (no 'countered'
        # status exists in the production check constraint assumptions).
        # Filtered PATCH so a concurrent accept/reject wins cleanly.
        updated = self._patch_pending(
            "shipment_requests", offer_id,
            {"proposed_price_per_tonne": proposed, "updated_at": utcnow()},
        )
        if updated is None:
            raise ValueError("only pending offers can be countered")
        return _map_offer(updated, weight or None)

    def get_latest_gps(self, trip_id: str | None = None, driver_id: str | None = None) -> dict | None:
        """Latest ``driver_locations`` row visible to the caller's JWT.

        RLS on the table restricts reads to the driver, admins, and
        participants of an accepted trip/shipment, so returning the first
        matching row is safe: rows the caller may not see are filtered out
        by Postgres before they reach us.
        """
        params: dict[str, str] = {
            "select": "lat,lng,heading,speed,accuracy,updated_at,trip_id,driver_id,is_sharing",
            "order": "updated_at.desc",
            "limit": "1",
        }
        if trip_id:
            params["trip_id"] = f"eq.{trip_id}"
        elif driver_id:
            params["driver_id"] = f"eq.{driver_id}"
        else:
            return None
        rows = self._rest("driver_locations", params)
        if not rows:
            return None
        row = rows[0]
        if row.get("is_sharing") is False:
            return None
        return {
            "lat": _num(row.get("lat")),
            "lng": _num(row.get("lng")),
            "heading": _num(row.get("heading")),
            "speed": _num(row.get("speed")),
            "accuracy": _num(row.get("accuracy")),
            "updated_at": row.get("updated_at"),
            "trip_id": row.get("trip_id"),
            "driver_id": row.get("driver_id"),
        }

    def confirm_request(self, request_id: str) -> dict:
        raw = self._raw_shipment(request_id)
        if raw is None:
            raise KeyError("request not found")
        if str(raw.get("status") or "").lower() != "pending":
            raise ValueError("only pending requests can be confirmed")
        # A booking can only be confirmed once an offer has been accepted.
        accepted = self._rest("shipment_requests", {
            "shipment_id": f"eq.{request_id}", "status": "eq.accepted", "limit": "1",
        })
        if not accepted:
            raise ValueError("a request can only be confirmed after an offer is accepted")
        # Production shipments have no 'confirmed' status; 'matched' is the
        # booked state. _map_shipment presents it back as 'confirmed'.
        # Filtered PATCH so a concurrent confirm/transition loses cleanly.
        resp = self._client.patch(
            "/rest/v1/shipments",
            json={"status": "matched"},
            params={"id": f"eq.{request_id}", "status": "eq.pending"},
            headers={"Prefer": "return=representation"},
        )
        resp.raise_for_status()
        updated_rows = resp.json()
        if not updated_rows:
            raise ValueError("only pending requests can be confirmed")
        return _map_shipment(updated_rows[0])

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

    # ------------------------------------------------------------------
    # Trucker: vehicle options (real seeded values)
    # ------------------------------------------------------------------
    def get_vehicle_options(self) -> list[dict]:
        return [
            {
                "type": "open_body",
                "label": "Open Body Truck",
                "capacity_tonnes": 12,
                "description": "General cargo, open deck, weather-exposed.",
            },
            {
                "type": "covered_body",
                "label": "Covered Body Truck",
                "capacity_tonnes": 10,
                "description": "Enclosed cargo box, weather-protected.",
            },
            {
                "type": "trailer",
                "label": "Trailer",
                "capacity_tonnes": 16,
                "description": "Heavy long-haul trailer for bulk cargo.",
            },
            {
                "type": "trailer_40ft",
                "label": "40 ft Trailer",
                "capacity_tonnes": 22,
                "description": "Large 40-foot container trailer.",
            },
            {
                "type": "6_wheeler",
                "label": "6-Wheeler Truck",
                "capacity_tonnes": 8,
                "description": "Medium intra-city truck, 6 wheels.",
            },
            {
                "type": "10_wheeler",
                "label": "10-Wheeler Truck",
                "capacity_tonnes": 12,
                "description": "Heavy medium-duty truck, 10 wheels.",
            },
            {
                "type": "12_wheeler",
                "label": "12-Wheeler Truck",
                "capacity_tonnes": 18,
                "description": "Heavy multi-axle truck, 12 wheels.",
            },
        ]

    # ------------------------------------------------------------------
    # Trucker: finish shipment (complete delivery)
    # ------------------------------------------------------------------
    def finish_shipment(self, trip_id: str, user_id: str, summary: str, note: str = "") -> dict:
        trip = self.get_trip(trip_id)
        if trip is None:
            raise ValueError("trip not found")
        if trip.get("transporter_user_id") not in (None, user_id):
            raise ValueError("only the trip's own transporter can finish it")
        if str(trip.get("status") or "").lower() == "completed":
            raise ValueError("trip is already completed")
        now = utcnow()
        # trips has no `note` column in LoadSaathi; the delivery summary is
        # recorded as the `delivered` milestone note below.
        self._update("trips", trip_id, {
            "status": "completed",
            "updated_at": now,
        })
        self.record_milestone(trip_id, user_id, "delivered", note or summary)
        return {
            "trip_id": trip_id,
            "status": "completed",
            "summary": summary,
            "finished_at": now,
        }

    # ------------------------------------------------------------------
    # Trucker: withdraw / reject own pending offer
    # ------------------------------------------------------------------
    def reject_own_offer(self, offer_id: str, user_id: str) -> dict:
        offer = self.get_offer(offer_id)
        if offer is None:
            raise ValueError("offer not found")
        if offer.get("transporter_user_id") != user_id:
            raise ValueError("only the offer's own transporter can withdraw it")
        if str(offer.get("status") or "").lower() != "pending":
            raise ValueError("only pending offers can be withdrawn")
        now = utcnow()
        self._update("shipment_requests", offer_id, {
            "status": "cancelled",
            "updated_at": now,
        })
        return self.get_offer(offer_id)
