import * as React from "react";
import { Check, X, Volume2, ChevronDown, Pencil } from "lucide-react";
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
  /** Once decided, the card locks permanently in this state. */
  resolved?: "approved" | "rejected" | null;
  onApprove: () => void;
  onReject: () => void;
  /** Optional: pre-fill the chat/form with the pending payload for editing. */
  onEdit?: () => void;
  onSpeak?: (text: string) => void;
  className?: string;
}

function humanLine(label: string, value: unknown) {
  if (value === null || value === undefined || value === "") return null;
  const text = typeof value === "object" ? JSON.stringify(value) : String(value);
  return { label, text };
}

/**
 * Shared human-in-the-loop approval card. Used by ChatView and the
 * Shipper/Trucker portals. Nothing is written until Approve is pressed;
 * the card reads like a person confirming ("Rourkela to Ranchi, 8 t,
 * total Rs 35,000"), not a raw payload dump. Raw details stay available
 * under a collapsed "Details" section for transparency.
 */
export function ApprovalCard({
  action,
  busy,
  disabled,
  resolved,
  onApprove,
  onReject,
  onEdit,
  onSpeak,
  className,
}: ApprovalCardProps) {
  const [expanded, setExpanded] = React.useState(false);

  if (!action) return null;

  const p = (action.payload ?? {}) as Record<string, unknown>;
  const weight = p.weight_tonnes ?? p.capacity_tonnes;
  const rate = typeof p.price_per_tonne === "number" ? (p.price_per_tonne as number) : null;
  const priceInr = typeof p.price_inr === "number" ? (p.price_inr as number) : null;
  const computedTotal =
    priceInr ??
    (rate !== null && typeof weight === "number" ? rate * (weight as number) : null);
  const budget = typeof p.budget_inr === "number" ? (p.budget_inr as number) : null;

  const lines = [
    humanLine("Route", p.origin_city || p.origin
      ? `${String(p.origin_city ?? p.origin ?? "")} → ${String(p.destination_city ?? p.destination ?? "")}`
      : null),
    humanLine("Goods", p.goods_description ?? p.goods),
    humanLine("Weight", weight != null ? `${weight} t` : null),
    humanLine("Vehicle", p.vehicle_type),
    humanLine("Pickup", p.pickup_date ?? p.departure_date),
    humanLine("Price", priceInr != null ? `Rs ${priceInr.toLocaleString("en-IN")}` : null),
    humanLine(
      "Rate",
      rate !== null ? `Rs ${rate.toLocaleString("en-IN")}/tonne` : null,
    ),
    humanLine(
      "Total",
      computedTotal != null ? `Rs ${Math.round(computedTotal).toLocaleString("en-IN")}` : null,
    ),
    humanLine("Budget", budget != null ? `Rs ${budget.toLocaleString("en-IN")}` : null),
    humanLine("Request", p.request_id),
    humanLine("Offer", p.offer_id),
  ].filter((l): l is { label: string; text: string } => l !== null);

  const payloadEntries = Object.entries(action.payload ?? {});

  if (resolved) {
    const approved = resolved === "approved";
    return (
      <div
        role="status"
        aria-live="polite"
        className={cn(
          "rounded-xl border p-3 space-y-1 lift",
          approved
            ? "border-emerald-500/40 bg-emerald-500/10"
            : "border-slate-700 bg-slate-900/60",
          className,
        )}
      >
        <div className="flex items-center gap-2">
          <StatusPill status={approved ? "confirmed" : "declined"} />
          <span className={cn("text-xs font-semibold", approved ? "text-emerald-300" : "text-slate-400")}>
            {approved ? "Confirmed — nothing can be changed now" : "Cancelled — nothing was written"}
          </span>
        </div>
        <div className="text-sm text-slate-200">{action.summary}</div>
      </div>
    );
  }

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

      {lines.length > 0 && (
        <dl className="space-y-1 text-sm">
          {lines.map((l) => (
            <div key={l.label} className="flex justify-between gap-3 border-b border-white/5 pb-1">
              <dt className="text-slate-500 shrink-0">{l.label}</dt>
              <dd className="text-slate-200 font-medium text-right break-words">{l.text}</dd>
            </div>
          ))}
        </dl>
      )}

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
            <span>Details</span>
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
          className="flex-1 min-h-[44px] bg-emerald-600 hover:bg-emerald-500 text-white shadow-glow-emerald"
          disabled={disabled || busy}
          onClick={onApprove}
          aria-label="Approve and confirm"
        >
          <Check size={13} /> Approve
        </Button>
        <Button
          type="button"
          variant="danger"
          className="flex-1 min-h-[44px]"
          disabled={disabled || busy}
          onClick={onReject}
          aria-label="Reject and cancel"
        >
          <X size={13} /> Reject
        </Button>
        {onEdit && (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="min-h-[44px] min-w-[44px]"
            onClick={onEdit}
            aria-label="Edit this action before approving"
            title="Edit"
          >
            <Pencil size={13} />
          </Button>
        )}
        {onSpeak && (
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="min-h-[44px] min-w-[44px]"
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
