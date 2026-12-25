import { useCallback, useEffect, useState } from "react";
import { myNotifications, NotificationRow } from "../lib/api";
import { GlassCard } from "./ui/GlassCard";
import { Bell, RefreshCw } from "lucide-react";

/** In-app notifications written by marketplace events (offer received,
 *  accepted, rejected, countered, booking confirmed, new matching load).
 *  Delivery beyond in-app rows depends on the configured webhook bridge;
 *  this panel shows exactly what the backend recorded. */
export function NotificationsPanel() {
  const [rows, setRows] = useState<NotificationRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setBusy(true);
    setError(null);
    try {
      setRows(await myNotifications());
    } catch (e) {
      setError(e instanceof Error ? e.message : "failed to load notifications");
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  return (
    <GlassCard className="p-5 mt-6">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 flex items-center gap-2">
          <Bell size={13} /> Notifications
        </h2>
        <button
          onClick={() => void refresh()}
          disabled={busy}
          aria-label="Refresh notifications"
          className="press p-2 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-800 disabled:opacity-40"
        >
          <RefreshCw size={13} className={busy ? "animate-spin" : ""} />
        </button>
      </div>
      {error && <div className="text-xs text-red-400 mb-2">{error}</div>}
      {rows.length === 0 ? (
        <p className="text-xs text-slate-500 py-2">No notifications yet. Offer, acceptance, and booking events will appear here.</p>
      ) : (
        <ul className="space-y-2">
          {rows.map((n) => (
            <li key={n.id} className="rounded-lg bg-slate-950 border border-slate-800 px-3 py-2">
              <div className="text-xs font-semibold text-slate-100">{n.title || n.type}</div>
              {n.body && <div className="text-xs text-slate-400 mt-0.5">{n.body}</div>}
              <div className="text-[10px] text-slate-600 mt-1">
                {n.created_at ? new Date(n.created_at).toLocaleString() : ""} · {n.id}
              </div>
            </li>
          ))}
        </ul>
      )}
    </GlassCard>
  );
}
