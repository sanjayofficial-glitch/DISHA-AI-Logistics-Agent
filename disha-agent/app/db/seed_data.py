"""Seed script for DISHA local demo data.

Populates SQLite with synthetic freight marketplace data for local
development and testing. All records are marked source='synthetic_seed_data'
and note='[DEMO] synthetic seed' so they are never mistaken for production
data.

Usage:
    python -m app.db.seed_data

Run from the disha-agent/ directory.
"""
from __future__ import annotations

from app.db.sqlite import SQLiteStore

TRIPS = [
    # Rourkela -> Ranchi corridor (steel transport)
    {
        "transporter_user_id": "user_trucker_001",
        "origin_city": "rourkela",
        "destination_city": "ranchi",
        "departure_date": "2026-12-13",
        "capacity_tonnes": 20.0,
        "price_per_tonne": 4500.0,
        "vehicle_type": "12_wheeler",
        "reliability_score": 0.92,
        "status": "active",
        "note": "[DEMO] synthetic seed - steel coil carrier",
    },
    {
        "transporter_user_id": "user_trucker_002",
        "origin_city": "rourkela",
        "destination_city": "ranchi",
        "departure_date": "2026-12-14",
        "capacity_tonnes": 10.0,
        "price_per_tonne": 4800.0,
        "vehicle_type": "6_wheeler",
        "reliability_score": 0.88,
        "status": "active",
        "note": "[DEMO] synthetic seed - small consignment carrier",
    },
    {
        "transporter_user_id": "user_trucker_003",
        "origin_city": "ranchi",
        "destination_city": "rourkela",
        "departure_date": "2026-12-15",
        "capacity_tonnes": 16.0,
        "price_per_tonne": 4200.0,
        "vehicle_type": "10_wheeler",
        "reliability_score": 0.90,
        "status": "active",
        "note": "[DEMO] synthetic seed - return load from Ranchi",
    },
    # Rourkela -> Kolkata corridor
    {
        "transporter_user_id": "user_trucker_001",
        "origin_city": "rourkela",
        "destination_city": "kolkata",
        "departure_date": "2026-12-16",
        "capacity_tonnes": 22.0,
        "price_per_tonne": 5200.0,
        "vehicle_type": "trailer_40ft",
        "reliability_score": 0.85,
        "status": "active",
        "note": "[DEMO] synthetic seed - long haul to Kolkata",
    },
    # Bhubaneswar -> Cuttack corridor (local Odisha)
    {
        "transporter_user_id": "user_trucker_004",
        "origin_city": "bhubaneswar",
        "destination_city": "cuttack",
        "departure_date": "2026-12-13",
        "capacity_tonnes": 8.0,
        "price_per_tonne": 2800.0,
        "vehicle_type": "6_wheeler",
        "reliability_score": 0.87,
        "status": "active",
        "note": "[DEMO] synthetic seed - local Odisha run",
    },
]

SHIPMENTS = [
    {
        "shipper_user_id": "user_shipper_001",
        "origin_city": "rourkela",
        "destination_city": "ranchi",
        "pickup_date": "2026-12-13",
        "weight_tonnes": 15.0,
        "goods": "Steel coils",
        "vehicle_type": "12_wheeler",
        "budget_per_tonne": 4600.0,
        "status": "pending",
        "note": "[DEMO] synthetic seed - shipper load request",
    },
    {
        "shipper_user_id": "user_shipper_002",
        "origin_city": "rourkela",
        "destination_city": "ranchi",
        "pickup_date": "2026-12-14",
        "weight_tonnes": 8.0,
        "goods": "Cement bags",
        "vehicle_type": "6_wheeler",
        "budget_per_tonne": 4900.0,
        "status": "pending",
        "note": "[DEMO] synthetic seed - cement load",
    },
    {
        "shipper_user_id": "user_shipper_003",
        "origin_city": "bhubaneswar",
        "destination_city": "cuttack",
        "pickup_date": "2026-12-13",
        "weight_tonnes": 5.0,
        "goods": "Textile",
        "vehicle_type": "6_wheeler",
        "budget_per_tonne": 3000.0,
        "status": "pending",
        "note": "[DEMO] synthetic seed - textile load",
    },
]

REQUESTS = [
    {
        "shipper_user_id": "user_shipper_001",
        "origin_city": "rourkela",
        "destination_city": "ranchi",
        "goods": "Steel coils",
        "weight_tonnes": 15.0,
        "vehicle_type": "12_wheeler",
        "pickup_date": "2026-12-13",
        "budget_inr": 4600.0,
        "status": "pending",
        "note": "[DEMO] synthetic seed - pending shipment request",
    },
]

OFFERS = [
    {
        "request_id": None,  # will be set after request creation
        "transporter_user_id": "user_trucker_001",
        "trip_id": None,
        "price_inr": 4550.0,
        "status": "pending",
        "note": "[DEMO] synthetic seed - transporter offer",
    },
]

NOTIFICATIONS = [
    {
        "user_id": "user_shipper_001",
        "type": "info",
        "title": "Welcome to DISHA",
        "body": "Your logistics assistant is ready. Speak or type your requirements.",
        "read": 0,
        "created_at": "2026-12-10T10:00:00Z",
    },
    {
        "user_id": "user_trucker_001",
        "type": "info",
        "title": "New loads available",
        "body": "New shipment requests posted from Rourkela to Ranchi.",
        "read": 0,
        "created_at": "2026-12-10T11:00:00Z",
    },
]

MILESTONES = [
    {
        "trip_id": None,  # will be set after trip creation
        "user_id": "user_trucker_001",
        "milestone": "picked_up",
        "note": "[DEMO] synthetic seed - goods picked up from Rourkela",
        "created_at": "2026-12-13T08:00:00Z",
    },
]


def main():
    store = SQLiteStore()

    # Insert trips
    for trip in TRIPS:
        existing = store.get_trip(trip["id"]) if "id" in trip else None
        # create via direct SQL for seed - use store methods where possible
        store._exec(
            """INSERT OR IGNORE INTO trips
            (id, transporter_user_id, origin_city, destination_city, departure_date,
             capacity_tonnes, price_per_tonne, vehicle_type, reliability_score,
             status, note, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f"TRIP-{hash(trip['origin_city'] + trip['destination_city'] + str(trip['departure_date'])) % 100000:05d}",
                trip["transporter_user_id"],
                trip["origin_city"],
                trip["destination_city"],
                trip["departure_date"],
                trip["capacity_tonnes"],
                trip["price_per_tonne"],
                trip["vehicle_type"],
                trip["reliability_score"],
                trip["status"],
                trip["note"],
                "synthetic_seed_data",
            ),
        )

    # Insert shipments
    for shipment in SHIPMENTS:
        store._exec(
            """INSERT OR IGNORE INTO shipments
            (id, shipper_user_id, origin_city, destination_city, pickup_date,
             weight_tonnes, goods, vehicle_type, budget_per_tonne, status,
             note, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f"SHP-{hash(shipment['origin_city'] + shipment['destination_city'] + str(shipment['pickup_date'])) % 100000:05d}",
                shipment["shipper_user_id"],
                shipment["origin_city"],
                shipment["destination_city"],
                shipment["pickup_date"],
                shipment["weight_tonnes"],
                shipment["goods"],
                shipment["vehicle_type"],
                shipment["budget_per_tonne"],
                shipment["status"],
                shipment["note"],
                "synthetic_seed_data",
            ),
        )

    # Insert requests
    for request in REQUESTS:
        store._exec(
            """INSERT OR IGNORE INTO requests
            (id, shipper_user_id, origin_city, destination_city, goods,
             weight_tonnes, vehicle_type, pickup_date, budget_inr, status,
             created_at, note, source)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f"REQ-{hash(request['origin_city'] + request['destination_city'] + str(request['pickup_date'])) % 100000:05d}",
                request["shipper_user_id"],
                request["origin_city"],
                request["destination_city"],
                request["goods"],
                request["weight_tonnes"],
                request["vehicle_type"],
                request["pickup_date"],
                request["budget_inr"],
                request["status"],
                "2026-12-10T09:00:00Z",
                request["note"],
                "synthetic_seed_data",
            ),
        )

    # Insert notifications
    for notif in NOTIFICATIONS:
        store._exec(
            """INSERT OR IGNORE INTO notifications
            (id, user_id, type, title, body, read, created_at)
            VALUES (?,?,?,?,?,?,?)""",
            (
                f"NOTIF-{hash(notif['user_id'] + notif['title']) % 100000:05d}",
                notif["user_id"],
                notif["type"],
                notif["title"],
                notif["body"],
                notif["read"],
                notif["created_at"],
            ),
        )

    # Print summary
    stats = store.get_market_stats()
    print("=== DISHA Seed Data ===")
    print(f"Active trips: {stats['active_trips']}")
    print(f"Pending shipments: {stats['pending_shipments']}")
    print(f"Pending requests: {stats['pending_requests']}")
    print(f"Source: {stats['source']}")
    print("Demo data seeded successfully.")


if __name__ == "__main__":
    main()
