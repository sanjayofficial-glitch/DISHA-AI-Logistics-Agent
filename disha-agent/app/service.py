"""AgentService — drives the LangGraph workflow per HTTP request.

Ownership model:
  * The verified user id lives in graph state (needed for isolation checks).
  * The raw JWT is request-scoped runtime context (contextvars), refreshed and
    revalidated on /approve. It is never persisted to checkpoints.
"""
from __future__ import annotations

import datetime as _dt
import threading
import uuid

from . import events as events_mod
from .config import settings
from .context import clear_request_context, set_request_context
from .db.interface import strip_owner_identifiers
from .db.user_store import DishaUserStore
from .graph import create_graph
from .logging_config import get_logger
from .providers import ProviderError

logger = get_logger(__name__)

# One lock per thread serializes approve(): two concurrent approvals (double
# click, two tabs) must not both execute the same pending write.
_approve_locks: dict[str, threading.Lock] = {}
_approve_locks_guard = threading.Lock()
_PENDING_TTL_SECONDS = 30 * 60


def _thread_lock(thread_id: str) -> threading.Lock:
    with _approve_locks_guard:
        lock = _approve_locks.get(thread_id)
        if lock is None:
            lock = threading.Lock()
            _approve_locks[thread_id] = lock
        return lock


class AgentService:
    def __init__(self) -> None:
        self.graph = None
        self._events = events_mod.EventStore()
        self._user_store = DishaUserStore()

    def _ensure_graph(self):
        if self.graph is None:
            self.graph = create_graph()
        return self.graph

    def _config(self, thread_id: str) -> dict:
        return {"configurable": {"thread_id": thread_id}}

    def chat(self, token: str, message: str, thread_id: str | None = None, lang: str | None = None, role_hint: str | None = None, idempotency_key: str | None = None) -> dict:
        from .auth import verify_token
        from .voice import normalize_freight_transcript

        claims = verify_token(token)
        user_id = claims.sub
        tid = thread_id or f"thr-{uuid.uuid4().hex[:12]}"
        # Normalize reply language: hi* -> hi, everything else -> en. The raw
        # JWT is deliberately NOT placed in state (checkpoints persist it);
        # it lives only in request contextvars for this call.
        language = "hi" if str(lang or "").lower().startswith("hi") else "en"
        # Voice-transcript normalization for the chat path too: browser STT
        # output ("find notes", Devanagari cities, number words) reaches the
        # same extraction the voice pipeline uses, instead of failing raw.
        normalized_message = normalize_freight_transcript(message) or message
        set_request_context(user_id, token)
        try:
            graph = self._ensure_graph()
            # Thread ownership: a client-supplied thread_id must belong to
            # the caller. Without this check, knowing another user's thread
            # id leaks their intent/candidates and lets the caller approve
            # their staged write (checkpoint user_id gets overwritten).
            try:
                _existing = graph.get_state(self._config(tid))
                _owner = (_existing.values or {}).get("user_id") if _existing else None
            except Exception:
                _owner = None
            if _owner and _owner != user_id:
                return {
                    "thread_id": tid,
                    "status": "forbidden",
                    "reply": "This conversation belongs to another user.",
                    "provider": "",
                    "approval_required": False,
                    "pending_action": None,
                    "candidates": [],
                    "demo_mode": settings.demo_mode,
                }
            profile = self._user_store.get_profile(user_id)
            # Conversational role (shipper vs trucker) for flow routing.
            # Server profile wins when present; the website's role hint is
            # a UX signal only and never grants access: every write still
            # requires this verified JWT plus explicit approval.
            def _clean_role(value) -> str:
                v = str(value or "").strip().lower()
                if v == "transporter":
                    v = "trucker"
                return v if v in ("shipper", "trucker") else ""

            role = _clean_role((profile or {}).get("role")) or _clean_role(role_hint)
            initial = {
                "thread_id": tid,
                "user_id": user_id,
                "language": language,
                "role": role,
                "message": normalized_message,
                "raw_message": message,
                "idempotency_key": idempotency_key or "",
                "user_profile": profile,
            }
            try:
                result = graph.invoke(initial, self._config(tid))
            except Exception as exc:  # langgraph versions may raise GraphInterrupt
                if "interrupt" in exc.__class__.__name__.lower():
                    result = graph.get_state(self._config(tid)).values
                else:
                    raise
            return self._respond(tid, user_id, result)
        except ProviderError as exc:
            return {
                "thread_id": tid,
                "status": "error",
                "reply": "The AI provider is unavailable right now. Please try again in a moment.",
                "provider": "unavailable",
                "approval_required": False,
                "pending_action": None,
            }
        except Exception as exc:  # never die silently mid-stream after HTTP 200
            logger.error("chat_failed: %s", exc)
            return {
                "thread_id": tid,
                "status": "error",
                "reply": "Something went wrong while processing that. Please try again.",
                "provider": "unavailable",
                "approval_required": False,
                "pending_action": None,
                "candidates": [],
                "demo_mode": settings.demo_mode,
            }
        finally:
            clear_request_context()

    def approve(self, token: str, thread_id: str) -> dict:
        from .auth import verify_token
        from .nodes._shared import _run_tool
        from .database import get_store

        claims = verify_token(token)
        user_id = claims.sub
        graph = self._ensure_graph()
        # Serialize approvals per thread: the read-check-execute-clear window
        # must be atomic or two concurrent calls execute the same write twice.
        with _thread_lock(thread_id):
            return self._approve_locked(token, user_id, thread_id, graph, _run_tool, get_store)

    def _approve_locked(self, token, user_id, thread_id, graph, _run_tool, get_store) -> dict:
        state = graph.get_state(self._config(thread_id))
        if not state or not state.values:
            return {"error": "thread not found", "status": "error"}
        owner = state.values.get("user_id")
        if owner != user_id:
            return {"error": "forbidden: not your thread", "status": "forbidden"}
        pa = state.values.get("pending_action")
        if not pa:
            return {"error": "nothing to approve", "status": "error"}
        # Stale staged actions expire: prices/routes may have moved on.
        created_raw = str(pa.get("created_at") or "")
        if created_raw:
            try:
                created = _dt.datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
                age = (_dt.datetime.now(_dt.timezone.utc) - created).total_seconds()
                if age > _PENDING_TTL_SECONDS:
                    graph.update_state(
                        self._config(thread_id),
                        {"status": "error", "reply": "That action expired. Please start again.",
                         "pending_action": None, "approval_required": False},
                    )
                    return {"status": "error", "reply": "That action expired. Please describe it again so I can prepare a fresh one."}
            except ValueError:
                pass
        set_request_context(user_id, token)
        try:
            # Revalidate JWT on approval — token must still be valid
            from .auth import verify_token

            claims = verify_token(token)
            if claims.sub != user_id:
                return {"error": "forbidden: token user mismatch", "status": "forbidden"}

            # Manually execute the pending tool — never auto-execute via graph
            store = get_store(token)
            result = _run_tool(pa["type"], store, pa["payload"])
            stamps = {
                "llm_provider": state.values.get("llm_provider"),
                "stt_provider": state.values.get("stt_provider"),
                "tts_provider": state.values.get("tts_provider"),
                "demo_mode": state.values.get("demo_mode"),
            }
            if result.ok:
                graph.update_state(
                    self._config(thread_id),
                    {
                        "status": "done",
                        "reply": f"Done — {pa['summary']}. (written: {result.data})",
                        "pending_action": None,
                        "approval_required": False,
                    },
                )
                self._events.append(thread_id, user_id, "execute", "done", pa["summary"])
                return self._respond(thread_id, user_id, {
                    "status": "done",
                    "reply": f"Done — {pa['summary']}. (written: {result.data})",
                    "pending_action": None,
                    "approval_required": False,
                    **stamps,
                })
            else:
                # Clear the pending action on failure: it must not be
                # re-approvable forever. The user restates the request.
                graph.update_state(
                    self._config(thread_id),
                    {
                        "status": "error",
                        "reply": f"The write failed: {result.error}",
                        "pending_action": None,
                        "approval_required": False,
                    },
                )
                self._events.append(thread_id, user_id, "execute", "error", str(result.error))
                return {
                    "status": "error",
                    "reply": f"The write failed: {result.error}",
                    "pending_action": None,
                    "approval_required": False,
                    **stamps,
                }
        except ProviderError:
            return {"status": "error", "reply": "The AI provider is unavailable right now. Please try again in a moment."}
        finally:
            clear_request_context()

    def reject(self, token: str, thread_id: str) -> dict:
        # Same per-thread lock as approve(): a concurrent approve/reject pair
        # must not race over the same staged write.
        with _thread_lock(thread_id):
            return self._reject_locked(token, thread_id)

    def _reject_locked(self, token: str, thread_id: str) -> dict:
        from .auth import verify_token

        claims = verify_token(token)
        user_id = claims.sub
        graph = self._ensure_graph()
        state = graph.get_state(self._config(thread_id))
        if not state or not state.values:
            return {"error": "thread not found", "status": "error"}
        if state.values.get("user_id") != user_id:
            return {"error": "forbidden: not your thread", "status": "forbidden"}
        if not state.values.get("pending_action"):
            return {"error": "nothing to reject", "status": "error"}
        graph.update_state(
            self._config(thread_id),
            {
                "approval_required": False,
                "pending_action": None,
                "status": "done",
                "reply": "Action rejected. Nothing was written.",
            },
        )
        self._events.append(thread_id, user_id, "coordinate", "rejected", "user rejected the pending action")
        return {"thread_id": thread_id, "status": "done", "reply": "Action rejected. Nothing was written.",
                "approval_required": False, "pending_action": None}

    def thread_events(self, token: str, thread_id: str) -> list[dict] | dict:
        from .auth import verify_token

        user_id = verify_token(token).sub
        graph = self._ensure_graph()
        state = graph.get_state(self._config(thread_id))
        if state and state.values and state.values.get("user_id") != user_id:
            return {"error": "forbidden", "status": "forbidden"}
        if state is None or not state.values:
            return {"error": "thread not found", "status": "error"}
        return self._events.list_for_thread(thread_id)

    def list_threads(self, token: str) -> list[str]:
        from .auth import verify_token

        user_id = verify_token(token).sub
        return self._events.thread_ids_for_user(user_id)

    def metrics(self) -> dict:
        return self._events.metrics()

    def _respond(self, thread_id: str, user_id: str, result: dict) -> dict:
        pending = result.get("pending_action")
        # Strip counterparty owner ids from candidate extras before they
        # leave the server (search results are shown to the other side).
        _cands = []
        for _c in result.get("candidates", []) or []:
            if isinstance(_c, dict):
                _cc = dict(_c)
                _ex = _cc.get("extra")
                if isinstance(_ex, dict):
                    _cc["extra"] = strip_owner_identifiers(_ex)
                _cands.append(_cc)
            else:
                _cands.append(_c)
        _spoken = None
        try:
            from .voice import spoken_summary

            _spoken = spoken_summary(
                result.get("reply") or "",
                status=result.get("status"),
                pending_action=pending,
                candidates=_cands,
                language=str(result.get("language") or "en"),
            )
        except Exception:
            _spoken = None
        return {
            "thread_id": thread_id,
            "status": result.get("status", "ok"),
            "reply": result.get("reply", ""),
            "clarification": result.get("clarification")
            or (result.get("intent") or {}).get("clarification")
            or None,
            "provider": result.get("provider", ""),
            "llm_provider": result.get("llm_provider") or result.get("provider", ""),
            "stt_provider": result.get("stt_provider") or "",
            "tts_provider": result.get("tts_provider") or "",
            "approval_required": bool(result.get("approval_required")),
            "pending_action": pending,
            # Honor an explicit browse count ("5 loads dikhao") up to 20;
            # default stays 5 like before.
            "candidates": _cands[
                : max(5, min(int((result.get("intent") or {}).get("limit") or 5), 20))
            ],
            "search_mode": result.get("search_mode"),
            "auto_filled": result.get("auto_filled") or None,
            "quote": result.get("quote") or None,
            "spoken_reply": _spoken,
            "demo_mode": result.get("demo_mode", settings.demo_mode),
            # Multi-agent transparency: which specialist agents ran this turn,
            # in delegation order (app/agents.py trace).
            "agents_run": [t.get("agent") for t in (result.get("agent_trace") or [])],
            "agent_trace": result.get("agent_trace") or [],
            "tracking": result.get("tracking"),
            "negotiation_advice": result.get("negotiation_advice"),
        }


service = AgentService()
