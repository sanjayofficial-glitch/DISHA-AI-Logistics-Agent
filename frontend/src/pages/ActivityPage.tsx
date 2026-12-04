/**
 * Live agent activity (brief screens 12, 13, 39).
 *
 * Two jobs, deliberately separated:
 *   #/activity              → all runs (threads) for this user
 *   #/activity/:threadId    → one run, node by node, from /threads/{id}/events
 *
 * Only recorded events are shown. If the API returns nothing, the screen says
 * so — it never fills the timeline with illustrative steps.
 */
import { useCallback, useEffect, useMemo, useState } from "react";
import { threadEvents, threads, ThreadEvent } from "../lib/api";
import { Card, CardHeader, CapabilityBadge, Badge, PageHeader, ProgressBar } from "../ui/primitives";
import { EmptyState, ErrorState, LoadingState } from "../ui/feedback";
import { LiveActivityTimeline } from "../ui/assistant";
import { DishaMascot } from "../ui/mascot";
import { Link, navigate } from "../lib/router";
import { NODE_LABEL, STATUS_LABEL, relative, shortId, statusTone, time } from "../lib/format";
import { PIPELINE_NODES } from "../lib/capabilities";
import { Activity, ArrowLeft, Clock, GitBranch } from "lucide-react";

interface RunRow {
  threadId: string;
  events: ThreadEvent[];
  lastAt: string;
  nodes: Set<string>;
}

export function ActivityPage({ threadId }: { threadId?: string }) {
  if (threadId) return <ThreadDetail threadId={threadId} />;
  return <AllRuns />;
}

/* -------------------------------------------------------------------------- */

function AllRuns() {
  const [runs, setRuns] = useState<RunRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const ids = await threads();
      const rows = await Promise.all(
        ids.slice(0, 20).map(async (id) => {
          try {
            const events = await threadEvents(id);
            return {
              threadId: id,
              events,
              lastAt: events.length ? events[events.length - 1].created_at : "",
              nodes: new Set(events.map((e) => e.node)),
            } as RunRow;
          } catch {
            return null;
          }
        }),
      );
      setRuns(rows.filter((r): r is RunRow => r !== null).sort((a, b) => b.lastAt.localeCompare(a.lastAt)));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load recorded runs.");
      setRuns([]);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <div>
      <PageHeader
        eyebrow="Transparency"
        title="Agent activity"
        subtitle="Every node DISHA executed, recorded by the backend. No chain-of-thought, no fabricated steps."
        actions={<CapabilityBadge state="live" label="From the events store" />}
      />

      <PlanSummary runs={runs ?? []} />

      {error ? (
        <ErrorState title="Could not load activity" detail={error} onRetry={load} />
      ) : runs === null ? (
        <Card>
          <LoadingState label="Reading recorded events…" />
        </Card>
      ) : runs.length === 0 ? (
        <Card>
          <EmptyState
            mascot={<DishaMascot expression="waiting" size="lg" />}
            title="No runs recorded yet"
            hint="Ask DISHA to find a truck or publish availability — every step it takes will be recorded here."
            action={
              <Link to="assistant" className="text-label font-semibold text-bl-700 hover:underline">
                Start a task →
              </Link>
            }
          />
        </Card>
      ) : (
        <div className="space-y-2">
          {runs.map((run) => (
            <RunCard key={run.threadId} run={run} />
          ))}
        </div>
      )}
    </div>
  );
}

function PlanSummary({ runs }: { runs: RunRow[] }) {
  const counts = useMemo(() => {
    const map: Record<string, number> = {};
    for (const r of runs) for (const n of r.nodes) map[n] = (map[n] ?? 0) + 1;
    return map;
  }, [runs]);

  return (
    <Card className="mb-4 p-4">
      <CardHeader
        title="The pipeline"
        subtitle="These five nodes are the entire AI workforce in this build — verified in app/graph.py."
        icon={<GitBranch size={16} />}
      />
      <div className="mt-3 grid gap-2 sm:grid-cols-2 lg:grid-cols-5">
        {PIPELINE_NODES.map((node, i) => {
          const count = counts[node.id] ?? 0;
          return (
            <div key={node.id} className="rounded-md border border-line bg-surface-inset p-2.5">
              <div className="flex items-center justify-between">
                <span className="text-caption font-bold uppercase tracking-wide text-ink-3">
                  {i + 1}. {node.label}
                </span>
                <DishaMascot expression={node.mascot} size={20} />
              </div>
              <p className="mt-1 text-caption leading-snug text-ink-2">{node.description}</p>
              <div className="mt-1.5 text-caption text-ink-4">
                {count > 0 ? `${count} recorded run${count === 1 ? "" : "s"}` : "not run yet"}
              </div>
            </div>
          );
        })}
      </div>
      <p className="mt-2.5 text-caption text-ink-4">
        The LS-01…LS-14 agent fleet named in the product brief is <strong>not</strong> running code.{" "}
        <Link to="operations/agents" className="font-semibold text-bl-700 hover:underline">
          See the honest agent roster →
        </Link>
      </p>
    </Card>
  );
}

function RunCard({ run }: { run: RunRow }) {
  const last = run.events[run.events.length - 1];
  const failed = run.events.some((e) => e.status === "error");
  const waiting = run.events.some((e) => e.status === "approval_required");
  const tone = failed ? "danger" : waiting ? "warning" : statusTone(last?.status);
  const progress = Math.min(1, run.nodes.size / PIPELINE_NODES.length);

  return (
    <Link
      to={`activity/${run.threadId}`}
      className="block rounded-lg border border-line bg-surface p-3.5 shadow-e0 transition-colors hover:border-bl-200 hover:bg-bl-50/30"
    >
      <div className="flex flex-wrap items-center gap-2">
        <Activity size={15} className="text-bl-500" aria-hidden />
        <span className="font-mono text-caption text-ink-3">{shortId(run.threadId)}</span>
        <Badge tone={tone}>{failed ? "failed" : waiting ? "awaiting approval" : "completed"}</Badge>
        <span className="ml-auto inline-flex items-center gap-1 text-caption text-ink-4">
          <Clock size={11} aria-hidden /> {relative(run.lastAt)}
        </span>
      </div>
      <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1">
        {[...run.nodes].map((n) => (
          <span key={n} className="text-caption text-ink-2">
            {NODE_LABEL[n] ?? n}
          </span>
        ))}
      </div>
      <ProgressBar value={progress} className="mt-2.5" tone={failed ? "danger" : "intel"} />
      <div className="mt-1 text-caption text-ink-4">
        {run.nodes.size} of {PIPELINE_NODES.length} pipeline stages recorded
      </div>
    </Link>
  );
}

/* -------------------------------------------------------------------------- */

function ThreadDetail({ threadId }: { threadId: string }) {
  const [events, setEvents] = useState<ThreadEvent[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setEvents(await threadEvents(threadId));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load this thread.");
      setEvents([]);
    }
  }, [threadId]);

  useEffect(() => {
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [load]);

  const failed = events?.filter((e) => e.status === "error") ?? [];

  return (
    <div>
      <button
        onClick={() => navigate("activity")}
        className="mb-3 inline-flex items-center gap-1.5 text-caption font-semibold text-ink-3 hover:text-ink"
      >
        <ArrowLeft size={14} /> All activity
      </button>

      <PageHeader
        eyebrow="Run detail"
        title="Agent execution"
        subtitle={`Thread ${threadId} — each row is a recorded backend event, newest last.`}
        actions={
          <Link
            to={`assistant/${threadId}`}
            className="inline-flex h-10 items-center rounded-md border border-line-strong bg-surface px-3 text-label font-semibold text-ink-2 hover:bg-nv-50"
          >
            Open conversation
          </Link>
        }
      />

      {error ? (
        <ErrorState title="Could not load this run" detail={error} onRetry={load} />
      ) : events === null ? (
        <Card>
          <LoadingState label="Loading events…" />
        </Card>
      ) : events.length === 0 ? (
        <Card>
          <EmptyState
            title="No events for this thread"
            hint="The backend has no recorded events for this id. It may belong to another account, or the id is wrong."
          />
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
          <Card className="p-4">
            <LiveActivityTimeline events={events} busy={false} live={false} />
          </Card>

          <div className="space-y-3">
            <Card className="p-4">
              <CardHeader title="Event log" subtitle="Raw rows, exactly as stored" icon={<GitBranch size={15} />} />
              <ul className="mt-3 divide-y divide-line">
                {events.map((e) => (
                  <li key={e.id} className="flex items-start justify-between gap-2 py-2">
                    <div className="min-w-0">
                      <div className="font-mono text-caption text-ink-2">{e.node}</div>
                      <div className="text-caption text-ink-4">{e.payload_summary || "—"}</div>
                    </div>
                    <div className="shrink-0 text-right">
                      <Badge tone={statusTone(e.status)}>{STATUS_LABEL[e.status] ?? e.status}</Badge>
                      <div className="mt-0.5 font-mono text-caption text-ink-4">{time(e.created_at)}</div>
                    </div>
                  </li>
                ))}
              </ul>
            </Card>

            {failed.length > 0 && (
              <Card className="border-state-danger/30 p-4">
                <CardHeader title="Failures" subtitle={`${failed.length} event(s) reported an error`} />
                <ul className="mt-2 space-y-1.5">
                  {failed.map((e) => (
                    <li key={e.id} className="rounded-sm bg-state-danger-soft p-2 text-caption text-ink-2">
                      <span className="font-mono">{e.node}</span> — {e.payload_summary}
                    </li>
                  ))}
                </ul>
              </Card>
            )}

            <Card className="p-4">
              <p className="text-caption text-ink-3">
                Events describe <strong>what</strong> DISHA did, not why in a hidden reasoning sense.
                Payload summaries are the backend's own recorded strings — nothing is reconstructed
                on the client.
              </p>
            </Card>
          </div>
        </div>
      )}
    </div>
  );
}
