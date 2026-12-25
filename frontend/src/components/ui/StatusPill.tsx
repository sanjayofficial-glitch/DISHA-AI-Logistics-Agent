import { Activity, AlertTriangle, CheckCircle2, Clock, FlaskConical, HelpCircle, Loader2, Mic, ThumbsUp, XCircle } from "lucide-react";
import { cn } from "../../lib/utils";

export type StatusKind =
  | "confirmed"
  | "accepted"
  | "active"
  | "pending"
  | "collecting"
  | "confirming"
  | "declined"
  | "rejected"
  | "error"
  | "demo";

const STATUS_CONFIG: Record<StatusKind, { icon: typeof Clock; label: string; className: string }> = {
  confirmed: { icon: CheckCircle2, label: "Confirmed", className: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30" },
  accepted: { icon: ThumbsUp, label: "Accepted", className: "text-emerald-400 bg-emerald-500/10 border-emerald-500/30" },
  active: { icon: Activity, label: "Active", className: "text-sky-400 bg-sky-500/10 border-sky-500/30" },
  pending: { icon: Clock, label: "Pending", className: "text-amber-400 bg-amber-500/10 border-amber-500/30" },
  collecting: { icon: Mic, label: "Collecting", className: "text-disha-400 bg-disha-500/10 border-disha-500/30" },
  confirming: { icon: HelpCircle, label: "Confirming", className: "text-disha-400 bg-disha-500/10 border-disha-500/30" },
  declined: { icon: XCircle, label: "Declined", className: "text-slate-400 bg-slate-500/10 border-slate-500/30" },
  rejected: { icon: XCircle, label: "Rejected", className: "text-red-400 bg-red-500/10 border-red-500/30" },
  error: { icon: AlertTriangle, label: "Error", className: "text-red-400 bg-red-500/10 border-red-500/30" },
  demo: { icon: FlaskConical, label: "Demo", className: "text-violet-400 bg-violet-500/10 border-violet-500/30" },
};

export interface StatusPillProps {
  status: StatusKind | string;
  /** Optional busy/loading state (spinner instead of the status icon). */
  loading?: boolean;
  className?: string;
}

/** Unified status badge — icon + text, never color-only. */
export function StatusPill({ status, loading, className }: StatusPillProps) {
  const known = STATUS_CONFIG[status as StatusKind];
  // Unknown statuses keep their real label (humanized) instead of
  // silently displaying "Pending" for delivered/open/in_transit etc.
  const cfg = known ?? {
    icon: Clock,
    label: String(status || "unknown").replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()),
    className: "text-slate-300 bg-slate-500/10 border-slate-500/30",
  };
  const Icon = cfg.icon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-md text-[10px] font-semibold uppercase tracking-wide border",
        cfg.className,
        className,
      )}
    >
      {loading ? <Loader2 className="h-3 w-3 animate-spin" aria-hidden /> : <Icon className="h-3 w-3" aria-hidden />}
      {cfg.label}
    </span>
  );
}
