/**
 * Logistics surfaces: shipments, vehicles, compatibility, quotes.
 *
 * Every visual assertion here is backed by a real backend field. Where the
 * backend cannot answer (cargo compatibility, tracking, ETA), the component
 * renders an explicit "not assessed" / "not connected" state instead of a
 * plausible-looking default.
 */
import { ReactNode } from "react";
import {
  BadgeCheck,
  Boxes,
  CalendarDays,
  CircleSlash2,
  Gauge,
  IndianRupee,
  MapPin,
  Package,
  Satellite,
  ShieldAlert,
  Truck,
  Weight,
} from "lucide-react";
import { Badge, CapabilityBadge, Card, ProgressBar } from "./primitives";
import { corridor, inr, date, tonnes, vehicleType, statusTone, percent } from "../lib/format";
import type { Candidate, MarketplaceRequest, QuotePayload, TripRow } from "../lib/api";

/* -------------------------------------------------------------------------- */
/* Small building blocks                                                      */
/* -------------------------------------------------------------------------- */

export function RouteLine({
  origin,
  destination,
  className = "",
}: {
  origin?: string | null;
  destination?: string | null;
  className?: string;
}) {
  return (
    <div className={`flex items-center gap-1.5 text-body-sm font-semibold text-ink ${className}`}>
      <MapPin size={13} className="shrink-0 text-brand-orange" aria-hidden />
      <span className="truncate">{corridor(origin, destination)}</span>
    </div>
  );
}

export function MetaRow({ items }: { items: { icon?: ReactNode; label: ReactNode }[] }) {
  return (
    <ul className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-caption text-ink-3">
      {items.map((it, i) => (
        <li key={i} className="inline-flex items-center gap-1">
          {it.icon && <span className="text-ink-4">{it.icon}</span>}
          {it.label}
        </li>
      ))}
    </ul>
  );
}

/* -------------------------------------------------------------------------- */
/* ShipmentCard                                                               */
/* -------------------------------------------------------------------------- */

export function ShipmentCard({
  request,
  actions,
  compact = false,
}: {
  request: MarketplaceRequest;
  actions?: ReactNode;
  compact?: boolean;
}) {
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <RouteLine origin={request.origin_city} destination={request.destination_city} />
          <MetaRow
            items={[
              { icon: <Package size={12} />, label: request.goods || "Goods" },
              { icon: <Weight size={12} />, label: tonnes(request.weight_tonnes) },
              ...(request.pickup_date
                ? [{ icon: <CalendarDays size={12} />, label: date(request.pickup_date) }]
                : []),
              ...(request.budget_inr
                ? [{ icon: <IndianRupee size={12} />, label: inr(request.budget_inr) }]
                : []),
              ...(request.vehicle_type
                ? [{ icon: <Truck size={12} />, label: vehicleType(request.vehicle_type) }]
                : []),
            ]}
          />
        </div>
        <Badge tone={statusTone(request.status)}>{request.status}</Badge>
      </div>

      {!compact && request.status_explained && (
        <p className="mt-2.5 rounded-sm bg-surface-inset px-2.5 py-2 text-caption text-ink-2">
          {request.status_explained}
        </p>
      )}

      <div className="mt-2 flex items-center justify-between gap-2">
        <span className="font-mono text-caption text-ink-4">{request.id}</span>
        {actions}
      </div>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/* VehicleCard                                                                */
/* -------------------------------------------------------------------------- */

export function VehicleCard({
  trip,
  actions,
  selected = false,
  onSelect,
}: {
  trip: TripRow;
  actions?: ReactNode;
  selected?: boolean;
  onSelect?: () => void;
}) {
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <RouteLine origin={trip.origin_city} destination={trip.destination_city} />
          <MetaRow
            items={[
              { icon: <Truck size={12} />, label: vehicleType(trip.vehicle_type) },
              { icon: <Weight size={12} />, label: `${tonnes(trip.capacity_tonnes)} capacity` },
              ...(trip.departure_date
                ? [{ icon: <CalendarDays size={12} />, label: `Departs ${date(trip.departure_date)}` }]
                : []),
            ]}
          />
        </div>
        <div className="shrink-0 text-right">
          <div className="font-display text-h3 font-extrabold text-ink tnum">
            {trip.price_per_tonne != null ? inr(trip.price_per_tonne) : "—"}
          </div>
          <div className="text-caption text-ink-3">per tonne</div>
        </div>
      </div>

      <div className="mt-3">
        <ProgressBar
          label="Transporter reliability"
          value={trip.reliability_score ?? 0}
          tone={
            (trip.reliability_score ?? 0) >= 0.9
              ? "success"
              : (trip.reliability_score ?? 0) >= 0.8
                ? "brand"
                : "warning"
          }
        />
      </div>

      <div className="mt-2 flex items-center justify-between gap-2">
        <span className="font-mono text-caption text-ink-4">{trip.id}</span>
        <div className="flex items-center gap-2">
          <Badge tone={statusTone(trip.status)}>{trip.status}</Badge>
          {actions}
        </div>
      </div>
    </>
  );

  if (onSelect) {
    return (
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        className={`w-full rounded-lg border p-4 text-left shadow-e0 transition-colors hover:border-bl-200 hover:bg-bl-50/40 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bl-500 ${
          selected ? "border-bl-500 bg-bl-50/60" : "border-line bg-surface"
        }`}
      >
        {body}
      </button>
    );
  }
  return <Card className="p-4">{body}</Card>;
}

/* -------------------------------------------------------------------------- */
/* DecisionCard — a scored candidate with full factor transparency            */
/* -------------------------------------------------------------------------- */

const FACTOR_LABEL: Record<string, string> = {
  route: "Route",
  capacity: "Capacity",
  price: "Price",
  date: "Date",
  reliability: "Reliability",
};

export function DecisionCard({
  candidate,
  rank,
  actions,
  expanded = false,
  onToggleExpand,
}: {
  candidate: Candidate;
  rank?: number;
  actions?: ReactNode;
  expanded?: boolean;
  onToggleExpand?: () => void;
}) {
  const extra = candidate.extra as Record<string, unknown>;
  const scorePct = Math.round(candidate.total_score * 100);
  const factors = Object.entries(candidate.factors ?? {});

  return (
    <Card className="overflow-hidden">
      <div className="flex items-start justify-between gap-3 border-b border-line bg-surface-inset px-4 py-3">
        <div className="flex items-center gap-2.5">
          {rank != null && (
            <span
              className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full text-label font-bold ${
                rank === 1 ? "bg-or-500 text-white" : "bg-nv-100 text-ink-2"
              }`}
              aria-label={`Rank ${rank}`}
            >
              {rank}
            </span>
          )}
          <div className="min-w-0">
            <RouteLine origin={candidate.origin_city} destination={candidate.destination_city} />
            <span className="font-mono text-caption text-ink-4">{candidate.id}</span>
          </div>
        </div>
        <div className="shrink-0 text-right">
          <div className="font-display text-h2 font-extrabold text-ink tnum">{candidate.total_score.toFixed(2)}</div>
          <div className="text-caption text-ink-3">match score</div>
        </div>
      </div>

      <div className="px-4 py-3">
        <MetaRow
          items={[
            ...(extra.capacity_tonnes != null
              ? [{ icon: <Weight size={12} />, label: `${tonnes(Number(extra.capacity_tonnes))} capacity` }]
              : []),
            ...(extra.price_per_tonne != null
              ? [{ icon: <IndianRupee size={12} />, label: `${inr(Number(extra.price_per_tonne))}/t` }]
              : []),
            ...(extra.vehicle_type
              ? [{ icon: <Truck size={12} />, label: vehicleType(String(extra.vehicle_type)) }]
              : []),
            ...(extra.departure_date
              ? [{ icon: <CalendarDays size={12} />, label: date(String(extra.departure_date)) }]
              : []),
          ]}
        />

        <div className="mt-3 grid grid-cols-5 gap-2">
          {factors.map(([key, f]) => (
            <div key={key} className="text-center">
              <div className="mx-auto h-1.5 w-full overflow-hidden rounded-full bg-nv-100">
                <div
                  className={`h-full rounded-full ${
                    f.score >= 0.8 ? "bg-state-success" : f.score >= 0.5 ? "bg-or-500" : "bg-state-warning"
                  }`}
                  style={{ width: `${Math.round(f.score * 100)}%` }}
                />
              </div>
              <div className="mt-1 truncate text-[0.625rem] font-medium uppercase tracking-wide text-ink-3">
                {FACTOR_LABEL[key] ?? key}
              </div>
            </div>
          ))}
        </div>

        {expanded && (
          <dl className="mt-3 space-y-1.5 rounded-sm bg-surface-inset p-2.5">
            {factors.map(([key, f]) => (
              <div key={key} className="flex items-start justify-between gap-3 text-caption">
                <dt className="font-medium text-ink-2">{FACTOR_LABEL[key] ?? key}</dt>
                <dd className="text-right text-ink-3">
                  <span className="font-mono text-ink-2 tnum">{f.score.toFixed(2)}</span> — {f.note}
                </dd>
              </div>
            ))}
            <div className="border-t border-line pt-1.5 text-caption text-ink-3">
              <span className="font-semibold text-ink-2">How this was computed: </span>
              <span className="font-mono">{candidate.explanation}</span>
            </div>
          </dl>
        )}

        <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-1.5">
            <CapabilityBadge state="live" label={`Score ${scorePct}`} />
            {candidate.is_demo && <CapabilityBadge state="estimate" label="Synthetic row" />}
          </div>
          <div className="flex items-center gap-1.5">
            {onToggleExpand && (
              <button
                type="button"
                onClick={onToggleExpand}
                className="rounded-md px-2 py-1.5 text-caption font-semibold text-bl-700 hover:bg-bl-50"
                aria-expanded={expanded}
              >
                {expanded ? "Hide breakdown" : "Why this rank?"}
              </button>
            )}
            {actions}
          </div>
        </div>
      </div>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/* FreightQuoteCard                                                           */
/* -------------------------------------------------------------------------- */

export function FreightQuoteCard({ quote }: { quote: QuotePayload }) {
  if (!quote.available) {
    return (
      <Card className="border-state-warning/40 bg-state-warning-soft/50 p-4">
        <div className="flex items-start gap-2.5">
          <ShieldAlert size={18} className="mt-0.5 shrink-0 text-state-warning" aria-hidden />
          <div>
            <p className="text-h3 font-semibold text-ink">Estimate unavailable</p>
            <p className="mt-1 text-body-sm text-ink-2">
              {quote.reason ?? "This corridor is not in the demo distance table."}
            </p>
            <p className="mt-2 text-caption text-ink-3">
              DISHA will not invent a distance. Unknown corridors produce no estimate by design.
            </p>
          </div>
        </div>
      </Card>
    );
  }

  const bd = quote.breakdown;

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-line px-4 py-4">
        <div>
          <div className="text-overline font-bold uppercase text-ink-3">Estimated total</div>
          <div className="mt-1 flex items-baseline gap-1.5">
            <IndianRupee size={20} className="text-brand-orange" aria-hidden />
            <span className="font-display text-display font-extrabold text-ink tnum">
              {Number(quote.total_inr).toLocaleString("en-IN")}
            </span>
          </div>
        </div>
        <div className="text-right">
          <div className="text-overline font-bold uppercase text-ink-3">Per tonne</div>
          <div className="font-display text-h2 font-extrabold text-or-700 tnum">
            {inr(quote.per_tonne_inr)}
          </div>
        </div>
      </div>

      <div className="space-y-3 px-4 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <CapabilityBadge state="estimate" label="Estimate — not a market quote" />
          <Badge tone="intel">{corridor(quote.origin, quote.destination)}</Badge>
          <Badge tone="neutral">{tonnes(quote.weight_tonnes)}</Badge>
        </div>

        {bd && (
          <div className="rounded-md bg-surface-inset p-3 font-mono text-caption text-ink-2">
            <div className="text-ink-3">Calculation</div>
            <div className="mt-1">
              ₹{bd.base_charge_per_km_inr}/km × {quote.distance_assumption_km} km × fuel/toll {bd.fuel_toll_factor}
            </div>
            <div className="mt-1 text-ink-3">{bd.formula}</div>
          </div>
        )}

        {quote.assumptions && quote.assumptions.length > 0 && (
          <div>
            <div className="text-overline font-bold uppercase text-ink-3">Assumptions</div>
            <ul className="mt-1 space-y-1">
              {quote.assumptions.map((a) => (
                <li key={a} className="flex gap-1.5 text-caption text-ink-3">
                  <span className="text-ink-4" aria-hidden>
                    •
                  </span>
                  {a}
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Card>
  );
}

/* -------------------------------------------------------------------------- */
/* CargoCompatibilityCard — three honest states                               */
/* -------------------------------------------------------------------------- */

export interface CompatibilityResult {
  feasible: boolean;
  reason?: string;
  total_weight_tonnes?: number;
  capacity_tonnes?: number;
  utilization?: number;
  route?: string;
  distance_estimate_km?: number | null;
  detour_estimate_km?: number | null;
  cargo_restrictions?: string;
  note?: string;
}

export function CargoCompatibilityCard({ result }: { result: CompatibilityResult }) {
  const assessedRestrictions = result.cargo_restrictions && !/not assessed/i.test(result.cargo_restrictions);

  return (
    <Card className="overflow-hidden">
      <div
        className={`flex items-start gap-3 border-b px-4 py-3 ${
          result.feasible
            ? "border-state-success/25 bg-state-success-soft/60"
            : "border-state-danger/25 bg-state-danger-soft/60"
        }`}
      >
        <span
          className={`mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-white ${
            result.feasible ? "bg-state-success" : "bg-state-danger"
          }`}
        >
          {result.feasible ? <BadgeCheck size={16} aria-hidden /> : <CircleSlash2 size={16} aria-hidden />}
        </span>
        <div className="min-w-0">
          <p className="text-h3 font-semibold text-ink">
            {result.feasible ? "Weight & route combination feasible" : "Combination not feasible"}
          </p>
          {result.reason && <p className="mt-0.5 text-body-sm text-ink-2">{result.reason}</p>}
        </div>
      </div>

      <div className="space-y-3 px-4 py-3">
        {result.feasible && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Stat label="Combined weight" value={tonnes(result.total_weight_tonnes)} />
            <Stat label="Capacity" value={tonnes(result.capacity_tonnes)} />
            <Stat label="Utilization" value={percent(result.utilization)} />
            <Stat label="Est. detour" value={result.detour_estimate_km != null ? `${result.detour_estimate_km} km` : "—"} />
          </div>
        )}

        <div className="rounded-md border border-line bg-surface-inset p-3">
          <div className="flex items-center gap-1.5 text-overline font-bold uppercase text-ink-3">
            <Boxes size={12} aria-hidden /> Cargo restrictions
          </div>
          {assessedRestrictions ? (
            <p className="mt-1 text-caption text-ink-2">{result.cargo_restrictions}</p>
          ) : (
            <>
              <div className="mt-1 flex items-center gap-2">
                <CapabilityBadge state="not_assessed" />
              </div>
              <p className="mt-1.5 text-caption text-ink-3">
                The demo marketplace has no cargo-restriction data, so DISHA cannot confirm that these
                loads may travel together. A feasibility result is <strong>not</strong> a safety clearance.
              </p>
            </>
          )}
        </div>

        {result.note && <p className="text-caption text-ink-4">{result.note}</p>}
      </div>
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div>
      <div className="text-caption text-ink-3">{label}</div>
      <div className="font-display text-h3 font-bold text-ink tnum">{value}</div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* TrackingPanel — honest capability state                                    */
/* -------------------------------------------------------------------------- */

export function TrackingPanel() {
  return (
    <Card className="overflow-hidden">
      <div className="border-b border-line bg-surface-inset px-4 py-3">
        <div className="flex items-center gap-2">
          <Satellite size={16} className="text-ink-4" aria-hidden />
          <h3 className="text-h3 font-semibold text-ink">Shipment visibility</h3>
          <CapabilityBadge state="not_built" />
        </div>
      </div>
      <div className="space-y-4 px-4 py-4">
        <div className="rounded-md border border-dashed border-line-strong bg-surface-warm p-4">
          <p className="text-body-sm font-medium text-ink">
            Live GPS tracking is not connected to DISHA.
          </p>
          <p className="mt-1 text-caption text-ink-3">
            There is no telemetry, no driver app and no routing provider in this build. Rather than
            drawing an invented map position or a guessed ETA, DISHA shows the delivery window it
            actually knows: the pickup date on the booking.
          </p>
        </div>

        <dl className="divide-y divide-line">
          <VisRow label="Corridor distance" state="estimate" text="Demo corridor table — an assumption, not a road route" />
          <VisRow label="Estimated transit time" state="not_assessed" text="No routing engine connected" />
          <VisRow label="Live vehicle position" state="not_built" text="No GPS source" />
          <VisRow label="Pickup OTP verification" state="not_built" text="No OTP service" />
          <VisRow label="Electronic proof of delivery" state="not_built" text="No document storage" />
        </dl>
      </div>
    </Card>
  );
}

function VisRow({
  label,
  state,
  text,
}: {
  label: string;
  state: "live" | "estimate" | "not_assessed" | "not_built";
  text: string;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2 py-2.5">
      <dt className="text-body-sm text-ink-2">{label}</dt>
      <dd className="flex items-center gap-2">
        <span className="text-caption text-ink-3">{text}</span>
        <CapabilityBadge state={state} />
      </dd>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Matching factors legend                                                    */
/* -------------------------------------------------------------------------- */

export function ScoringLegend({ className = "" }: { className?: string }) {
  const weights = [
    { label: "Route", w: 35, tone: "brand" as const },
    { label: "Capacity", w: 25, tone: "intel" as const },
    { label: "Price", w: 20, tone: "success" as const },
    { label: "Date", w: 10, tone: "warning" as const },
    { label: "Reliability", w: 10, tone: "brand" as const },
  ];
  return (
    <div className={`flex flex-wrap items-center gap-x-4 gap-y-2 ${className}`}>
      <span className="inline-flex items-center gap-1.5 text-caption font-medium text-ink-3">
        <Gauge size={13} aria-hidden /> Deterministic weights
      </span>
      {weights.map((w) => (
        <span key={w.label} className="inline-flex items-center gap-1.5 text-caption text-ink-2">
          <span className="font-mono font-semibold tnum">{w.w}%</span>
          {w.label}
        </span>
      ))}
    </div>
  );
}
