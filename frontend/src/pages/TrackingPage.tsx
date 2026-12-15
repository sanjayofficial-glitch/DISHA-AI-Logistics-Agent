import { useCallback, useEffect, useState } from "react";
import { trackingStatus, trackingMilestones, TrackingStatus, TrackingMilestone } from "../lib/api";
import { DemoBadge } from "../components/DemoBadge";
import { GlassCard } from "../components/ui/GlassCard";
import { EmptyState } from "../components/ui/EmptyState";
import { StatusPill } from "../components/ui/StatusPill";
import { MapPin, Truck, Clock, RefreshCw } from "lucide-react";

function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  } catch {
    return iso;
  }
}

function MilestoneItem({ m }: { m: TrackingMilestone }) {
  const statusConfig: Record<string, { icon: any; color: string }> = {
    picked_up: { icon: Truck, color: "text-disha-400" },
    in_transit: { icon: Truck, color: "text-blue-400" },
    reached_destination: { icon: MapPin, color: "text-emerald-400" },
    delivered: { icon: MapPin, color: "text-emerald-400" },
    delayed: { icon: Clock, color: "text-amber-400" },
  };
  const cfg = statusConfig[m.milestone] ?? { icon: MapPin, color: "text-slate-400" };
  return (
    <div className="relative flex items-start gap-3 pl-4 py-2 border-l border-slate-700/50 first:pt-0 last:pb-0">
      <span className={`absolute -left-[10px] top-1 w-3 h-3 rounded-full ${cfg.color}`} />
      <div>
        <div className="text-sm font-medium text-slate-100">{m.milestone.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())}</div>
        {m.note && <div className="text-xs text-slate-400 mt-0.5">{m.note}</div>}
        <div className="text-[10px] text-slate-500">{formatDate(m.created_at)}</div>
      </div>
    </div>
  );
}

export function TrackingPage() {
  const [requestId, setRequestId] = useState("");
  const [status, setStatus] = useState<NonNullable<TrackingStatus["request"]> | null>(null);
  const [milestones, setMilestones] = useState<TrackingMilestone[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    if (!requestId) return;
    setBusy(true);
    setError(null);
    try {
      const [s, m] = await Promise.all([trackingStatus(requestId), trackingMilestones(requestId)]);
      setStatus(s.request);
      setMilestones(m.milestones);
    } catch (e) {
      setError(e instanceof Error ? e.message : "tracking failed");
    } finally {
      setBusy(false);
    }
  }, [requestId]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <div className="max-w-3xl mx-auto py-6 space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-bold text-slate-50 flex items-center gap-2">
            <MapPin size={16} className="text-disha-400" />
            Shipment Tracking
          </h1>
          <DemoBadge />
        </div>
        <div className="flex items-center gap-2">
          <input
            value={requestId}
            onChange={(e) => setRequestId(e.target.value)}
            placeholder="Enter request ID (e.g. REQ-XXXX)"
            className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm focus:outline-none focus:border-disha-600/60 w-full md:w-64"
          />
          <button
            onClick={refresh}
            disabled={busy || !requestId.trim()}
            className="press px-4 py-2 rounded-lg bg-disha-600 hover:bg-disha-500 text-white disabled:opacity-40 transition-colors min-h-[44px]"
          >
            <RefreshCw size={14} className={busy ? "animate-spin" : ""} />
          </button>
        </div>
      </div>

      {error && <div className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 text-red-400 text-sm">{error}</div>}

      {status ? (
        <div className="grid lg:grid-cols-3 gap-6">
          {/* Status card */}
          <GlassCard className="p-4 col-span-1 lg:col-span-1">
            <div className="flex items-center gap-2 mb-3">
              <StatusPill status={status.status} />
            </div>
            <div className="text-sm font-semibold text-slate-100">{status.origin_city} → {status.destination_city}</div>
            <div className="text-xs text-slate-400 mt-1">
              {status.goods || "Goods"} · {status.weight_tonnes}t
              {status.pickup_date ? ` · pickup ${formatDate(status.pickup_date)}` : ""}
              {status.budget_inr ? ` · budget ₹${Number(status.budget_inr).toLocaleString()}` : ""}
            </div>
            <div className="mt-3 p-3 rounded-lg border border-slate-700/50 bg-slate-950/50">
              <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1">Request ID</div>
              <div className="font-mono text-xs text-slate-300">{status.id}</div>
            </div>
          </GlassCard>

          {/* Timeline */}
          <GlassCard className="p-4 col-span-2 lg:col-span-2">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400">Timeline</h2>
            </div>
            <div className="space-y-0">
              {milestones.length === 0 && (
                <EmptyState
                  icon={<Clock size={20} />}
                  title="No milestone history yet"
                  description="Milestones appear as the shipment progresses."
                />
              )}
              {milestones.map((m) => (
                <MilestoneItem key={m.id} m={m} />
              ))}
            </div>
          </GlassCard>
        </div>
      ) : (
        <EmptyState
          icon={<MapPin size={24} />}
          title="Track a shipment"
          description="Enter a request ID above to see its status and milestone history."
        />
      )}
    </div>
  );
}
