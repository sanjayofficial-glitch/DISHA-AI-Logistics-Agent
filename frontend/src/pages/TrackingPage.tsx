import { useCallback, useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { trackingStatus, trackingMilestones, trackingRecordMilestone, getEpod, getOnboardingProfile, getUser, EpodResponse, TrackingStatus, TrackingMilestone } from "../lib/api";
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
  const Icon = cfg.icon;
  return (
    <div className="relative flex items-start gap-3 pl-4 py-2 border-l border-slate-700/50 first:pt-0 last:pb-0">
      <span className={`absolute -left-[10px] top-1 w-3 h-3 rounded-full bg-current ${cfg.color}`} />
      <div>
        <div className="text-sm font-medium text-slate-100 flex items-center gap-1.5">
          <Icon size={13} className={cfg.color} />
          {m.milestone.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())}
        </div>
        {m.note && <div className="text-xs text-slate-400 mt-0.5">{m.note}</div>}
        <div className="text-[10px] text-slate-500">{formatDate(m.created_at)}</div>
      </div>
    </div>
  );
}

export function TrackingPage() {
  const [searchParams] = useSearchParams();
  const [requestId, setRequestId] = useState(() => searchParams.get("id") || "");
  const [status, setStatus] = useState<NonNullable<TrackingStatus["request"]> | null>(null);
  const [milestones, setMilestones] = useState<TrackingMilestone[]>([]);
  const [tripId, setTripId] = useState<string | null>(null);
  const [milestoneText, setMilestoneText] = useState("");
  const [milestoneNote, setMilestoneNote] = useState("");
  const [recordLine, setRecordLine] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [epod, setEpod] = useState<EpodResponse | null>(null);
  // Milestone writes are transporter-only: hide the form from shippers.
  // Role comes from the server profile (demo session is the sync fallback).
  const [role, setRole] = useState<string | null>(() => getUser()?.role ?? null);
  const isShipper = role === "shipper";
  const isTrucker = role === "trucker" || role === "transporter";

  useEffect(() => {
    let cancelled = false;
    getOnboardingProfile()
      .then((res) => {
        if (!cancelled && res.profile?.role) setRole(res.profile.role);
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, []);

  // Fetch only on explicit submit (button/Enter/deep link), never per
  // keystroke: typing an id used to spam status+milestone requests.
  const refresh = useCallback(async (idArg?: string) => {
    const id = (idArg ?? requestId).trim();
    if (!id) return;
    setBusy(true);
    setError(null);
    try {
      const [s, m, ep] = await Promise.all([
        trackingStatus(id),
        trackingMilestones(id),
        // ePOD is shipper-owned; a transporter viewer gets 403 -> null here,
        // rendered below as "available to the owning shipper", never faked.
        getEpod(id).catch(() => null),
      ]);
      setStatus(s.request);
      setMilestones(m.milestones);
      setTripId(m.trip_id ?? null);
      setEpod(ep);
    } catch (e) {
      setStatus(null);
      setMilestones([]);
      setTripId(null);
      setEpod(null);
      setError(e instanceof Error ? e.message : "tracking failed");
    } finally {
      setBusy(false);
    }
  }, [requestId]);

  useEffect(() => {
    const deepId = searchParams.get("id");
    if (deepId) void refresh(deepId);
    // Deep-link fetch once on mount only.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function recordMilestone() {
    if (!tripId || !milestoneText.trim() || busy) return;
    setBusy(true);
    setError(null);
    setRecordLine(null);
    try {
      await trackingRecordMilestone(tripId, { milestone: milestoneText.trim(), note: milestoneNote.trim() });
      setRecordLine(`Recorded update "${milestoneText.trim()}" on trip ${tripId}.`);
      setMilestoneText("");
      setMilestoneNote("");
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "could not record milestone");
    } finally {
      setBusy(false);
    }
  }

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
          <label className="sr-only" htmlFor="tracking-id">Request ID</label>
          <input
            id="tracking-id"
            value={requestId}
            onChange={(e) => setRequestId(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") void refresh(); }}
            placeholder="Enter request ID (e.g. REQ-XXXX)"
            className="bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm focus:outline-none focus:border-disha-600/60 w-full md:w-64"
          />
          <button
            onClick={() => void refresh()}
            disabled={busy || !requestId.trim()}
            aria-label="Track shipment"
            className="press flex items-center gap-1.5 px-4 py-2 rounded-lg bg-disha-600 hover:bg-disha-500 text-white text-sm disabled:opacity-40 transition-colors min-h-[44px]"
          >
            <RefreshCw size={14} className={busy ? "animate-spin" : ""} />
            Track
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
            {tripId && isShipper && (
              <p className="mt-4 border-t border-slate-800 pt-3 text-[11px] text-slate-500">
                Milestone updates can only be recorded by the trip&apos;s transporter — the write form is hidden for shipper accounts.
              </p>
            )}
            {tripId && isTrucker && (
              <div className="mt-4 border-t border-slate-800 pt-3 space-y-2">
                <div className="text-[10px] uppercase tracking-wide text-slate-500">
                  Record trip update (trip {tripId}; only the trip transporter can post)
                </div>
                <div className="flex flex-wrap gap-2">
                  <input
                    value={milestoneText}
                    onChange={(e) => setMilestoneText(e.target.value)}
                    placeholder="e.g. picked_up, loaded, delivered"
                    aria-label="Milestone"
                    className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2 text-xs w-44 focus:outline-none focus:border-disha-600/60"
                  />
                  <input
                    value={milestoneNote}
                    onChange={(e) => setMilestoneNote(e.target.value)}
                    placeholder="Note (optional)"
                    aria-label="Milestone note"
                    className="bg-slate-950 border border-slate-700 rounded-lg px-2.5 py-2 text-xs flex-1 min-w-[140px] focus:outline-none focus:border-disha-600/60"
                  />
                  <button
                    onClick={() => void recordMilestone()}
                    disabled={busy || !milestoneText.trim()}
                    className="press text-xs px-3 py-2 min-h-[44px] rounded-lg bg-disha-600 hover:bg-disha-500 text-white font-semibold disabled:opacity-40"
                  >
                    Record update
                  </button>
                </div>
                {recordLine && <div className="text-xs text-emerald-300">{recordLine}</div>}
              </div>
            )}
          </GlassCard>

          {/* ePOD — real delivered flag + evidence from the shipper endpoint */}
          <GlassCard className="p-4 col-span-1 lg:col-span-3">
            <div className="flex items-center justify-between mb-2">
              <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400">ePOD — proof of delivery</h2>
              {epod && (
                <span className={epod.delivered ? "text-xs font-semibold text-emerald-300" : "text-xs font-semibold text-amber-300"}>
                  {epod.delivered ? "Delivered" : "Not delivered yet"}
                </span>
              )}
            </div>
            {epod ? (
              <div className="text-xs text-slate-300 space-y-1">
                <div>
                  Request <span className="font-mono">{epod.request_id}</span> · status{" "}
                  <span className="font-semibold text-slate-100">{epod.status ?? status.status}</span>
                </div>
                <div>
                  {epod.delivered
                    ? `Delivery evidence recorded${epod.delivery_at ? ` at ${formatDate(epod.delivery_at)}` : ""}.`
                    : "No delivery evidence yet — confirmed/booked is not delivered."}
                </div>
                <div className="text-slate-400">
                  Milestones: {epod.milestones.length}
                  {epod.delivery_proofs?.length ? ` · delivery proofs: ${epod.delivery_proofs.length}` : ""}
                  {epod.trip_id ? ` · trip ${epod.trip_id}` : ""}
                </div>
                {epod.milestones.length > 0 && (
                  <ul className="space-y-0.5 pt-1">
                    {epod.milestones.map((m) => (
                      <li key={m.id}>
                        {m.milestone.replace(/_/g, " ")}{m.note ? ` — ${m.note}` : ""} · {formatDate(m.created_at)}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ) : (
              <p className="text-xs text-slate-500">
                ePOD is available to the shipper who owns this request, once delivery evidence is recorded.
              </p>
            )}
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
