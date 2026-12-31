import { useCallback, useEffect, useRef, useState } from "react";
import { chat, approve, reject, myRequests, myShipperOffers, acceptShipperOffer, rejectShipperOffer, counterShipperOffer, getEpod, EpodResponse, MarketplaceRequest, Offer, ApiError, PendingAction, OnboardingProfile } from "../lib/api";
import { DemoBadge } from "./DemoBadge";
import { ApprovalCard } from "./ui/ApprovalCard";
import { GlassCard } from "./ui/GlassCard";
import { NotificationsPanel } from "./NotificationsPanel";
import { EmptyState } from "./ui/EmptyState";
import { StatusPill } from "./ui/StatusPill";
import { Loader2, Send, CheckCircle2, PackageSearch, MapPin, Sparkles } from "lucide-react";

interface FormState {
  origin: string;
  destination: string;
  goods: string;
  weight: string;
  vehicle: string;
  date: string;
  budget: string;
}

const EMPTY: FormState = { origin: "", destination: "", goods: "", weight: "", vehicle: "", date: "", budget: "" };

function formFromProfile(profile?: OnboardingProfile | null): FormState {
  if (!profile) return EMPTY;
  return {
    ...EMPTY,
    origin: profile.base_city || "",
    goods: profile.cargo_or_truck_type || "",
    weight: profile.typical_capacity_tons != null ? String(profile.typical_capacity_tons) : "",
  };
}

export function ShipperPortal({ profile }: { profile?: OnboardingProfile | null }) {
  const [form, setForm] = useState<FormState>(() => formFromProfile(profile));
  const [requests, setRequests] = useState<MarketplaceRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [statusLine, setStatusLine] = useState<string | null>(null);
  const [estimateQuote, setEstimateQuote] = useState<{ estimated_price_inr: number; label?: string; price_classification?: string } | null>(null);
  // One idempotency key per form submission attempt: retries/double-clicks
  // of the same submit replay the same request instead of duplicating it.
  const submitKeyRef = useRef<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [pendingThreadId, setPendingThreadId] = useState<string | null>(null);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [counterInputs, setCounterInputs] = useState<Record<string, string>>({});
  const [epod, setEpod] = useState<EpodResponse | null>(null);
  const [epodBusy, setEpodBusy] = useState(false);
  const [epodError, setEpodError] = useState<string | null>(null);

  // Pre-filter the portal with the onboarding defaults once they load.
  useEffect(() => {
    setForm((f) => (f === EMPTY ? formFromProfile(profile) : f));
  }, [profile]);

  const refresh = useCallback(async () => {
    try {
      setRequests(await myRequests());
    } catch (e) {
      setError(e instanceof Error ? e.message : "failed to load requests");
    } finally {
      setLoading(false);
    }
    try {
      setOffers(await myShipperOffers());
    } catch {
      setOffers([]);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  function set<K extends keyof FormState>(k: K, v: string) {
    setForm((f) => ({ ...f, [k]: v }));
  }

  async function submit() {
    // Client validation mirrors the backend schema: nonsense never leaves
    // the form as a chat message.
    const weightNum = Number(form.weight);
    if (!form.origin.trim() || !form.destination.trim()) {
      setError("Pickup city and delivery city are both required.");
      return;
    }
    if (form.origin.trim().toLowerCase() === form.destination.trim().toLowerCase()) {
      setError("Pickup and delivery cities must be different.");
      return;
    }
    if (!form.weight.trim() || !Number.isFinite(weightNum) || weightNum <= 0) {
      setError("Enter a weight above 0 tonnes.");
      return;
    }
    if (form.budget.trim()) {
      const b = Number(form.budget);
      if (!Number.isFinite(b) || b <= 0) {
        setError("Budget must be a number above zero, or left blank.");
        return;
      }
    }
    if (form.date) {
      const today = new Date().toISOString().slice(0, 10);
      if (form.date < today) {
        setError("Pickup date cannot be in the past.");
        return;
      }
    }
    setBusy(true);
    setError(null);
    setStatusLine(null);
    const msg =
      `Create a request: from ${form.origin} to ${form.destination}, ` +
      `${form.weight} tonnes, ${form.goods || "goods"}${form.vehicle ? ", " + form.vehicle : ""}, ` +
      `${form.date || "tomorrow"}${form.budget ? ", budget " + form.budget : ""}`;
    try {
      if (!submitKeyRef.current) {
        submitKeyRef.current =
          typeof crypto !== "undefined" && "randomUUID" in crypto
            ? crypto.randomUUID()
            : `submit-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
      }
      const { done } = await chat(msg, undefined, submitKeyRef.current);
      setEstimateQuote(done.quote ?? null);
      if (done.status === "approval_required" && done.pending_action) {
        setStatusLine(`Approval required: ${done.pending_action.summary}. Nothing written yet — click Approve to confirm.`);
        setPendingAction(done.pending_action);
        setPendingThreadId(done.thread_id);
      } else if (done.status === "needs_input") {
        setStatusLine(`Disha needs more detail: ${done.reply ?? ""}`);
      } else {
        setStatusLine(done.reply ?? "Request created.");
        // Only clear on completion: rejecting or answering a follow-up
        // question must not force the shipper to retype everything.
        setForm(EMPTY);
      }
      await refresh();
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 429
          ? "Rate limited — please wait a moment."
          : e instanceof Error
            ? e.message
            : "Request failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function onApprove(threadId: string) {
    setBusy(true);
    setError(null);
    try {
      const res = await approve(threadId);
      setStatusLine(res.reply);
      submitKeyRef.current = null;
      setPendingAction(null);
      setPendingThreadId(null);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "approval failed");
    } finally {
      setBusy(false);
    }
  }

  async function onReject(threadId: string) {
    setBusy(true);
    setError(null);
    try {
      const res = await reject(threadId);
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

  async function offerAction(kind: "accept" | "reject" | "counter", offerId: string) {
    setBusy(true);
    setError(null);
    try {
      if (kind === "accept") await acceptShipperOffer(offerId);
      else if (kind === "reject") await rejectShipperOffer(offerId);
      else {
        const price = Number(counterInputs[offerId]);
        if (!Number.isFinite(price) || price <= 0) {
          setError("Enter a counter price above zero rupees.");
          setBusy(false);
          return;
        }
        await counterShipperOffer(offerId, price);
      }
      setStatusLine(`Offer ${offerId}: ${kind === "counter" ? "counter sent" : `${kind}ed`}. Refreshing…`);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "offer action failed");
    } finally {
      setBusy(false);
    }
  }

  async function confirmRequest(id: string) {
    setBusy(true);
    setError(null);
    try {
      const { done } = await chat(`confirm request ${id}`);
      if (done.status === "approval_required" && done.pending_action) {
        setStatusLine(`Approval required: ${done.pending_action.summary}. Nothing written yet — click Approve to confirm.`);
        setPendingAction(done.pending_action);
        setPendingThreadId(done.thread_id);
      } else {
        setStatusLine(done.reply ?? "Request confirmed.");
      }
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "confirmation failed");
    } finally {
      setBusy(false);
    }
  }

  async function loadEpod(requestId: string) {
    setEpodBusy(true);
    setEpodError(null);
    setEpod(null);
    try {
      setEpod(await getEpod(requestId));
    } catch (e) {
      setEpodError(e instanceof Error ? e.message : "could not load ePOD");
    } finally {
      setEpodBusy(false);
    }
  }

  const inputCls =
    "bg-slate-950 border border-slate-700 rounded-xl px-3 py-2 text-sm focus:outline-none focus:border-disha-600/60 w-full";

  return (
    <>
    <div className="grid lg:grid-cols-[420px_1fr] gap-6">
      <GlassCard className="p-5 space-y-4 h-fit">
        <div className="flex items-center gap-2">
          <h1 className="text-lg font-bold text-slate-50">Shipper Portal</h1>
          <DemoBadge />
        </div>
        {profile && (
          <div className="rounded-xl border border-disha-600/25 bg-disha-600/10 px-3 py-2.5 space-y-1">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold text-disha-300">
              <Sparkles size={12} />
              Disha is using your profile
            </div>
            <div className="flex flex-wrap gap-1.5 text-[10px] text-slate-300">
              {profile.base_city && (
                <span className="chip border-slate-600/50 bg-slate-800/60 text-slate-300">
                  <MapPin size={10} /> {profile.base_city}
                </span>
              )}
              {profile.cargo_or_truck_type && (
                <span className="chip border-slate-600/50 bg-slate-800/60 text-slate-300">
                  {profile.cargo_or_truck_type}
                </span>
              )}
              {profile.typical_capacity_tons != null && (
                <span className="chip border-slate-600/50 bg-slate-800/60 text-slate-300">
                  {profile.typical_capacity_tons}T typical
                </span>
              )}
            </div>
          </div>
        )}
        {profile && profile.preferred_corridors.length > 0 && (
          <div>
            <div className="text-[10px] uppercase tracking-wide text-slate-500 mb-1.5">Frequent destinations</div>
            <div className="flex flex-wrap gap-1.5">
              {profile.preferred_corridors.map((city) => (
                <button
                  key={city}
                  type="button"
                  onClick={() => set("destination", city)}
                  className={`chip min-h-[26px] border transition-colors ${
                    form.destination === city
                      ? "border-disha-600/60 bg-disha-600/20 text-disha-300"
                      : "border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {city}
                </button>
              ))}
            </div>
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-xs text-slate-400">
            Pickup city
            <input className={inputCls} value={form.origin} onChange={(e) => set("origin", e.target.value)} placeholder="Rourkela" />
          </label>
          <label className="space-y-1 text-xs text-slate-400">
            Delivery city
            <input className={inputCls} value={form.destination} onChange={(e) => set("destination", e.target.value)} placeholder="Ranchi" />
          </label>
        </div>
        <label className="block space-y-1 text-xs text-slate-400">
          Goods description
          <input className={inputCls} value={form.goods} onChange={(e) => set("goods", e.target.value)} placeholder="Industrial goods" />
        </label>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-xs text-slate-400">
            Weight (tonnes)
            <input className={inputCls} type="number" min="0" step="any" value={form.weight} onChange={(e) => set("weight", e.target.value)} placeholder="8" />
          </label>
          <label className="space-y-1 text-xs text-slate-400">
            Vehicle
            <select className={inputCls} value={form.vehicle} onChange={(e) => set("vehicle", e.target.value)}>
              <option value="">Any</option>
              <option value="open body">Open body</option>
              <option value="trailer">Trailer</option>
              <option value="covered body">Covered body</option>
            </select>
          </label>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <label className="space-y-1 text-xs text-slate-400">
            Pickup date
            <input className={inputCls} type="date" min={new Date().toISOString().slice(0, 10)} value={form.date} onChange={(e) => set("date", e.target.value)} />
          </label>
          <label className="space-y-1 text-xs text-slate-400">
            Budget (₹)
            <input className={inputCls} type="number" min="0" step="any" value={form.budget} onChange={(e) => set("budget", e.target.value)} placeholder="40000" />
          </label>
        </div>
        {error && <div className="text-xs text-red-400">{error}</div>}
        {statusLine && <div className="text-xs text-emerald-300 bg-emerald-500/10 border border-emerald-500/30 rounded-lg px-3 py-2">{statusLine}</div>}
        {estimateQuote && (
          <div className="text-xs text-sky-200 bg-sky-500/10 border border-sky-500/30 rounded-lg px-3 py-2">
            <span className="font-semibold">DISHA indicative estimate: ₹{Number(estimateQuote.estimated_price_inr).toLocaleString("en-IN")}</span>{" "}
            ({estimateQuote.label || "fixture-based estimate"}
            {estimateQuote.price_classification ? `, ${estimateQuote.price_classification}` : ""}). Transporter-listed
            rates, when shown in chat results, are sellers' prices and are separate from this estimate.
          </div>
        )}
        {pendingAction && (
          <ApprovalCard
            action={pendingAction}
            busy={busy}
            disabled={!pendingThreadId}
            onApprove={() => pendingThreadId && onApprove(pendingThreadId)}
            onReject={() => pendingThreadId && onReject(pendingThreadId)}
          />
        )}
        <button
          onClick={submit}
          disabled={busy || !form.origin || !form.destination || !form.weight}
          className="press w-full flex items-center justify-center gap-2 bg-disha-600 hover:bg-disha-500 text-white rounded-xl px-4 py-2.5 text-sm font-semibold disabled:opacity-40 transition-colors min-h-[44px] shadow-glow-amber"
        >
          {busy ? <Loader2 size={15} className="animate-spin" /> : <Send size={15} />}
          Post load request
        </button>
      </GlassCard>

      <GlassCard className="p-5">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3">My requests</h2>
        {loading && requests.length === 0 ? (
          <p className="text-xs text-slate-500 py-6 text-center" role="status">Loading your requests…</p>
        ) : requests.length === 0 ? (
          <EmptyState
            icon={<PackageSearch size={22} />}
            title="No requests yet"
            description="Create one in the form above or via Disha Chat."
          />
        ) : null}
        <div className="space-y-3">
          {requests.map((r) => (
            <div key={r.id} className="group glass rounded-xl border-b-0 p-4 lift hover:border-white/20">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <div className="text-sm font-semibold text-slate-100">
                    {r.origin_city} → {r.destination_city}
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5">
                    {r.goods || "Goods"} · {r.weight_tonnes}t
                    {r.pickup_date ? ` · pickup ${r.pickup_date}` : ""}
                    {r.budget_inr ? ` · budget ₹${Number(r.budget_inr).toLocaleString()}` : ""}
                  </div>
                  <div className="text-[10px] font-mono text-slate-500 mt-1">{r.id}</div>
                </div>
                <div className="flex flex-col items-end gap-2">
                  <StatusPill status={r.status} />
                  {r.status === "pending" && (
                    <button
                      onClick={() => confirmRequest(r.id)}
                      disabled={busy}
                      className="press flex items-center gap-1 text-xs px-2.5 py-1.5 min-h-[44px] rounded-lg bg-emerald-600/20 border border-emerald-600/40 text-emerald-300 hover:bg-emerald-600/30 disabled:opacity-40"
                    >
                      <CheckCircle2 size={13} /> Confirm booking
                    </button>
                  )}
                </div>
              </div>
              {r.confirmed_at && (
                <div className="text-[10px] text-slate-500 mt-2">confirmed {new Date(r.confirmed_at).toLocaleString()}</div>
              )}
              <a
                href={`#/tracking?id=${encodeURIComponent(r.id)}`}
                className="inline-block text-[11px] text-disha-400 hover:text-disha-300 underline mt-2"
              >
                Track this shipment
              </a>
              <button
                type="button"
                onClick={() => void loadEpod(r.id)}
                disabled={epodBusy}
                className="ml-3 inline-block text-[11px] text-emerald-300 hover:text-emerald-200 underline mt-2 disabled:opacity-50"
              >
                View ePOD
              </button>
            </div>
          ))}
        </div>

        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mt-6 mb-3">Offers on my loads</h2>
        {offers.filter((o) => o.status === "pending").length === 0 ? (
          <p className="text-xs text-slate-500 py-4 text-center">No pending offers yet.</p>
        ) : (
          <div className="space-y-3">
            {offers
              .filter((o) => o.status === "pending")
              .map((o) => (
                <div key={o.id} className="glass rounded-xl p-4">
                  <div className="text-sm font-semibold text-slate-100">
                    {o.origin_city ?? "?"} → {o.destination_city ?? "?"}
                    {o.price_inr != null && (
                      <span className="text-emerald-300"> · ₹{Number(o.price_inr).toLocaleString("en-IN")}</span>
                    )}
                  </div>
                  <div className="text-[10px] font-mono text-slate-500 mt-1">{o.id} · on {o.request_id}</div>
                  <div className="flex flex-wrap items-center gap-2 mt-3">
                    <button
                      onClick={() => offerAction("accept", o.id)}
                      disabled={busy}
                      className="press text-xs px-3 py-2 min-h-[44px] rounded-lg bg-emerald-600/20 border border-emerald-600/40 text-emerald-300 hover:bg-emerald-600/30 disabled:opacity-40"
                    >
                      Accept
                    </button>
                    <button
                      onClick={() => offerAction("reject", o.id)}
                      disabled={busy}
                      className="press text-xs px-3 py-2 min-h-[44px] rounded-lg bg-red-600/15 border border-red-500/40 text-red-300 hover:bg-red-600/25 disabled:opacity-40"
                    >
                      Reject
                    </button>
                    <input
                      className="bg-slate-950 border border-slate-700 rounded-lg px-2 py-2 text-xs w-28"
                      type="number"
                      min="0"
                      placeholder="Counter ₹"
                      aria-label={`Counter price for offer ${o.id}`}
                      value={counterInputs[o.id] ?? ""}
                      onChange={(e) => setCounterInputs((m) => ({ ...m, [o.id]: e.target.value }))}
                    />
                    <button
                      onClick={() => offerAction("counter", o.id)}
                      disabled={busy}
                      className="press text-xs px-3 py-2 min-h-[44px] rounded-lg bg-amber-600/20 border border-amber-500/40 text-amber-200 hover:bg-amber-600/30 disabled:opacity-40"
                    >
                      Counter
                    </button>
                  </div>
                </div>
              ))}
          </div>
        )}
      </GlassCard>
    </div>
    {(epod || epodError || epodBusy) && (
      <div className="fixed inset-0 z-40 flex items-center justify-center bg-black/60 p-4" role="dialog" aria-modal="true" aria-label="Electronic proof of delivery">
        <GlassCard className="p-5 w-full max-w-lg max-h-[85vh] overflow-y-auto">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-bold text-slate-50">ePOD — proof of delivery</h2>
            <button type="button" onClick={() => { setEpod(null); setEpodError(null); }} className="text-xs text-slate-400 hover:text-slate-200 underline">Close</button>
          </div>
          {epodBusy && <p className="text-xs text-slate-400" role="status">Loading ePOD…</p>}
          {epodError && <p className="text-xs text-red-400">{epodError}</p>}
          {epod && (
            <div className="space-y-3 text-xs text-slate-300">
              <div>
                Request <span className="font-mono">{epod.request_id}</span> · status{" "}
                <span className="font-semibold text-slate-100">{epod.status ?? "—"}</span>
              </div>
              <div className={epod.delivered ? "text-emerald-300 font-semibold" : "text-amber-300 font-semibold"}>
                {epod.delivered ? "Delivered — delivery evidence recorded." : "Not delivered yet — no delivery evidence recorded."}
              </div>
              {epod.delivery_at && <div>Delivered at: {new Date(epod.delivery_at).toLocaleString()}</div>}
              <div>
                <div className="font-semibold text-slate-200 mb-1">Milestones</div>
                {epod.milestones.length === 0 ? (
                  <p className="text-slate-500">No milestone history yet.</p>
                ) : (
                  <ul className="space-y-1">
                    {epod.milestones.map((m) => (
                      <li key={m.id}>{m.milestone.replace(/_/g, " ")}{m.note ? ` — ${m.note}` : ""} · {new Date(m.created_at).toLocaleString()}</li>
                    ))}
                  </ul>
                )}
              </div>
              {!!epod.delivery_proofs?.length && (
                <div>
                  <div className="font-semibold text-slate-200 mb-1">Delivery proofs</div>
                  <pre className="whitespace-pre-wrap rounded-lg border border-slate-700 bg-slate-950 p-2 text-[10px] text-slate-400">{JSON.stringify(epod.delivery_proofs, null, 2)}</pre>
                </div>
              )}
            </div>
          )}
        </GlassCard>
      </div>
    )}
    <NotificationsPanel />
    </>
  );
}
