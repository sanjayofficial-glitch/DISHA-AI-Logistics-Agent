"""AgentService — drives the LangGraph workflow per HTTP request.

Ownership model:
  * The verified user id lives in graph state (needed for isolation checks).
  * The raw JWT is request-scoped runtime context (contextvars), refreshed and
    revalidated on /approve. It is never persisted to checkpoints.
"""
from __future__ import annotations

import uuid

from . import events as events_mod
from .config import settings
from .context import clear_request_context, set_request_context
from .db.user_store import DishaUserStore
from .graph import create_graph
from .providers import ProviderError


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

    def chat(self, token: str, message: str, thread_id: str | None = None, lang: str | None = None) -> dict:
        from .auth import verify_token

        claims = verify_token(token)
        user_id = claims.sub
        tid = thread_id or f"thr-{uuid.uuid4().hex[:12]}"
        # Normalize reply language: hi* -> hi, everything else -> en. The raw
        # JWT is deliberately NOT placed in state (checkpoints persist it);
        # it lives only in request contextvars for this call.
        language = "hi" if str(lang or "").lower().startswith("hi") else "en"
        set_request_context(user_id, token)
        try:
            graph = self._ensure_graph()
            profile = self._user_store.get_profile(user_id)
            initial = {
                "thread_id": tid,
                "user_id": user_id,
                "language": language,
                "message": message,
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
                "reply": f"AI provider unavailable. {exc}",
                "provider": "unavailable",
                "approval_required": False,
                "pending_action": None,
            }
        finally:
            clear_request_context()

    def approve(self, token: str, thread_id: str) -> dict:
        from .auth import verify_token
        from . import events as events_mod
        from .nodes._shared import _run_tool
        from .database import get_store

        claims = verify_token(token)
        user_id = claims.sub
        graph = self._ensure_graph()
        state = graph.get_state(self._config(thread_id))
        if not state or not state.values:
            return {"error": "thread not found", "status": "error"}
        owner = state.values.get("user_id")
        if owner != user_id:
            return {"error": "forbidden: not your thread", "status": "forbidden"}
        pa = state.values.get("pending_action")
        if not pa:
            return {"error": "nothing to approve", "status": "error"}
        set_request_context(user_id, token)
        try:
            # Revalidate JWT on approval — token must still be valid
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
                graph.update_state(
                    self._config(thread_id),
                    {
                        "status": "error",
                        "reply": f"The write failed: {result.error}",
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
        except ProviderError as exc:
            return {"status": "error", "reply": f"AI provider unavailable. {exc}"}
        finally:
            clear_request_context()

    def reject(self, token: str, thread_id: str) -> dict:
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
        return {
            "thread_id": thread_id,
            "status": result.get("status", "ok"),
            "reply": result.get("reply", ""),
            "clarification": result.get("clarification") or None,
            "provider": result.get("provider", ""),
            "llm_provider": result.get("llm_provider") or result.get("provider", ""),
            "stt_provider": result.get("stt_provider") or "",
            "tts_provider": result.get("tts_provider") or "",
            "approval_required": bool(result.get("approval_required")),
            "pending_action": pending,
            "candidates": result.get("candidates", [])[:5],
            "search_mode": result.get("search_mode"),
            "auto_filled": result.get("auto_filled") or None,
            "demo_mode": result.get("demo_mode", settings.demo_mode),
        }


service = AgentService()
