"""Voice intake — speech-to-structured-request for Disha.

Flow (per user session):
  1. start(role, mode, language) creates a session ("guided" asks one field
     at a time; "freeform" parses one full utterance).
  2. turn(session_id, transcript) extracts slots from the transcript
     (deterministic regex baseline + LLM JSON extraction when a real
     provider is configured), advances the draft, and either asks the
     next question, or moves to confirmation.
  3. On spoken/button confirmation the request is committed (shipper:
     create shipment request; trucker: search the load database, then
     optionally make an offer on one of the found loads) and the result
     is returned for the UI to speak/render.

Language: sessions run in English or Hindi/Hinglish. Prompts,
confirmations and summaries are bilingual; the recognizers understand
Hinglish direction words (se/tak/ko), Hindi goods aliases, rupaye
budgets and Hindi number words ("load do", "paanch").

Everything is honest and labeled: demo mode uses the same deterministic
extractors as the demo provider, and every response reports the provider.
"""
from __future__ import annotations

import datetime as dt
import difflib
import io as _io
import json
import re
import time
import uuid
from typing import Any, Literal

import httpx

from . import events as events_mod
from .config import settings
from .context import clear_request_context, set_request_context
from .database import get_store
from .geo import load_cities, normalize_city_name
from .providers import (
    DemoProvider,
    complete_structured_with_waterfall,
    get_provider,
    synthesize_with_waterfall,
    transcribe_with_waterfall,
)
from .providers.demo import (
    _extract_budget,
    _extract_date,
    _extract_goods,
    _extract_vehicle,
    _extract_weight,
    LOCATIONS,
)
from .state import VoiceIntentPayload

Role = Literal["shipper", "trucker"]
Mode = Literal["guided", "freeform"]
Language = Literal["en", "hi", "od"]

# ---------------------------------------------------------------------------
# Slot definitions (English prompts + Hindi/Hinglish prompts)
# ---------------------------------------------------------------------------

# required slot -> (field label, English prompt)
SHIPPER_REQUIRED: dict[str, tuple[str, str]] = {
    "goods": ("goods", "What are you shipping? For example, steel or cement."),
    "origin": ("origin", "Where is pickup? From which city?"),
    "destination": ("destination", "Where is delivery? To which city?"),
    "weight_tonnes": ("weight_tonnes", "How much weight, in tonnes?"),
    "pickup_date": ("pickup_date", "When do you need pickup? Tomorrow, or a date like 15 December."),
}

SHIPPER_OPTIONAL: dict[str, tuple[str, str]] = {
    "vehicle_type": ("vehicle_type", "Any vehicle preference, like open body, container, or trailer?"),
    "budget_inr": ("budget_inr", "Do you have a budget for this move, in rupees?"),
    "dimensions": ("dimensions", "Any size or dimension of the cargo? For example, 12 foot coils."),
    "handling_instructions": ("handling_instructions", "Any loading or unloading instruction? For example, crane unloading."),
    "time_window": ("time_window", "Any pickup time window? For example, morning 8 to 11."),
}

TRUCKER_REQUIRED: dict[str, tuple[str, str]] = {
    "origin": ("origin", "Where is your truck right now?"),
    "destination": ("destination", "Where do you want to go?"),
}

TRUCKER_OPTIONAL: dict[str, tuple[str, str]] = {
    "pickup_date": ("pickup_date", "Any pickup date preference?"),
    "flexible_stops": ("flexible_stops", "Any intermediate stops you can accept on the way?"),
}

HI_PROMPTS: dict[str, str] = {
    "goods": "Kya bhejna hai? Jaise steel ya cement.",
    "origin": "Loading kahan se hai? Kaunse sheher se?",
    "destination": "Delivery kahan hai? Kaunse sheher tak?",
    "weight_tonnes": "Kitna weight hai, tonnes mein?",
    "pickup_date": "Kab pickup chahiye? Kal, ya koi date jaise 15 December.",
    "vehicle_type": "Kaunsa vehicle chahiye? Open body, container, ya trailer?",
    "budget_inr": "Budget kitna hai, rupees mein?",
    "dimensions": "Cargo ka size koi hai? Jaise 12 foot coils.",
    "handling_instructions": "Loading ya unloading ki koi instruction hai? Jaise crane se utarna hai.",
    "time_window": "Pickup ka koi time hai? Jaise subah 8 se 11.",
    "flexible_stops": "Raste me koi beech wala stop chalega kya?",
}

SLOT_LABELS: dict[str, str] = {
    "goods": "What you're shipping",
    "origin": "Pickup city",
    "destination": "Delivery city",
    "weight_tonnes": "Weight (tonnes)",
    "pickup_date": "Pickup date",
    "vehicle_type": "Vehicle type",
    "budget_inr": "Budget (₹)",
    "dimensions": "Dimensions",
    "handling_instructions": "Handling instructions",
    "time_window": "Pickup time window",
    "flexible_stops": "Flexible stops",
}

ODIA_PROMPTS: dict[str, str] = {
    "goods": "Kana pathaiba? Udaharan swarupe steel kimba cement.",
    "origin": "Uthapana kana thau? Keun sahara tharu?",
    "destination": "Pahaniba kana thau? Keun sahara paryanta?",
    "weight_tonnes": "Ojana kete tonne?",
    "pickup_date": "Kebe uthapana chahie? Aajana, kimba tarikha jepari 15 Disembar.",
    "vehicle_type": "Keun vehicle chahie? Open body, container, kimba trailer?",
    "budget_inr": "Budget kete tanka?",
}

# Odia yes/no affirmation words (romanized Odia + common English/India English)
YES_WORDS_ODIA = (
    "han", "han ji", "bilkula", "kara", "ho jae", "confirm", "approved",
    "thik", "thik ache", "ok", "okay", "done", "patha", "chalu kar",
)
NO_WORDS_ODIA = (
    "na", "na ki", "mat kara", "ruka", "cancel", "change", "restart",
    "bhula", "nahin", "chhodo", "start over", "puni tharu",
)

# English yes/no affirmation words
YES_WORDS = (
    "yes", "yep", "yeah", "yup", "correct", "confirm", "approved",
    "ok", "okay", "done", "proceed", "go ahead", "absolutely",
    # Hindi / Hinglish affirmations
    "haan", "haan ji", "ji haan", "theek hai", "bilkul", "sahi hai",
    "theek", "chalo", "carry on", "hmm",
)
NO_WORDS = (
    "no", "nope", "cancel", "stop", "change", "restart",
    "rewrite", "start over", "don't", "do not", "nah",
    # Hindi / Hinglish negations
    "nahi", "nahin", "na", "mat", "chhod", "ruko", "ruk jao",
    "mat karo", "galat", "galat hai", "cancel kar do",
)

# ---------------------------------------------------------------------------
# Hinglish vocabulary
# ---------------------------------------------------------------------------

GOODS_HI: dict[str, str] = {
    "ispat": "Steel",
    "loha": "Steel",
    "siment": "Cement",
    "koila": "Coal",
    "koyla": "Coal",
    "chawal": "Rice",
    "gehu": "Wheat",
    "gehun": "Wheat",
    "annaaj": "Grain",
    "khad": "Fertilizer",
    "kapda": "Textile",
    "kapde": "Textile",
    "machine": "Machinery",
    "lohe": "Iron",
}

GOODS_ODIA: dict[str, str] = {
    "ispa": "Steel",
    "selua": "Steel",
    "simanta": "Cement",
    "kol": "Coal",
    "chaula": "Rice",
    "gahu": "Wheat",
    "gahamu": "Wheat",
    "ana": "Grain",
    "sara": "Fertilizer",
    "kapada": "Textile",
    "yantra": "Machinery",
    "loha": "Iron",
}

NUM_WORDS: dict[str, int] = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
    "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "chhe": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10,
}

# Hindi numerals that are safe to interpret even on their own ("do" is
# excluded because it collides with the English verb "do").
HINDI_SAFE_NUMBERS: dict[str, int] = {
    "ek": 1, "teen": 3, "char": 4, "paanch": 5, "chhe": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10,
}

ODIA_NUMBERS: dict[str, int] = {
    "eka": 1, "dui": 2, "tini": 3, "chaari": 4, "pansa": 5,
    "chaha": 6, "sata": 7, "aatha": 8, "naua": 9, "dasha": 10,
}


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.strip().lower())


def _contains_word_phrase(text: str, phrases) -> bool:
    """Word-boundary phrase match. Substring matching made "booking"
    contain "ok" (false confirm) and "another" contain "no" (false
    cancel): a spoken confirmation must be a whole word/phrase."""
    tokens = set(re.findall(r"[a-z']+", text))
    padded = f" {text} "
    for phrase in phrases:
        if " " in phrase:
            if f" {phrase} " in padded:
                return True
        elif phrase in tokens:
            return True
    return False


def _is_yes(text: str, language: Language = "en") -> bool:
    t = _norm(text)
    if language == "od":
        return _contains_word_phrase(t, YES_WORDS_ODIA)
    return _contains_word_phrase(t, YES_WORDS)


def _is_no(text: str, language: Language = "en") -> bool:
    t = _norm(text)
    if language == "od":
        return _contains_word_phrase(t, NO_WORDS_ODIA)
    return _contains_word_phrase(t, NO_WORDS)


# ---------------------------------------------------------------------------
# Extraction
# ---------------------------------------------------------------------------

def _regex_extract(text: str, focus: str | None = None, language: Language = "en") -> dict[str, Any]:
    """Deterministic baseline extraction (same recognizers as demo planner).

    Direction-aware in English and Hinglish: "from <city>" / "<city> se"
    set origin; "to <city>" / "<city> tak|ko" set destination. When a
    single city is mentioned without a direction word, it is assigned to
    the slot currently being asked (`focus`), so a guided "from Kolkata"
    only fills origin instead of both cities.
    """
    text = _norm(text)
    out: dict[str, Any] = {}

    cands: list[tuple[int, str]] = []
    seen: set[str] = set()
    for key, canon in LOCATIONS.items():
        if key in seen:
            continue
        m = re.search(rf"\b{key}\b", text)
        if m:
            seen.add(key)
            cands.append((m.start(), canon))
    cands.sort()

    origin: str | None = None
    destination: str | None = None
    origin_pos: int | None = None

    for key, canon in LOCATIONS.items():
        if origin is None and re.search(rf"\bfrom\s+(?:a |an )?{key}\b", text):
            origin = canon
        if origin is None and re.search(rf"\b{key}\s+se\b", text):
            origin = canon
        if destination is None and re.search(rf"\bto\s+(?:a |an )?{key}\b", text):
            destination = canon
        if destination is None and re.search(rf"\b{key}\s+(?:tak|ko)\b", text):
            destination = canon

    if origin is None and cands:
        if focus == "destination" and len(cands) == 1:
            if destination is None:
                destination = cands[0][1]
            # else: a lone city spoken while asking destination only fills
            # destination; origin stays unset.
        else:
            origin = cands[0][1]
            origin_pos = cands[0][0]

    if origin is not None and origin_pos is None:
        for pos, canon in cands:
            if canon == origin:
                origin_pos = pos
                break

    if destination is None:
        for pos, canon in reversed(cands):
            if pos != origin_pos:
                destination = canon
                break

    if origin:
        out["origin"] = origin
    if destination:
        out["destination"] = destination

    weight = _extract_weight(text)
    if weight is not None:
        out["weight_tonnes"] = weight
    date_ = _extract_date(text)
    if date_:
        out["pickup_date"] = date_
    vehicle = _extract_vehicle(text)
    if vehicle:
        out["vehicle_type"] = vehicle
    goods = _extract_goods(text)
    if not goods:
        goods_dict = GOODS_ODIA if language == "od" else GOODS_HI
        for key, canon in goods_dict.items():
            if key in text:
                goods = canon
                break
    if goods:
        out["goods"] = goods
    budget = _extract_budget(text)
    if budget is None:
        m = re.search(r"(?:rupaye|rupay|rs)\s*(\d+(?:,\d{3})*)", text)
        if m:
            budget = float(m.group(1).replace(",", ""))
    if budget is not None:
        out["budget_inr"] = budget

    # Optional detail fields: cue-based extraction in freeform speech, and
    # the whole utterance when DISHA is asking that exact slot (guided).
    _dim = (
        re.search(r"(\d+\s*(?:x|by)\s*\d+(?:\s*(?:fit|feet|foot|ft|inch|in|m))?(?:\s*(?:x|by)\s*\d+(?:\s*(?:fit|feet|foot|ft|inch|in|m))?)?)", text)
        or re.search(r"(\d+\s*(?:foot|feet|ft|inch)\s+[a-z ]+?)(?:,|$)", text)
        or re.search(r"dimensions?\s*[:\-]?\s*([a-z0-9][a-z0-9 ,\-]{2,60})", text)
    )
    if _dim:
        out["dimensions"] = _dim.group(1).strip(" ,")
    elif focus == "dimensions" and text.strip():
        out["dimensions"] = text.strip(" ,")

    _handling = (
        re.search(r"((?:crane|forklift|manual (?:loading|unloading)|loading with [^.,]+|unloading with [^.,]+)[^.,]*)", text)
        or re.search(r"handling[^.:-]*[:\-]\s*([a-z0-9][a-z0-9 ,\-]{2,80})", text)
    )
    if _handling:
        out["handling_instructions"] = _handling.group(1).strip(" ,")
    elif focus == "handling_instructions" and text.strip():
        out["handling_instructions"] = text.strip(" ,")

    _window = (
        re.search(r"((?:morning|afternoon|evening|night)\s*\d{1,2}\s*(?:to|-)\s*\d{1,2}(?:\s*(?:am|pm))?)", text)
        or re.search(r"(\d{1,2}\s*(?:am|pm)?\s*(?:to|-)\s*\d{1,2}\s*(?:am|pm))", text)
        or re.search(r"time window\s*[:\-]?\s*([a-z0-9][a-z0-9 ,\-]{2,40})", text)
    )
    if _window:
        out["time_window"] = _window.group(1).strip(" ,")
    elif focus == "time_window" and text.strip():
        out["time_window"] = text.strip(" ,")

    _stops = re.search(r"(?:via|through|stops? at|stop at)\s+([a-z][a-z ,\-]{1,60})", text)
    if _stops:
        out["flexible_stops"] = _stops.group(1).strip(" ,")
    elif focus == "flexible_stops" and text.strip():
        out["flexible_stops"] = text.strip(" ,")

    return out


def _llm_json_extract(text: str, role: Role, language: Language) -> dict[str, Any] | None:
    """LLM structured extraction via the configured provider. Returns None
    when no real provider is available or parsing fails (caller falls back
    to the deterministic extractors)."""
    provider = get_provider()
    if provider.name == "demo":
        return None
    lang_hint = (
        "The user may speak Hinglish; interpret Hindi words like "
        "'se' (from), 'tak'/'ko' (to), 'kal' (tomorrow), 'parso' "
        "(day after tomorrow), 'aaj' (today)."
        if language == "hi"
        else "The user may speak Odia; interpret Odia words like "
        "'tharu' (from), 'paryanta' (to), 'aajana' (today), "
        "'naya' (tomorrow)."
        if language == "od"
        else ""
    )
    system = (
        "You extract logistics details from a spoken freight request. "
        "Return ONLY valid JSON with no prose and no markdown fences, using these keys: "
        "origin (city name), destination (city name), goods (item description), "
        "weight_tonnes (number), pickup_date (YYYY-MM-DD), vehicle_type, "
        "budget_inr (number), dimensions (cargo size), handling_instructions, "
        "time_window (pickup time window), flexible_stops, vehicle_number. "
        "Use null for anything not mentioned. "
        "Interpret relative dates: 'tomorrow', 'kal' = tomorrow; 'parso' = "
        "day after tomorrow; 'today', 'aaj' = today. " + lang_hint
    )
    user = f"User role: {role}\nSpoken request: {text}"
    try:
        raw = provider.complete(system, user).strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        return {k: v for k, v in data.items() if v is not None and v != ""}
    except Exception:
        return None


def extract_slots(text: str, role: Role, focus: str | None = None, language: Language = "en", _session=None) -> dict[str, Any]:
    """Merge LLM extraction over the deterministic baseline. LLM wins for
    free-text fields; both are normalized afterwards. When a session is
    passed, stamps which path actually extracted (honest provider label)."""
    merged = dict(_regex_extract(text, focus, language))
    llm = _llm_json_extract(text, role, language)
    _string_fields = {"origin", "destination", "goods", "vehicle_type", "pickup_date",
                      "dimensions", "handling_instructions", "time_window",
                      "flexible_stops", "vehicle_number"}
    if llm:
        if _session is not None:
            _session._extract_via = "llm"
        for k, v in llm.items():
            if k in merged and isinstance(v, (int, float)) and isinstance(merged[k], (int, float)):
                merged[k] = v
            elif k in _string_fields and v:
                # A correct LLM city beats a wrong regex city; previously
                # string fields never overrode the regex baseline.
                merged[k] = v
            elif k not in merged:
                merged[k] = v
    elif _session is not None:
        _session._extract_via = "demo" if get_provider().name == "demo" else "regex"
    if "weight_tonnes" in merged:
        try:
            merged["weight_tonnes"] = float(merged["weight_tonnes"])
        except (TypeError, ValueError):
            merged.pop("weight_tonnes", None)
    if "budget_inr" in merged:
        try:
            merged["budget_inr"] = float(merged["budget_inr"])
        except (TypeError, ValueError):
            merged.pop("budget_inr", None)
    if isinstance(merged.get("pickup_date"), str):
        m = re.search(r"(\d{4})-(\d{2})-(\d{2})", merged["pickup_date"])
        if m:
            merged["pickup_date"] = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return merged


def _extract_any_id(text: str) -> str | None:
    """Find a marketplace id like REQ-XXXX / OFF-XXXX / TRIP-XXXX."""
    m = re.search(r"\b(REQ|OFF|TRIP)-[A-Z0-9]{4,16}\b", text.upper())
    return m.group(0) if m else None


def _parse_load_index(text: str) -> int | None:
    """Parse a spoken load position: 'load two', 'number 3', 'do' etc."""
    t = _norm(text)
    m = re.search(r"\b(?:load|number|no\.?|num|#)\s*(\d{1,2})\b", t)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(?:load|number|no\.?|num)\s+([a-z]+)\b", t)
    if m and m.group(1) in NUM_WORDS:
        return NUM_WORDS[m.group(1)]
    m = re.search(r"\b(\d{1,2})\s*(?:load|number|no\.?|num)?\b", t)
    if m:
        return int(m.group(1))
    # bare Hindi number word (safe set only)
    m = re.fullmatch(r"(ek|teen|char|paanch|chhe|saat|aath|nau|das)", t)
    if m:
        return HINDI_SAFE_NUMBERS[m.group(1)]
    # bare Odia number word
    m = re.fullmatch(r"(eka|dui|tini|chaari|pansa|chaha|sata|aatha|naua|dasha)", t)
    if m:
        return ODIA_NUMBERS[m.group(1)]
    return None


# ---------------------------------------------------------------------------
# Session
# ---------------------------------------------------------------------------

def _server_role(user_id: str) -> str:
    """Return the role from the completed onboarding profile, or ''."""
    try:
        from .db.user_store import DishaUserStore

        profile = DishaUserStore().get_profile(user_id)
        if not profile or not profile.get("onboarding_completed"):
            return ""
        role = str(profile.get("role") or "").strip().lower()
        return "trucker" if role == "transporter" else role
    except Exception:
        return ""


class VoiceSession:
    def __init__(self, session_id: str, user_id: str, role: Role, mode: Mode, language: Language = "en", token: str | None = None):
        self.id = session_id
        self.user_id = user_id
        # Caller's JWT (memory only, refreshed every turn by the endpoint)
        # so guided commits work in Supabase mode instead of failing
        # tokenless with a 500.
        self.token = token
        self._field_attempts: dict[str, int] = {}
        self._confirm_attempts = 0
        self._extract_via: str | None = None
        self.last_seen = time.monotonic()
        self.role = role
        self.mode = mode
        self.language = language
        self.status: Literal["collecting", "confirming", "done"] = "collecting"
        self.phase: Literal["search", "offer"] = "search"
        self.draft: dict[str, Any] = {}
        self.required = dict(SHIPPER_REQUIRED if role == "shipper" else TRUCKER_REQUIRED)
        self.optional = dict(SHIPPER_OPTIONAL if role == "shipper" else TRUCKER_OPTIONAL)
        self.last_ask = ""
        self.last_field: str | None = None
        self.summary = ""
        self.result: dict[str, Any] | None = None
        self.created_at = time.monotonic()
        # offer sub-flow state (trucker)
        self.candidates: list[dict] = []
        self.offer_target: dict | None = None
        self.offer_price: float | None = None

    # -- helpers ----------------------------------------------------------
    def _prompt(self, field: str) -> str:
        if self.language == "hi":
            return HI_PROMPTS.get(field) or self.required.get(field, self.optional.get(field, ("", "")))[1]
        if self.language == "od":
            return ODIA_PROMPTS.get(field) or self.required.get(field, self.optional.get(field, ("", "")))[1]
        return self.required.get(field, self.optional.get(field, ("", "")))[1]

    def missing(self) -> list[str]:
        return [k for k in self.required if k not in self.draft]

    def filled(self) -> dict[str, Any]:
        return {k: v for k, v in self.draft.items() if v not in (None, "")}

    def _ask(self, field: str) -> str:
        self.last_field = field
        self.last_ask = self._prompt(field)
        self.status = "collecting"
        return self.last_ask

    def first_ask(self) -> str:
        missing = self.missing()
        if not missing:
            return self.confirm_prompt()
        return self._ask(missing[0])

    # -- prose builders (bilingual) --------------------------------------
    def _summary_bits(self) -> list[str]:
        f = self.filled()
        bits: list[str] = []
        if f.get("goods"):
            bits.append(str(f["goods"]))
        if f.get("origin") and f.get("destination"):
            bits.append(f"from {f['origin']} to {f['destination']}")
        if f.get("weight_tonnes"):
            bits.append(f"{f['weight_tonnes']:g} tonnes")
        if f.get("pickup_date"):
            bits.append(f"pickup {f['pickup_date']}")
        if f.get("budget_inr"):
            bits.append(f"budget ₹{int(f['budget_inr']):,}")
        if f.get("dimensions"):
            bits.append(str(f["dimensions"]))
        if f.get("handling_instructions"):
            bits.append(str(f["handling_instructions"]))
        if f.get("time_window"):
            bits.append(f"pickup window {f['time_window']}")
        if f.get("flexible_stops"):
            bits.append(f"flexible stops: {f['flexible_stops']}")
        return bits

    def confirm_prompt(self) -> str:
        self.status = "confirming"
        bits = self._summary_bits()
        if self.role == "shipper":
            if self.language == "hi":
                core = ", ".join(bits) if bits else "aapki request"
                self.summary = f"Aapki request taiyaar hai: {core}. Kya main post kar doon?"
            else:
                self.summary = (
                    "Your request: " + ", ".join(bits) + ". Shall I post it?"
                    if bits
                    else "Your request is ready. Shall I post it?"
                )
        else:
            if self.language == "hi":
                core = " ".join(bits) if bits else ""
                self.summary = f"Main loads dhoondh loon {core}? Kya dekhoon?"
            else:
                core = " ".join(bits) if bits else ""
                self.summary = ("I'll search loads " + core + ". Shall I look?") if core else "Shall I search loads for you?"
        return self.summary

    def offer_prompt(self) -> str:
        if self.language == "hi":
            return "Aap in mein se kisi ek load par offer kar sakte hain. Load number boliye, jaise 'load do'."
        return "You can make an offer on one of these loads. Say the load number, like 'load two'."

    def offer_price_prompt(self) -> str:
        if self.language == "hi":
            return "Kitne rupees ka offer karna hai?"
        return "What price would you like to offer, in rupees?"

    def offer_confirm_prompt(self) -> str:
        f = self.filled()
        target = self.offer_target or {}
        label = target.get("id", "the load")
        price = self.offer_price or 0
        if self.language == "hi":
            return f"Load {label} par ₹{int(price):,} ka offer bhej doon?"
        return f"Offer of ₹{int(price):,} on {label}. Shall I send it?"

    def offer_done_summary(self) -> str:
        offer = (self.result or {}).get("offer", {})
        oid = offer.get("id", "")
        if self.language == "hi":
            return f"Ho gaya. Aapka offer {oid} bhej diya gaya."
        return f"Done. Your offer {oid} was sent to the shipper."

    # -- turn handling ----------------------------------------------------
    def advance(self, transcript: str, confirm: bool = False) -> dict[str, Any]:
        self.last_seen = time.monotonic()
        provider_name = get_provider().name

        # --- offer sub-flow (trucker, after a search) --------------------
        if self.role == "trucker" and self.status == "done" and self.phase == "search":
            if _is_no(transcript, self.language):
                return self.response(provider_name)
            req_id = _extract_any_id(transcript)
            idx = _parse_load_index(transcript) if not req_id else None
            if idx is not None or req_id:
                target = None
                if req_id:
                    target = next((c for c in self.candidates if str(c.get("id", "")).upper() == req_id.upper()), None)
                    if target is None:
                        target = next(
                            (c for c in self.candidates if str(c.get("request_id", "")).upper() == req_id.upper()),
                            None,
                        )
                elif idx and 1 <= idx <= len(self.candidates):
                    target = self.candidates[idx - 1]
                if target is None:
                    return {
                        **self.response(provider_name),
                        "ask": (
                            "Mujhe woh load nahi mila. Load number boliye, jaise 'load do'."
                            if self.language == "hi"
                            else "I couldn't find that load. Say the load number, like 'load two'."
                        ),
                    }
                self.offer_target = target
                self.offer_price = None
                self.phase = "offer"
                self.status = "collecting"
                self.last_field = None
                ask = self.offer_price_prompt()
                self.last_ask = ask
                return {**self.response(provider_name), "ask": ask}
            if transcript.strip():
                return {
                    **self.response(provider_name),
                    "ask": (
                        "Load number boliye, ya 'nahi' boliye."
                        if self.language == "hi"
                        else "Say the load number, or say no."
                    ),
                }
            return self.response(provider_name)

        if self.role == "trucker" and self.phase == "offer":
            if self.offer_price is None:
                extracted = extract_slots(transcript, self.role, focus=None, language=self.language, _session=self)
                price = extracted.get("budget_inr")
                if price is None and transcript.strip():
                    # allow a bare number to be the price
                    m = re.search(r"(\d+(?:,\d{3})*(?:\.\d+)?)", transcript)
                    if m:
                        price = float(m.group(1).replace(",", ""))
                if price is None:
                    ask = self.offer_price_prompt()
                    self.last_ask = ask
                    return {**self.response(provider_name), "ask": ask}
                self.offer_price = price
                self.status = "confirming"
                ask = self.offer_confirm_prompt()
                self.last_ask = ask
                self.summary = ask
                return {**self.response(provider_name), "ask": ask, "summary": ask}
            # price is set -> awaiting confirmation (negation checked first:
            # "no, don't send, ok?" must cancel, not commit)
            if confirm:
                return self.commit_offer(provider_name)
            if _is_no(transcript, self.language):
                self.offer_price = None
                self._confirm_attempts = 0
                self.phase = "search"
                self.status = "done"
                ask = self.offer_prompt()
                self.last_ask = ask
                return {**self.response(provider_name), "ask": ask}
            if _is_yes(transcript, self.language):
                return self.commit_offer(provider_name)
            self._confirm_attempts += 1
            if self._confirm_attempts >= 3:
                self._confirm_attempts = 0
                self.offer_price = None
                self.phase = "search"
                self.status = "done"
                ask = self.offer_prompt()
                self.last_ask = ask
                return {**self.response(provider_name), "ask": ask}
            return {
                **self.response(provider_name),
                "ask": (
                    "Kripya haan ya nahi boliye."
                    if self.language == "hi"
                    else "Please say yes to send the offer, or no to cancel."
                ),
            }

        if self.status == "done":
            return self.response(provider_name)

        if self.status == "confirming":
            _toks = set(re.findall(r"[a-z']+", _norm(transcript)))
            # Slot correction ("change destination to Patna") edits that one
            # field and re-asks; it must not wipe the whole draft.
            if transcript.strip() and (_toks & {"change", "badlo", "correct", "sudharo", "update", "nahi"}):
                _edited = extract_slots(transcript, self.role, focus=None, language=self.language, _session=self)
                _updated = False
                for _k, _v in _edited.items():
                    if _k in self.required or _k in self.optional:
                        self.draft[_k] = _v
                        _updated = True
                if _updated:
                    self._confirm_attempts = 0
                    ask = self.confirm_prompt()
                    self.summary = ask
                    return {**self.response(provider_name), "ask": ask, "summary": ask}
            if confirm:
                return self.commit(provider_name)
            if _is_no(transcript, self.language):
                self.draft = {}
                self._confirm_attempts = 0
                self.status = "collecting"
                ask = (
                    "Theek hai, shuru se karte hain. " + self.first_ask()
                    if self.language == "hi"
                    else "Okay, let's start over. " + self.first_ask()
                )
                return {**self.response(provider_name), "ask": ask}
            if _is_yes(transcript, self.language):
                return self.commit(provider_name)
            self._confirm_attempts += 1
            if self._confirm_attempts >= 3:
                self._confirm_attempts = 0
                self.draft = {}
                self.status = "collecting"
                ask = (
                    "Theek hai, shuru se karte hain. " + self.first_ask()
                    if self.language == "hi"
                    else "Okay, let's start over. " + self.first_ask()
                )
                return {**self.response(provider_name), "ask": ask}
            return {
                **self.response(provider_name),
                "ask": (
                    "Kripya haan ya nahi boliye."
                    if self.language == "hi"
                    else "Please say yes to post it, or no to start over."
                ),
            }

        # collecting
        _asked_field = self.last_field
        extracted = extract_slots(transcript, self.role, focus=self.last_field, language=self.language, _session=self)
        for k, v in extracted.items():
            if k in self.required or k in self.optional:
                self.draft[k] = v
                self._field_attempts.pop(k, None)

        # Attempt cap: an unrecognized answer (unknown city) must not loop
        # the same question forever. Bail out to typed input after 3 misses.
        if not extracted and _asked_field:
            self._field_attempts[_asked_field] = self._field_attempts.get(_asked_field, 0) + 1
            if self._field_attempts[_asked_field] >= 3:
                self._field_attempts[_asked_field] = 0
                _label = SLOT_LABELS.get(_asked_field, _asked_field)
                ask = (
                    f"Samajh nahi payi. {_label} likh kar bhej dijiye, ya dobara dheere boliye."
                    if self.language == "hi"
                    else f"I could not understand that. Please type the {_label}, or say it again slowly."
                )
                self.last_ask = ask
                return {**self.response(provider_name), "ask": ask}

        missing = self.missing()
        if not missing:
            ask = self.confirm_prompt()
            return {**self.response(provider_name), "ask": ask, "summary": self.summary}

        if self.mode == "freeform":
            labels = ", ".join(SLOT_LABELS.get(m, m) for m in missing)
            self.status = "collecting"
            self.last_field = None
            if self.language == "hi":
                self.last_ask = f"Mujhe abhi bhi chahiye: {labels}. Yeh boliye."
            else:
                self.last_ask = f"I still need: {labels}. Please say them."
            return {**self.response(provider_name), "ask": self.last_ask}

        ask = self._ask(missing[0])
        return {**self.response(provider_name), "ask": ask}

    def commit(self, provider_name: str) -> dict[str, Any]:
        verified = _server_role(self.user_id)
        if verified != self.role:
            self.status = "collecting"
            self.last_ask = (
                "Please complete role onboarding before I can write. "
                "Your saved account role does not match this voice session."
            )
            return {**self.response(provider_name), "ask": self.last_ask,
                    "error": "role_verification_required"}
        f = self.filled()
        store = get_store(self.token)
        events = events_mod.EventStore()
        if self.role == "shipper":
            payload = {
                "shipper_user_id": self.user_id,
                "origin": f.get("origin"),
                "destination": f.get("destination"),
                "goods": f.get("goods", ""),
                "weight_tonnes": f.get("weight_tonnes"),
                "vehicle_type": f.get("vehicle_type", ""),
                "pickup_date": f.get("pickup_date", ""),
                "dimensions": f.get("dimensions", ""),
                "handling_instructions": f.get("handling_instructions", ""),
                "time_window": f.get("time_window", ""),
                "budget_inr": f.get("budget_inr"),
            }
            # Standard write path: same validated marketplace tool as chat
            # (role gate, duplicate/idempotency handling, ownership).
            from .tools.registry import get_tool as _get_tool

            set_request_context(self.user_id, self.token or "")
            try:
                tool_result = _get_tool("create_shipment_request").run(store, payload)
            finally:
                clear_request_context()
            if not tool_result.ok:
                self.status = "collecting"
                self.last_ask = (
                    f"I could not post that request: {tool_result.error}. "
                    "Please tell me the missing or corrected detail."
                )
                return {**self.response(provider_name), "ask": self.last_ask, "error": "write_failed"}
            request = tool_result.data["row"]
            self.status = "done"
            self.phase = "search"
            self.result = {"type": "request_created", "request": request}
            events.append(self.id, self.user_id, "voice_intake", "request_created",
                         f"voice request {request.get('id')} {request.get('origin_city')}->{request.get('destination_city')}")
        else:
            intent = {
                "origin": f.get("origin"),
                "destination": f.get("destination"),
                "pickup_date": f.get("pickup_date", ""),
            }
            rows = store.search_pending_requests(f.get("origin", ""), f.get("destination", ""))
            from .tools.matching import rank_candidates
            candidates = rank_candidates(rows, intent, "find_load",
                                         is_demo=getattr(store, "is_demo_store", True))
            self.candidates = candidates
            self.status = "done"
            self.phase = "search"
            self.result = {
                "type": "load_search",
                "candidates": candidates[:5],
                "count": len(candidates),
            }
            events.append(self.id, self.user_id, "voice_intake", "load_search",
                         f"voice load search {f.get('origin')}->{f.get('destination')} ({len(candidates)} results)")
        self.summary = self._done_summary()
        return self.response(provider_name)

    def commit_offer(self, provider_name: str) -> dict[str, Any]:
        verified = _server_role(self.user_id)
        if verified != "trucker":
            self.status = "collecting"
            self.last_ask = (
                "Please complete trucker onboarding before I can send an offer. "
                "Your saved account role does not match this voice session."
            )
            return {**self.response(provider_name), "ask": self.last_ask,
                    "error": "role_verification_required"}
        target = self.offer_target or {}
        store = get_store(self.token)
        events = events_mod.EventStore()
        # Standard write path: same validated marketplace tool as chat
        # (role gate, request exists-and-pending check, trip ownership).
        from .tools.registry import get_tool as _get_tool

        set_request_context(self.user_id, self.token or "")
        try:
            tool_result = _get_tool("create_transporter_offer").run(store, {
                "request_id": str(target.get("id") or target.get("request_id") or "").upper(),
                "trip_id": target.get("trip_id"),
                "price_inr": self.offer_price,
            })
        finally:
            clear_request_context()
        if not tool_result.ok:
            self.offer_price = None
            self.phase = "search"
            self.status = "done"
            self.summary = f"I could not send that offer: {tool_result.error}"
            return {**self.response(provider_name), "summary": self.summary, "error": "write_failed"}
        row = tool_result.data["row"]
        self.status = "done"
        self.phase = "offer"
        self.result = {"type": "offer_created", "offer": row}
        self.summary = self.offer_done_summary()
        events.append(self.id, self.user_id, "voice_intake", "offer_created",
                     f"voice offer {row.get('id')} on {row.get('request_id')} at ₹{row.get('price_inr')}")
        return self.response(provider_name)

    def _done_summary(self) -> str:
        if self.role == "shipper" and self.result:
            r = self.result.get("request", {})
            if self.language == "hi":
                return (f"Ho gaya. Aapki request {r.get('id')} post ho gayi: "
                        f"{r.get('goods') or 'goods'} {r.get('origin_city')} se "
                        f"{r.get('destination_city')}. Shipper portal mein dikhegi.")
            return (f"Done. Your request {r.get('id')} is posted: "
                    f"{r.get('goods') or 'goods'} from {r.get('origin_city')} to "
                    f"{r.get('destination_city')}. You'll see it in the shipper portal.")
        count = (self.result or {}).get("count", 0)
        if self.language == "hi":
            return f"Ho gaya. Mujhe aapke route par {count} load mile. Dobara search ke liye restart boliye."
        return f"Done. I found {count} load{'s' if count != 1 else ''} on your route. Say restart to search again."

    def response(self, provider_name: str) -> dict[str, Any]:
        # Honest stamp: when extraction fell back to the deterministic
        # regex (or demo), say so instead of claiming the configured LLM.
        if getattr(self, "_extract_via", None) in ("regex", "demo"):
            provider_name = self._extract_via
        resp: dict[str, Any] = {
            "session_id": self.id,
            "role": self.role,
            "mode": self.mode,
            "language": self.language,
            "status": self.status,
            "phase": self.phase,
            "field": self.last_field,
            "filled": self.filled(),
            "missing": self.missing() if self.status != "done" else [],
            "summary": self.summary or None,
            "result": self.result,
            "provider": provider_name,
            "demo_mode": settings.demo_mode,
        }
        if (
            self.role == "trucker"
            and self.status == "done"
            and self.phase == "search"
            and self.result and self.result.get("type") == "load_search"
        ):
            resp["offer_prompt"] = self.offer_prompt()
        return resp


# ---------------------------------------------------------------------------
# Store
# ---------------------------------------------------------------------------

class VoiceSessionStore:
    def __init__(self, ttl_seconds: float = 1800, max_sessions: int = 50):
        self._sessions: dict[str, VoiceSession] = {}
        self.ttl = ttl_seconds
        self.max = max_sessions

    def new(self, user_id: str, role: Role, mode: Mode, language: Language = "en", token: str | None = None) -> VoiceSession:
        self._expire()
        sid = f"vsi-{uuid.uuid4().hex[:12]}"
        session = VoiceSession(sid, user_id, role, mode, language, token=token)
        self._sessions[sid] = session
        if len(self._sessions) > self.max:
            oldest = min(self._sessions, key=lambda k: self._sessions[k].created_at)
            self._sessions.pop(oldest, None)
        return session

    def get(self, session_id: str, user_id: str | None = None) -> VoiceSession | None:
        """Fetch a session. When user_id is given the session is only
        returned if it belongs to that user (strict isolation)."""
        self._expire()
        session = self._sessions.get(session_id)
        if session is None:
            return None
        if user_id is not None and session.user_id != user_id:
            return None
        session.last_seen = time.monotonic()
        return session

    def drop(self, session_id: str) -> None:
        self._sessions.pop(session_id, None)

    def _expire(self) -> None:
        now = time.monotonic()
        # Sliding expiry from last activity, not creation: an active guided
        # conversation must not die at 30 minutes from its start.
        stale = [k for k, s in self._sessions.items() if now - getattr(s, "last_seen", s.created_at) > self.ttl]
        for k in stale:
            self._sessions.pop(k, None)


# ===========================================================================
# Voice-to-Action pipeline (Phase 3)
# ===========================================================================

VALID_VOICE_ACTIONS = ("create_load", "find_loads", "place_bid", "confirm_booking", "check_status")

REQUIRED_FIELDS: dict[str, list[str]] = {
    "create_load": ["origin", "destination", "material", "weight_tons"],
    "find_loads": ["origin", "destination"],
    "place_bid": ["request_id", "offered_rate_inr"],
    "confirm_booking": ["request_id"],
    "check_status": [],
}

_FOLLOW_UP_QUESTIONS: dict[str, str] = {
    "origin": "Where is pickup? From which city?",
    "destination": "Where is delivery? To which city?",
    "material": "What are you shipping?",
    "weight_tons": "How much weight, in tonnes?",
    "request_id": "Which load or request id? (e.g. REQ-XXXX)",
    "offered_rate_inr": "What price would you like to offer, in rupees?",
    "action": "What would you like to do? Create a load, find loads, place a bid, confirm a booking, or check status?",
}


class VoiceCommandError(RuntimeError):
    """User-facing voice command error (surfaced as HTTP 422)."""


class SttUnavailable(VoiceCommandError):
    """No speech-to-text provider could transcribe the audio."""


# ---------------------------------------------------------------------------
# STT waterfall
# ---------------------------------------------------------------------------

def _stt_text_from_json(data: Any) -> str:
    if isinstance(data, dict):
        return str(data.get("transcript") or data.get("text") or "")
    if isinstance(data, str):
        return data
    return ""


def transcribe_audio(audio_bytes: bytes, filename: str = "audio.webm", language: str = "en") -> tuple[str, str]:
    """STT waterfall via configurable provider chain.

    Returns (text, stt_provider). Raises `SttUnavailable` when no provider
    can transcribe — the client should send a transcript instead.

    The caller's language is threaded through (the previous code read a
    non-existent settings.default_language, forcing English STT for Hindi
    and Odia speakers)."""
    lang = str(language or "en").strip().lower().split("-")[0].split("_")[0]
    if lang not in ("en", "hi", "od"):
        lang = "en"
    return transcribe_with_waterfall(audio_bytes, filename, lang)


# ---------------------------------------------------------------------------
# Domain text normalizer
# ---------------------------------------------------------------------------

_NUM_WORDS: dict[str, int] = {
    "ek": 1, "do": 2, "teen": 3, "char": 4, "paanch": 5, "chhe": 6,
    "saat": 7, "aath": 8, "nau": 9, "das": 10,
    "gyaarah": 11, "barah": 12, "terah": 13, "chaudah": 14, "pandrah": 15,
    "solah": 16, "satrah": 17, "atharah": 18, "unnees": 19, "bees": 20,
    "tis": 30, "chalis": 40, "pachas": 50, "pachaas": 50, "pachhas": 50,
    "saath": 60, "sattar": 70,
    "assi": 80, "nabbe": 90,
    # Odia number words
    "eka": 1, "dui": 2, "tini": 3, "chaari": 4, "pansa": 5,
    "chaha": 6, "sata": 7, "aatha": 8, "naua": 9, "dasha": 10,
}

_MULTIPLIERS: dict[str, int] = {"sau": 100, "hazaar": 1000, "hazar": 1000, "lakh": 100000, "laakh": 100000}

_TRUCK_UNIT_ALIASES: dict[str, str] = {
    "chakka": "wheeler",
    "chhakka": "wheeler",
    "wheeler": "wheeler",
}


def _replace_indic_number_words(text: str) -> str:
    """'bees ton' -> '20 ton', 'paanch sau' -> '500', 'do hazaar bees' -> 2020."""
    tokens = text.split()
    out: list[Any] = []
    i = 0
    n = len(tokens)
    while i < n:
        tok = tokens[i].strip(".,")
        low = tok.lower()
        if low in _MULTIPLIERS:
            if out and isinstance(out[-1], int):
                out.append(out.pop() * _MULTIPLIERS[low])
            else:
                out.append(_MULTIPLIERS[low])
            i += 1
            continue
        if low in _NUM_WORDS:
            nxt = tokens[i + 1].strip(".,").lower() if i + 1 < n else ""
            val = _NUM_WORDS[low]
            if nxt in _MULTIPLIERS:
                out.append(val * _MULTIPLIERS[nxt])
                i += 2
            else:
                out.append(val)
                i += 1
            continue
        out.append(tokens[i])
        i += 1
    # Merge adjacent place-value numbers ("do hazaar bees" -> 2020,
    # "do sau bees" -> 220), never "2000 20".
    merged: list[Any] = []
    for x in out:
        if (
            isinstance(x, int)
            and merged
            and isinstance(merged[-1], int)
            and merged[-1] > x
            and merged[-1] % 10 == 0
        ):
            merged[-1] += x
        else:
            merged.append(x)
    return " ".join(str(x) if isinstance(x, int) else x for x in merged)


def _city_alias_replacer() -> list[tuple[str, str]]:
    aliases = sorted(
        ((a, canon) for a, canon in load_cities().items()),
        key=lambda kv: len(kv[0]),
        reverse=True,
    )
    return [(a, canon) for a, canon in aliases if len(a) >= 3]


def normalize_freight_transcript(text: str) -> str:
    """Normalize spoken Indian freight terms before LLM extraction.

    - phonetic city/corridor spellings -> canonical names (cities.json)
    - Indian number words -> digits ("bees ton" -> "20 ton")
    - freight units & truck types ("12 chakka" -> "12_wheeler",
      "trailer" -> "trailer_40ft")
    - Hindi goods aliases ("ispat" -> "steel")
    - Odia goods aliases ("ispa" -> "Steel")
    """
    if text is None:
        return None
    if not isinstance(text, str):
        return str(text)
    t = " ".join(text.strip().lower().split())

    for alias, canon in _city_alias_replacer():
        if alias.isascii():
            t = re.sub(rf"\b{re.escape(alias)}\b", canon, t)
        else:
            # Devanagari vowel signs are not \w in Python re, so \b never
            # matches around Hindi-script city names. Use explicit
            # separator boundaries instead (start/end or punctuation/space).
            t = re.sub(
                rf"(^|[\s,.;:!?]){re.escape(alias)}(?=$|[\s,.;:!?])",
                rf"\g<1>{canon}",
                t,
            )

    # STT freight-word mishears: "find notes" is almost always "find loads"
    # in this app (users ask DISHA for loads, not documents). Only correct
    # when a freight intent verb is present, so genuine "notes" talk in
    # other contexts is untouched.
    _freight_verbs = (
        "find", "show", "dikhao", "dhundh", "chahiye", "available", "batao", "bataiye",
    )
    if any(v in t for v in _freight_verbs):
        t = re.sub(r"\bnotes\b", "loads", t)
        t = re.sub(r"\bnote\b", "load", t)

    # Fuzzy pass for voice misspellings that are not in the alias table
    # (e.g. "raurkela", "ranachi"). Conservative cutoff so ordinary Hindi
    # words are not mangled into city names.
    _cities_now = load_cities()
    _fuzzy_keys = [k for k in _cities_now if len(k) >= 5 and " " not in k]
    _tokens = t.split(" ")
    for _idx, _tok in enumerate(_tokens):
        _clean = _tok.strip(".,!?;:")
        if len(_clean) >= 5 and _clean.isalpha() and _clean not in _cities_now:
            _hit = difflib.get_close_matches(_clean, _fuzzy_keys, n=1, cutoff=0.85)
            if _hit:
                _tokens[_idx] = _cities_now[_hit[0]]
    t = " ".join(_tokens)

    t = _replace_indic_number_words(t)

    for chakka, wheeler in _TRUCK_UNIT_ALIASES.items():
        t = re.sub(rf"\b(\d{{1,3}})\s*{re.escape(chakka)}s?\b", r"\1_" + wheeler, t)
    t = re.sub(r"\btrailer\b(?!_40ft)", "trailer_40ft", t)

    for key, canon in GOODS_HI.items():
        t = re.sub(rf"\b{re.escape(key)}\b", canon, t)
    for key, canon in GOODS_ODIA.items():
        t = re.sub(rf"\b{re.escape(key)}\b", canon, t)
    return t


# ---------------------------------------------------------------------------
# Strict intent extraction
# ---------------------------------------------------------------------------

VOICE_INTENT_SCHEMA_HINT = {
    "role": '"shipper"|"trucker"|"unknown"',
    "action": '"create_load"|"find_loads"|"place_bid"|"confirm_booking"|"check_status"',
    "origin": "string|null",
    "destination": "string|null",
    "material": "string|null",
    "weight_tons": "number|null",
    "truck_type": "string|null",
    "offered_rate_inr": "number|null",
    "request_id": "string|null",
    "summary": "string",
}

VOICE_INTENT_PROMPT = """You are Disha, a logistics operations agent. Extract a structured voice command from a spoken freight request (Hindi/Hinglish/Odia/Indian English). Return ONLY a JSON object matching this schema:
{schema}
Action meanings:
- create_load: shipper wants to post a new shipment/load request.
- find_loads: trucker wants to search available loads on a route.
- place_bid: trucker wants to make an offer on a specific load/request.
- confirm_booking: shipper confirms an existing booking/request.
- check_status: user asks about their requests/offers status.
Rules:
- "se" means from (origin); "tak"/"ko" mean to (destination); "kal" = tomorrow; "parso" = day after tomorrow; "aaj" = today.
- Interpret Indian number words ("bees" = 20) and freight units ("12 chakka" = 12_wheeler, "trailer" = trailer_40ft).
- Weight is in tonnes.
- If the role cannot be determined set "role": "unknown".
- Leave unknown fields null. The "summary" is a one-sentence human-readable summary.
Never add fields beyond this schema."""


def _as_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def _required_fields(payload: VoiceIntentPayload) -> list[str]:
    return [
        f for f in REQUIRED_FIELDS.get(payload.action, [])
        if getattr(payload, f) in (None, "", 0)
    ]


def _dedupe_cities(payload: VoiceIntentPayload) -> VoiceIntentPayload:
    """A single mentioned city is often assigned to both origin and
    destination by the deterministic extractor. For freight a same-city
    route is meaningless, so treat the destination as unstated."""
    if (
        payload.origin
        and payload.destination
        and payload.origin.strip().lower() == payload.destination.strip().lower()
    ):
        payload.destination = None
        payload.missing_fields = _required_fields(payload)
    return payload


_STATUS_KEYWORDS = ("status", "kitni", "kahan hai", "update", "progress", "hisaab")

# Voice command shortcuts — single-utterance triggers for every major feature,
# so a driver or shipper can run the whole app by voice without touching the
# screen. Each maps to (action, role, hint) handled like a normal intent.
_VOICE_SHORTCUTS = (
    # status / overview
    (("my status", "check status", "kitni requests", "requests ki status", "hisaab", "update"), "check_status", None, "Here's your status."),
    # role switching
    (("switch to trucker", "i am a trucker", "trucker mode", "driver mode"), None, "trucker", "Switched to trucker mode. What would you like to do — find loads or place a bid?"),
    (("switch to shipper", "i am a shipper", "shipper mode"), None, "shipper", "Switched to shipper mode. What would you like to do — create a load or check your requests?"),
    # create load
    (("new shipment", "create load", "post a load", "list a load", "naya load", "naya shipment"), "create_load", "shipper", "Let's create a new load. Tell me what you're shipping and where from and to."),
    # find loads
    (("find loads", "search loads", "loads available", "kahan load", "load dhoondo"), "find_loads", "trucker", "I'll search for loads on your route. Where are you and where do you want to go?"),
    # place bid / offer
    (("place bid", "make offer", "send offer", "bolo rate", "offer lagao"), "place_bid", "trucker", "Which load do you want to bid on, and at what rate?"),
    # confirm booking
    (("confirm booking", "approve load", "yes confirm", "confirm it", "haan confirm"), "confirm_booking", "shipper", "Which request should I confirm?"),
    # cancel / start over
    (("cancel", "start over", "restart", "abort", "chhod do", "ruko"), "cancel", None, "Cancelled. Starting fresh — what would you like to do?"),
)


def _match_voice_shortcut(text: str) -> tuple[str | None, str | None, str | None] | None:
    """Check if the utterance is a voice command shortcut. Returns
    (action, role_hint, spoken_reply) or None."""
    tl = text.strip().lower()
    for triggers, action, role_hint, reply in _VOICE_SHORTCUTS:
        for t in triggers:
            if t in tl:
                return (action, role_hint, reply)
    return None


def _apply_profile_to_payload(payload: VoiceIntentPayload, profile: dict | None) -> dict:
    """Auto-fill unstated voice-command fields from the onboarding profile.

    Returns {field: value} for everything filled so the caller can confirm
    the assumption explicitly in its reply. Never overwrites what the user
    actually said.
    """
    filled: dict = {}
    if not profile or not isinstance(profile, dict):
        return filled
    role = profile.get("role")
    base = str(profile.get("base_city") or "").strip()
    cargo = str(profile.get("cargo_or_truck_type") or "").strip()
    capacity = profile.get("typical_capacity_tons")

    if payload.action in ("create_load", "find_loads") and not payload.origin and base:
        payload.origin = base
        filled["origin"] = base
    if payload.action == "create_load":
        if not payload.material and cargo and role == "shipper":
            payload.material = cargo
            filled["material"] = cargo
        if not payload.weight_tons and capacity:
            payload.weight_tons = float(capacity)
            filled["weight_tons"] = capacity
    if payload.action == "find_loads" and not payload.truck_type and cargo and role == "trucker":
        payload.truck_type = cargo
        filled["truck_type"] = cargo
    payload.missing_fields = _required_fields(payload)
    return filled


def _profile_assumption_note(filled: dict) -> str:
    if not filled:
        return ""
    bits = ", ".join(f"{k.replace('_', ' ')}={v}" for k, v in filled.items())
    return f" Using your saved profile: {bits}. Correct me anytime."


_ACTION_PLAN_TO_VOICE = {
    "create_request": "create_load",
    "send_offer": "place_bid",
    "confirm_request": "confirm_booking",
    "find_load": "find_loads",
}

_ROLE_ACTION_PLAN_TO_VOICE = {
    "shipper": {
        "create_request": "create_load",
        "find_truck": "create_load",
        "confirm_request": "confirm_booking",
    },
    "trucker": {
        "find_load": "find_loads",
        "send_offer": "place_bid",
    },
}


def _voice_payload_from_plan(plan: dict, role_hint: str | None, language: str = "en") -> VoiceIntentPayload:
    role = role_hint if role_hint in ("shipper", "trucker") else "unknown"
    role_map = _ROLE_ACTION_PLAN_TO_VOICE.get(role, {})
    action = role_map.get(plan.get("action")) or _ACTION_PLAN_TO_VOICE.get(plan.get("action"))
    action_missing = action is None
    payload = VoiceIntentPayload(
        role=role,
        action=action or "check_status",
        language=language,
        origin=_clean_str(plan.get("origin")),
        destination=_clean_str(plan.get("destination")),
        material=_clean_str(plan.get("goods")),
        weight_tons=_as_float(plan.get("weight_tonnes")),
        truck_type=_clean_str(plan.get("vehicle_type")),
        offered_rate_inr=_as_float(plan.get("budget_inr")),
        request_id=_clean_str(plan.get("request_id")),
        summary=_clean_str(plan.get("summary")) or "",
    )
    missing = _required_fields(payload)
    if action_missing and "action" not in missing:
        missing = ["action"] + missing
    payload.missing_fields = missing
    return _dedupe_cities(payload)


def _voice_payload_from_dict(data: dict, role_hint: str | None, language: str = "en") -> VoiceIntentPayload:
    role = str(data.get("role") or role_hint or "unknown").lower()
    if role not in ("shipper", "trucker", "unknown"):
        role = "unknown"
    action = str(data.get("action") or "check_status").lower()
    if action not in VALID_VOICE_ACTIONS:
        action = "check_status"
    origin = _clean_str(data.get("origin"))
    destination = _clean_str(data.get("destination"))
    payload = VoiceIntentPayload(
        role=role,
        action=action,
        language=language,
        origin=normalize_city_name(origin) or origin,
        destination=normalize_city_name(destination) or destination,
        material=_clean_str(data.get("material")),
        weight_tons=_as_float(data.get("weight_tons")),
        truck_type=_clean_str(data.get("truck_type")),
        offered_rate_inr=_as_float(data.get("offered_rate_inr")),
        request_id=_clean_str(data.get("request_id")),
        summary=_clean_str(data.get("summary")) or "",
    )
    payload.missing_fields = _required_fields(payload)
    return _dedupe_cities(payload)


def _apply_direction_words(payload: VoiceIntentPayload, text: str) -> VoiceIntentPayload:
    """Assign a lone extracted city to the slot the user actually pointed
    at. Extractors default a single city to origin, so a follow-up answer
    like "to Ranchi" (answering the destination question) landed in the
    origin slot and the draft merge could never complete the route."""
    low = str(text or "").lower()
    toks = set(re.findall(r"[a-z']+", low))
    says_dest = bool(toks & {"to", "tak", "ko"}) or "ke liye" in low
    says_orig = bool(toks & {"from", "se"}) or "pickup" in low or "loading" in low
    if payload.origin and not payload.destination and says_dest and not says_orig:
        payload.destination = payload.origin
        payload.origin = None
    elif payload.destination and not payload.origin and says_orig and not says_dest:
        payload.origin = payload.destination
        payload.destination = None
    payload.missing_fields = _required_fields(payload)
    return payload


def extract_voice_intent(text: str, role_hint: str | None = None, language: str = "en") -> tuple[VoiceIntentPayload, str]:
    """Strict structured intent extraction with waterfall fallback.

    Returns (payload, llm_provider). The deterministic demo planner is the
    terminal fallback and is always labeled.
    """
    provider = get_provider()
    # Status/intent questions are handled deterministically — no LLM needed,
    # and never a claim that an LLM ran.
    if any(k in text.lower() for k in _STATUS_KEYWORDS):
        role = role_hint if role_hint in ("shipper", "trucker") else "unknown"
        payload = VoiceIntentPayload(role=role, action="check_status", language=language)
        payload.missing_fields = _required_fields(payload)
        provider_label = provider.name if not isinstance(provider, DemoProvider) else "demo"
        return payload, provider_label
    if not isinstance(provider, DemoProvider):
        try:
            prompt = VOICE_INTENT_PROMPT.format(schema=json.dumps(VOICE_INTENT_SCHEMA_HINT, indent=2))
            result = complete_structured_with_waterfall(
                "You extract logistics voice commands. Be honest and never invent details.",
                f"Spoken request: {text}",
                VOICE_INTENT_SCHEMA_HINT,
                start=provider,
            )
            if isinstance(result.data, dict):
                try:
                    payload = _voice_payload_from_dict(result.data, role_hint, language=language)
                    return _apply_direction_words(payload, text), result.llm_provider
                except Exception:
                    pass
        except Exception:
            pass
    plan = DemoProvider().plan(text)
    return _apply_direction_words(_voice_payload_from_plan(plan, role_hint, language=language), text), "demo"


# ---------------------------------------------------------------------------
# Canonical graph integration
# ---------------------------------------------------------------------------

def _canonical_message(payload: VoiceIntentPayload, source_text: str = "") -> str:
    """Render the payload as a canonical graph message the existing agent
    pipeline (supervisor -> LS-01 -> ...) can parse deterministically. The
    original utterance is preserved in `raw_message` for audit."""
    if payload.action == "create_load":
        parts = ["create a request", payload.origin or "", "se", payload.destination or ""]
        msg = " ".join(parts)
        if payload.weight_tons:
            msg += f" {payload.weight_tons:g} ton"
        if payload.material:
            msg += f" {payload.material}"
        if payload.truck_type:
            msg += f" {payload.truck_type}"
        # Mine a relative date ("kal", "parso", ...) from the original
        # utterance if present so the graph does not ask for it again.
        if source_text:
            parsed_date = _extract_date(source_text)
            if parsed_date:
                msg += f" pickup {parsed_date}"
        if payload.offered_rate_inr:
            msg += f" budget {int(payload.offered_rate_inr)}"
        return msg
    if payload.action == "find_loads":
        return f"find load {payload.origin or ''} se {payload.destination or ''}".strip()
    if payload.action == "place_bid":
        return f"send offer on {payload.request_id} at ₹{int(payload.offered_rate_inr)}"
    if payload.action == "confirm_booking":
        return f"confirm request {payload.request_id}"
    return "help"


def _seed_intent(payload: VoiceIntentPayload) -> dict:
    if payload.action == "create_load":
        return {
            "action": "create_request",
            "origin": payload.origin,
            "destination": payload.destination,
            "goods": payload.material or "",
            "weight_tonnes": payload.weight_tons,
            "vehicle_type": payload.truck_type or "",
            "pickup_date": "",
            "budget_inr": payload.offered_rate_inr,
            "summary": payload.summary,
        }
    if payload.action == "find_loads":
        return {"action": "find_load", "origin": payload.origin, "destination": payload.destination,
                "summary": payload.summary}
    if payload.action == "place_bid":
        return {"action": "send_offer", "request_id": payload.request_id,
                "budget_inr": payload.offered_rate_inr, "trip_id": None, "summary": payload.summary}
    if payload.action == "confirm_booking":
        return {"action": "confirm_request", "request_id": payload.request_id, "summary": payload.summary}
    return {"action": "chat", "summary": payload.summary}


def _invoke_graph(initial_state: dict, thread_id: str) -> dict:
    from .graph import create_graph

    graph = create_graph()
    config = {"configurable": {"thread_id": thread_id}}
    try:
        result = graph.invoke(initial_state, config)
    except Exception as exc:  # langgraph versions may raise GraphInterrupt
        if "interrupt" in exc.__class__.__name__.lower():
            result = graph.get_state(config).values
        else:
            raise
    return result or {}


# ---------------------------------------------------------------------------
# TTS
# ---------------------------------------------------------------------------

_ONES = [
    "zero", "one", "two", "three", "four", "five", "six", "seven", "eight",
    "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen",
    "sixteen", "seventeen", "eighteen", "nineteen",
]
_TENS = {20: "twenty", 30: "thirty", 40: "forty", 50: "fifty", 60: "sixty", 70: "seventy", 80: "eighty", 90: "ninety"}
_MONTHS = ["January", "February", "March", "April", "May", "June", "July",
           "August", "September", "October", "November", "December"]


def _int_words(n: int) -> str:
    """Indian-system number words: 25000 -> 'twenty-five thousand'."""
    if n < 20:
        return _ONES[n]
    if n < 100:
        tens = (n // 10) * 10
        return _TENS[tens] + (f"-{_ONES[n % 10]}" if n % 10 else "")
    if n < 1000:
        rest = n % 100
        return _ONES[n // 100] + " hundred" + (f" {_int_words(rest)}" if rest else "")
    if n < 100000:
        rest = n % 1000
        return _int_words(n // 1000) + " thousand" + (f" {_int_words(rest)}" if rest else "")
    if n < 10000000:
        rest = n % 100000
        return _int_words(n // 100000) + " lakh" + (f" {_int_words(rest)}" if rest else "")
    rest = n % 10000000
    return _int_words(n // 10000000) + " crore" + (f" {_int_words(rest)}" if rest else "")


def _num_token_words(token: str) -> str:
    cleaned = token.replace(",", "")
    if "." in cleaned:
        whole, frac = cleaned.split(".", 1)
        try:
            whole_words = _int_words(int(whole))
        except ValueError:
            return token
        frac_words = " ".join(_ONES[int(d)] for d in frac if d.isdigit())
        return f"{whole_words} point {frac_words}".strip()
    try:
        n = int(cleaned)
    except ValueError:
        return token
    if len(cleaned.lstrip("-")) > 12:
        return " ".join(_ONES[int(d)] for d in cleaned if d.isdigit())
    if n < 0:
        return f"minus {_int_words(-n)}"
    return _int_words(n)


def speakable_text(text: str) -> str:
    """Convert display text into human-spoken text for TTS.

    Reading raw UI text aloud is what makes a voice sound robotic: rupee
    signs, arrows, ISO dates and ids like REQ-HIST1 get spelled out letter
    by letter. This normalizer expands currency, dates and numbers into
    words and replaces ids with a spoken reference. Screen text is never
    modified; this runs only on the synthesis path."""
    if not text:
        return text
    t = str(text)
    t = re.sub(r"https?://\S+", "", t)
    t = t.replace("₹", " rupees ").replace("Rs.", "rupees").replace("Rs", "rupees")
    t = t.replace("→", " to ").replace("->", " to ")
    t = re.sub(r"\b[A-Z]{2,}-[A-Z0-9]{3,}\b", "your reference", t)
    t = re.sub(
        r"\b(\d{4})-(\d{2})-(\d{2})\b",
        lambda m: f"{int(m.group(2))} {_MONTHS[int(m.group(2)) - 1]} {_int_words(int(m.group(1)))}"
        if 1 <= int(m.group(2)) <= 12 else m.group(0),
        t,
    )
    t = re.sub(r"-?\d[\d,]*(?:\.\d+)?", lambda m: _num_token_words(m.group(0)), t)
    for _ch in "*_`#>~":
        t = t.replace(_ch, "")
    return re.sub(r"\s+", " ", t).strip()


def spoken_summary(reply: str, status: str | None = None, pending_action: dict | None = None,
                   candidates: list | None = None, language: str = "en") -> str:
    """Short human spoken confirmation for a turn.

    The screen shows the full reply; the voice speaks one brief sentence,
    like a real coordinator confirming back — numbers in words, plain asks,
    no jargon."""
    hi = str(language or "en").lower().startswith("hi")
    if pending_action and pending_action.get("summary"):
        base = speakable_text(str(pending_action["summary"]))
        if hi:
            return f"{base} taiyaar hai. Confirm karne ke liye 'haan' boliye, cancel ke liye 'nahi'."
        return f"{base} is ready. Say yes to confirm, or no to cancel."
    if candidates:
        n = len(candidates)
        if hi:
            return f"Aapke route par {n} load mile hain. Sabse achha screen par hai. Bid lagwana hai?"
        return f"I found {n} load{'s' if n != 1 else ''} on your route. The best match is on your screen. Want me to place a bid?"
    text = str(reply or "").strip()
    if not text:
        return ""
    parts = re.split(r"(?<=[.!?।])\s+", text)
    short = " ".join(parts[:2]).strip()
    if len(short) > 240:
        short = short[:240].rsplit(" ", 1)[0]
    return speakable_text(short)


def synthesize_speech(text: str, language: str = "en") -> dict:
    """Optional TTS via configurable provider chain with browser fallback.

    Returns {"tts_provider": ..., "text": ...}; when audio is available it
    also includes "audio_b64". Never blocks on network — any failure falls
    back to returning text for `window.speechSynthesis`."""
    return synthesize_with_waterfall(speakable_text(text), language)


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

# Stateful multi-turn drafts for voice commands. The pipeline used to be
# stateless: a missing-field reply discarded everything, so the next
# utterance (answering only the missing field) started from zero.
_VOICE_DRAFTS: dict[str, tuple[dict, float]] = {}
_VOICE_DRAFT_TTL_S = 1800.0


def _draft_get(key: str) -> dict | None:
    item = _VOICE_DRAFTS.get(key)
    if item is None:
        return None
    payload, ts = item
    if time.monotonic() - ts > _VOICE_DRAFT_TTL_S:
        _VOICE_DRAFTS.pop(key, None)
        return None
    return payload


def _draft_put(key: str, payload: dict) -> None:
    _VOICE_DRAFTS[key] = (dict(payload), time.monotonic())


def _draft_clear(key: str) -> None:
    _VOICE_DRAFTS.pop(key, None)


def _assert_thread_owner(thread_id: str, user_id: str) -> None:
    """Reject a client-supplied thread_id owned by another user (same
    ownership rule as service.chat) before any graph state is read."""
    try:
        from .graph import create_graph

        graph = create_graph()
        state = graph.get_state({"configurable": {"thread_id": thread_id}})
        owner = (state.values or {}).get("user_id") if state else None
    except Exception:
        return
    if owner and owner != user_id:
        raise VoiceCommandError("this conversation belongs to another user")


def process_voice_command(
    *,
    token: str,
    user_id: str,
    transcript: str | None = None,
    audio_bytes: bytes | None = None,
    audio_filename: str | None = None,
    role: str | None = None,
    language: str = "en",
    thread_id: str | None = None,
    stt_provider: str | None = None,
    tts_provider: str | None = None,
) -> dict:
    """End-to-end voice-to-action pipeline.

    STT -> normalize -> strict intent extraction -> follow-up OR graph
    (coordinate -> approval interrupt -> execute) -> TTS readback. Every
    response is stamped with the exact provider chain that executed.
    """
    if audio_bytes:
        transcript, stt_provider = transcribe_audio(audio_bytes, audio_filename or "audio.webm", language=language)
    elif transcript:
        stt_provider = stt_provider or "browser_speech"
    else:
        raise VoiceCommandError("provide either audio_file or transcript")

    raw = transcript.strip() if transcript else ""
    if not raw:
        raise VoiceCommandError("empty transcript")

    normalized = normalize_freight_transcript(raw)

    # Voice command shortcuts — single-utterance triggers for every major
    # feature. Runs before intent extraction so a driver or shipper can say
    # "check my status", "switch to trucker", "new shipment", "find loads",
    # "place bid", "confirm booking", or "cancel" and Disha acts on it at once.
    shortcut = _match_voice_shortcut(normalized)
    shortcut_spoken = None
    if shortcut:
        shortcut_action, shortcut_role, shortcut_reply = shortcut
        shortcut_spoken = shortcut_reply
        if shortcut_action == "cancel":
            if _draft_key:
                _draft_clear(_draft_key)
            spoken = synthesize_speech(shortcut_reply, language=language)
            return {
                "status": "cancelled",
                "reply": shortcut_reply,
                "spoken": spoken.get("text") or shortcut_reply,
                "language": language,
                "llm_provider": "demo",
                "stt_provider": stt_provider or "browser_speech",
                "tts_provider": spoken["tts_provider"],
                "demo_mode": True,
                "raw_message": raw,
                "normalized_transcript": normalized,
                "voice_payload": {"action": "cancel", "role": role or "unknown"},
                "audio_b64": spoken.get("audio_b64"),
                "audio_format": spoken.get("audio_format") or "wav",
            }
        if shortcut_role:
            role = shortcut_role
        if shortcut_action:
            payload = VoiceIntentPayload(
                role=shortcut_role or (role or "unknown"),
                action=shortcut_action,
                language=language,
            )
            # Extract slots from the utterance so "find loads from Rourkela to
            # Ranchi" fills origin/destination instead of returning needs_input.
            _slot_role = (shortcut_role or role or "shipper")
            try:
                _slots = extract_slots(normalized, _slot_role, language=language)
            except Exception:
                _slots = {}
            for _f in ("origin", "destination", "material", "weight_tons",
                       "truck_type", "offered_rate_inr", "request_id",
                       "vehicle_type", "budget_inr", "dimensions",
                       "handling_instructions", "time_window", "flexible_stops"):
                if _f in _slots:
                    setattr(payload, _f, _slots[_f])
            payload.missing_fields = _required_fields(payload)
            llm_provider = "demo"
            demo_mode = True
            effective_role = payload.role if payload.role != "unknown" else (role or "unknown")
        else:
            payload, llm_provider = extract_voice_intent(normalized, role_hint=role, language=language)
            demo_mode = llm_provider == "demo"
            effective_role = payload.role if payload.role != "unknown" else (role or "unknown")
    else:
        payload, llm_provider = extract_voice_intent(normalized, role_hint=role, language=language)
        demo_mode = llm_provider == "demo"
        effective_role = payload.role if payload.role != "unknown" else (role or "unknown")

    # Merge the previous turn's draft (same user + thread): fields the user
    # already gave are kept, the new utterance only fills gaps.
    _draft_key = f"{user_id}:{thread_id}" if thread_id else None
    if _draft_key:
        _stored = _draft_get(_draft_key)
        if _stored:
            for _f in ("origin", "destination", "material", "weight_tons",
                       "truck_type", "offered_rate_inr", "request_id"):
                if getattr(payload, _f, None) is None and _stored.get(_f) is not None:
                    setattr(payload, _f, _stored[_f])
            if payload.action == "check_status" and _stored.get("action") not in (None, "check_status"):
                payload.action = _stored["action"]
            if effective_role == "unknown" and _stored.get("role") in ("shipper", "trucker"):
                effective_role = _stored["role"]
                payload.role = effective_role

    # Personal coordinator defaults: the onboarding profile fills unstated
    # fields (home base, usual cargo, payload) and the assumption is always
    # confirmed back to the user.
    from .db.user_store import DishaUserStore

    profile = DishaUserStore().get_profile(user_id)
    auto_filled = _apply_profile_to_payload(payload, profile)
    assumption_note = _profile_assumption_note(auto_filled)

    def respond(status: str, reply: str, **extra) -> dict:
        return {
            "status": status,
            "reply": reply,
            "spoken": reply,
            "language": language,
            "llm_provider": llm_provider,
            "stt_provider": stt_provider,
            "tts_provider": tts_provider or "browser_speech",
            "demo_mode": demo_mode,
            "raw_message": raw,
            "normalized_transcript": normalized,
            "voice_payload": payload.model_dump(),
            **extra,
        }

    if effective_role == "unknown":
        return respond("needs_input",
                       "Are you a shipper or a trucker? Please say 'shipper' or 'trucker'.")

    if payload.action in ("create_load", "confirm_booking") and effective_role != "shipper":
        return respond("needs_input", "Creating loads and confirming bookings are shipper actions. Are you a shipper?")
    if payload.action in ("find_loads", "place_bid") and effective_role != "trucker":
        return respond("needs_input", "Finding loads and placing bids are trucker actions. Are you a trucker?")

    missing = _required_fields(payload)
    if missing:
        question = _FOLLOW_UP_QUESTIONS.get(missing[0], "Please provide the missing details.")
        if _draft_key:
            _draft_put(_draft_key, {**payload.model_dump(), "role": effective_role})
        return respond("needs_input", question + assumption_note, missing_fields=missing,
                       auto_filled=auto_filled or None)
    if _draft_key:
        _draft_clear(_draft_key)

    tid = thread_id or f"thr-{uuid.uuid4().hex[:12]}"
    if thread_id:
        _assert_thread_owner(tid, user_id)
    set_request_context(user_id, token)
    try:
        if payload.action == "check_status":
            store = get_store(token)
            requests = store.get_user_requests(user_id)
            offers = store.get_user_offers(user_id)
            pending_reqs = [r for r in requests if r.get("status") == "pending"]
            pending_offers = [o for o in offers if o.get("status") == "pending"]
            reply = (
                f"You have {len(requests)} requests ({len(pending_reqs)} pending) and "
                f"{len(offers)} offers ({len(pending_offers)} pending)."
            )
            spoken_text = shortcut_spoken or reply
            spoken = synthesize_speech(spoken_text, language=language)
            return {
                "status": "ok",
                "reply": reply,
                "spoken": spoken.get("text") or spoken_text,
                "language": language,
                "llm_provider": llm_provider,
                "stt_provider": stt_provider or "browser_speech",
                "tts_provider": spoken["tts_provider"],
                "demo_mode": demo_mode,
                "raw_message": raw,
                "normalized_transcript": normalized,
                "voice_payload": payload.model_dump(),
                "thread_id": tid,
                "requests": requests[:5],
                "offers": offers[:5],
                "audio_b64": spoken.get("audio_b64"),
                "audio_format": spoken.get("audio_format") or "wav",
            }

        message = _canonical_message(payload, normalized)
        # No raw JWT in state (checkpoints persist state); set_request_context
        # above already carries it for this call only.
        initial = {
            "thread_id": tid,
            "user_id": user_id,
            "language": language,
            "role": effective_role,
            "message": message,
            "raw_message": raw,
            "intent": _seed_intent(payload),
            "voice_payload": payload.model_dump(),
            "user_profile": profile,
            "auto_filled": auto_filled,
            "llm_provider": llm_provider,
            "stt_provider": stt_provider,
            "demo_mode": demo_mode,
        }
        result = _invoke_graph(initial, tid)
        reply = result.get("reply") or ""
        if assumption_note and assumption_note.strip() not in reply:
            reply += assumption_note
        response = respond(
            result.get("status", "ok"),
            reply,
            thread_id=tid,
            approval_required=bool(result.get("approval_required")),
            pending_action=result.get("pending_action"),
            candidates=result.get("candidates", [])[:5],
            search_mode=result.get("search_mode"),
            auto_filled=result.get("auto_filled") or auto_filled or None,
        )
        # Speak a short human confirmation, not the full screen reply.
        # Voice shortcuts carry their own spoken reply; otherwise summarize.
        spoken_text = shortcut_spoken or spoken_summary(
            reply,
            status=result.get("status"),
            pending_action=result.get("pending_action"),
            candidates=result.get("candidates") or [],
            language=language,
        ) or response["spoken"]
        spoken = synthesize_speech(spoken_text, language=language)
        response["spoken"] = spoken.get("text") or response["spoken"]
        response["tts_provider"] = spoken["tts_provider"]
        if "audio_b64" in spoken:
            response["audio_b64"] = spoken["audio_b64"]
            response["audio_format"] = spoken.get("audio_format") or "wav"
        return response
    finally:
        clear_request_context()


sessions = VoiceSessionStore()
