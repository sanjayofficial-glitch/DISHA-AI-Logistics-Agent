import { useCallback, useEffect, useState } from "react";
import {
  chat,
  approve,
  reject,
  myOffers,
  truckerShipments,
  getVehicleOptions,
  finishShipment,
  withdrawOffer,
  Shipment,
  Offer,
  VehicleOption,
  ApiError,
  OnboardingProfile,
  PendingAction,
} from "../lib/api";
import { DemoBadge } from "./DemoBadge";
import { GlassCard } from "./ui/GlassCard";
import { NotificationsPanel } from "./NotificationsPanel";
import { EmptyState } from "./ui/EmptyState";
import { StatusPill } from "./ui/StatusPill";
import { ApprovalCard } from "./ui/ApprovalCard";
import { Loader2, Send, Truck, X } from "lucide-react";

/** Pre-filter the load board with the saved profile: corridor cities and
 *  max payload capacity, ordered by the chosen AI service mode. */
function filterForProfile(rows: Shipment[], profile?: OnboardingProfile | null): Shipment[] {
  if (!profile) return rows;
  const corridors = new Set(
    [profile.base_city, ...profile.preferred_corridors]
      .map((c) => (c || "").trim().toLowerCase())
      .filter(Boolean),
  );
  const capacity = profile.typical_capacity_tons;
  const filtered = rows.filter((s) => {
    if (capacity != null && Number(s.weight_tonnes) > capacity) return false;
    if (corridors.size === 0) return true;
    return corridors.has((s.origin_city || "").toLowerCase()) || corridors.has((s.destination_city || "").toLowerCase());
  });
  const out = [...filtered];
  if (profile.service_preference === "best_rate") {
    out.sort((a, b) => (b.budget_inr ?? 0) - (a.budget_inr ?? 0) || b.score - a.score);
  } else if (profile.service_preference === "fastest_dispatch") {
    out.sort((a, b) => (a.pickup_date || "9999").localeCompare(b.pickup_date || "9999") || b.score - a.score);
  } else {
    out.sort((a, b) => b.score - a.score);
  }
  return out;
}

export function TruckerPortal({ profile }: { profile?: OnboardingProfile | null }) {
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [vehicleOptions, setVehicleOptions] = useState<VehicleOption[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [statusLine, setStatusLine] = useState<string | null>(null);
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [pendingThreadId, setPendingThreadId] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [finishBusy, setFinishBusy] = useState<Record<string, boolean>>({});
  const [withdrawBusy, setWithdrawBusy] = useState<Record<string, boolean>>({});
  const visibleShipments = showAll ? [...shipments].sort((a, b) => b.score - a.score) : filterForProfile(shipments, profile);

  const refresh = useCallback(async () => {
    try {
      const [s, o, v] = await Promise.all([truckerShipments(), myOffers(), getVehicleOptions()]);
      setShipments(s);
      setOffers(o);
      setVehicleOptions(v);
    } catch (e) {
      setError(e instanceof Error ? e.message : "failed to load portal");
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  async function sendOffer(s: Shipment) {
    if (busy) return;
    const price = prices[s.id]?.trim();
    if (price) {
      const n = Number(price.replace(/,/g, ""));
      if (!Number.isFinite(n) || n <= 0) {
        setError("Offer price must be a number above zero (for example 38000).");
        return;
      }
    }
    setBusy(true);
    setError(null);
    try {
      const msg = `send offer for ${s.id}${price ? ` at ${price}` : ""}`;
      const { done } = await chat(msg);
      if (done.status === "approval_required" && done.pending_action) {
        setStatusLine(`Approval required: ${done.pending_action.summary}. Nothing sent yet — click Approve to send.`);
        setPendingAction(done.pending_action);
        setPendingThreadId(done.thread_id);
      } else {
        setStatusLine(done.reply ?? "Offer sent.");
      }
      await refresh();
    } catch (e) {
      setError(e instanceof ApiError && e.status === 429 ? "Rate limited — wait a moment." : e instanceof Error ? e.message : "Offer failed.");
    } finally {
      setBusy(false);
    }
  }

  async function onApprovePending() {
    if (!pendingThreadId || busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = await approve(pendingThreadId);
      setStatusLine(res.reply);
      setPendingAction(null);
      setPendingThreadId(null);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "approval failed");
    } finally {
      setBusy(false);
    }
  }

  async function onRejectPending() {
    if (!pendingThreadId || busy) return;
    setBusy(true);
    setError(null);
    try {
      const res = await reject(pendingThreadId);
      setStatusLine(res.reply);
      setPendingAction(null);
      setPendingThreadId(null);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "rejection failed");
    } finally {
      setBusy(false);
    }
  }

  async function onWithdrawOffer(offerId: string) {
    if (withdrawBusy[offerId]) return;
    setWithdrawBusy((p) => ({ ...p, [offerId]: true }));
    setError(null);
    try {
      await withdrawOffer(offerId);
      setStatusLine("Offer withdrawn.");
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "withdraw failed");
    } finally {
      setWithdrawBusy((p) => ({ ...p, [offerId]: false }));
    }
  }

  async function onFinishShipment(tripId: string) {
    if (finishBusy[tripId]) return;
    const summary = window.prompt("Enter a short delivery summary (what was delivered, condition, any issues):");
    if (!summary) return;
    setFinishBusy((p) => ({ ...p, [tripId]: true }));
    setError(null);
    try {
      await finishShipment(tripId, summary);
      setStatusLine("Shipment finished — delivery recorded.");
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "finish failed");
    } finally {
      setFinishBusy((p) => ({ ...p, [tripId]: false }));
    }
  }

  return (
    <>
    <div className="grid lg:grid-cols-2 gap-6">
      <GlassCard className="p-5">
        <div className="flex items-center gap-2 mb-4">
          <h1 className="text-lg font-bold text-slate-50">Trucker Portal</h1>
          <DemoBadge />
        </div>
        {profile && (
          <div className="flex flex-wrap items-center gap-2 -mt-2 mb-3 text-[11px] text-slate-400">
            <span className="font-medium text-slate-300">{profile.company_or_fleet_name || "Your fleet"}</span>
            <span>·</span>
            <span>base: {profile.base_city || "—"}</span>
            {profile.preferred_language && (
              <span className="chip border-slate-700 text-slate-400">{profile.preferred_language}</span>
            )}
            {profile.cargo_or_truck_type && (
              <span className="chip border-slate-700 text-slate-400">{profile.cargo_or_truck_type.replace(/_/g, " ")}</span>
            )}
            {profile.typical_capacity_tons != null && (
              <span className="chip border-slate-700 text-slate-400">{profile.typical_capacity_tons}T max</span>
            )}
            {shipments.length > visibleShipments.length && !showAll && (
              <span className="text-[10px] text-slate-500">
                {shipments.length - visibleShipments.length} load(s) hidden by your profile filters{" "}
                <button onClick={() => setShowAll(true)} className="underline text-disha-400 hover:text-disha-300">
                  Show all loads
                </button>
              </span>
            )}
            {showAll && (
              <button onClick={() => setShowAll(false)} className="underline text-disha-400 hover:text-disha-300 text-[10px]">
                Showing all loads — back to profile filter
              </button>
            )}
          </div>
        )}
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3">Compatible pending loads</h2>
        {error && <div className="text-xs text-red-400 mb-3">{error}</div>}
        {statusLine && (
          <div className="text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-3 py-2 mb-3">{statusLine}</div>
        )}
        {pendingAction && (
          <div className="mb-3">
            <ApprovalCard action={pendingAction} busy={busy} disabled={!pendingThreadId} onApprove={onApprovePending} onReject={onRejectPending} />
          </div>
        )}
        <div className="space-y-3 max-h-[560px] overflow-y-auto pr-1 scrollbar-hide">
          {visibleShipments.length === 0 && (
            <div className="flex flex-col items-center gap-3 py-8 text-center">
              <svg className="h-12 text-slate-700" viewBox="0 0 32 32" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                <rect x="2" y="6" width="28" height="20" rx="4" />
                <path d="M8 10 L24 10 M8 20 L24 20" />
                <circle cx="16" cy="13" r="1.5" fill="currentColor" />
                <path d="M13 16 L16 13 L19 16" fill="none" stroke="currentColor" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <p className="text-sm text-slate-200">No pending loads right now.</p>
              <p className="text-xs text-slate-500">Matches appear here once a shipment is posted to this corridor.</p>
            </div>
          )}
          {visibleShipments.map((s) => (
            <div key={s.id} className="group glass rounded-xl border-b-0 p-4 lift hover:border-white/20">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-slate-100">
                    {s.origin_city} → {s.destination_city}
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5">
                    {s.goods || "Goods"} · {s.weight_tonnes}t
                    {s.pickup_date ? ` · pickup ${s.pickup_date}` : ""}
                    {s.budget_inr ? ` · budget ₹${Number(s.budget_inr).toLocaleString()}` : ""}
                  </div>
                  <div className="text-[10px] font-mono text-slate-500 mt-1">{s.id}</div>
                  <div className="text-[10px] text-slate-500 mt-1">
                    score <span className="text-disha-500 font-bold">{s.score.toFixed(2)}</span> · {s.explanation}
                  </div>
                  {/* Transparent estimate breakdown */}
                  {s.factors && (
                    <div className="mt-2 text-[9px] text-slate-500/70 bg-slate-950/40 rounded-lg p-2 border border-slate-800/50">
                      <div className="text-[9px] font-semibold text-disha-400 mb-1">Match breakdown</div>
                      <div className="grid grid-cols-2 gap-1 text-[9px]">
                        {Object.entries(s.factors).map(([key, f]) => (
                          <div key={key} className="flex justify-between">
                            <span className="text-slate-600">{key}:</span>
                            <span className="text-slate-300">{f.score.toFixed(2)}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                  {/* Vehicle options reference */}
                  {vehicleOptions.length > 0 && (
                    <div className="mt-2 text-[9px] text-slate-500/70">
                      <span className="font-semibold text-disha-400 mr-1">Vehicle options:</span>
                      {vehicleOptions.map((v) => (
                        <span key={v.type} className="inline-block mr-2 px-1.5 py-0.5 rounded bg-slate-800/50 border border-slate-700/30 text-slate-300">
                          {v.label} ({v.capacity_tonnes}T)
                        </span>
                      ))}
                    </div>
                  )}
                </div>
                <div className="text-right space-y-2">
                  <input
                    className="w-28 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1 text-xs focus:outline-none focus:border-disha-600/60 min-h-[10px]"
                    placeholder="₹"
                    value={prices[s.id] ?? ""}
                    onChange={(e) => setPrices((p) => ({ ...p, [s.id]: e.target.value }))}
                  />
                  <button
                    onClick={() => sendOffer(s)}
                    disabled={busy}
                    className="press w-full flex items-center justify-center gap-1.5 text-xs px-2.5 py-1.5 min-h-[44px] rounded-lg bg-disha-600/20 border border-disha-600/40 text-disha-500 hover:bg-disha-600/30 disabled:opacity-40"
                  >
                    {busy ? <Loader2 size={12} className="animate-spin" /> : <Send size={12} />}
                    Send offer
                  </button>
                </div>
              </div>
            </div>
          ))}
        </div>
      </GlassCard>

      <GlassCard className="p-5">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3">My offers & jobs</h2>
        {offers.length === 0 && (
          <EmptyState
            icon={<Truck size={22} />}
            title="No offers yet"
            description="Send one from the panel above."
          />
        )}
        <div className="space-y-3">
          {offers.map((o) => (
            <div key={o.id} className="group glass rounded-xl border-b-0 p-4 lift hover:border-white/20">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-slate-100">
                    {o.origin_city || "—"} → {o.destination_city || "—"}
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5">
                    {o.goods || "Goods"} · {o.weight_tonnes ?? "—"}t
                    {o.price_inr ? ` · offer ₹${Number(o.price_inr).toLocaleString()}` : ""}
                  </div>
                  {/* Booking reference prominently displayed */}
                  <div className="text-[10px] font-mono text-disha-400 mt-1">
                    <span className="mr-1">Booking ref:</span>
                    {o.request_id}
                  </div>
                  <div className="text-[10px] font-mono text-slate-500 mt-0.5">
                    Offer id: {o.id}
                  </div>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <StatusPill status={o.status} />
                  {o.request_status && <StatusPill status={o.request_status} />}
                  {o.status === "pending" && (
                    <span className="text-[10px] text-slate-500">Awaiting shipper decision</span>
                  )}
                  {o.status === "pending" && (
                    <button
                      onClick={() => onWithdrawOffer(o.id)}
                      disabled={withdrawBusy[o.id]}
                      className="press text-xs text-red-400 hover:text-red-300 hover:bg-red-500/10 rounded-lg px-2 py-1 transition-colors"
                    >
                      {withdrawBusy[o.id] ? <Loader2 size={11} className="animate-spin" /> : <X size={11} />}
                      Withdraw
                    </button>
                  )}
                  {o.status === "accepted" && o.trip_id && (
                    <button
                      onClick={() => onFinishShipment(o.trip_id as string)}
                      disabled={finishBusy[o.trip_id as string]}
                      className="press text-xs text-emerald-400 hover:text-emerald-300 hover:bg-emerald-500/10 rounded-lg px-2 py-1 transition-colors"
                    >
                      {finishBusy[o.trip_id as string] ? <Loader2 size={11} className="animate-spin" /> : <Truck size={11} />}
                      Finish shipment
                    </button>
                  )}
                  {o.status === "accepted" && !o.trip_id && (
                    <span className="max-w-[180px] text-right text-[10px] leading-snug text-slate-500" title="Finishing a shipment acts on a trip (TRIP-…). This accepted offer has no linked trip_id, so an offer id (OFF-…) cannot be sent to the finish endpoint.">
                      No linked trip — finish unavailable (offer has no trip_id)
                    </span>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      </GlassCard>
    </div>
    <NotificationsPanel />
    </>
  );
}
