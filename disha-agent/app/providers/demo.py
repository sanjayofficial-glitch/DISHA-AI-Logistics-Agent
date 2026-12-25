"""Deterministic demo planner — no LLM, no network.

Used only when no real LLM provider is configured (demo mode). It is an
honest, labeled alternative: the UI shows a DEMO MODE badge and the provider
name is reported as "demo" in every response envelope. It never pretends to
be an AI model.

Recognition is deliberately simple and transparent. It handles Romanized
Hinglish/English freight requests and a fixed set of explicit commands.
Unsupported intents produce an honest reply explaining what is available.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from .base import BaseProvider

# Canonical locations (subset known to the demo seed).
LOCATIONS = {
    "rourkela": "Rourkela",
    "ranchi": "Ranchi",
    "kolkata": "Kolkata",
    "jamshedpur": "Jamshedpur",
    "bhubaneswar": "Bhubaneswar",
    "cuttack": "Cuttack",
    "patna": "Patna",
    "siliguri": "Siliguri",
    "durgapur": "Durgapur",
    "asansol": "Asansol",
    "paradip": "Paradip",
    "nagpur": "Nagpur",
    "raipur": "Raipur",
    "bhilai": "Bhilai",
    "bilaspur": "Bilaspur",
    "gaya": "Gaya",
    "dhanbad": "Dhanbad",
    "bokaro": "Bokaro",
    "balasore": "Balasore",
    "berhampur": "Berhampur",
    "sambalpur": "Sambalpur",
    "jharsuguda": "Jharsuguda",
    "angul": "Angul",
}

VEHICLE_TYPES = {
    "open": "open_body",
    "open body": "open_body",
    "trailer": "trailer",
    "trailer_40ft": "trailer_40ft",
    "container": "container",
    "covered": "covered_body",
    "covered body": "covered_body",
    "truck": "open_body",
    "6 wheeler": "6_wheeler",
    "6_wheeler": "6_wheeler",
    "10 wheeler": "10_wheeler",
    "10_wheeler": "10_wheeler",
    "12 wheeler": "12_wheeler",
    "12_wheeler": "12_wheeler",
    "14 wheeler": "14_wheeler",
    "14_wheeler": "14_wheeler",
    "22 wheeler": "22_wheeler",
    "22_wheeler": "22_wheeler",
    "flatbed": "flatbed",
}


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.strip().lower())


def _find_location(text: str) -> tuple[str | None, str | None]:
    # Fuzzy/geographic finder handles Devanagari city names and voice
    # misspellings ("raurkela", "राउरकेला") that exact substring matching
    # missed, which caused endless "Loading kahan se hai?" loops.
    from ..geo import find_cities_in_text

    found = find_cities_in_text(text)
    if not found:
        # Fall back to the static subset map (kept for compatibility).
        hits = []
        for key, canonical in LOCATIONS.items():
            if key in text:
                hits.append((text.index(key), canonical))
        if not hits:
            return None, None
        hits.sort()
        return hits[0][1], hits[-1][1]
    # First mention is origin, last is destination ("X se Y" phrasing).
    return found[0], found[-1]


def _extract_weight(text: str) -> float | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(tonnes|tonne|tons|ton|tn)\b", text)
    if m:
        return float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*kg\b", text)
    if m:
        return float(m.group(1)) / 1000.0
    m = re.search(r"(\d+(?:\.\d+)?)\s*(quintal|qtl)\b", text)
    if m:
        return float(m.group(1)) / 10.0
    return None


def _extract_date(text: str) -> str | None:
    today = dt.date.today()
    if "parso" in text or "day after tomorrow" in text:
        return (today + dt.timedelta(days=2)).isoformat()
    if "kal" in text or "tomorrow" in text:
        return (today + dt.timedelta(days=1)).isoformat()
    if "aaj" in text or "today" in text:
        return today.isoformat()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", text)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    m = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](\d{2,4})", text)
    if m:
        d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if y < 100:
            y += 2000
        try:
            return dt.date(y, mo, d).isoformat()
        except ValueError:
            return None
    days = {"monday": 0, "tuesday": 1, "wednesday": 2, "thursday": 3,
            "friday": 4, "saturday": 5, "sunday": 6}
    for name, idx in days.items():
        if name in text:
            delta = (idx - today.weekday()) % 7
            if delta == 0:
                delta = 7
            return (today + dt.timedelta(days=delta)).isoformat()
    return None


def _extract_budget(text: str) -> float | None:
    m = re.search(r"(?:rs\.?|inr|rupees?|₹)\s*(\d+(?:,\d{3})*(?:\.\d+)?)", text)
    if m:
        return float(m.group(1).replace(",", ""))
    m = re.search(r"budget\s+(\d+(?:,\d{3})*)", text)
    if m:
        return float(m.group(1).replace(",", ""))
    # Bare offer price: "send offer ... at 38000" (amounts that large are
    # money in freight messages; ids and years are filtered by the >=100
    # rule plus the explicit "at" anchor).
    m = re.search(r"\bat\s+(\d+(?:,\d{3})*(?:\.\d+)?)", text)
    if m:
        value = float(m.group(1).replace(",", ""))
        if value >= 100:
            return value
    return None


def _extract_vehicle(text: str) -> str | None:
    for key, canonical in VEHICLE_TYPES.items():
        if key in text:
            return canonical
    return None


def _extract_goods(text: str) -> str | None:
    keywords = ["steel", "cement", "coal", "rice", "wheat", "iron", "pipe",
                "machinery", "industrial", "textile", "grain", "fertilizer",
                "chemical", "paper", "brick", "stone", "sand", "food"]
    for kw in keywords:
        if kw in text:
            return kw.title()
    return None


def _extract_any_id(text: str) -> str | None:
    """Find a marketplace id like REQ-XXXX / OFF-XXXX / TRIP-XXXX."""
    m = re.search(r"\b(REQ|OFF|TRIP)-[A-Z0-9]{4,16}\b", text.upper())
    return m.group(0) if m else None


class DemoProvider(BaseProvider):
    name = "demo"

    def complete(self, system: str, user: str) -> str:
        intent = self.plan(user)
        if intent.get("clarification"):
            return intent["clarification"]
        # Hindi-first replies for the no-LLM demo path: Indian customers
        # mostly speak Hinglish, so answer in Hinglish when they do.
        lowered = _norm(user)
        is_hindi = bool(re.search(r"[\u0900-\u097f]", user)) or any(
            w in lowered for w in (
                "mujhe", "chahiye", "kaise", "kya kar sakte ho", "batao",
                "dhundho", "dhoondho", "gaadi", "yaad rakho",
            )
        )
        if intent["action"] == "help" and is_hindi:
            return ("Namaste! Mai DISHA hu, demo mode me chal rahi hu (koi AI "
                    "provider configured nahi hai). Mai truck dhundh sakti hu, "
                    "load dhundh sakti hu, aur aapki approval ke baad request ya "
                    "offer bana sakti hu. Try kijiye: 'Rourkela se Ranchi, "
                    "8 tonne ispat, kal'.")
        if intent["action"] == "track" and is_hindi:
            return ("Demo mode me live tracking available nahi hai. Mai truck "
                    "dhundhne, load dhundhne aur booking confirm karne me madad "
                    "kar sakti hu. Tracking ke liye sign in karke apna portal "
                    "dekhiye.")
        if intent["action"] == "chat" and is_hindi:
            return ("Samajh gayi. Madad ke liye route batayein, jaise 'Rourkela "
                    "se Ranchi', weight aur date ke saath, ya apni truck ke liye "
                    "'load dhundho' boliye.")
        if intent["action"] == "help":
            return ("I'm Disha, running in demo mode (no AI provider configured). "
                    "I can find trucks for a shipment, find loads for a truck, and "
                    "create requests/offers with your approval. Try: "
                    "'Rourkela se Ranchi, 8 ton industrial goods, kal'.")
        if intent["action"] == "track":
            return ("Live tracking is not available in demo mode. I can help you "
                    "find trucks, find loads, and create/confirm requests.")
        if intent["action"] == "chat":
            return ("I understood your message. To help, tell me a route like "
                    "'from Rourkela to Ranchi' with weight and date, or ask me to "
                    "'find loads' for your truck.")
        return intent.get("summary") or "OK"

    def complete_structured(self, system: str, user: str, schema: dict | None = None) -> dict:
        """Demo structured output is the deterministic plan itself.

        The structured waterfall passes the full intake prompt, whose
        "User request:" prefix and profile block poison the keyword
        planner (the word "request" alone flipped searches into creates).
        Extract just the user's message line, as the old fallback did."""
        msg = user or ""
        marker = "User request:"
        if marker in msg:
            msg = msg.split(marker, 1)[1]
        for sep in ("\n\n[[", "\n\nThe user's saved profile", "\n[["):
            if sep in msg:
                msg = msg.split(sep, 1)[0]
        return self.plan(msg.strip())

    # -- intent engine -----------------------------------------------------
    def plan(self, message: str) -> dict[str, Any]:
        text = _norm(message)
        intent: dict[str, Any] = {
            "action": "chat",
            "missing_fields": [],
            "summary": "",
            "provider": "demo",
        }

        # --- explicit commands -------------------------------------------
        if "remember that" in text or "yaad rakho" in text or "remember:" in text:
            idx = max(text.find("remember that"), text.find("yaad rakho"), text.find("remember:"))
            fact = text[idx:].split("remember", 1)[-1].lstrip(" :").strip()
            if fact:
                intent["action"] = "remember"
                intent["fact_text"] = fact
                intent["summary"] = f"Save memory: {fact}"
                return intent

        _vn = re.search(r"\b([A-Z]{2})\s?-?\s?(\d{2})\s?-?\s?([A-Z]{1,3})\s?-?\s?(\d{4})\b", message.upper())
        if _vn:
            intent["vehicle_number"] = "".join(_vn.groups())

        if (
            "counter offer" in text
            or "counteroffer" in text
            or "counter at" in text
            or "counter the offer" in text
        ):
            offer_id = _extract_any_id(text)
            price = _extract_budget(text)
            if not offer_id or not offer_id.startswith("OFF-") or price is None:
                intent["action"] = "counter_offer"
                intent["clarification"] = "Which offer should I counter, and at what price in rupees?"
                return intent
            intent["action"] = "counter_offer"
            intent["offer_id"] = offer_id
            intent["budget_inr"] = price
            intent["summary"] = f"Counter offer {offer_id} at ₹{int(price):,}"
            return intent

        if (
            "reject offer" in text
            or "decline offer" in text
            or "reject the offer" in text
            or "decline the offer" in text
        ):
            offer_id = _extract_any_id(text)
            if not offer_id or not offer_id.startswith("OFF-"):
                intent["action"] = "reject_offer"
                intent["clarification"] = "Which offer should I reject? Please give the offer id (e.g. OFF-XXXX)."
                return intent
            intent["action"] = "reject_offer"
            intent["offer_id"] = offer_id
            intent["summary"] = f"Reject offer {offer_id}"
            return intent

        if "accept offer" in text or "accept the offer" in text:
            offer_id = _extract_any_id(text)
            if not offer_id or not offer_id.startswith("OFF-"):
                intent["action"] = "accept_offer"
                intent["clarification"] = "Which offer should I accept? Please give the offer id (e.g. OFF-XXXX)."
                return intent
            intent["action"] = "accept_offer"
            intent["offer_id"] = offer_id
            intent["summary"] = f"Accept offer {offer_id}"
            return intent

        if "confirm request" in text or "confirm the request" in text or "confirm booking" in text:
            req_id = _extract_any_id(text)
            if not req_id or not req_id.startswith("REQ-"):
                intent["action"] = "confirm_request"
                intent["clarification"] = "Which request should I confirm? Please give the request id (e.g. REQ-XXXX)."
                return intent
            intent["action"] = "confirm_request"
            intent["request_id"] = req_id
            intent["summary"] = f"Confirm request {req_id}"
            return intent

        if "send offer" in text or "make an offer" in text or "offer on" in text:
            req_id = _extract_any_id(text)
            if not req_id or not req_id.startswith("REQ-"):
                intent["action"] = "send_offer"
                intent["clarification"] = "Which shipment/request should I make an offer on? Give the request id (e.g. REQ-XXXX)."
                return intent
            intent["action"] = "send_offer"
            intent["request_id"] = req_id
            price = _extract_budget(text)
            if price:
                intent["budget_inr"] = price
            intent["summary"] = f"Send offer on request {req_id}" + (f" at ₹{int(price):,}" if price else "")
            return intent

        _milestone_patterns = (
            (("pickup ho gaya", "pickup done", "picked up", "pickup complete"), "picked_up"),
            (("loading ho gaya", "load ho gaya", "loading done", "loaded the truck"), "loaded"),
            (("delivery complete", "delivery ho gaya", "delivered", "pahuch gaya", "pahunch gaya"), "delivered"),
        )
        _milestone_label = next(
            (label for keys, label in _milestone_patterns if any(k in text for k in keys)),
            None,
        )
        _milestone_generic = any(
            k in text for k in ("trip update", "update trip", "update my trip", "milestone")
        )
        if _milestone_label or _milestone_generic:
            if not _milestone_label:
                intent["action"] = "update_milestone"
                intent["clarification"] = "What update should I record for that trip, for example loaded, picked up, or delivered?"
                return intent
            trip_id = _extract_any_id(text)
            if not trip_id or not trip_id.startswith("TRIP-"):
                intent["action"] = "update_milestone"
                intent["milestone"] = _milestone_label
                intent["clarification"] = "Which trip should I update? Please give the trip id (e.g. TRIP-XXXX)."
                return intent
            intent["action"] = "update_milestone"
            intent["trip_id"] = trip_id
            intent["milestone"] = _milestone_label
            intent["summary"] = f"Record '{_milestone_label}' update on trip {trip_id}"
            return intent

        if "track" in text:
            intent["action"] = "track"
            intent["summary"] = "Tracking requested"
            return intent

        if "help" in text or "kya kar sakte ho" in text:
            intent["action"] = "help"
            return intent

        # --- explicit post-trip command (trucker) --------------------------
        if any(k in text for k in ("trip post", "post trip", "meri trip", "trip banao",
                                   "trip daalo", "trip create", "apni trip")):
            origin, destination = _find_location(text)
            if origin and origin == destination:
                # Single city mentioned: treat as origin for now; the
                # multi-turn merge assigns it correctly by direction words.
                destination = None
            weight = _extract_weight(text)
            date_ = _extract_date(text)
            vehicle = _extract_vehicle(text)
            budget = _extract_budget(text)
            missing = []
            if not origin:
                missing.append("origin")
            if not destination:
                missing.append("destination")
            intent["action"] = "create_trip"
            if origin:
                intent["origin"] = origin
            if destination:
                intent["destination"] = destination
            if weight is not None:
                intent["weight_tonnes"] = weight
            if date_:
                intent["pickup_date"] = date_
            if vehicle:
                intent["vehicle_type"] = vehicle
            if budget is not None:
                intent["budget_inr"] = budget
            if missing:
                intent["missing_fields"] = missing
                intent["clarification"] = (
                    "Loading kahan se hai? (Where is pickup?)"
                    if "origin" in missing
                    else "Delivery kahan tak hai? (Where is delivery?)"
                )
                return intent
            intent["summary"] = (
                f"Post trip {origin} → {destination} ({weight:g}t)"
                if weight is not None else f"Post trip {origin} → {destination}"
            )
            return intent

        # --- explicit create-request command ------------------------------
        if any(k in text for k in ("create a request", "create request", "new request",
                                   "shipment request", "request banao", "request create karo")):
            origin, destination = _find_location(text)
            weight = _extract_weight(text)
            date_ = _extract_date(text)
            vehicle = _extract_vehicle(text)
            goods = _extract_goods(text)
            budget = _extract_budget(text)
            missing = []
            if not origin:
                missing.append("origin")
            if not destination:
                missing.append("destination")
            if not weight:
                missing.append("weight_tonnes")
            if not date_:
                missing.append("pickup_date")
            intent["action"] = "create_request"
            if origin:
                intent["origin"] = origin
            if destination:
                intent["destination"] = destination
            if weight is not None:
                intent["weight_tonnes"] = weight
            if date_:
                intent["pickup_date"] = date_
            if vehicle:
                intent["vehicle_type"] = vehicle
            if goods:
                intent["goods"] = goods
            if budget is not None:
                intent["budget_inr"] = budget
            if missing:
                intent["missing_fields"] = missing
                intent["clarification"] = ("I need more details to create the request: " +
                                           ", ".join(missing) + ".")
                return intent
            intent["summary"] = f"Create shipment request {origin} → {destination} ({weight:g}t)"
            return intent

        # --- find truck vs find load -------------------------------------
        origin, destination = _find_location(text)
        weight = _extract_weight(text)
        date_ = _extract_date(text)
        vehicle = _extract_vehicle(text)
        goods = _extract_goods(text)
        budget = _extract_budget(text)

        is_transporter = any(k in text for k in (
            "load milega", "load chahiye", "find load", "return load",
            "empty truck", "meri gaadi", "load dhoondh", "load kahan",
            "meri truck", "truck kahan", "khali truck",
        )) or (
            # Generic load-seeking phrasing ("loads dhundho", "loads
            # dikhao") that the fixed keyword list kept missing, which
            # fell through to find_truck and looped on pickup questions.
            ("load" in text or "loads" in text)
            and not any(k in text for k in ("post load", "load post", "load bhejna", "request"))
            and any(k in text for k in ("dhundh", "dhoondh", "dikhao", "chahiye", "find", "show", "available", "milega", "kahan"))
        )

        action = "find_load" if is_transporter else "find_truck"

        intent["action"] = action
        if origin:
            intent["origin"] = origin
        if destination:
            intent["destination"] = destination
        if weight is not None:
            intent["weight_tonnes"] = weight
        if date_:
            intent["pickup_date"] = date_
        if vehicle:
            intent["vehicle_type"] = vehicle
        if goods:
            intent["goods"] = goods
        if budget is not None:
            intent["budget_inr"] = budget

        # Loads are searched from the transporter's current route: if only
        # one city is given, treat it as the origin (truck location).
        missing: list[str] = []
        if not origin and action == "find_truck":
            missing.append("origin")
        if not destination and action == "find_truck":
            missing.append("destination")
        if action == "find_load":
            if not origin:
                missing.append("origin")
            if not destination:
                missing.append("destination")
        # Weight and date are optional for find_truck — matching engine
        # scores them neutrally when missing. Don't block on them.
        if missing:
            intent["missing_fields"] = missing
            if "origin" in missing:
                intent["clarification"] = "Loading kahan se hai? (Where is pickup?)"
            elif "destination" in missing:
                intent["clarification"] = "Where is delivery (destination)?"
            elif "weight_tonnes" in missing:
                intent["clarification"] = "Kitna weight hai, tonnes mein? (Weight in tonnes?)"
            elif "pickup_date" in missing:
                intent["clarification"] = "Kab pickup chahiye? (Which pickup date?)"
            return intent

        summary_bits = []
        if origin:
            summary_bits.append(origin)
        if destination:
            summary_bits.append(f"to {destination}")
        if weight is not None:
            summary_bits.append(f"{weight:g} tonnes")
        if goods:
            summary_bits.append(goods)
        if date_:
            summary_bits.append(f"pickup {date_}")
        if budget is not None:
            summary_bits.append(f"budget ₹{int(budget):,}")
        intent["summary"] = f"{'Find loads for' if action == 'find_load' else 'Find trucks for'} " + ", ".join(summary_bits) if summary_bits else ""
        return intent
