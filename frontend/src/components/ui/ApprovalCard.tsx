import * as React from "react";
import { Check, X, Volume2, ChevronDown } from "lucide-react";
import { cn } from "../../lib/utils";
import { Button } from "./Button";
import { StatusPill } from "./StatusPill";

export interface ApprovalAction {
  type: string;
  summary: string;
  payload?: Record<string, unknown>;
  created_at?: string;
}

export interface ApprovalCardProps {
  /** The pending human-in-the-loop action (from `pending_action`). */
  action: ApprovalAction | null | undefined;
  busy?: boolean;
  /** Disable the approve/reject buttons (e.g. no thread id yet). */
  disabled?: boolean;
  onApprove: () => void;
  onReject: () => void;
  onSpeak?: (text: string) => void;
  className?: string;
}

/**
 * Shared human-in-the-loop approval card. Used by ChatView and the
 * Shipper/Trucker portals. Nothing is written until Approve is pressed;
 * the card announces itself politely for screen readers.
 */
export function ApprovalCard({
  action,
  busy,
  disabled,
  onApprove,
  onReject,
  onSpeak,
  className,
}: ApprovalCardProps) {
  const [expanded, setExpanded] = React.useState(false);

  if (!action) return null;

  const payloadEntries = Object.entries(action.payload ?? {});

  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "rounded-xl border border-amber-500/40 bg-ink-900/80 p-3 shadow-glow-amber space-y-2 lift",
        className,
      )}
    >
      <div className="flex items-center gap-2">
        <StatusPill status="confirming" />
        <span className="text-xs font-semibold text-amber-300">Approval required — nothing has been written yet</span>
      </div>

      <div className="text-sm text-slate-200">{action.summary}</div>

      <div className="flex items-center gap-2 text-[10px] font-mono text-slate-500 break-all">
        <span>action: {action.type}</span>
        {action.created_at && <span>· {action.created_at}</span>}
      </div>

      {payloadEntries.length > 0 && (
        <div className="rounded-lg border border-white/10 bg-ink-950/60">
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            aria-expanded={expanded}
            className="focus-ring flex w-full items-center justify-between gap-2 px-3 py-2 text-left text-[11px] font-semibold text-slate-300 hover:text-white"
          >
            <span>Request payload</span>
            <ChevronDown size={13} className={cn("transition-transform", expanded && "rotate-180")} />
          </button>
          {expanded && (
            <dl className="space-y-1 border-t border-white/10 px-3 py-2 font-mono text-[10px]">
              {payloadEntries.map(([key, value]) => (
                <div key={key} className="flex gap-2">
                  <dt className="shrink-0 text-slate-500">{key}</dt>
                  <dd className="text-slate-300 break-all">
                    {typeof value === "object" && value !== null ? JSON.stringify(value) : String(value ?? "—")}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      )}

      <div className="flex gap-2">
        <Button
          type="button"
          variant="secondary"
          className="flex-1 bg-emerald-600 hover:bg-emerald-500 text-white shadow-glow-emerald"
          disabled={disabled || busy}
          onClick={onApprove}
        >
          <Check size={13} /> Approve
        </Button>
        <Button
          type="button"
          variant="danger"
          className="flex-1"
          disabled={disabled || busy}
          onClick={onReject}
        >
          <X size={13} /> Reject
        </Button>
        {onSpeak && (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            onClick={() => onSpeak(action.summary)}
            aria-label="Speak the pending action"
            title="Speak"
          >
            <Volume2 size={13} />
          </Button>
        )}
      </div>
    </div>
  );
}
