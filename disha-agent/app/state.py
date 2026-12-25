"""Graph state and shared schemas."""
from __future__ import annotations

import operator
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field


class Intent(TypedDict, total=False):
    action: str  # find_truck | find_load | create_request | create_trip |
    #              send_offer | accept_offer | reject_offer | confirm_request |
    #              update_milestone | remember | track | help | chat
    origin: str
    destination: str
    goods: str
    weight_tonnes: float
    vehicle_type: str
    vehicle_number: str
    pickup_date: str  # ISO date
    pickup_address: str
    delivery_address: str
    dimensions: str  # cargo dimensions/volume, shipper-stated only
    handling_instructions: str  # loading/handling notes, shipper-stated only
    time_window: str  # pickup time window, shipper-stated only
    flexible_stops: str  # intermediate stops a trucker accepts, trucker-stated only
    budget_inr: float
    price_inr: float  # counteroffer price when action == counter_offer
    request_id: str
    offer_id: str
    trip_id: str
    fact_text: str
    missing_fields: list[str]
    clarification: str  # question to ask when fields are missing
    summary: str  # human-readable summary of understood intent
    milestone: str  # transit milestone label (trucker status update)


class VoiceIntentPayload(BaseModel):
    """Strict structured intent extracted from a spoken voice command.

    Small local models (1.5b) are forced to produce exactly this JSON object;
    `missing_fields` is recomputed authoritatively (never trusted from the
    model) so follow-up questions are always accurate.
    """

    model_config = ConfigDict(extra="forbid")

    role: Literal["shipper", "trucker", "unknown"] = "unknown"
    action: Literal[
        "create_load", "find_loads", "place_bid", "confirm_booking", "check_status"
    ] = "check_status"
    language: Literal["en", "hi", "od"] = "en"
    origin: str | None = None
    destination: str | None = None
    material: str | None = None
    weight_tons: float | None = None
    truck_type: str | None = None
    offered_rate_inr: float | None = None
    request_id: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    summary: str = ""


class Candidate(TypedDict, total=False):
    id: str
    source_table: str  # trips | shipments | requests
    origin_city: str
    destination_city: str
    total_score: float
    factors: dict
    explanation: str
    extra: dict
    is_demo: bool
    source: str


class PendingAction(TypedDict, total=False):
    type: str  # create_shipment_request | create_transporter_offer | create_trip |
    #           accept_offer | reject_offer | confirm_request | record_milestone
    payload: dict
    summary: str
    created_at: str


class DishaState(TypedDict, total=False):
    thread_id: str
    user_id: str
    # SECURITY: the raw JWT must never enter graph state. Checkpoints persist
    # state to SQLite/Postgres, so a token here would be stored at rest. The
    # JWT travels only in request-scoped contextvars (app.context), refreshed
    # and revalidated per request, and is cleared afterwards.
    language: str  # en | hi | od (reply language requested by the client)
    role: str  # shipper | trucker | unknown
    message: str
    raw_message: str  # original utterance before canonical rendering
    intent: Intent
    candidates: list[Candidate]
    pending_action: PendingAction
    approval_required: bool
    reply: str
    spoken_reply: str  # TTS readback text
    provider: str
    llm_provider: str  # exact provider that executed (honesty stamp)
    stt_provider: str  # exact speech-to-text provider used
    tts_provider: str  # exact text-to-speech provider used
    demo_mode: bool
    voice_payload: dict  # VoiceIntentPayload dump (audit)
    idempotency_key: str  # client-supplied create-request idempotency key (optional)
    user_profile: dict  # onboarding profile (personal coordinator defaults)
    auto_filled: dict  # fields auto-filled from the user profile
    status: str  # ok | needs_input | approval_required | done | error
    search_mode: str  # find_truck | find_load
    raw_rows: list[dict]
    tool_error: str | None
    # --- Multi-agent fields ------------------------------------------------
    supervisor_route: str  # which route the supervisor chose
    agent_chain: Annotated[list[str], operator.add]  # agents that processed this request (audit trail)
    normalized_origin: str  # canonical origin city (LS-03)
    normalized_destination: str  # canonical destination city (LS-03)
    match_summary: str  # LLM-generated match explanation (LS-05)
    compatibility_check: dict  # commodity compatibility result (Cargo Engine)
    quote: dict  # price estimate result (LS-04)
    booking_validation: dict  # booking rule validation result (LS-06)
    bids: list[dict]  # bids on the shipper's requests (shipper_review_bids)
    milestone: dict  # last recorded transit milestone (trucker)
    # --- Multi-agent orchestration fields (app/agents.py) -------------------
    agent_trace: Annotated[list[dict], operator.add]  # per-agent contract trace for supervisor audit
    tracking: dict  # TrackingAgent result (GPS when shared, else manual only)
    negotiation_advice: dict  # NegotiationAgent price context (never a commit)
    market_stats: dict  # MarketContextAgent result (parallel marketplace counts)
