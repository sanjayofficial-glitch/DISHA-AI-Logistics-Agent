"""Counterparty notifications for marketplace events.

Delivery contract (honest by construction):
- An in-app notification row is always written to the recipient via the
  active store (SQLite demo or live Supabase ``notifications`` table).
- When ``NOTIFICATION_WEBHOOK_URL`` is configured, the same notification is
  POSTed as JSON to that endpoint, where an email/push/WhatsApp bridge can
  subscribe. With no webhook configured, delivery is in-app only and callers
  must not claim an SMS/email/push was sent.
- Notification failures never fail the marketplace write that triggered
  them: the write already succeeded, and a missed notification is counted
  and logged by exception class name only (never payloads, URLs with
  credentials, or row contents).

Required staging test before relying on live notifications: with two test
users on a staging Supabase project, submit an offer via the transporter
JWT and confirm the shipper's in-app row is actually inserted. Under a
strict own-row INSERT policy (user_id = auth.uid()) cross-user inserts
from the caller's JWT are denied by RLS and surface here only as
row_failed counter increments. Do not bypass RLS and do not use a
service-role key from this backend to work around it without a reviewed
policy decision.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

from .config import settings
from .logging_config import get_logger

logger = get_logger(__name__)

# Process-local outcome counters for observability. Values are counts only;
# no recipient, payload, or error text is retained here.
_notification_stats: dict[str, int] = {"delivered": 0, "row_failed": 0, "webhook_failed": 0}


def get_notification_stats() -> dict[str, int]:
    """Return a copy of notification outcome counters (sanitized metrics)."""
    return dict(_notification_stats)


def notify_counterparty(
    store: Any,
    recipient_id: str | None,
    type_: str,
    title: str,
    body: str,
) -> dict | None:
    """Write an in-app notification row for ``recipient_id`` and best-effort
    forward it to the configured delivery webhook. Returns the row or None.
    """
    if not recipient_id:
        return None
    row = None
    try:
        row = store.send_notification(recipient_id, type_, title, body)
        _notification_stats["delivered"] += 1
    except Exception as exc:  # noqa: BLE001 - never fail the triggering write
        _notification_stats["row_failed"] += 1
        logger.warning("notification_row_failed", extra={"reason": exc.__class__.__name__})
        return None

    webhook = (settings.notification_webhook_url or "").strip()
    if webhook:
        try:
            import httpx

            httpx.post(
                webhook,
                json={
                    "recipient_id": recipient_id,
                    "type": type_,
                    "title": title,
                    "body": body,
                    "notification_id": row.get("id") if isinstance(row, dict) else None,
                    "ts": _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds"),
                },
                timeout=5.0,
            )
        except Exception as exc:  # noqa: BLE001 - delivery bridge is best-effort
            _notification_stats["webhook_failed"] += 1
            logger.warning("notification_webhook_failed", extra={"reason": exc.__class__.__name__})
    return row
