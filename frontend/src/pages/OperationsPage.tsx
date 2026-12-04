/**
 * Founder / Operations Command Center (brief screens 36–45).
 *
 * Core honesty stance:
 *  - the "AI workforce" is the five LangGraph nodes, shown with their real names;
 *  - the LS-01…LS-14 fleet from the brief is rendered as a ROADMAP with the true
 *    status of each, never as running agents;
 *  - metrics come from GET /metrics and render "unavailable" when the backend
 *    genuinely cannot compute them;
 *  - there is no audit log — events are labelled as events.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  approvals,
  marketStats,
  MarketStats,
  metrics,
  Metrics,
  threads,
  threadEvents,
  ThreadEvent,
} from "../lib/api";
import { useAuthUser } from "../components/authContext";
import { API_URL } from "../lib/api";
import {
  Badge,
  Button,
  Card,
  CardHeader,
  CapabilityBadge,
  MetricCard,
  PageHeader,
  ProgressBar,
  Skeleton,
} from "../ui/primitives";
import { EmptyState, ErrorState } from "../ui/feedback";
import { DishaMascot, MascotExpression } from "../ui/mascot";
import { Link } from "../lib/router";
import { shortId, time } from "../lib/format";
import { PIPELINE_NODES } from "../lib/capabilities";
import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  ListChecks,
  Server,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";

/* LS roadmap — every entry is a documented brief agent with its TRUE status. */
const LS_AGENTS: {
  id: string;
  name: string;
  status: "built" | "partial" | "not_built";
  maps?: string;
  note: string;
}[] = [
  { id: "LS-01", name: "Shipper Intake", status: "built", maps: "understand + create_shipment_request", note: "Parses a shipper request and prepares a pending shipment." },
  { id: "LS-02", name: "Trucker Onboarding", status: "partial", maps: "register_vehicle_availability", note: "Availability can be published. No truck/driver documents or KYC entity exists." },
  { id: "LS-03", name: "Address Normalization", status: "partial", maps: "clean_city()", note: "City strings are normalised; there is no address parser or geocoder." },
  { id: "LS-04", name: "Quote", status: "partial", maps: "pricing.quote()", note: "Deterministic corridor estimate only — no market rate feed." },
  { id: "LS-05", name: "Matchmaker", status: "built", maps: "discover + rank", note: "Deterministic 5-factor scoring, fully explainable." },
  { id: "LS-06", name: "Booking Confirmation", status: "built", maps: "confirm_request", note: "Approval-gated booking confirmation with an accepted-offer precondition." },
  { id: "LS-07", name: "Trip Control Tower", status: "not_built", maps: undefined, note: "No GPS, telemetry or ETA provider connected." },
  { id: "LS-08", name: "Support Triage", status: "not_built", maps: undefined, note: "No ticket model." },
  { id: "LS-09", name: "Invoice & Payout", status: "not_built", maps: undefined, note: "No invoicing or payment rail." },
  { id: "LS-10", name: "Collections", status: "not_built", maps: undefined, note: "Not implemented." },
  { id: "LS-11", name: "Retention / NPS", status: "not_built", maps: undefined, note: "Not implemented." },
  { id: "LS-12", name: "Fraud & Leakage", status: "not_built", maps: undefined, note: "Not implemented." },
  { id: "LS-13", name: "Founder Command Center", status: "partial", maps: "this screen", note: "Read-only oversight of the 5 real nodes. No escalation engine." },
  { id: "LS-14", name: "HR Ops", status: "not_built", maps: undefined, note: "Not implemented." },
];

export function OperationsPage({ view }: { view?: string }) {
  if (view === "agents") return <AgentRoster />;
  if (view === "health") return <SystemHealth />;
  return <Overview />;
}

/* ========================================================================== */
/* Overview                                                                   */
/* ========================================================================== */

function Overview() {
  const user = useAuthUser();
  const [stats, setStats] = useState<MarketStats | null>(null);
  const [mets, setMets] = useState<Metrics | null>(null);
  const [pending, setPending] = useState<number | null>(null);
  const [runs, setRuns] = useState<{ id: string; events: ThreadEvent[] }[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, m, a, ids] = await Promise.all([marketStats(), metrics(), approvals(), threads()]);
      setStats(s);
      setMets(m);
      setPending(a.length);
      const recent = await Promise.all(
        ids.slice(0, 5).map(async (id) => ({ id, events: await threadEvents(id).catch(() => []) })),
      );
      setRuns(recent);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the command center.");
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, [load]);

  const nodeCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const r of runs ?? []) for (const e of r.events) counts[e.node] = (counts[e.node] ?? 0) + 1;
    return counts;
  }, [runs]);

  const errors = (runs ?? []).flatMap((r) => r.events).filter((e) => e.status === "error");

  return (
    <div>
      <PageHeader
        eyebrow="Operations"
        title="Command Center"
        subtitle={`Read-only oversight of everything DISHA actually executed. Signed in as ${user.display_name} (${user.role}).`}
        actions={<CapabilityBadge state="live" label="From the events store" />}
      />

      {error && <ErrorState title="Command Center could not refresh" detail={error} onRetry={load} className="mb-4" />}

      {/* ---- metric strip ---- */}
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-3 xl:grid-cols-6">
        <MetricCard label="Active vehicles" value={stats?.active_trips ?? null} tone="intel" icon={<Activity size={14} />} />
        <MetricCard label="Pending shipments" value={stats?.pending_shipments ?? null} tone="intel" icon={<ListChecks size={14} />} />
        <MetricCard label="Approvals waiting" value={pending} tone={pending ? "warning" : "success"} icon={<ShieldCheck size={14} />} />
        <MetricCard
          label="Offers sent"
          value={mets?.offers_sent ?? null}
          icon={<TrendingUp size={14} />}
          hint="Counted from shipment_requests"
        />
        <MetricCard
          label="Acceptance rate"
          value={mets?.acceptance_rate != null ? `${(mets.acceptance_rate * 100).toFixed(0)}%` : null}
          tone="success"
          hint="Accepted ÷ total offers"
        />
        <MetricCard
          label="Match success"
          value={mets?.match_success_rate != null ? `${(mets.match_success_rate * 100).toFixed(0)}%` : null}
          tone="success"
          hint="Confirmed ÷ total requests"
        />
      </div>

      <div className="grid gap-4 xl:grid-cols-[minmax(0,1fr)_minmax(0,360px)]">
        {/* ---- pipeline ---- */}
        <div className="space-y-4">
          <Card className="p-4">
            <CardHeader
              title="The AI workforce"
              subtitle="Five LangGraph nodes. This is the complete implemented agent surface."
              icon={<Bot size={16} />}
              actions={<CapabilityBadge state="live" label="app/graph.py" />}
            />
            <div className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
              {PIPELINE_NODES.map((node, i) => {
                const count = nodeCounts[node.id] ?? 0;
                return (
                  <div key={node.id} className="rounded-md border border-line bg-surface-inset p-3">
                    <div className="flex items-center justify-between">
                      <span className="text-caption font-bold uppercase tracking-wide text-ink-3">
                        {i + 1}. {node.label}
                      </span>
                      <DishaMascot expression={node.mascot as MascotExpression} size={22} />
                    </div>
                    <p className="mt-1 text-caption leading-snug text-ink-2">{node.description}</p>
                    <div className="mt-2 flex items-center justify-between">
                      <Badge tone="success" dot>
                        live
                      </Badge>
                      <span className="text-caption text-ink-4">{count} events</span>
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="mt-3 flex items-center justify-between gap-2">
              <p className="text-caption text-ink-4">
                The LS-01…LS-14 fleet from the brief is a <strong>roadmap</strong>, not running code.
              </p>
              <Link to="operations/agents" className="shrink-0 text-caption font-semibold text-bl-700 hover:underline">
                Agent roster →
              </Link>
            </div>
          </Card>

          <Card className="p-4">
            <CardHeader
              title="Recent runs"
              subtitle="Each thread is one task DISHA executed."
              icon={<Activity size={16} />}
            />
            {runs === null ? (
              <div className="mt-3 space-y-2">
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </div>
            ) : runs.length === 0 ? (
              <EmptyState
                title="No runs yet"
                hint="Ask DISHA to do something and the run will appear here."
                action={
                  <Link to="assistant" className="text-label font-semibold text-bl-700 hover:underline">
                    Open the assistant →
                  </Link>
                }
              />
            ) : (
              <ul className="mt-3 divide-y divide-line">
                {runs.map((r) => {
                  const last = r.events[r.events.length - 1];
                  const failed = r.events.some((e) => e.status === "error");
                  const waiting = r.events.some((e) => e.status === "approval_required");
                  return (
                    <li key={r.id}>
                      <Link
                        to={`activity/${r.id}`}
                        className="flex items-center justify-between gap-3 py-2.5 hover:bg-nv-50/60"
                      >
                        <div className="min-w-0">
                          <div className="font-mono text-caption text-ink-3">{shortId(r.id)}</div>
                          <div className="text-caption text-ink-4">
                            {r.events.length} event{r.events.length === 1 ? "" : "s"}
                            {last ? ` · last at ${time(last.created_at)}` : ""}
                          </div>
                        </div>
                        <Badge tone={failed ? "danger" : waiting ? "warning" : "success"}>
                          {failed ? "failed" : waiting ? "awaiting approval" : "completed"}
                        </Badge>
                      </Link>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
        </div>

        {/* ---- side rail ---- */}
        <div className="space-y-4">
          <Card className="p-4">
            <CardHeader title="Needs a human" subtitle="Approval gate" icon={<ShieldCheck size={16} />} />
            <div className="mt-3 flex items-baseline gap-2">
              <span className={`font-display text-display font-extrabold tnum ${pending ? "text-state-warning" : "text-state-success"}`}>
                {pending ?? "—"}
              </span>
              <span className="text-body-sm text-ink-3">{pending === 1 ? "action waiting" : "actions waiting"}</span>
            </div>
            <ProgressBar value={pending ? Math.min(1, pending / 5) : 0} tone={pending ? "warning" : "success"} className="mt-2" />
            <Link
              to="approvals"
              className="mt-3 inline-flex h-9 items-center rounded-md border border-line-strong bg-surface px-3 text-label font-semibold text-ink-2 hover:bg-nv-50"
            >
              Open approval queue
            </Link>
          </Card>

          <Card className="p-4">
            <CardHeader title="Failures" subtitle="Recorded error events" icon={<AlertTriangle size={16} />} />
            {errors.length === 0 ? (
              <div className="mt-3 flex items-center gap-2 text-body-sm text-state-success">
                <CheckCircle2 size={15} /> No error events in recent runs
              </div>
            ) : (
              <ul className="mt-3 space-y-1.5">
                {errors.slice(0, 5).map((e) => (
                  <li key={e.id} className="rounded-sm bg-state-danger-soft p-2 text-caption text-ink-2">
                    <span className="font-mono">{e.node}</span> — {e.payload_summary || "error"}
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card className="p-4">
            <CardHeader title="Honesty notes" subtitle="Read before quoting any number" icon={<AlertTriangle size={15} />} />
            <ul className="mt-2 space-y-2 text-caption text-ink-3">
              <li>
                <strong className="text-ink-2">Events ≠ audit log.</strong> There is no immutable audit
                trail with actor, IP and before/after diffs.
              </li>
              <li>
                <strong className="text-ink-2">No escalation engine.</strong> Humans approve actions;
                nothing auto-escalates.
              </li>
              <li>
                <strong className="text-ink-2">"unavailable" is deliberate.</strong> Values the backend
                cannot compute are never estimated on the client.
              </li>
            </ul>
            <Link to="account/help" className="mt-2 inline-block text-caption font-semibold text-bl-700 hover:underline">
              Full capability matrix →
            </Link>
          </Card>
        </div>
      </div>
    </div>
  );
}

/* ========================================================================== */
/* Agent roster                                                               */
/* ========================================================================== */

function AgentRoster() {
  const [counts, setCounts] = useState<Record<string, number> | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const ids = await threads();
        const all = await Promise.all(ids.slice(0, 20).map((id) => threadEvents(id).catch(() => [])));
        const c: Record<string, number> = {};
        for (const evs of all) for (const e of evs) c[e.node] = (c[e.node] ?? 0) + 1;
        setCounts(c);
      } catch {
        setCounts({});
      }
    })();
  }, []);

  const built = LS_AGENTS.filter((a) => a.status === "built").length;
  const partial = LS_AGENTS.filter((a) => a.status === "partial").length;
  const notBuilt = LS_AGENTS.filter((a) => a.status === "not_built").length;

  return (
    <div>
      <PageHeader
        eyebrow="Operations"
        title="Agent roster"
        subtitle="What is actually running, what is partial, and what is still a roadmap item."
      />

      <div className="mb-4 grid gap-3 sm:grid-cols-3">
        <Card className="border-state-success/30 p-4">
          <div className="text-overline font-bold uppercase text-ink-3">Fully built</div>
          <div className="mt-1 font-display text-metric font-extrabold text-state-success">{built}</div>
        </Card>
        <Card className="border-state-warning/30 p-4">
          <div className="text-overline font-bold uppercase text-ink-3">Partial</div>
          <div className="mt-1 font-display text-metric font-extrabold text-state-warning">{partial}</div>
        </Card>
        <Card className="p-4">
          <div className="text-overline font-bold uppercase text-ink-3">Not built</div>
          <div className="mt-1 font-display text-metric font-extrabold text-ink-4">{notBuilt}</div>
        </Card>
      </div>

      <Card className="mb-4 p-4">
        <CardHeader
          title="Running now: five pipeline nodes"
          subtitle="These are the only executable AI components in this build."
          icon={<Bot size={16} />}
          actions={<CapabilityBadge state="live" label="verified" />}
        />
        <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
          {PIPELINE_NODES.map((n) => (
            <div key={n.id} className="rounded-md border border-line bg-surface-inset p-3">
              <div className="flex items-center justify-between">
                <span className="font-mono text-caption font-semibold uppercase text-ink-2">{n.id}</span>
                <DishaMascot expression={n.mascot as MascotExpression} size={20} />
              </div>
              <p className="mt-1 text-caption text-ink-3">{n.description}</p>
              <div className="mt-1.5 text-caption text-ink-4">
                {counts?.[n.id] != null ? `${counts[n.id]} recorded events` : "—"}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <Card className="overflow-hidden">
        <div className="border-b border-line px-4 py-3">
          <h2 className="text-h3 font-semibold text-ink">LS-01 → LS-14 roadmap</h2>
          <p className="mt-0.5 text-caption text-ink-3">
            Every agent named in the product brief, with its true implementation status. No card here
            claims a capability that is not in the repository.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-body-sm">
            <thead className="bg-surface-inset text-overline uppercase text-ink-3">
              <tr>
                <th scope="col" className="px-4 py-2.5 font-bold">ID</th>
                <th scope="col" className="px-4 py-2.5 font-bold">Agent</th>
                <th scope="col" className="px-4 py-2.5 font-bold">Status</th>
                <th scope="col" className="hidden px-4 py-2.5 font-bold md:table-cell">Implemented as</th>
                <th scope="col" className="hidden px-4 py-2.5 font-bold lg:table-cell">Notes</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {LS_AGENTS.map((a) => (
                <tr key={a.id} className="hover:bg-nv-50/60">
                  <td className="px-4 py-2.5 font-mono text-caption text-ink-3">{a.id}</td>
                  <td className="px-4 py-2.5 font-medium text-ink">{a.name}</td>
                  <td className="px-4 py-2.5">
                    <Badge
                      tone={a.status === "built" ? "success" : a.status === "partial" ? "warning" : "neutral"}
                      dot
                    >
                      {a.status === "built" ? "built" : a.status === "partial" ? "partial" : "not built"}
                    </Badge>
                  </td>
                  <td className="hidden px-4 py-2.5 font-mono text-caption text-ink-3 md:table-cell">
                    {a.maps ?? "—"}
                  </td>
                  <td className="hidden px-4 py-2.5 text-caption text-ink-3 lg:table-cell">{a.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

/* ========================================================================== */
/* System health                                                              */
/* ========================================================================== */

function SystemHealth() {
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [checkedAt, setCheckedAt] = useState<string>("");

  const load = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/health`);
      setHealth(await res.json());
      setCheckedAt(new Date().toISOString());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Health check failed.");
      setHealth(null);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  const ok = health?.status === "ok";
  const db = health?.database === "reachable";
  const demo = health?.demo_mode === true;

  return (
    <div>
      <PageHeader
        eyebrow="Operations"
        title="System health"
        subtitle="Exactly what GET /health reports. Nothing more is instrumented."
        actions={
          <Button variant="secondary" size="sm" onClick={load}>
            Recheck
          </Button>
        }
      />

      {error ? (
        <ErrorState title="Health endpoint unreachable" detail={error} onRetry={load} />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <Card className="p-4">
            <CardHeader title="Service" subtitle="FastAPI + LangGraph" icon={<Server size={16} />} />
            <dl className="mt-3 divide-y divide-line">
              <Row label="Status" value={ok ? "ok" : "unknown"} tone={ok ? "success" : "danger"} />
              <Row label="Service" value={String(health?.service ?? "—")} />
              <Row label="Version" value={String(health?.version ?? "—")} mono />
              <Row label="Environment" value={String(health?.environment ?? "—")} />
              <Row label="Database" value={db ? "reachable" : "unreachable"} tone={db ? "success" : "danger"} />
              <Row label="Demo mode" value={demo ? "on — deterministic planner" : "off — LLM configured"} />
              <Row label="Checked" value={checkedAt ? time(checkedAt) : "—"} />
            </dl>
          </Card>

          <Card className="p-4">
            <CardHeader title="Integrations" subtitle="What is and is not connected" icon={<Activity size={16} />} />
            <ul className="mt-3 divide-y divide-line">
              {[
                { label: "Gemini / Groq LLM", state: demo ? "not_built" : "live", note: demo ? "No API key configured — deterministic demo planner is used." : "Configured." },
                { label: "Supabase store", state: "not_assessed", note: "Store selector is set to demo (SQLite). Not connected to production." },
                { label: "GPS / telemetry", state: "not_built", note: "No provider." },
                { label: "OSRM routing", state: "not_built", note: "Demo corridor table only." },
                { label: "Payments / payouts", state: "not_built", note: "No payment rail." },
                { label: "WhatsApp / SMS", state: "not_built", note: "No messaging provider." },
              ].map((i) => (
                <li key={i.label} className="flex items-start justify-between gap-3 py-2">
                  <div className="min-w-0">
                    <div className="text-body-sm text-ink">{i.label}</div>
                    <div className="text-caption text-ink-3">{i.note}</div>
                  </div>
                  <CapabilityBadge state={i.state as "live" | "not_assessed" | "not_built"} />
                </li>
              ))}
            </ul>
          </Card>
        </div>
      )}
    </div>
  );
}

function Row({
  label,
  value,
  tone,
  mono,
}: {
  label: string;
  value: string;
  tone?: "success" | "danger";
  mono?: boolean;
}) {
  return (
    <div className="flex items-center justify-between gap-3 py-2">
      <dt className="text-caption text-ink-3">{label}</dt>
      <dd
        className={`text-body-sm font-medium ${tone === "success" ? "text-state-success" : tone === "danger" ? "text-state-danger" : "text-ink"} ${mono ? "font-mono" : ""}`}
      >
        {value}
      </dd>
    </div>
  );
}
