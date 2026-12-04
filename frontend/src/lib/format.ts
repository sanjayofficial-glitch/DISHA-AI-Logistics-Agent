/** Shared formatters. One place for ₹, dates, ids and relative time so every
 *  screen renders the same value the same way. */

export function inr(value: number | null | undefined, opts: { compact?: boolean } = {}): string {
  if (value == null || Number.isNaN(value)) return "—";
  if (opts.compact && Math.abs(value) >= 100000) {
    const lakhs = value / 100000;
    return `₹${lakhs.toFixed(lakhs >= 10 ? 0 : 1)}L`;
  }
  return `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
}

export function tonnes(value: number | null | undefined): string {
  if (value == null || Number.isNaN(value)) return "—";
  return `${Number(value) % 1 === 0 ? Number(value) : Number(value).toFixed(1)}t`;
}

export function percent(value: number | null | undefined, digits = 0): string {
  if (value == null || Number.isNaN(value)) return "—";
  return `${(value * 100).toFixed(digits)}%`;
}

/** Title-cases a backend city value ("rourkela" → "Rourkela"). */
export function city(value: string | null | undefined): string {
  if (!value) return "—";
  return value
    .split(/\s+/)
    .map((w) => (w.length ? w[0].toUpperCase() + w.slice(1) : w))
    .join(" ");
}

export function corridor(origin?: string | null, destination?: string | null): string {
  return `${city(origin)} → ${city(destination)}`;
}

/** Safe date formatting — never prints "Invalid Date". */
export function date(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" });
}

export function dateTime(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function time(value: string | null | undefined): string {
  if (!value) return "—";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" });
}

/** "just now", "4m ago", "2h ago", "3d ago" — relative to now. */
export function relative(value: string | null | undefined): string {
  if (!value) return "";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return "";
  const diff = Math.max(0, Date.now() - d.getTime()) / 1000;
  if (diff < 45) return "just now";
  if (diff < 3600) return `${Math.round(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.round(diff / 3600)}h ago`;
  if (diff < 604800) return `${Math.round(diff / 86400)}d ago`;
  return date(value);
}

/** Human label for vehicle type enum values from the backend. */
const VEHICLE_LABELS: Record<string, string> = {
  open_body: "Open body",
  covered_body: "Covered body",
  trailer: "Trailer",
  container: "Container",
  tanker: "Tanker",
};

export function vehicleType(value: string | null | undefined): string {
  if (!value) return "Vehicle";
  return VEHICLE_LABELS[value] ?? value.replace(/_/g, " ").replace(/\b\w/g, (m) => m.toUpperCase());
}

/** Short, readable thread id for display; full id stays in title/aria. */
export function shortId(id: string | null | undefined): string {
  if (!id) return "—";
  return id.length > 14 ? `${id.slice(0, 10)}…` : id;
}

/** Map a backend status to a semantic tone used by Badge/Chip. */
export type Tone = "neutral" | "success" | "warning" | "danger" | "intel" | "brand";

export function statusTone(status: string | null | undefined): Tone {
  switch ((status ?? "").toLowerCase()) {
    case "confirmed":
    case "accepted":
    case "done":
    case "ok":
    case "active":
    case "completed":
      return "success";
    case "pending":
    case "approval_required":
    case "needs_input":
    case "counter":
    case "skipped":
      return "warning";
    case "declined":
    case "cancelled":
    case "error":
    case "rejected":
    case "expired":
    case "failed":
      return "danger";
    default:
      return "neutral";
  }
}

/** Friendly label for a node/status pair from the events store. */
export const NODE_LABEL: Record<string, string> = {
  understand: "Understood the request",
  discover: "Searched the marketplace",
  rank: "Scored candidates",
  coordinate: "Prepared the action",
  execute: "Executed after approval",
};

export const STATUS_LABEL: Record<string, string> = {
  done: "Done",
  ok: "OK",
  error: "Error",
  skipped: "Skipped",
  approval_required: "Waiting for approval",
  rejected: "Rejected",
  expired: "Expired",
  needs_input: "Needs your input",
};
