/**
 * Notifications (brief screen 33).
 * The endpoint is read-only in this build, so the screen is explicitly read-only
 * instead of offering a mark-as-read control that cannot persist.
 */
import { useCallback, useEffect, useState } from "react";
import { notifications, NotificationRow } from "../lib/api";
import { Card, Badge, CapabilityBadge, PageHeader } from "../ui/primitives";
import { EmptyState, ErrorState, LoadingState } from "../ui/feedback";
import { DishaMascot } from "../ui/mascot";
import { relative } from "../lib/format";
import { Bell } from "lucide-react";

const TYPE_TONE: Record<string, "neutral" | "warning" | "success" | "intel"> = {
  request: "warning",
  offer: "intel",
  booking: "success",
  system: "neutral",
};

export function NotificationsPage() {
  const [rows, setRows] = useState<NotificationRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setRows(await notifications());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load notifications.");
      setRows([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <PageHeader
        eyebrow="Operations"
        title="Notifications"
        subtitle="Messages the backend recorded for your account."
        actions={<CapabilityBadge state="read_only" label="Read-only" />}
      />

      <div className="mb-4 rounded-lg border border-bl-200 bg-bl-50 px-3 py-2.5">
        <p className="text-caption text-ink-2">
          Marking as read is not implemented — there is no write endpoint for notifications. The list
          is therefore honest about being informational only.
        </p>
      </div>

      {error ? (
        <ErrorState title="Could not load notifications" detail={error} onRetry={load} />
      ) : rows === null ? (
        <Card>
          <LoadingState label="Loading notifications…" rows={2} />
        </Card>
      ) : rows.length === 0 ? (
        <Card>
          <EmptyState
            mascot={<DishaMascot expression="welcoming" size="lg" />}
            title="No notifications"
            hint="When a request, offer or booking changes, the notification appears here."
          />
        </Card>
      ) : (
        <div className="space-y-2">
          {rows.map((n) => (
            <Card key={n.id} className="flex items-start gap-3 p-3.5">
              <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-nv-50 text-ink-3">
                <Bell size={15} aria-hidden />
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-body-sm font-semibold text-ink">{n.title}</span>
                  <Badge tone={TYPE_TONE[n.type] ?? "neutral"}>{n.type}</Badge>
                  {n.read === 0 && <Badge tone="brand">unread</Badge>}
                </div>
                <p className="mt-0.5 text-body-sm text-ink-2">{n.body}</p>
                <p className="mt-1 font-mono text-caption text-ink-4">
                  {n.id} · {relative(n.created_at)}
                </p>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
