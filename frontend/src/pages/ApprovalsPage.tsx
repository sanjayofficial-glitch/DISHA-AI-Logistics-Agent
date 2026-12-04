/**
 * Human approval queue (brief screens 16 & 41).
 *
 * The gate only means something if the human can see WHAT will be written.
 * Since Phase 1.2 the backend exposes the pending payload, so this screen shows
 * the real origin/destination/weight/price and requires an explicit choice.
 */
import { useCallback, useEffect, useState } from "react";
import { approvals, approve, reject, ApprovalRow } from "../lib/api";
import { ApprovalCard } from "../ui/assistant";
import { Card, CapabilityBadge, PageHeader, Badge } from "../ui/primitives";
import { ConfirmationDialog, EmptyState, ErrorState, LoadingState } from "../ui/feedback";
import { DishaMascot } from "../ui/mascot";
import { useToast } from "../ui/Toast";
import { relative, shortId } from "../lib/format";
import { Link } from "../lib/router";
import { RefreshCw } from "lucide-react";

export function ApprovalsPage() {
  const [rows, setRows] = useState<ApprovalRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmReject, setConfirmReject] = useState<ApprovalRow | null>(null);
  const toast = useToast();

  const refresh = useCallback(async () => {
    try {
      setRows(await approvals());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the approval queue.");
      setRows([]);
    }
  }, []);

  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 8000);
    return () => clearInterval(t);
  }, [refresh]);

  async function act(threadId: string, doApprove: boolean) {
    setBusy(true);
    try {
      const res = doApprove ? await approve(threadId) : await reject(threadId);
      toast.push(res.reply || (doApprove ? "Approved — action executed." : "Rejected — nothing was written."), doApprove ? "success" : "info");
      await refresh();
    } catch (e) {
      toast.push(`Action failed: ${e instanceof Error ? e.message : "unknown error"}`, "error");
    } finally {
      setBusy(false);
      setConfirmReject(null);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="Human in the loop"
        title="Approvals"
        subtitle="DISHA prepares actions but never writes them. Nothing on this list has been executed yet."
        actions={
          <button
            onClick={refresh}
            className="inline-flex h-10 items-center gap-1.5 rounded-md border border-line-strong bg-surface px-3 text-label font-semibold text-ink-2 hover:bg-nv-50"
          >
            <RefreshCw size={14} aria-hidden /> Refresh
          </button>
        }
      />

      <div className="mb-4 rounded-lg border border-bl-200 bg-bl-50 p-3">
        <div className="flex items-start gap-2.5">
          <CapabilityBadge state="live" label="Approval gate" />
          <p className="text-caption text-ink-2">
            The LangGraph workflow is interrupted before its <span className="font-mono">execute</span>{" "}
            node. Approving resumes it; rejecting clears the pending action. Pending actions expire
            after 24 hours and are never auto-applied.
          </p>
        </div>
      </div>

      {error ? (
        <ErrorState title="Could not load approvals" detail={error} onRetry={refresh} />
      ) : rows === null ? (
        <Card>
          <LoadingState label="Loading the approval queue…" />
        </Card>
      ) : rows.length === 0 ? (
        <Card>
          <EmptyState
            mascot={<DishaMascot expression="waiting" size="lg" />}
            title="Nothing waiting for you"
            hint="When DISHA prepares a shipment request, an offer, vehicle availability or a counter-offer, it appears here first."
            action={
              <Link to="assistant" className="text-label font-semibold text-bl-700 hover:underline">
                Ask DISHA to do something →
              </Link>
            }
          />
        </Card>
      ) : (
        <div className="space-y-3">
          <div className="flex items-center gap-2">
            <Badge tone="warning" dot>
              {rows.length} pending
            </Badge>
            <span className="text-caption text-ink-3">Oldest first</span>
          </div>
          {[...rows]
            .sort((a, b) => a.created_at.localeCompare(b.created_at))
            .map((row) => (
              <div key={row.thread_id}>
                <div className="mb-1 flex items-center justify-between px-1">
                  <Link
                    to={`assistant/${row.thread_id}`}
                    className="font-mono text-caption text-ink-4 hover:text-bl-700 hover:underline"
                    title={row.thread_id}
                  >
                    thread {shortId(row.thread_id)}
                  </Link>
                  <span className="text-caption text-ink-4">{relative(row.created_at)}</span>
                </div>
                <ApprovalCard
                  action={row}
                  threadId={row.thread_id}
                  busy={busy}
                  onApprove={(tid) => act(tid, true)}
                  onReject={() => setConfirmReject(row)}
                />
              </div>
            ))}
        </div>
      )}

      <ConfirmationDialog
        open={confirmReject !== null}
        title="Reject this action?"
        body={
          <>
            Nothing will be written. The pending action{" "}
            <span className="font-medium text-ink">"{confirmReject?.summary}"</span> will be discarded
            and DISHA will need a new instruction to retry.
          </>
        }
        confirmLabel="Reject action"
        cancelLabel="Keep it"
        destructive
        busy={busy}
        onConfirm={() => confirmReject && act(confirmReject.thread_id, false)}
        onCancel={() => setConfirmReject(null)}
      />
    </div>
  );
}
