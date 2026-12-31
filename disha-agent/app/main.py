"""DISHA FastAPI application.

Demo mode note: when no real LLM key is configured the service runs in
demo mode (deterministic planner, synthetic seed data). Every response
carries this fact; the UI shows a DEMO MODE badge.
"""
from __future__ import annotations

import asyncio
import collections
import json
import time
import uuid
from contextlib import asynccontextmanager
from typing import Literal, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from . import events as events_mod
from .auth import create_dev_token, require_token, require_user, verify_token
from .config import settings
from .database import get_store
from .db.interface import strip_owner_identifiers
from .db.user_store import DishaUserStore
from .logging_config import configure_logging, get_logger
from .memory.store import MemoryStore
from .providers import get_provider, synthesize_with_waterfall
from .service import service
from .voice import SttUnavailable, VoiceCommandError, process_voice_command, sessions as voice_sessions, speakable_text, spoken_summary

configure_logging()
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Startup/shutdown hooks (replaces deprecated on_event)."""
    from .seed.bootstrap import ensure_demo_seeded

    ensure_demo_seeded()
    logger.info(
        "service_started",
        extra={
            "service": settings.app_name,
            "version": settings.version,
            "environment": settings.environment,
            "demo_mode": settings.demo_mode,
        },
    )
    yield


_is_prod = settings.environment == "production"
app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    lifespan=lifespan,
    # No unauthenticated API schema disclosure in production.
    docs_url=None if _is_prod else "/docs",
    redoc_url=None if _is_prod else "/redoc",
    openapi_url=None if _is_prod else "/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

_event_store = events_mod.EventStore()
_memory = MemoryStore()
_user_store = DishaUserStore()

# ---------------------------------------------------------------------------
# Rate limiting (in-memory sliding window)
# ---------------------------------------------------------------------------
_ratelimits: dict[tuple[str, str], collections.deque] = collections.defaultdict(collections.deque)


def _check_rate_limit(user_id: str, bucket: str, limit: int) -> None:
    key = (user_id, bucket)
    now = time.monotonic()
    dq = _ratelimits[key]
    while dq and now - dq[0] > 60:
        dq.popleft()
    if len(dq) >= limit:
        raise HTTPException(status_code=429, detail="rate limit exceeded — please wait and retry")
    dq.append(now)


# ---------------------------------------------------------------------------
# Models
# ---------------------------------------------------------------------------
class DemoLoginBody(BaseModel):
    user_id: str = Field(min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9._-]+$")
    display_name: str = Field(default="", max_length=100)


class ChatBody(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: Optional[str] = Field(default=None, max_length=64)
    lang: Optional[str] = Field(default=None, max_length=8)
    # UX role hint from the hosting website (shipper/trucker). Conversation
    # routing only; never trusted for authorization (see service.chat).
    role: Optional[str] = Field(default=None, max_length=16)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class ApproveBody(BaseModel):
    thread_id: str = Field(min_length=4, max_length=64)


class FactBody(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class SearchBody(BaseModel):
    origin: str = Field(min_length=1, max_length=100)
    destination: str = Field(min_length=1, max_length=100)
    weight_tonnes: Optional[float] = Field(default=None, gt=0)
    pickup_date: str = Field(default="", max_length=10)
    budget_inr: Optional[float] = Field(default=None, gt=0)


class VoiceStartBody(BaseModel):
    role: Literal["shipper", "trucker"]
    mode: Literal["guided", "freeform"] = "guided"
    language: Literal["en", "hi", "od"] = "en"


class VoiceTurnBody(BaseModel):
    session_id: str = Field(min_length=4, max_length=64)
    transcript: str = Field(min_length=0, max_length=4000)
    confirm: bool = False


class VoiceCommandBody(BaseModel):
    """JSON body for POST /api/voice/command (multipart audio also accepted)."""

    transcript: Optional[str] = Field(default=None, max_length=4000)
    stt_provider: Optional[str] = Field(default=None, max_length=50)
    tts_provider: Optional[str] = Field(default=None, max_length=50)
    role: Optional[Literal["shipper", "trucker"]] = Field(default=None)
    language: Literal["en", "hi", "od"] = "en"
    thread_id: Optional[str] = Field(default=None, max_length=64)


class OnboardingProfileBody(BaseModel):
    """Onboarding profile for a shipper or trucker.

    Matches the `user_profiles` table. JSON columns (`preferred_corridors`,
    `facilities`) are stored as JSON text by DishaUserStore.
    """

    model_config = ConfigDict(extra="ignore")

    role: Literal["shipper", "trucker"]
    display_name: str = Field(default="", max_length=120)
    company_or_fleet_name: str = Field(default="", max_length=160)
    base_city: str = Field(default="", max_length=100)
    preferred_language: str = Field(default="English", max_length=32)
    cargo_or_truck_type: str = Field(default="", max_length=80)
    typical_capacity_tons: Optional[float] = Field(default=None, ge=0, le=1000)
    preferred_corridors: list[str] = Field(default_factory=list)
    facilities: dict[str, bool] = Field(default_factory=dict)
    service_preference: Optional[Literal["fastest_dispatch", "best_rate", "verified_gps"]] = Field(default=None)
    onboarding_completed: bool = True


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------
@app.get("/health")
def health():
    db_ok = True
    try:
        store = get_store()
        store.get_market_stats()
    except Exception:
        # In Supabase mode get_store() requires a caller JWT, so a bare
        # healthcheck would always fail. Ping REST with the anon key:
        # any HTTP response means the database endpoint is reachable.
        db_ok = False
        if settings.supabase_url and settings.supabase_anon_key:
            try:
                import httpx

                resp = httpx.get(
                    f"{settings.supabase_url.rstrip('/')}/rest/v1/",
                    headers={"apikey": settings.supabase_anon_key},
                    timeout=3.0,
                )
                db_ok = resp.status_code < 500
            except Exception:
                db_ok = False
    body = {
        "service": settings.app_name,
        "version": settings.version,
        "environment": settings.environment,
        "database": "reachable" if db_ok else "unreachable",
        "demo_mode": settings.demo_mode,
        "status": "ok" if db_ok else "degraded",
    }
    # Honest signal: a dead database must fail healthchecks, not pass them.
    if not db_ok:
        return JSONResponse(status_code=503, content=body)
    return body


@app.get("/agents")
def list_agents_endpoint(user_id: str = Depends(require_user)):
    """Multi-agent catalog: each specialist agent and its state contract."""
    from .agents import list_agents

    return {"agents": list_agents()}


# ---------------------------------------------------------------------------
# Demo login (dev only)
# ---------------------------------------------------------------------------
@app.post("/auth/demo-login")
def demo_login(req: Request, body: DemoLoginBody):
    _check_rate_limit(f"demo-login:{req.client.host if req.client else 'unknown'}", "demo_login", 60)
    if not settings.demo_login_enabled:
        raise HTTPException(status_code=403, detail="demo login disabled in this configuration")
    token = create_dev_token(body.user_id)
    return {"token": token, "user_id": body.user_id,
            "display_name": body.display_name or body.user_id,
            "demo_mode": True}


# ---------------------------------------------------------------------------
# Chat (streams the assistant reply as ndjson chunks)
# ---------------------------------------------------------------------------
# Some signed-out clients stringify a missing token ("Bearer None"). Treat
# those null sentinels as anonymous visitors: public info only, no service
# call and no marketplace/private data. A missing header or a real invalid
# token still returns 401 exactly as before, and valid tokens are unchanged.
_ANONYMOUS_TOKEN_SENTINELS = {"none", "null", "undefined", "anonymous"}
_ANONYMOUS_REPLY = (
    "LoadSaathi connects shippers with truckers across India. Shippers can "
    "post loads and compare quotes, and truckers can find return loads, "
    "place offers, and track trips. Please sign in to search trucks or "
    "loads, post a request, or track a shipment."
)

_ANONYMOUS_REPLY_HI = (
    "Namaste! Mai DISHA hu, aapki LoadSaathi assistant. LoadSaathi shippers ko "
    "truckers se jodta hai. Shipper apna load post karke bhade compare kar sakta "
    "hai, aur trucker ko return load mil sakta hai. Truck dhundhne, load post "
    "karne ya shipment track karne ke liye kripya pehle sign in karein. "
    "Register karne ke liye upar Create account dabaiye aur Shipper ya Trucker "
    "choose kijiye."
)


def _anonymous_chat_response(req: Request, body: ChatBody) -> StreamingResponse:
    client_host = req.client.host if req.client else "unknown"
    _check_rate_limit(f"anonymous:{client_host}", "chat", settings.chat_rate_limit_per_min)
    provider_name = get_provider().name
    thread_id = body.thread_id or f"anon-{uuid.uuid4().hex[:12]}"
    reply_text = (
        _ANONYMOUS_REPLY_HI
        if str(body.lang or "").lower().startswith("hi")
        else _ANONYMOUS_REPLY
    )

    async def gen():
        for i in range(0, len(reply_text), 80):
            chunk = reply_text[i:i + 80]
            yield json.dumps({"type": "chunk", "text": chunk}) + "\n"
            await asyncio.sleep(0.01)
        yield json.dumps({
            "type": "done",
            "status": "ok",
            "authenticated": False,
            "thread_id": thread_id,
            "provider": provider_name,
            "llm_provider": provider_name,
            "stt_provider": "",
            "tts_provider": "browser_speech",
            "approval_required": False,
            "pending_action": None,
            "candidates": [],
            "search_mode": None,
            "auto_filled": None,
            "demo_mode": settings.demo_mode,
        }) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@app.post("/chat")
async def chat(req: Request, body: ChatBody):
    authorization = req.headers.get("authorization")
    bearer_token = ""
    if authorization and authorization.lower().startswith("bearer "):
        bearer_token = authorization.split(" ", 1)[1].strip()
    if bearer_token.lower() in _ANONYMOUS_TOKEN_SENTINELS:
        return _anonymous_chat_response(req, body)
    # Authenticated path unchanged: missing/invalid tokens still raise 401.
    user_id = require_user(authorization)
    auth = require_token(authorization)
    _check_rate_limit(user_id, "chat", settings.chat_rate_limit_per_min)
    token = auth[1]

    async def gen():
        _chat_kwargs = {"idempotency_key": body.idempotency_key} if body.idempotency_key else {}
        result = await asyncio.to_thread(service.chat, token, body.message, body.thread_id, body.lang, body.role, **_chat_kwargs)
        reply = result.get("reply") or ""
        # stream the completed reply in plain-text chunks (honest: no fake
        # token generation; the chunking is transport only)
        for i in range(0, len(reply), 80):
            chunk = reply[i:i + 80]
            yield json.dumps({"type": "chunk", "text": chunk}) + "\n"
            await asyncio.sleep(0.01)
        payload = {
            "type": "done",
            "reply": reply,
            "spoken_reply": result.get("spoken_reply"),
            "clarification": result.get("clarification"),
            "status": result.get("status"),
            "authenticated": True,
            "thread_id": result.get("thread_id"),
            "provider": result.get("provider"),
            "llm_provider": result.get("llm_provider"),
            "stt_provider": result.get("stt_provider"),
            "tts_provider": result.get("tts_provider") or "browser_speech",
            "approval_required": result.get("approval_required", False),
            "pending_action": result.get("pending_action"),
            "candidates": result.get("candidates", []),
            "search_mode": result.get("search_mode"),
            "auto_filled": result.get("auto_filled") or None,
            "demo_mode": result.get("demo_mode", settings.demo_mode),
            "agents_run": result.get("agents_run") or [],
            "agent_trace": result.get("agent_trace") or [],
            "tracking": result.get("tracking"),
            "negotiation_advice": result.get("negotiation_advice"),
            "quote": result.get("quote") or None,
        }
        yield json.dumps(payload) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


# ---------------------------------------------------------------------------
# Voice intake (hands-free spoken request building)
# ---------------------------------------------------------------------------
@app.post("/voice/intake/start")
def voice_intake_start(body: VoiceStartBody, user_id: str = Depends(require_user),
                       auth: tuple[str, str] = Depends(require_token)):
    """Start a voice intake session for the current user (shipper or trucker)."""
    _check_rate_limit(user_id, "voice", 60)
    # Read-only voice flows can start with a UX role hint. Write commits in
    # VoiceSession verify the role against the server-side profile before
    # writing; the hint is never authorization by itself.
    session = voice_sessions.new(user_id, body.role, body.mode, body.language, token=auth[1])
    ask = session.first_ask()
    resp = session.response(get_provider().name)
    resp["ask"] = ask
    return resp


@app.post("/voice/intake/turn")
def voice_intake_turn(body: VoiceTurnBody, user_id: str = Depends(require_user),
                      auth: tuple[str, str] = Depends(require_token)):
    """Advance a voice session with one spoken transcript (or a button
    confirm). Returns the next prompt, confirmation, or final result."""
    _check_rate_limit(user_id, "voice", 60)
    session = voice_sessions.get(body.session_id, user_id)
    if session is not None:
        session.token = auth[1]
    if session is None:
        raise HTTPException(status_code=404, detail="voice session not found or expired")
    transcript = (body.transcript or "").strip()
    if not transcript and not body.confirm:
        raise HTTPException(status_code=422, detail="transcript is empty")
    return session.advance(transcript, confirm=body.confirm)


# ---------------------------------------------------------------------------
# Voice-to-Action (Phase 3) — full pipeline endpoint
# ---------------------------------------------------------------------------
@app.post("/api/voice/command")
async def voice_command(request: Request, user_id: str = Depends(require_user),
                        auth: tuple[str, str] = Depends(require_token)):
    """Run the full voice-to-action pipeline.

    Accepts either multipart audio upload (`audio_file` + optional form
    fields) or a JSON body (`transcript`, `stt_provider`, `role`, ...).
    Returns structured state, spoken confirmation text, and the exact
    provider chain (llm/stt/tts + demo_mode) that executed.
    """
    _check_rate_limit(user_id, "voice", 60)
    token = auth[1]
    # Bound audio uploads before buffering: a spoken command is seconds of
    # audio, never hundreds of MB. Reject early on Content-Length.
    _MAX_AUDIO_BYTES = 25 * 1024 * 1024
    _clen = request.headers.get("content-length") or ""
    if _clen.isdigit() and int(_clen) > _MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="audio upload too large (max 25 MB)")
    ctype = request.headers.get("content-type", "").lower()

    audio_bytes = None
    audio_filename = None
    transcript = None
    role = None
    language = "en"
    thread_id = None
    stt_provider = None
    tts_provider = None

    try:
        if ctype.startswith(("multipart/form-data", "application/x-www-form-urlencoded")):
            form = await request.form()
            audio_file = form.get("audio_file")
            if audio_file is not None:
                audio_bytes = await audio_file.read()
                if len(audio_bytes) > _MAX_AUDIO_BYTES:
                    raise HTTPException(status_code=413, detail="audio upload too large (max 25 MB)")
                audio_filename = getattr(audio_file, "filename", None) or "audio.webm"
            transcript = form.get("transcript") or None
            role = form.get("role") or None
            language = form.get("language") or "en"
            thread_id = form.get("thread_id") or None
            stt_provider = form.get("stt_provider") or None
            tts_provider = form.get("tts_provider") or None
        else:
            body = VoiceCommandBody.model_validate(await request.json())
            transcript = body.transcript
            stt_provider = body.stt_provider
            tts_provider = body.tts_provider
            role = body.role
            language = body.language
            thread_id = body.thread_id
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("voice_command_bad_payload: %s", exc)
        raise HTTPException(status_code=422, detail="invalid voice command payload") from exc

    try:
        result = await asyncio.to_thread(
            process_voice_command,
            token=token,
            user_id=user_id,
            transcript=transcript,
            audio_bytes=audio_bytes,
            audio_filename=audio_filename,
            role=role,
            language=language,
            thread_id=thread_id,
            stt_provider=stt_provider,
            tts_provider=tts_provider,
        )
    except (SttUnavailable, VoiceCommandError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return result


# ---------------------------------------------------------------------------
# Human-voice TTS for the website widget
# ---------------------------------------------------------------------------
class DishaTtsBody(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    lang: Literal["en", "hi", "od"] = "hi"


@app.post("/api/disha/tts")
async def disha_tts(req: Request, body: DishaTtsBody):
    """Speak widget text with a human Indian voice (Sarvam/Gnani waterfall).

    The website widget's browser speechSynthesis sounds robotic on Hindi
    and is the fallback of last resort. This endpoint lets the widget use
    the configured human TTS providers instead. Auth is optional: speech
    carries no private data, so signed-out visitors get the greeting voice
    too. Abuse is bounded by a strict per-caller rate limit (20/min) and a
    600-char text cap. A token that this backend cannot verify (e.g. a
    Clerk token signed for Supabase) is treated as anonymous, never as an
    error, so voice quality does not depend on the JWT contract.
    """
    user_key = f"anonymous:{req.client.host if req.client else 'unknown'}"
    authorization = req.headers.get("authorization") or ""
    if authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
        if token and token.lower() not in _ANONYMOUS_TOKEN_SENTINELS:
            try:
                user_key = verify_token(token).sub
            except Exception:
                pass
    _check_rate_limit(user_key, "tts", 20)
    text = " ".join(body.text.split()).strip()
    if not text:
        raise HTTPException(status_code=422, detail="text is empty")
    # Speak numbers/currency the human way, not as characters/symbols.
    text = speakable_text(text)
    result = await asyncio.to_thread(synthesize_with_waterfall, text, body.lang)
    if not isinstance(result, dict):
        result = {"tts_provider": "browser_speech", "text": text}
    return {
        "tts_provider": result.get("tts_provider", "browser_speech"),
        "audio_b64": result.get("audio_b64"),
        "audio_format": result.get("audio_format"),
        "lang": body.lang,
    }


# ---------------------------------------------------------------------------
# Onboarding — personal coordinator profile
# ---------------------------------------------------------------------------
@app.post("/api/onboarding/complete")
def onboarding_complete(body: OnboardingProfileBody, user_id: str = Depends(require_user)):
    """Save the user's onboarding profile and automatically seed structured
    summary facts into long-term memory so LangGraph turns use them as the
    personal coordinator's defaults."""
    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    profile = _user_store.upsert_profile(user_id, body.model_dump())
    facts = _memory.seed_onboarding_facts(user_id, profile)
    _event_store.append(
        f"onboarding-{user_id}", user_id, "onboarding", "completed",
        f"role={profile['role']} base={profile.get('base_city') or '-'} "
        f"cargo={profile.get('cargo_or_truck_type') or '-'} "
        f"service={profile.get('service_preference') or '-'}",
    )
    return {
        "profile": profile,
        "facts": facts,
        "onboarding_completed": True,
        "role": profile["role"],
    }


@app.get("/api/onboarding/profile")
def onboarding_profile(user_id: str = Depends(require_user)):
    """Fetch the current user's onboarding profile (null when not onboarded)."""
    profile = _user_store.get_profile(user_id)
    if not profile:
        return {"profile": None, "onboarding_completed": False}
    return {"profile": profile, "onboarding_completed": bool(profile.get("onboarding_completed"))}


# ---------------------------------------------------------------------------
# Approval gate
# ---------------------------------------------------------------------------
@app.post("/approve")
def approve(body: ApproveBody, auth: tuple[str, str] = Depends(require_token)):
    _check_rate_limit(auth[0], "write", settings.write_rate_limit_per_min)
    result = service.approve(auth[1], body.thread_id)
    if result.get("status") == "forbidden":
        raise HTTPException(status_code=403, detail=result.get("error"))
    if result.get("error"):
        raise HTTPException(status_code=404, detail=result.get("error"))
    return result


@app.post("/reject")
def reject(body: ApproveBody, auth: tuple[str, str] = Depends(require_token)):
    _check_rate_limit(auth[0], "write", settings.write_rate_limit_per_min)
    result = service.reject(auth[1], body.thread_id)
    if result.get("status") == "forbidden":
        raise HTTPException(status_code=403, detail=result.get("error"))
    if result.get("error"):
        raise HTTPException(status_code=404, detail=result.get("error"))
    return result


# ---------------------------------------------------------------------------
# LoadSaathi frontend compatibility (/api/disha/*)
#
# Thin wrappers over the same service.chat / service.approve / service.reject
# calls the routes above use, shaped for the separate LOAD-SAATHI-APP- repo
# widget (supabase/src/lib/dishaAgent.ts). Existing routes above are
# untouched; these return one JSON object instead of the NDJSON stream.
# ---------------------------------------------------------------------------
class DishaChatBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    message: str = Field(min_length=1, max_length=4000)
    sessionId: Optional[str] = Field(default=None, max_length=256)
    thread_id: Optional[str] = Field(default=None, max_length=256)
    # lang selects the reply language (hi Hinglish / en). role is the
    # website's shipper/trucker UX hint for conversation routing only.
    # history and pathname are accepted for compatibility and ignored.
    lang: Optional[str] = Field(default=None, max_length=8)
    role: Optional[str] = Field(default=None, max_length=16)
    idempotency_key: Optional[str] = Field(default=None, max_length=128)


class DishaApproveBody(BaseModel):
    model_config = ConfigDict(extra="ignore")

    actionId: Optional[str] = Field(default=None, max_length=256)
    thread_id: Optional[str] = Field(default=None, max_length=256)
    approve: bool = True
    requestId: Optional[str] = Field(default=None, max_length=256)


def _disha_error_response(status_code: int, message: str, **extra) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": message, "detail": message, **extra},
    )


def _disha_role_from_profile(profile) -> Optional[str]:
    if not isinstance(profile, dict):
        return None
    for key in ("role", "user_type", "userType", "type"):
        value = profile.get(key)
        if isinstance(value, str):
            value = value.strip().lower()
            if value == "transporter":
                value = "trucker"
            if value in ("shipper", "trucker"):
                return value
    return None


def _lookup_disha_role(user_id: str, token: Optional[str] = None) -> Optional[str]:
    """Server-side role only (never a client-sent role): onboarding profile
    first, then the Supabase `profiles.user_type` when Supabase is configured.
    Returns None when no lookup is available."""
    try:
        role = _disha_role_from_profile(_user_store.get_profile(user_id))
        if role:
            return role
    except Exception:
        pass
    if token and settings.supabase_url and settings.supabase_anon_key:
        try:
            rest = getattr(get_store(token), "_rest", None)
            if callable(rest):
                rows = rest("user_profiles", {"id": f"eq.{user_id}", "select": "user_type", "limit": "1"})
                if rows:
                    role = _disha_role_from_profile(rows[0])
                    if role:
                        return role
        except Exception:
            pass
    return None


def _disha_first_present(source: dict, keys: tuple[str, ...]):
    for key in keys:
        if source.get(key) is not None:
            return source[key]
    return None


def _disha_person(merged: dict, nested_keys: tuple[str, ...], name_keys: tuple[str, ...]) -> dict:
    src: dict = {}
    for key in nested_keys:
        value = merged.get(key)
        if isinstance(value, dict):
            src = value
            break
        if isinstance(value, str) and value.strip():
            src = {"full_name": value}
            break
    person: dict = {}
    full_name = src.get("full_name") or src.get("name") or _disha_first_present(merged, name_keys)
    if full_name:
        person["full_name"] = full_name
    rating = src.get("rating", merged.get("rating"))
    if rating is not None:
        person["rating"] = rating
    is_verified = src.get("is_verified", merged.get("is_verified", merged.get("verified")))
    if is_verified is not None:
        person["is_verified"] = is_verified
    return person


def _disha_map_candidates(result: dict, caller_role: Optional[str]) -> tuple[list[dict], list[dict]]:
    """Map backend candidates to the frontend loads/shipments shapes.

    Backend candidates are `{id, source_table, origin_city, destination_city,
    extra: {...row fields...}}` (see tools/matching.rank_candidates). Trip
    rows (capacity_tonnes / transporter_user_id / price_per_tonne) become
    frontend loads with a trucker{}; shipment/request rows (weight_tonnes /
    goods / budget_inr / budget_per_tonne / shipper_user_id) become shipments
    with a shipper{}. Unknown fields are dropped.
    """
    loads: list[dict] = []
    shipments: list[dict] = []
    search_mode = str(result.get("search_mode") or "").lower()
    for candidate in result.get("candidates") or []:
        if not isinstance(candidate, dict):
            continue
        extra = candidate.get("extra") if isinstance(candidate.get("extra"), dict) else {}
        row = candidate.get("row") if isinstance(candidate.get("row"), dict) else {}
        merged = {**row, **extra}
        for key, value in candidate.items():
            if key not in ("extra", "row") and value is not None:
                merged[key] = value

        load_score = sum(1 for k in (
            "available_capacity_tonnes", "capacity_tonnes", "available_capacity",
            "capacity", "price_per_tonne", "rate_per_tonne", "transporter_user_id",
            "trucker", "transporter", "departure_date",
        ) if merged.get(k) is not None)
        shipment_score = sum(1 for k in (
            "budget_per_tonne", "budget_inr", "goods_description", "goods",
            "shipper_user_id", "shipper", "weight_tonnes", "pickup_date",
        ) if merged.get(k) is not None)
        if load_score > shipment_score:
            is_load = True
        elif shipment_score > load_score:
            is_load = False
        else:
            source_table = str(candidate.get("source_table") or merged.get("source_table") or "").lower()
            if source_table in ("trips", "trip", "loads", "load"):
                is_load = True
            elif source_table in ("shipments", "shipment", "requests", "request"):
                is_load = False
            elif search_mode == "find_truck":
                is_load = True
            elif search_mode == "find_load":
                is_load = False
            else:
                is_load = caller_role != "trucker"

        item: dict = {
            "id": merged.get("id"),
            "origin_city": merged.get("origin_city") or merged.get("origin") or "",
            "destination_city": merged.get("destination_city") or merged.get("destination") or "",
        }
        departure_date = _disha_first_present(merged, ("departure_date", "pickup_date", "date"))
        if departure_date:
            item["departure_date"] = departure_date
        if is_load:
            capacity = _disha_first_present(
                merged, ("available_capacity_tonnes", "capacity_tonnes", "available_capacity", "capacity"))
            if capacity is not None:
                item["available_capacity_tonnes"] = capacity
            price = _disha_first_present(merged, ("price_per_tonne", "rate_per_tonne"))
            if price is not None:
                item["price_per_tonne"] = price
            vehicle_type = merged.get("vehicle_type") or merged.get("truck_type") or merged.get("vehicle")
            if vehicle_type:
                item["vehicle_type"] = vehicle_type
            item["trucker"] = _disha_person(
                merged, ("trucker", "transporter", "driver"),
                ("trucker_name", "trucker_full_name", "transporter_name", "transporter_full_name", "driver_name"))
            loads.append(item)
        else:
            weight = _disha_first_present(merged, ("weight_tonnes", "weight_tons", "weight"))
            if weight is not None:
                item["weight_tonnes"] = weight
            budget = _disha_first_present(merged, ("budget_per_tonne", "budget_inr", "budget"))
            if budget is not None:
                item["budget_per_tonne"] = budget
            goods = (merged.get("goods_description") or merged.get("goods")
                     or merged.get("material") or merged.get("goods_desc"))
            if goods:
                item["goods_description"] = goods
            item["shipper"] = _disha_person(
                merged, ("shipper",), ("shipper_name", "shipper_full_name"))
            shipments.append(item)
    return loads, shipments


def _disha_map_pending_action(pending_action, action_id: str) -> Optional[dict]:
    if not isinstance(pending_action, dict) or not pending_action:
        return None
    raw_type = str(pending_action.get("type") or "").strip().lower()
    if raw_type in ("post_load", "post_trip"):
        mapped_type = raw_type
    elif raw_type in ("create_shipment_request", "create_request", "create_load", "create_shipment"):
        mapped_type = "post_load"
    elif raw_type in ("create_transporter_offer", "send_offer", "create_offer",
                      "accept_offer", "reject_offer", "confirm_request", "create_trip"):
        mapped_type = "post_trip"
    elif "trip" in raw_type or "offer" in raw_type or "transporter" in raw_type:
        mapped_type = "post_trip"
    elif "shipment" in raw_type or "load" in raw_type or "request" in raw_type:
        mapped_type = "post_load"
    else:
        payload = pending_action.get("payload") if isinstance(pending_action.get("payload"), dict) else {}
        mapped_type = "post_trip" if any(k in payload for k in ("trip_id", "offer_id", "price_inr")) else "post_load"
    details = pending_action.get("details")
    if details is None:
        details = pending_action.get("payload") if pending_action.get("payload") is not None else {}
    return {
        "type": mapped_type,
        "actionId": action_id,
        "summary": pending_action.get("summary") or "",
        "details": details,
    }


@app.post("/api/disha/chat")
async def disha_chat(body: DishaChatBody, user_id: str = Depends(require_user),
                     auth: tuple[str, str] = Depends(require_token)):
    """LoadSaathi widget chat: streams the assistant reply as NDJSON chunks
    shaped for dishaAgent.ts.

    Backward compatible: a non-streaming response still parses as one
    NDJSON line, so existing single-shot callers keep working. Voice mode
    reads the stream line-by-line so spoken replies can start as soon as the
    first text chunk arrives.
    """
    _check_rate_limit(user_id, "chat", settings.chat_rate_limit_per_min)
    token = auth[1]
    thread_id = body.sessionId or body.thread_id
    # Server-resolved role wins; the website hint is the fallback for
    # conversation routing only (never authorization).
    role_hint = _lookup_disha_role(user_id, token) or body.role
    try:
        _chat_kwargs = {"idempotency_key": body.idempotency_key} if body.idempotency_key else {}
        result = await asyncio.to_thread(service.chat, token, body.message, thread_id, body.lang, role_hint, **_chat_kwargs)
    except HTTPException as exc:
        return _disha_error_response(exc.status_code, str(exc.detail))
    except Exception as exc:
        logger.error("disha_chat_failed: %s", exc)
        return _disha_error_response(500, "service failure")
    if not isinstance(result, dict):
        return _disha_error_response(500, "service failure: invalid service response")
    if result.get("status") == "error":
        message = result.get("error") or result.get("reply") or "service failure"
        return _disha_error_response(500, str(message))

    request_id = result.get("thread_id") or str(uuid.uuid4())
    pending_action = _disha_map_pending_action(result.get("pending_action"), str(request_id))
    loads, shipments = _disha_map_candidates(result, _lookup_disha_role(user_id, token))
    reply = result.get("reply") or result.get("message") or ""
    approval_required = bool(result.get("approval_required") or pending_action is not None)

    async def gen():
        # Stream reply text in small chunks so voice playback can start early.
        for i in range(0, len(reply), 80):
            chunk = reply[i:i + 80]
            yield json.dumps({
                "ok": True,
                "message": chunk,
                "type": "chunk",
                "requestId": request_id,
            }) + "\n"
            await asyncio.sleep(0.01)
        # Final done payload carries all metadata (loads, shipments, pending action).
        yield json.dumps({
            "ok": True,
            "message": reply,
            "spoken_reply": result.get("spoken_reply") or spoken_summary(
                reply,
                status=result.get("status"),
                pending_action=result.get("pending_action"),
                candidates=result.get("candidates") or [],
                language=str(body.lang or "en"),
            ),
            "status": result.get("status"),
            "clarification": result.get("clarification") or None,
            "loads": loads,
            "shipments": shipments,
            "pending_action": pending_action,
            "approval_required": approval_required,
            "agents_run": result.get("agents_run") or [],
            "quote": result.get("quote") or None,
            "requestId": request_id,
            "type": "done",
        }) + "\n"

    return StreamingResponse(gen(), media_type="application/x-ndjson")


@app.post("/api/disha/approve")
def disha_approve(body: DishaApproveBody, auth: tuple[str, str] = Depends(require_token)):
    """LoadSaathi widget approval: approve=true approves, false rejects."""
    _check_rate_limit(auth[0], "write", settings.write_rate_limit_per_min)
    action_id = body.actionId or body.thread_id
    if not action_id:
        return _disha_error_response(422, "actionId or thread_id is required", approved=False)
    token = auth[1]
    try:
        result = service.approve(token, action_id) if body.approve else service.reject(token, action_id)
    except HTTPException as exc:
        return _disha_error_response(exc.status_code, str(exc.detail), approved=False)
    except Exception as exc:
        logger.error("disha_approve_failed: %s", exc)
        return _disha_error_response(500, "service failure", approved=False)
    if not isinstance(result, dict):
        result = {"result": result}
    if result.get("status") == "forbidden":
        return _disha_error_response(403, str(result.get("error") or "forbidden"), approved=False, result=result)
    if result.get("error"):
        return _disha_error_response(404, str(result.get("error")), approved=False, result=result)
    approved = bool(body.approve and result.get("status") != "error")
    payload: dict = {"approved": approved, "result": result}
    if body.approve and result.get("status") == "error":
        payload["error"] = str(result.get("reply") or "service failure")
    return payload


@app.get("/api/disha/auth/verify")
def disha_auth_verify(authorization: Optional[str] = Header(default=None)):
    """LoadSaathi widget auth check. Always 200; role comes from the
    server-side profile lookup only, never from the client."""
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip()
    if not token:
        return {"authenticated": False, "user_id": None, "role": None}
    try:
        claims = verify_token(token)
    except Exception:
        return {"authenticated": False, "user_id": None, "role": None}
    return {
        "authenticated": True,
        "user_id": claims.sub,
        "role": _lookup_disha_role(claims.sub, token),
    }


# ---------------------------------------------------------------------------
# Threads / events
# ---------------------------------------------------------------------------
@app.get("/threads")
def list_threads(user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    return {"threads": service.list_threads(auth[1])}


@app.get("/threads/{thread_id}/events")
def thread_events(thread_id: str, auth: tuple[str, str] = Depends(require_token)):
    result = service.thread_events(auth[1], thread_id)
    if isinstance(result, dict) and result.get("status") == "forbidden":
        raise HTTPException(status_code=403, detail="forbidden")
    if isinstance(result, dict) and result.get("status") == "error":
        raise HTTPException(status_code=404, detail="thread not found")
    return {"thread_id": thread_id, "events": result}


# ---------------------------------------------------------------------------
# Memory (per-user facts, strict isolation)
# ---------------------------------------------------------------------------
@app.get("/memory")
def list_memory(user_id: str = Depends(require_user)):
    return {"facts": _memory.list_facts(user_id)}


@app.post("/memory")
def add_memory(body: FactBody, user_id: str = Depends(require_user)):
    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    fact = _memory.add_fact(user_id, body.text)
    return {"fact": fact}


@app.patch("/memory/{fact_id}")
def update_memory(fact_id: str, body: FactBody, user_id: str = Depends(require_user)):
    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    fact = _memory.update_fact(user_id, fact_id, body.text)
    if fact is None:
        raise HTTPException(status_code=404, detail="fact not found")
    return {"fact": fact}


@app.delete("/memory/{fact_id}")
def delete_memory(fact_id: str, user_id: str = Depends(require_user)):
    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    if not _memory.delete_fact(user_id, fact_id):
        raise HTTPException(status_code=404, detail="fact not found")
    return {"deleted": True}


# ---------------------------------------------------------------------------
# Metrics
# ---------------------------------------------------------------------------
@app.get("/metrics")
def metrics(user_id: str = Depends(require_user)):
    return service.metrics()


# ---------------------------------------------------------------------------
# Portals
# ---------------------------------------------------------------------------
@app.post("/market/search/trips")
def market_search_trips(body: SearchBody, user_id: str = Depends(require_user),
                        auth: tuple[str, str] = Depends(require_token)):
    """Scored trip search (read-only) — used by the Command Center."""
    store = get_store(auth[1])
    from .tools.marketplace import clean_city
    rows = store.search_trips(clean_city(body.origin), clean_city(body.destination))
    intent = {
        "origin": clean_city(body.origin),
        "destination": clean_city(body.destination),
        "weight_tonnes": body.weight_tonnes,
        "pickup_date": body.pickup_date,
        "budget_inr": body.budget_inr,
    }
    from .tools.matching import rank_candidates
    is_demo = bool(getattr(store, "is_demo_store", True))
    candidates = rank_candidates(rows, intent, "find_truck", is_demo=is_demo)
    return {"candidates": candidates, "count": len(candidates),
            "is_demo": is_demo,
            "source": "synthetic_seed_data" if is_demo else "live"}


@app.get("/portal/shipper/requests")
def shipper_requests(user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    store = get_store(auth[1])
    return {"requests": store.get_user_requests(user_id)}


@app.get("/portal/trucker/shipments")
def trucker_shipments(user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    store = get_store(auth[1])
    rows = store.get_pending_shipments()
    is_demo_board = bool(getattr(store, "is_demo_store", True))
    # Neutral scoring for browsing (route match only to the corridor)
    enriched = []
    from .tools.matching import score_candidate
    for row in rows:
        if row.get("status") != "pending":
            continue
        scored = score_candidate(
            row,
            {"origin": row.get("origin_city"), "destination": row.get("destination_city"),
             "budget_inr": row.get("budget_inr"), "pickup_date": row.get("pickup_date")},
            "find_load",
        )
        item = strip_owner_identifiers(dict(row))
        item["score"] = scored["total_score"]
        item["factors"] = scored["factors"]
        item["explanation"] = scored["explanation"]
        item["is_demo"] = is_demo_board
        item["source"] = "synthetic_seed_data" if is_demo_board else "live"
        enriched.append(item)
    enriched.sort(key=lambda r: r["score"], reverse=True)
    return {"shipments": enriched}


@app.get("/portal/trucker/offers")
def trucker_offers(user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    store = get_store(auth[1])
    # Keep the caller's own transporter id (self-identifier, part of the
    # established response contract); production rows also carry the
    # counterparty shipper id, which must never be exposed to the trucker.
    return {"offers": [
        {k: v for k, v in dict(o).items() if k not in ("shipper_id", "shipper_user_id")}
        for o in store.get_user_offers(user_id)
    ]}


@app.get("/portal/shipper/offers")
def shipper_offers(user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    """Offers placed on the signed-in shipper's own requests (for portal
    accept/reject/counter buttons). Counterparty user ids are stripped.

    Includes offers on seeded/demo shipments owned by the shipper as well as
    chat-created requests, so discovery-linked offers are actionable here.
    """
    store = get_store(auth[1])
    out = []
    seen: set[str] = set()

    def _append_offers(parent: dict) -> None:
        for offer in store.get_request_offers(parent["id"]):
            oid = offer.get("id")
            if oid in seen:
                continue
            seen.add(oid)
            item = strip_owner_identifiers(dict(offer))
            item["origin_city"] = parent.get("origin_city")
            item["destination_city"] = parent.get("destination_city")
            item["goods"] = parent.get("goods")
            out.append(item)

    for req in store.get_user_requests(user_id):
        _append_offers(req)
    if hasattr(store, "get_user_shipments"):
        for ship in store.get_user_shipments(user_id):
            _append_offers(ship)
    return {"offers": out}


class PortalCounterBody(BaseModel):
    price_inr: float = Field(gt=0)


def _portal_offer_action(tool_name: str, offer_id: str, user_id: str, token: str, args: dict):
    """Run a marketplace write tool from the portal.

    The tool layer re-checks completed-profile role and request ownership,
    so these direct endpoints are as safe as the chat approval path: the
    button click in the portal is the user's explicit confirmation.
    """
    from .context import clear_request_context, set_request_context
    from .tools.registry import get_tool as _get_tool

    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    set_request_context(user_id, token)
    try:
        result = _get_tool(tool_name).run(get_store(token), args)
    finally:
        clear_request_context()
    if not result.ok:
        status_code = (
            403 if result.error_code == "business_logic"
            else 404 if result.error_code == "not_found"
            else 500
        )
        raise HTTPException(status_code=status_code, detail=result.error or "action failed")
    return {"ok": True, "tool": tool_name, "offer_id": offer_id, "result": result.data}


@app.post("/portal/offers/{offer_id}/accept")
def portal_accept_offer(offer_id: str, user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    return _portal_offer_action("accept_offer", offer_id, user_id, auth[1], {"offer_id": offer_id})


@app.post("/portal/offers/{offer_id}/reject")
def portal_reject_offer(offer_id: str, user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    return _portal_offer_action("reject_offer", offer_id, user_id, auth[1], {"offer_id": offer_id})


@app.post("/portal/offers/{offer_id}/counter")
def portal_counter_offer(offer_id: str, body: PortalCounterBody, user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    return _portal_offer_action(
        "counter_offer", offer_id, user_id, auth[1],
        {"offer_id": offer_id, "price_inr": body.price_inr},
    )


# ---------------------------------------------------------------------------
# Trucker portal extensions
# ---------------------------------------------------------------------------

@app.get("/portal/trucker/vehicle-options")
def trucker_vehicle_options(user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    """Real seeded vehicle options for truckers to post trips / match loads."""
    store = get_store(auth[1])
    return {"vehicle_options": store.get_vehicle_options()}


@app.post("/portal/trucker/shipments/{shipment_id}/finish")
def trucker_finish_shipment(
    shipment_id: str,
    body: dict,
    user_id: str = Depends(require_user),
    auth: tuple[str, str] = Depends(require_token),
):
    """Trucker marks his own trip as completed with a delivery summary."""
    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    summary = str(body.get("summary") or "").strip()
    if not summary:
        raise HTTPException(status_code=422, detail="summary is required")
    note = str(body.get("note") or "").strip()
    # Use the tool registry path so role/ownership checks apply.
    from .context import clear_request_context, set_request_context
    from .tools.registry import get_tool as _get_tool
    set_request_context(user_id, auth[1])
    try:
        result = _get_tool("finish_shipment").run(get_store(auth[1]), {
            "trip_id": shipment_id,
            "summary": summary,
            "note": note,
        })
    finally:
        clear_request_context()
    if not result.ok:
        status_code = (
            403 if result.error_code == "business_logic"
            else 404 if result.error_code == "not_found"
            else 500
        )
        raise HTTPException(status_code=status_code, detail=result.error or "finish failed")
    return {"ok": True, "tool": "finish_shipment", "trip_id": shipment_id, "result": result.data}


@app.post("/portal/offers/{offer_id}/withdraw")
def portal_withdraw_own_offer(
    offer_id: str,
    user_id: str = Depends(require_user),
    auth: tuple[str, str] = Depends(require_token),
):
    """Trucker withdraws / rejects his own pending offer."""
    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    from .context import clear_request_context, set_request_context
    from .tools.registry import get_tool as _get_tool
    set_request_context(user_id, auth[1])
    try:
        result = _get_tool("reject_own_offer").run(get_store(auth[1]), {"offer_id": offer_id})
    finally:
        clear_request_context()
    if not result.ok:
        status_code = (
            403 if result.error_code == "business_logic"
            else 404 if result.error_code == "not_found"
            else 500
        )
        raise HTTPException(status_code=status_code, detail=result.error or "withdraw failed")
    return {"ok": True, "tool": "reject_own_offer", "offer_id": offer_id, "result": result.data}


@app.get("/portal/notifications")
def notifications(user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    store = get_store(auth[1])
    try:
        rows = store.get_user_notifications(user_id)
    except Exception:
        rows = []
    return {"notifications": rows}


@app.get("/portal/shipper/shipments/{request_id}/tracking")
def portal_shipment_tracking(request_id: str, user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    """Portal-facing tracking: shipment status + milestone history for one
    request. Visible to the shipper (owner) and to any transporter who has an
    offer on that request."""
    store = get_store(auth[1])
    status = store.get_request_status(request_id)
    if status is None:
        raise HTTPException(status_code=404, detail="request not found")
    if status.get("shipper_user_id") and status["shipper_user_id"] != user_id:
        offers = store.get_request_offers(request_id)
        has_offer = any(o.get("transporter_user_id") == user_id for o in offers)
        if not has_offer:
            raise HTTPException(status_code=403, detail="not authorized to track this request")
    public_status = {k: v for k, v in status.items() if k != "shipper_user_id"}
    # Resolve trip + milestones (requests have no trip_id; use accepted offer).
    offers = store.get_request_offers(request_id)
    trip_id = status.get("trip_id")
    if not trip_id:
        accepted = next(
            (o for o in offers if str(o.get("status") or "").lower() == "accepted" and o.get("trip_id")),
            None,
        )
        linked = accepted or next((o for o in offers if o.get("trip_id")), None)
        trip_id = linked.get("trip_id") if linked else None
    try:
        milestones = store.get_milestones(trip_id) if trip_id else []
    except Exception:
        milestones = []
    is_demo = bool(getattr(store, "is_demo_store", True))
    return {
        "request": public_status,
        "trip_id": trip_id,
        "milestones": milestones,
        "milestones_count": len(milestones),
        "last_milestone": milestones[-1].get("milestone") if milestones else None,
        "last_update_at": milestones[-1].get("created_at") if milestones else None,
        "is_demo": is_demo,
        "source": "synthetic_seed_data" if is_demo else "live",
    }


@app.get("/portal/shipper/shipments/{request_id}/epod")
def portal_shipment_epod(request_id: str, user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    """ePOD (proof of delivery): confirms whether a shipment is delivered and
    returns the milestone history as delivery evidence. Visible only to the
    shipper who owns the request (a transporter's own trips surface via their
    offer history, not this endpoint)."""
    store = get_store(auth[1])
    status = store.get_request_status(request_id)
    if status is None:
        raise HTTPException(status_code=404, detail="request not found")
    if status.get("shipper_user_id") and status["shipper_user_id"] != user_id:
        raise HTTPException(status_code=403, detail="only the shipper can retrieve ePOD for this shipment")
    # Resolve trip via accepted offer (requests have no trip_id).
    offers = store.get_request_offers(request_id)
    accepted = next(
        (o for o in offers if str(o.get("status") or "").lower() == "accepted"),
        None,
    )
    trip_id = status.get("trip_id") or (accepted.get("trip_id") if accepted else None)
    try:
        milestones = store.get_milestones(trip_id) if trip_id else []
    except Exception:
        milestones = []
    delivered_milestone = next(
        (m for m in reversed(milestones) if str(m.get("milestone") or "").lower() == "delivered"),
        None,
    )
    delivery_proofs: list = []
    if hasattr(store, "get_delivery_proofs"):
        try:
            delivery_proofs = store.get_delivery_proofs(request_id, trip_id) or []
        except Exception:
            delivery_proofs = []
    # Delivered ONLY on terminal status, a `delivered` milestone, or an
    # accepted/auto-accepted delivery proof. Submitted/disputed/rejected
    # proofs and `confirmed`/`matched` (booked) never count as delivered.
    accepted_proofs = [
        p for p in delivery_proofs
        if str(p.get("status") or "").strip().lower() in ("accepted", "auto_accepted")
    ]
    is_delivered = (
        str(status.get("status") or "").lower() in ("completed", "delivered")
        or delivered_milestone is not None
        or bool(accepted_proofs)
    )
    public_status = {k: v for k, v in status.items() if k != "shipper_user_id"}
    is_demo = bool(getattr(store, "is_demo_store", True))
    return {
        "request_id": request_id,
        "trip_id": trip_id,
        "status": public_status.get("status"),
        "delivered": is_delivered,
        "confirmed_at": public_status.get("confirmed_at"),
        "origin_city": public_status.get("origin_city"),
        "destination_city": public_status.get("destination_city"),
        "goods": public_status.get("goods"),
        "weight_tonnes": public_status.get("weight_tonnes"),
        "milestones": milestones,
        "delivery_proofs": delivery_proofs,
        "delivery_milestone": delivered_milestone.get("milestone") if delivered_milestone else None,
        "delivery_at": delivered_milestone.get("created_at") if delivered_milestone else None,
        "is_demo": is_demo,
        "source": "synthetic_seed_data" if is_demo else "live",
    }


# ---------------------------------------------------------------------------
# Tracking — shipment status and milestone history
# ---------------------------------------------------------------------------

@app.get("/api/tracking/{request_id}")
def tracking_status(request_id: str, user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    """Get the current status of a shipment request for tracking."""
    store = get_store(auth[1])
    status = store.get_request_status(request_id)
    if status is None:
        raise HTTPException(status_code=404, detail="request not found")
    # Role-based visibility: shipper can see their own requests, transporter
    # can see requests they have offers on
    if status.get("shipper_user_id") and status["shipper_user_id"] != user_id:
        # Check if user has an offer on this request
        offers = store.get_request_offers(request_id)
        has_offer = any(o.get("transporter_user_id") == user_id for o in offers)
        if not has_offer:
            raise HTTPException(status_code=403, detail="not authorized to track this request")
    # Owner id was fetched only for the check above; never return it.
    public_status = {k: v for k, v in status.items() if k != "shipper_user_id"}
    # Label from the store, not the LLM mode: a keyless run against SQLite still
    # serves synthetic rows even when settings.demo_mode is False.
    is_demo = bool(getattr(store, "is_demo_store", True))
    return {"request": public_status, "is_demo": is_demo,
            "source": "synthetic_seed_data" if is_demo else "live"}


@app.get("/api/tracking/{request_id}/milestones")
def tracking_milestones(request_id: str, user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    """Get milestone history for a shipment request's trip."""
    store = get_store(auth[1])
    req = store.get_request(request_id)
    if req is None and hasattr(store, "get_shipment"):
        req = store.get_shipment(request_id)
    if req is None:
        raise HTTPException(status_code=404, detail="request not found")
    # Same role-based visibility as tracking_status
    offers = store.get_request_offers(request_id)
    if req.get("shipper_user_id") and req["shipper_user_id"] != user_id:
        has_offer = any(o.get("transporter_user_id") == user_id for o in offers)
        if not has_offer:
            raise HTTPException(status_code=403, detail="not authorized to view milestones")
    # Milestones key on trips, requests have no trip_id column: resolve via
    # the accepted offer's trip first, then any offer carrying a trip link.
    trip_id = req.get("trip_id")
    if not trip_id:
        accepted = next(
            (o for o in offers if str(o.get("status") or "").lower() == "accepted" and o.get("trip_id")),
            None,
        )
        linked = accepted or next((o for o in offers if o.get("trip_id")), None)
        trip_id = linked.get("trip_id") if linked else None
    try:
        milestones = store.get_milestones(trip_id) if trip_id else []
    except Exception:  # noqa: BLE001 - live milestones table may not exist yet
        milestones = []
    return {"request_id": request_id, "trip_id": trip_id, "milestones": milestones}


class MilestoneBody(BaseModel):
    milestone: str = Field(min_length=1, max_length=50)
    note: str = Field(default="", max_length=500)


@app.post("/api/tracking/{trip_id}/milestones")
def tracking_record_milestone(
    trip_id: str,
    body: MilestoneBody,
    user_id: str = Depends(require_user),
    auth: tuple[str, str] = Depends(require_token),
):
    """Record a transit milestone (trucker status update). Only the trip's
    own transporter may post milestones on it."""
    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    store = get_store(auth[1])
    trip = store.get_trip(trip_id) if hasattr(store, "get_trip") else None
    if trip is None:
        raise HTTPException(status_code=404, detail="trip not found")
    # Fail closed: a trip with no recorded owner must not be writable by anyone.
    if not trip.get("transporter_user_id") or trip["transporter_user_id"] != user_id:
        raise HTTPException(status_code=403, detail="only the trip's transporter can record milestones")
    return store.record_milestone(trip_id, user_id, body.milestone, body.note)


# ---------------------------------------------------------------------------
# Customer Support — tickets
# ---------------------------------------------------------------------------

class SupportTicketBody(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    priority: str = Field(default="medium", max_length=20)


@app.post("/api/support/tickets")
def support_create_ticket(
    body: SupportTicketBody,
    user_id: str = Depends(require_user),
    auth: tuple[str, str] = Depends(require_token),
):
    """Create a support ticket."""
    _check_rate_limit(user_id, "write", settings.write_rate_limit_per_min)
    store = get_store(auth[1])
    ticket = store.create_support_ticket(
        user_id=user_id,
        subject=body.subject,
        description=body.description,
        priority=body.priority,
    )
    return {"ticket": ticket, "is_demo": True, "source": "synthetic_seed_data"}


@app.get("/api/support/tickets")
def support_list_tickets(user_id: str = Depends(require_user), auth: tuple[str, str] = Depends(require_token)):
    """List the current user's support tickets."""
    store = get_store(auth[1])
    tickets = store.get_user_support_tickets(user_id)
    return {"tickets": tickets, "is_demo": True, "source": "synthetic_seed_data"}
