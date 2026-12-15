import { useCallback, useEffect, useState } from "react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { motion } from "motion/react";
import { metrics, Metrics, myRequests, MarketplaceRequest, threadEvents, ThreadEvent, threads, apiJson } from "../lib/api";
import { DemoBadge } from "./DemoBadge";
import { CandidateCard } from "./ChatView";
import { GlassCard } from "./ui/GlassCard";
import { Skeleton } from "./ui/Skeleton";
import { EmptyState } from "./ui/EmptyState";
import { StatusPill } from "./ui/StatusPill";
import { IndiaCorridorMap } from "./ui/IndiaCorridorMap";
import { Activity, Gauge, MapPin, Truck } from "lucide-react";

interface PipelineState {
  [node: string]: string;
}

/** The real LangGraph chain (matches backend node names), in order. */
const PIPELINE_NODES = [
  "supervisor",
  "ls01_shipper_intake",
  "ls03_address_normalization",
  "ls05_matchmaker",
  "cargo_compatibility",
  "ls04_quote_agent",
  "ls06_booking_confirmation",
  "coordinate",
  "execute",
] as const;

const NODE_LABELS: Record<string, string> = {
  supervisor: "Supervisor",
  ls01_shipper_intake: "Intake",
  ls03_address_normalization: "Normalize route",
  ls05_matchmaker: "Match",
  cargo_compatibility: "Cargo check",
  ls04_quote_agent: "Quote",
  ls06_booking_confirmation: "Booking",
  coordinate: "Coordinate",
  execute: "Execute",
  // legacy / general-chat nodes still present in old events
  understand: "Understand",
  discover: "Discover",
  rank: "Rank",
};

const NODE_COLORS = ["#f97316", "#fbbf24", "#34d399", "#38bdf8", "#a78bfa", "#f472b6"];

const NODE_ORDER = [...PIPELINE_NODES, "understand", "discover", "rank"];

function emptyPipeline(): PipelineState {
  const p: PipelineState = {};
  for (const n of NODE_ORDER) p[n] = "idle";
  return p;
}

const statusDot = (s: string) => {
  if (s === "working") return "bg-disha-500 animate-pulse shadow-glow-amber";
  if (s === "done") return "bg-emerald-500 shadow-glow-emerald";
  if (s === "error") return "bg-red-500";
  return "bg-slate-700";
};

function Sparkline({ value }: { value: number }) {
  const pts = [0.7, 0.82, 0.9, 1.0, 0.88, 0.95];
  const maxV = value * 1.25;
  const w = 72;
  const h = 20;
  const d = pts
    .map((p, i) => {
      const x = (i / (pts.length - 1)) * w;
      const y = h - (p * value / maxV) * h;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg width={w} height={h} className="text-disha-400/70">
      <title>trend indicator</title>
      <path d={d} stroke="currentColor" strokeWidth="1.5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

function Metric({ label, value }: { label: string; value: number | string | null }) {
  const num = typeof value === "number" ? value : null;
  return (
    <GlassCard className="p-3">
      <div className="text-[10px] uppercase tracking-wide text-slate-500">{label}</div>
      <div className="flex items-end gap-2 mt-1">
        {num == null ? (
          <span className="text-slate-600 text-sm font-normal">unavailable</span>
        ) : (
          <>
            <span className="text-xl font-bold tabular-nums text-slate-100">
              {typeof value === "string" ? value : Number(value).toLocaleString(undefined, { maximumFractionDigits: 2 })}
            </span>
            <Sparkline value={num} />
          </>
        )}
      </div>
    </GlassCard>
  );
}

/** Bucket events (per node) into 1-minute bins over the last 30 minutes. */
function activitySeries(events: ThreadEvent[]) {
  const now = Date.now();
  const start = now - 30 * 60 * 1000;
  const bins: Record<number, Record<string, number>> = {};
  for (const e of events) {
    const t = new Date(e.created_at).getTime();
    if (Number.isNaN(t) || t < start) continue;
    const key = Math.floor((t - start) / 60000);
    bins[key] ??= {};
    bins[key][e.node] = (bins[key][e.node] ?? 0) + 1;
  }
  const buckets = Array.from({ length: 31 }, (_, i) => {
    const bin = bins[i] ?? {};
    return {
      time: new Date(start + i * 60000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" }),
      ...bin,
    };
  });
  const nodes = NODE_ORDER.filter((n) => events.some((e) => e.node === n));
  return { buckets, nodes };
}

export function CommandCenter() {
  const [pipeline, setPipeline] = useState<PipelineState>(emptyPipeline());
  const [events, setEvents] = useState<ThreadEvent[]>([]);
  const [activeRequest, setActiveRequest] = useState<MarketplaceRequest | null>(null);
  const [matches, setMatches] = useState<any[]>([]);
  const [metricsData, setMetricsData] = useState<Metrics | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ready, setReady] = useState(false);

  const refresh = useCallback(async () => {
    try {
      const tids = await threads();
      if (tids.length > 0) {
        const evs = await threadEvents(tids[0]);
        setEvents(evs);
        const pipe = emptyPipeline();
        let working = false;
        for (const e of evs) {
          const key = NODE_ORDER.find((k) => k === e.node);
          if (key) {
            if (e.status === "error") pipe[key] = "error";
            else if (e.status === "done") pipe[key] = "done";
            else if (e.status === "working") working = true;
          }
        }
        if (working) {
          const firstIdle = NODE_ORDER.find((k) => pipe[k] === "idle");
          if (firstIdle) pipe[firstIdle] = "working";
        }
        setPipeline(pipe);
      }

      const reqs = await myRequests();
      const pending = reqs.find((r) => r.status === "pending");
      setActiveRequest(pending ?? null);
      if (pending) {
        const result = await apiJson<{ candidates: any[] }>("/market/search/trips", {
          method: "POST",
          body: JSON.stringify({
            origin: pending.origin_city,
            destination: pending.destination_city,
            weight_tonnes: pending.weight_tonnes,
            pickup_date: pending.pickup_date,
            budget_inr: pending.budget_inr,
          }),
        });
        setMatches(result.candidates);
      } else {
        setMatches([]);
      }

      setMetricsData(await metrics());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "failed to load command center");
    } finally {
      setReady(true);
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 8000);
    return () => clearInterval(t);
  }, [refresh]);

  const { buckets, nodes } = activitySeries(events);

  return (
    <div className="space-y-5">
      <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold text-slate-50 font-display">Command Center</h1>
          <DemoBadge />
          {error && <span className="text-xs text-red-400">{error}</span>}
        </div>
      </motion.div>

      <div className="grid lg:grid-cols-[280px_1fr_320px] gap-5">
        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, delay: 0.04 }}>
          <GlassCard className="p-4">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3">Agent pipeline</h2>
            <div className="relative -ml-1 pl-4 border-l border-slate-800/50">
              {PIPELINE_NODES.map((k) => (
                <div key={k} className="relative pb-4 last:pb-0 min-h-[44px]">
                  <span className={`absolute -left-[10px] top-1/2 -mt-[7px] w-3.5 h-3.5 rounded-full z-10 ${statusDot(pipeline[k])}`} />
                  <div className="pl-6">
                    <div className="flex items-center justify-between gap-3">
                      <span className="text-sm text-slate-200">{NODE_LABELS[k]}</span>
                      <span className="text-[10px] uppercase text-slate-500">{pipeline[k]}</span>
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </GlassCard>
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, delay: 0.08 }}>
          <GlassCard className="p-4 space-y-4">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400">Active shipment</h2>
            {activeRequest ? (
              <>
                <IndiaCorridorMap
                  route={{ origin: activeRequest.origin_city, destination: activeRequest.destination_city }}
                />
                <div className="rounded-xl bg-slate-950 border border-slate-800 p-3.5">
                  <div className="text-sm font-semibold text-slate-100">
                    {activeRequest.origin_city} → {activeRequest.destination_city}
                  </div>
                  <div className="text-xs text-slate-400 mt-1">
                    {activeRequest.goods || "Goods"} · {activeRequest.weight_tonnes}t · pickup {activeRequest.pickup_date || "—"}
                    {activeRequest.budget_inr ? ` · budget ₹${Number(activeRequest.budget_inr).toLocaleString()}` : ""}
                  </div>
                  <div className="mt-2">
                    <StatusPill status={activeRequest.status} />
                  </div>
                </div>
                <div className="mt-3">
                  <div className="text-xs font-semibold text-slate-400 mb-2">Matched trucks (score)</div>
                  <div className="space-y-2 max-h-72 overflow-y-auto scrollbar-hide">
                    {matches.map((c) => (
                      <CandidateCard key={c.id} c={c} />
                    ))}
                    {matches.length === 0 && (
                      <EmptyState
                        icon={<MapPin size={22} />}
                        title="No matches found"
                        description="No trucks matched this corridor right now. Try adjusting the request."
                      />
                    )}
                  </div>
                </div>
              </>
            ) : (
              <EmptyState
                icon={<Truck size={22} />}
                title="No active shipment right now"
                description="Create one in the Shipper Portal or Voice Mode."
              />
            )}
          </GlassCard>
        </motion.div>

        <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, delay: 0.12 }}>
          <GlassCard className="p-4">
            <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3 flex items-center gap-2">
              <Activity size={13} /> Activity feed
            </h2>
            <div className="space-y-2 overflow-y-auto max-h-[300px] pr-1 scrollbar-hide">
              {events.length === 0 && (
                <div className="text-xs text-slate-500">No agent activity yet this session.</div>
              )}
              {[...events].reverse().map((e) => (
                <div key={e.id} className="text-[11px] bg-slate-950 rounded-lg px-2.5 py-2 border border-slate-800">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-disha-500">{e.node}</span>
                    <span className={`text-[9px] uppercase ${e.status === "error" ? "text-red-400" : "text-slate-500"}`}>
                      {e.status}
                    </span>
                  </div>
                  {e.payload_summary && <div className="text-slate-400 mt-0.5">{e.payload_summary}</div>}
                  <div className="text-slate-600 mt-0.5">{new Date(e.created_at).toLocaleTimeString()}</div>
                </div>
              ))}
            </div>
          </GlassCard>
        </motion.div>
      </div>

      <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, delay: 0.16 }}>
        <GlassCard className="p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3 flex items-center gap-2">
            <Gauge size={13} /> Measured metrics (from recorded events)
          </h2>
          {!ready ? (
            <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
              {Array.from({ length: 6 }).map((_, i) => (
                <Skeleton key={i} className="h-20" />
              ))}
            </div>
          ) : (
            <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3">
              <Metric label="Request → match (s)" value={metricsData?.request_to_match_seconds ?? null} />
              <Metric label="Eligible trucks found" value={metricsData?.eligible_trucks_found ?? null} />
              <Metric label="Offers sent" value={metricsData?.offers_sent ?? null} />
              <Metric label="Acceptance rate" value={metricsData?.acceptance_rate != null ? `${(metricsData.acceptance_rate * 100).toFixed(0)}%` : null} />
              <Metric label="Time to booking (s)" value={metricsData?.time_to_booking_confirmation_seconds ?? null} />
              <Metric label="Match success rate" value={metricsData?.match_success_rate != null ? `${(metricsData.match_success_rate * 100).toFixed(0)}%` : null} />
            </div>
          )}
          <div className="mt-3 text-[10px] text-slate-500">
            Every number comes from the backend events store. When a value cannot be computed it shows “unavailable” — never an estimate.
          </div>
        </GlassCard>
      </motion.div>

      <motion.div initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2, delay: 0.2 }}>
        <GlassCard className="p-4">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-3 flex items-center gap-2">
            <Activity size={13} /> Activity trend (last 30 min)
          </h2>
          {!ready ? (
            <Skeleton className="h-44" />
          ) : events.length === 0 ? (
            <EmptyState
              icon={<Activity size={22} />}
              title="No activity to chart yet"
              description="Run a request in Chat or Voice Mode and watch the pipeline here."
            />
          ) : (
            <div className="h-44">
              <ResponsiveContainer width="100%" height="100%">
                <AreaChart data={buckets} margin={{ top: 4, right: 4, left: -24, bottom: 0 }}>
                  <defs>
                    {nodes.map((n, i) => (
                      <linearGradient key={n} id={`grad-${n}`} x1="0" y1="0" x2="0" y2="1">
                        <stop offset="0%" stopColor={NODE_COLORS[i % NODE_COLORS.length]} stopOpacity={0.5} />
                        <stop offset="100%" stopColor={NODE_COLORS[i % NODE_COLORS.length]} stopOpacity={0.05} />
                      </linearGradient>
                    ))}
                  </defs>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" vertical={false} />
                  <XAxis dataKey="time" tick={{ fontSize: 9, fill: "#64748b" }} axisLine={false} tickLine={false} minTickGap={30} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 9, fill: "#64748b" }} axisLine={false} tickLine={false} />
                  <Tooltip
                    contentStyle={{
                      background: "#0b1020",
                      border: "1px solid #18223d",
                      borderRadius: 12,
                      fontSize: 11,
                      color: "#e2e8f0",
                    }}
                    labelStyle={{ color: "#94a3b8" }}
                  />
                  {nodes.map((n, i) => (
                    <Area
                      key={n}
                      type="monotone"
                      dataKey={n}
                      name={n}
                      stackId="1"
                      stroke={NODE_COLORS[i % NODE_COLORS.length]}
                      strokeWidth={1.5}
                      fill={`url(#grad-${n})`}
                      isAnimationActive
                    />
                  ))}
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}
        </GlassCard>
      </motion.div>
    </div>
  );
}
