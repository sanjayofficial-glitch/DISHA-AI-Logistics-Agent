"""Local SQLite demo store — the default persistence backend.

Used when no Supabase project is configured. Every returned write carries
synthetic markers ([DEMO] / source='synthetic_seed_data') so nothing is ever
mistaken for real marketplace data.
"""
from __future__ import annotations

import sqlite3
import threading
import uuid
from pathlib import Path
from typing import Any

from ..config import settings
from .interface import MarketplaceStore, _norm_city, utcnow

SCHEMA = """
CREATE TABLE IF NOT EXISTS trips (
    id TEXT PRIMARY KEY,
    transporter_user_id TEXT NOT NULL,
    origin_city TEXT NOT NULL,
    destination_city TEXT NOT NULL,
    departure_date TEXT,
    capacity_tonnes REAL,
    price_per_tonne REAL,
    vehicle_type TEXT,
    flexible_stops TEXT DEFAULT '',
    reliability_score REAL DEFAULT 0.8,
    status TEXT DEFAULT 'active',
    note TEXT DEFAULT '',
    source TEXT DEFAULT 'synthetic_seed_data'
);
CREATE TABLE IF NOT EXISTS shipments (
    id TEXT PRIMARY KEY,
    shipper_user_id TEXT NOT NULL,
    origin_city TEXT NOT NULL,
    destination_city TEXT NOT NULL,
    pickup_date TEXT,
    weight_tonnes REAL,
    goods TEXT,
    vehicle_type TEXT,
    budget_inr REAL,
    status TEXT DEFAULT 'pending',
    note TEXT DEFAULT '',
    source TEXT DEFAULT 'synthetic_seed_data'
);
CREATE TABLE IF NOT EXISTS requests (
    id TEXT PRIMARY KEY,
    shipper_user_id TEXT NOT NULL,
    origin_city TEXT NOT NULL,
    destination_city TEXT NOT NULL,
    goods TEXT,
    weight_tonnes REAL,
    vehicle_type TEXT,
    pickup_date TEXT,
    budget_inr REAL,
    dimensions TEXT DEFAULT '',
    handling_instructions TEXT DEFAULT '',
    time_window TEXT DEFAULT '',
    status TEXT DEFAULT 'pending',
    created_at TEXT,
    confirmed_at TEXT,
    note TEXT DEFAULT '',
    source TEXT DEFAULT 'synthetic_seed_data'
);
CREATE TABLE IF NOT EXISTS shipment_requests (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    transporter_user_id TEXT NOT NULL,
    trip_id TEXT,
    price_inr REAL,
    status TEXT DEFAULT 'pending',
    created_at TEXT,
    decided_at TEXT,
    note TEXT DEFAULT '',
    source TEXT DEFAULT 'synthetic_seed_data'
);
CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    type TEXT,
    title TEXT,
    body TEXT,
    read INTEGER DEFAULT 0,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS facts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    text TEXT NOT NULL,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id TEXT,
    user_id TEXT,
    node TEXT,
    status TEXT,
    payload_summary TEXT,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS milestones (
    id TEXT PRIMARY KEY,
    trip_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    milestone TEXT NOT NULL,
    note TEXT DEFAULT '',
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS support_tickets (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    description TEXT,
    status TEXT DEFAULT 'open',
    priority TEXT DEFAULT 'medium',
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS request_idempotency (
    user_id TEXT NOT NULL,
    idempotency_key TEXT NOT NULL,
    request_id TEXT NOT NULL,
    created_at TEXT,
    PRIMARY KEY (user_id, idempotency_key)
);
CREATE INDEX IF NOT EXISTS idx_trips_cities ON trips(origin_city, destination_city);
CREATE INDEX IF NOT EXISTS idx_shipments_cities ON shipments(origin_city, destination_city);
CREATE INDEX IF NOT EXISTS idx_events_user ON events(user_id, thread_id);
CREATE INDEX IF NOT EXISTS idx_facts_user ON facts(user_id);
CREATE INDEX IF NOT EXISTS idx_milestones_trip ON milestones(trip_id);
CREATE INDEX IF NOT EXISTS idx_offers_request ON shipment_requests(request_id);
"""


class SQLiteStore(MarketplaceStore):
    """Local demo store. Every returned write carries synthetic markers."""

    def __init__(self, db_path: Path | str | None = None):
        self.db_path = Path(db_path or settings.db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        # Concurrent writers (chat + voice threads) otherwise fail instantly
        # with "database is locked"; wait briefly instead.
        self._conn.execute("PRAGMA busy_timeout=5000")
        # Serialize all writes across threads to prevent corruption.
        self._lock = threading.Lock()
        self._conn.executescript(SCHEMA)
        self._ensure_columns()
        self._conn.commit()

    def _ensure_columns(self) -> None:
        """Add later columns to a pre-existing local demo database file.

        CREATE TABLE IF NOT EXISTS never alters an existing file, so a demo
        database created before these fields existed would otherwise fail on
        writes that reference them.
        """
        wanted = {
            "trips": ("flexible_stops",),
            "requests": ("dimensions", "handling_instructions", "time_window"),
        }
        for table, columns in wanted.items():
            existing = {
                row[1] for row in self._conn.execute(f"PRAGMA table_info({table})")
            }
            for column in columns:
                if column not in existing:
                    self._conn.execute(
                        f"ALTER TABLE {table} ADD COLUMN {column} TEXT DEFAULT ''"
                    )
        # Database-level duplicate guard: at most one pending request per
        # shipper+route+cargo+weight. Legacy demo files that already contain
        # duplicate pending rows keep working via the tool-layer semantic
        # dedupe, so a failed index creation must never break store startup.
        try:
            self._conn.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_requests_pending_dedupe "
                "ON requests(shipper_user_id, origin_city, destination_city, lower(goods), weight_tonnes) "
                "WHERE status='pending'"
            )
        except sqlite3.IntegrityError:
            pass

    # -- helpers ----------------------------------------------------------
    def _q(self, sql: str, params: tuple = ()) -> list[dict]:
        cur = self._conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]

    def _q1(self, sql: str, params: tuple = ()) -> dict | None:
        rows = self._q(sql, params)
        return rows[0] if rows else None

    def _exec(self, sql: str, params: tuple = ()) -> None:
        with self._lock:
            self._conn.execute(sql, params)
            self._conn.commit()

    # -- reads ------------------------------------------------------------
    def _search_optional(self, table: str, status: str, order: str, origin: str, destination: str, limit: int | None) -> list[dict]:
        """Route search with OPTIONAL origin/destination filters.

        Truckers know only where their truck is (origin) and want every load
        leaving there; a browse request may give neither city. Empty filter
        means "any", so a missing destination no longer returns zero rows.
        """
        o, d = _norm_city(origin), _norm_city(destination)
        limit = limit or settings.search_limit
        clauses = ["status=?"]
        params: list = [status]
        if o:
            clauses.append("origin_city=?")
            params.append(o)
        if d:
            clauses.append("destination_city=?")
            params.append(d)
        params.append(limit)
        rows = self._q(
            f"SELECT * FROM {table} WHERE {' AND '.join(clauses)} ORDER BY {order} LIMIT ?",
            tuple(params),
        )
        return [dict(r) for r in rows]

    def search_trips(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        return self._search_optional("trips", "active", "departure_date", origin, destination, limit)

    def _merged_pending_loads(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        """Unified demo discovery source of truth.

        Chat-created loads live in ``requests`` while seeded browse loads live
        in ``shipments``. Transporter discovery (chat find_load, voice search,
        Trucker Portal) must see both, otherwise a shipper-created REQ- would
        be invisible to transporters. Rows are deduped by id and capped.
        """
        cap = limit or settings.search_limit
        seen: set[str] = set()
        merged: list[dict] = []
        for row in (
            self._search_optional("requests", "pending", "created_at DESC", origin, destination, cap)
            + self._search_optional("shipments", "pending", "pickup_date", origin, destination, cap)
        ):
            rid = row.get("id")
            if rid in seen:
                continue
            seen.add(rid)
            merged.append(row)
        return merged[:cap]

    def search_shipments(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        return self._merged_pending_loads(origin, destination, limit)

    def search_pending_requests(self, origin: str, destination: str, limit: int | None = None) -> list[dict]:
        return self._merged_pending_loads(origin, destination, limit)

    def find_duplicate_request(
        self,
        shipper_user_id: str,
        origin: str,
        destination: str,
        goods: str,
        weight_tonnes: float,
        status: str = "pending",
    ) -> dict | None:
        o, d = _norm_city(origin), _norm_city(destination)
        g = _norm_city(goods) if goods else ""
        return self._q1(
            "SELECT * FROM requests "
            "WHERE shipper_user_id=? AND origin_city=? AND destination_city=? "
            "AND LOWER(goods)=? AND weight_tonnes=? AND status=? "
            "ORDER BY created_at DESC LIMIT 1",
            (shipper_user_id, o, d, g, weight_tonnes, status),
        )

    def get_market_stats(self) -> dict:
        active_trips = self._q1("SELECT COUNT(*) c FROM trips WHERE status='active'")["c"]
        pending_shipments = self._q1("SELECT COUNT(*) c FROM shipments WHERE status='pending'")["c"]
        pending_requests = self._q1("SELECT COUNT(*) c FROM requests WHERE status='pending'")["c"]
        return {
            "active_trips": active_trips,
            "pending_shipments": pending_shipments,
            "pending_requests": pending_requests,
            "is_demo": True,
            "source": "synthetic_seed_data",
        }

    def get_user_requests(self, user_id: str) -> list[dict]:
        return self._q("SELECT * FROM requests WHERE shipper_user_id=? ORDER BY created_at DESC", (user_id,))

    def get_user_offers(self, user_id: str) -> list[dict]:
        return self._q(
            "SELECT so.*, COALESCE(r.origin_city, s.origin_city) AS origin_city, "
            "COALESCE(r.destination_city, s.destination_city) AS destination_city, "
            "COALESCE(r.goods, s.goods) AS goods, "
            "COALESCE(r.weight_tonnes, s.weight_tonnes) AS weight_tonnes, "
            "COALESCE(r.pickup_date, s.pickup_date) AS pickup_date, "
            "COALESCE(r.status, s.status) AS request_status "
            "FROM shipment_requests so "
            "LEFT JOIN requests r ON r.id=so.request_id "
            "LEFT JOIN shipments s ON s.id=so.request_id "
            "WHERE so.transporter_user_id=? ORDER BY so.created_at DESC",
            (user_id,),
        )

    def get_user_shipments(self, user_id: str) -> list[dict]:
        return self._q(
            "SELECT * FROM shipments WHERE shipper_user_id=? ORDER BY pickup_date",
            (user_id,),
        )

    def get_pending_shipments(self) -> list[dict]:
        seeded = self._q(
            "SELECT s.*, (SELECT COUNT(*) FROM shipment_requests so WHERE so.request_id=s.id AND so.status='pending') "
            "AS offers_pending FROM shipments s WHERE s.status='pending' ORDER BY s.pickup_date",
        )
        created = self._q(
            "SELECT r.*, (SELECT COUNT(*) FROM shipment_requests so WHERE so.request_id=r.id AND so.status='pending') "
            "AS offers_pending FROM requests r WHERE r.status='pending' ORDER BY r.pickup_date",
        )
        seen: set[str] = set()
        out: list[dict] = []
        for row in created + seeded:
            if row.get("id") in seen:
                continue
            seen.add(row.get("id"))
            out.append(row)
        return out

    # -- idempotency --------------------------------------------------------
    def get_idempotent_request(self, user_id: str, idempotency_key: str) -> dict | None:
        row = self._q1(
            "SELECT request_id FROM request_idempotency WHERE user_id=? AND idempotency_key=?",
            (user_id, idempotency_key),
        )
        if not row:
            return None
        return self.get_request(row["request_id"]) or {"id": row["request_id"], "status": "pending"}

    def record_idempotency(self, user_id: str, idempotency_key: str, request_id: str) -> bool:
        with self._lock:
            cur = self._conn.execute(
                "INSERT OR IGNORE INTO request_idempotency (user_id, idempotency_key, request_id, created_at) VALUES (?,?,?,?)",
                (user_id, idempotency_key, request_id, utcnow()),
            )
            self._conn.commit()
            return cur.rowcount > 0

    def get_shipment(self, shipment_id: str) -> dict | None:
        return self._q1("SELECT * FROM shipments WHERE id=?", (shipment_id,))

    def get_trip(self, trip_id: str) -> dict | None:
        return self._q1("SELECT * FROM trips WHERE id=?", (trip_id,))

    def get_request(self, request_id: str) -> dict | None:
        return self._q1("SELECT * FROM requests WHERE id=?", (request_id,))

    def get_offer(self, offer_id: str) -> dict | None:
        return self._q1("SELECT * FROM shipment_requests WHERE id=?", (offer_id,))

    def get_request_offers(self, request_id: str) -> list[dict]:
        return self._q(
            "SELECT * FROM shipment_requests WHERE request_id=? ORDER BY created_at DESC",
            (request_id,),
        )

    # -- writes -----------------------------------------------------------
    def create_shipment_request(self, payload: dict) -> dict:
        rid = str(payload.get("id") or f"REQ-{uuid.uuid4().hex[:8].upper()}").upper()
        row = {
            "id": rid,
            "shipper_user_id": payload["shipper_user_id"],
            "origin_city": _norm_city(payload.get("origin")),
            "destination_city": _norm_city(payload.get("destination")),
            "goods": str(payload.get("goods") or ""),
            "weight_tonnes": payload.get("weight_tonnes"),
            "vehicle_type": str(payload.get("vehicle_type") or ""),
            "pickup_date": str(payload.get("pickup_date") or ""),
            "budget_inr": payload.get("budget_inr"),
            "dimensions": str(payload.get("dimensions") or ""),
            "handling_instructions": str(payload.get("handling_instructions") or ""),
            "time_window": str(payload.get("time_window") or ""),
            "status": "pending",
            "created_at": utcnow(),
            "confirmed_at": None,
            "note": "[DEMO] synthetic request",
            "source": "synthetic_seed_data",
        }
        self._exec(
            "INSERT INTO requests (id, shipper_user_id, origin_city, destination_city, goods, "
            "weight_tonnes, vehicle_type, pickup_date, budget_inr, dimensions, handling_instructions, "
            "time_window, status, created_at, confirmed_at, note, source) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            tuple(row[k] for k in ("id", "shipper_user_id", "origin_city", "destination_city", "goods",
                                   "weight_tonnes", "vehicle_type", "pickup_date", "budget_inr",
                                   "dimensions", "handling_instructions", "time_window",
                                   "status", "created_at", "confirmed_at", "note", "source")),
        )
        return self.get_request(rid) or row

    def create_trip(self, payload: dict) -> dict:
        tid = f"TRIP-{uuid.uuid4().hex[:8].upper()}"
        row = {
            "id": tid,
            "transporter_user_id": payload["transporter_user_id"],
            "origin_city": _norm_city(payload.get("origin")),
            "destination_city": _norm_city(payload.get("destination")),
            "departure_date": str(payload.get("departure_date") or ""),
            "capacity_tonnes": payload.get("capacity_tonnes") or payload.get("weight_tonnes"),
            "price_per_tonne": payload.get("price_per_tonne") or payload.get("budget_inr"),
            "vehicle_type": str(payload.get("vehicle_type") or ""),
            "flexible_stops": str(payload.get("flexible_stops") or ""),
            "reliability_score": 0.8,
            "status": "active",
            "note": "[DEMO] synthetic trip",
            "source": "synthetic_seed_data",
        }
        self._exec(
            "INSERT INTO trips (id, transporter_user_id, origin_city, destination_city, "
            "departure_date, capacity_tonnes, price_per_tonne, vehicle_type, flexible_stops, "
            "reliability_score, status, note, source) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            tuple(row[k] for k in ("id", "transporter_user_id", "origin_city", "destination_city",
                                    "departure_date", "capacity_tonnes", "price_per_tonne",
                                    "vehicle_type", "flexible_stops", "reliability_score",
                                    "status", "note", "source")),
        )
        return self.get_trip(tid) or row

    def create_transporter_offer(self, payload: dict) -> dict:
        oid = f"OFF-{uuid.uuid4().hex[:8].upper()}"
        row = {
            "id": oid,
            "request_id": payload["request_id"],
            "transporter_user_id": payload["transporter_user_id"],
            "trip_id": payload.get("trip_id"),
            "price_inr": payload.get("price_inr"),
            "status": "pending",
            "created_at": utcnow(),
            "decided_at": None,
            "note": "[DEMO] synthetic offer",
            "source": "synthetic_seed_data",
        }
        self._exec(
            "INSERT INTO shipment_requests (id, request_id, transporter_user_id, trip_id, price_inr, "
            "status, created_at, decided_at, note, source) VALUES (?,?,?,?,?,?,?,?,?,?)",
            tuple(row[k] for k in ("id", "request_id", "transporter_user_id", "trip_id", "price_inr",
                                   "status", "created_at", "decided_at", "note", "source")),
        )
        return self.get_offer(oid) or row

    def send_notification(self, user_id: str, type_: str, title: str, body: str) -> dict:
        nid = f"NOTIF-{uuid.uuid4().hex[:8].upper()}"
        row = {"id": nid, "user_id": user_id, "type": type_, "title": title,
               "body": body, "read": 0, "created_at": utcnow()}
        self._exec(
            "INSERT INTO notifications (id, user_id, type, title, body, read, created_at) "
            "VALUES (?,?,?,?,?,?,?)",
            (nid, user_id, type_, title, body, 0, row["created_at"]),
        )
        return row

    def accept_offer(self, offer_id: str) -> dict:
        offer = self.get_offer(offer_id)
        if not offer:
            raise KeyError("offer not found")
        if offer["status"] != "pending":
            raise ValueError("only pending offers can be accepted")
        request_id = offer.get("request_id") or ""
        # Single atomic conditional update: this offer must still be pending,
        # no other offer on the same request may already be accepted, and the
        # parent request/shipment must not already be confirmed. Concurrent
        # accepts of competing offers cannot both pass this guard.
        with self._lock:
            cur = self._conn.execute(
                "UPDATE shipment_requests SET status='accepted', decided_at=? "
                "WHERE id=? AND status='pending' "
                "AND NOT EXISTS (SELECT 1 FROM shipment_requests o WHERE o.request_id=? AND o.status='accepted' AND o.id != ?) "
                "AND NOT EXISTS (SELECT 1 FROM requests r WHERE r.id=? AND r.status='confirmed') "
                "AND NOT EXISTS (SELECT 1 FROM shipments s WHERE s.id=? AND s.status='confirmed')",
                (utcnow(), offer_id, request_id, offer_id, request_id, request_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                parent = self.get_request(request_id) or self.get_shipment(request_id)
                if parent and str(parent.get("status") or "").lower() == "confirmed":
                    raise ValueError("cannot accept an offer after the booking is confirmed")
                others = [o for o in self.get_request_offers(request_id) if str(o.get("status") or "").lower() == "accepted"]
                if others:
                    raise ValueError("another offer on this request has already been accepted")
                raise ValueError("only pending offers can be accepted")
        return self.get_offer(offer_id) or offer

    def reject_offer(self, offer_id: str) -> dict:
        offer = self.get_offer(offer_id)
        if not offer:
            raise KeyError("offer not found")
        if offer["status"] != "pending":
            raise ValueError("only pending offers can be rejected")
        with self._lock:
            cur = self._conn.execute(
                "UPDATE shipment_requests SET status='rejected', decided_at=? WHERE id=? AND status='pending'",
                (utcnow(), offer_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                raise ValueError("only pending offers can be rejected")
        return self.get_offer(offer_id) or offer

    def counter_offer(self, offer_id: str, price_inr: float) -> dict:
        offer = self.get_offer(offer_id)
        if not offer:
            raise KeyError("offer not found")
        if offer["status"] != "pending":
            raise ValueError("only pending offers can be countered")
        previous = offer.get("price_inr")
        with self._lock:
            cur = self._conn.execute(
                "UPDATE shipment_requests SET price_inr=?, note=? WHERE id=? AND status='pending'",
                (
                    price_inr,
                    f"Countered at ₹{price_inr:,.0f} (was ₹{previous:,.0f})" if previous else f"Countered at ₹{price_inr:,.0f}",
                    offer_id,
                ),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                raise ValueError("only pending offers can be countered")
        return self.get_offer(offer_id) or offer

    def confirm_request(self, request_id: str) -> dict:
        req = self.get_request(request_id)
        if not req:
            raise KeyError("request not found")
        if req["status"] != "pending":
            raise ValueError("only pending requests can be confirmed")
        # Atomic guard: a booking can only be confirmed once a transporter
        # offer has actually been accepted.
        now = utcnow()
        with self._lock:
            cur = self._conn.execute(
                "UPDATE requests SET status='confirmed', confirmed_at=? "
                "WHERE id=? AND status='pending' "
                "AND EXISTS (SELECT 1 FROM shipment_requests o WHERE o.request_id=? AND o.status='accepted')",
                (now, request_id, request_id),
            )
            self._conn.commit()
            if cur.rowcount == 0:
                raise ValueError("a request can only be confirmed after an offer is accepted")
        return self.get_request(request_id) or req

    def _update_linked_request_status(self, trip_id: str, new_status: str) -> None:
        """Advance linked requests.status when a trip progresses.

        `confirmed` is kept only before transit starts; picked_up/in_transit
        moves the booking to in_transit, finishing moves it to delivered.
        Never regress a delivered request back to in_transit.
        """
        guard = "" if new_status == "delivered" else " AND status != 'delivered'"
        self._exec(
            "UPDATE requests SET status=? "
            "WHERE id IN (SELECT request_id FROM shipment_requests WHERE trip_id=? AND status='accepted')"
            + guard,
            (new_status, trip_id),
        )

    def record_milestone(self, trip_id: str, user_id: str, milestone: str, note: str = "") -> dict:
        mid = f"MIL-{uuid.uuid4().hex[:8].upper()}"
        row = {
            "id": mid,
            "trip_id": trip_id,
            "user_id": user_id,
            "milestone": milestone,
            "note": note,
            "created_at": utcnow(),
        }
        self._exec(
            "INSERT INTO milestones (id, trip_id, user_id, milestone, note, created_at) "
            "VALUES (?,?,?,?,?,?)",
            (mid, trip_id, user_id, milestone, note, row["created_at"]),
        )
        if str(milestone or "").strip().lower() in ("picked_up", "in_transit"):
            self._update_linked_request_status(trip_id, "in_transit")
        return row

    def get_milestones(self, trip_id: str) -> list[dict]:
        return self._q(
            "SELECT * FROM milestones WHERE trip_id=? ORDER BY created_at ASC",
            (trip_id,),
        )

    def get_request_status(self, request_id: str) -> dict | None:
        # shipper_user_id is included for the endpoint's ownership check;
        # the HTTP layer strips it from the public response.
        return self._q1(
            "SELECT id, shipper_user_id, status, origin_city, destination_city, goods, weight_tonnes, "
            "pickup_date, budget_inr, created_at, confirmed_at FROM requests WHERE id=?",
            (request_id,),
        )

    def get_user_notifications(self, user_id: str) -> list[dict]:
        return self._q(
            "SELECT * FROM notifications WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
            (user_id,),
        )

    def create_support_ticket(
        self,
        user_id: str,
        subject: str,
        description: str,
        priority: str = "medium",
    ) -> dict:
        tid = f"SUP-{uuid.uuid4().hex[:8].upper()}"
        now = utcnow()
        row = {
            "id": tid,
            "user_id": user_id,
            "subject": subject,
            "description": description,
            "status": "open",
            "priority": priority,
            "created_at": now,
            "updated_at": now,
        }
        self._exec(
            "INSERT INTO support_tickets (id, user_id, subject, description, status, priority, "
            "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?)",
            tuple(row[k] for k in ("id", "user_id", "subject", "description", "status",
                                   "priority", "created_at", "updated_at")),
        )
        return row

    def get_user_support_tickets(self, user_id: str) -> list[dict]:
        return self._q(
            "SELECT * FROM support_tickets WHERE user_id=? ORDER BY created_at DESC",
            (user_id,),
        )

    # ------------------------------------------------------------------
    # Trucker: vehicle options (real seeded values)
    # ------------------------------------------------------------------
    def get_vehicle_options(self) -> list[dict]:
        """Real seeded vehicle options observed across trips and transporter
        profiles. Each option: type, label, typical capacity tonnes, description."""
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
        """Mark a trucker's trip as completed with a delivery summary."""
        trip = self.get_trip(trip_id)
        if trip is None:
            raise ValueError("trip not found")
        if trip.get("transporter_user_id") not in (None, user_id):
            raise ValueError("only the trip's own transporter can finish it")
        if str(trip.get("status") or "").lower() == "completed":
            raise ValueError("trip is already completed")
        fid = f"FIN-{uuid.uuid4().hex[:8].upper()}"
        now = utcnow()
        with self._lock:
            self._conn.execute(
                "UPDATE trips SET status='completed', note=? WHERE id=?",
                (f"{trip.get('note', '')} [finished:{summary}]", trip_id),
            )
            self._conn.commit()
        self._update_linked_request_status(trip_id, "delivered")
        # Record a delivery milestone as the finish record
        self.record_milestone(trip_id, user_id, "delivered", note or summary)
        return {
            "finish_id": fid,
            "trip_id": trip_id,
            "status": "completed",
            "summary": summary,
            "finished_at": now,
        }

    # ------------------------------------------------------------------
    # Trucker: withdraw / reject own pending offer
    # ------------------------------------------------------------------
    def reject_own_offer(self, offer_id: str, user_id: str) -> dict:
        """Let a trucker withdraw / reject their own pending offer."""
        offer = self.get_offer(offer_id)
        if offer is None:
            raise ValueError("offer not found")
        if offer.get("transporter_user_id") != user_id:
            raise ValueError("only the offer's own transporter can withdraw it")
        if str(offer.get("status") or "").lower() != "pending":
            raise ValueError("only pending offers can be withdrawn")
        now = utcnow()
        with self._lock:
            self._conn.execute(
                "UPDATE shipment_requests SET status='withdrawn', decided_at=? WHERE id=?",
                (now, offer_id),
            )
            self._conn.commit()
        return self.get_offer(offer_id)
