/**
 * Matching results + partial-truckload feasibility (brief screens 14, 15, 21, 22, 23).
 *
 * Everything shown comes from POST /market/search/trips and POST /market/ptl.
 * The compatibility card explicitly reports that cargo restrictions are NOT
 * assessed, because the demo schema has no such data.
 */
import { useEffect, useState } from "react";
import {
  apiJson,
  Candidate,
  ptlCheck,
  PtlResult,
  marketTrips,
  TripRow,
  truckerShipments,
  Shipment,
} from "../lib/api";
import { DecisionCard, CargoCompatibilityCard, ScoringLegend } from "../ui/logistics";
import { Button, Card, CapabilityBadge, Chip, Field, Input, PageHeader, Select } from "../ui/primitives";
import { EmptyState, ErrorState, LoadingState } from "../ui/feedback";
import { DishaMascot } from "../ui/mascot";
import { tonnes, vehicleType } from "../lib/format";
import { Combine, Search, SlidersHorizontal } from "lucide-react";

interface SearchForm {
  origin: string;
  destination: string;
  weight: string;
  date: string;
  budget: string;
  vehicleType: string;
}

const DEFAULT_FORM: SearchForm = {
  origin: "Rourkela",
  destination: "Ranchi",
  weight: "8",
  date: "",
  budget: "",
  vehicleType: "",
};

export function MatchingPage() {
  const [form, setForm] = useState<SearchForm>(DEFAULT_FORM);
  const [candidates, setCandidates] = useState<Candidate[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [sort, setSort] = useState<"score" | "price" | "capacity">("score");
  const [showFilters, setShowFilters] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  async function search() {
    if (!form.origin.trim() || !form.destination.trim()) {
      setFormError("Enter both an origin and a destination city.");
      return;
    }
    if (form.weight && (Number.isNaN(Number(form.weight)) || Number(form.weight) <= 0)) {
      setFormError("Weight must be a positive number of tonnes.");
      return;
    }
    setFormError(null);
    setBusy(true);
    setError(null);
    try {
      const body: Record<string, unknown> = {
        origin: form.origin.trim(),
        destination: form.destination.trim(),
        weight_tonnes: form.weight ? Number(form.weight) : undefined,
      };
      if (form.date) body.pickup_date = form.date;
      if (form.budget) body.budget_inr = Number(form.budget);
      const data = await apiJson<{ candidates: Candidate[] }>("/market/search/trips", {
        method: "POST",
        body: JSON.stringify(body),
      });
      setCandidates(data.candidates);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Search failed.");
      setCandidates([]);
    } finally {
      setBusy(false);
    }
  }

  const sorted = (() => {
    if (!candidates) return null;
    const copy = [...candidates];
    if (sort === "price") {
      copy.sort(
        (a, b) =>
          Number((a.extra as any)?.price_per_tonne ?? Infinity) -
          Number((b.extra as any)?.price_per_tonne ?? Infinity),
      );
    } else if (sort === "capacity") {
      copy.sort(
        (a, b) =>
          Number((b.extra as any)?.capacity_tonnes ?? 0) - Number((a.extra as any)?.capacity_tonnes ?? 0),
      );
    }
    return copy;
  })();

  return (
    <div>
      <PageHeader
        eyebrow="My work"
        title="Matching"
        subtitle="Deterministic ranking of real marketplace rows. The score is arithmetic, not a model opinion."
        actions={<CapabilityBadge state="live" label="Deterministic engine" />}
      />

      <Card className="p-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="grid flex-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <Field label="Origin" htmlFor="m-origin" required>
              <Input
                id="m-origin"
                value={form.origin}
                onChange={(e) => setForm((f) => ({ ...f, origin: e.target.value }))}
                placeholder="e.g. Rourkela"
                invalid={!!formError && !form.origin.trim()}
              />
            </Field>
            <Field label="Destination" htmlFor="m-destination" required>
              <Input
                id="m-destination"
                value={form.destination}
                onChange={(e) => setForm((f) => ({ ...f, destination: e.target.value }))}
                placeholder="e.g. Ranchi"
                invalid={!!formError && !form.destination.trim()}
              />
            </Field>
            <Field label="Load weight (t)" htmlFor="m-weight">
              <Input
                id="m-weight"
                type="number"
                min={0.1}
                step={0.5}
                value={form.weight}
                onChange={(e) => setForm((f) => ({ ...f, weight: e.target.value }))}
                placeholder="8"
              />
            </Field>
            <Field label="Pickup date" htmlFor="m-date" hint="Optional — improves the date score">
              <Input
                id="m-date"
                type="date"
                value={form.date}
                onChange={(e) => setForm((f) => ({ ...f, date: e.target.value }))}
              />
            </Field>
          </div>
        </div>

        <div className="mt-3 flex flex-wrap items-center gap-2">
          <Button onClick={search} loading={busy} icon={!busy ? <Search size={15} /> : undefined} disabledReason="Origin and destination are required" size="md">
            Find matching vehicles
          </Button>
          <Button
            variant="secondary"
            onClick={() => setShowFilters((s) => !s)}
            icon={<SlidersHorizontal size={15} />}
            aria-expanded={showFilters}
          >
            Budget & filters
          </Button>
          {formError && <span className="text-caption text-state-danger">{formError}</span>}
        </div>

        {showFilters && (
          <div className="mt-3 grid gap-3 border-t border-line pt-3 sm:grid-cols-2">
            <Field label="Budget (₹)" htmlFor="m-budget" hint="Used only for the price factor — never as a price">
              <Input
                id="m-budget"
                type="number"
                min={0}
                value={form.budget}
                onChange={(e) => setForm((f) => ({ ...f, budget: e.target.value }))}
                placeholder="40000"
              />
            </Field>
            <Field label="Vehicle type preference" htmlFor="m-vehicle" hint="Informational — the ranking does not filter on it yet">
              <Select
                id="m-vehicle"
                value={form.vehicleType}
                onChange={(e) => setForm((f) => ({ ...f, vehicleType: e.target.value }))}
              >
                <option value="">Any vehicle</option>
                <option value="open_body">Open body</option>
                <option value="covered_body">Covered body</option>
                <option value="trailer">Trailer</option>
              </Select>
            </Field>
          </div>
        )}
      </Card>

      <div className="mt-4">
        <ScoringLegend className="mb-3" />

        {error ? (
          <ErrorState title="Search failed" detail={error} onRetry={search} />
        ) : busy ? (
          <Card>
            <LoadingState label="Scoring marketplace rows…" />
          </Card>
        ) : sorted === null ? (
          <Card>
            <EmptyState
              mascot={<DishaMascot expression="searching" size="lg" />}
              title="Search a corridor to begin"
              hint="The demo marketplace has seeded trips on Rourkela → Ranchi, Ranchi → Kolkata, Kolkata → Siliguri and more."
              action={
                <Button variant="secondary" size="sm" onClick={search}>
                  Try Rourkela → Ranchi
                </Button>
              }
            />
          </Card>
        ) : sorted.length === 0 ? (
          <Card>
            <EmptyState
              mascot={<DishaMascot expression="searching" size="lg" />}
              title="No vehicles on this corridor"
              hint="DISHA found no active trips for that origin and destination. It will not invent one."
              action={
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setForm(DEFAULT_FORM);
                    setCandidates(null);
                  }}
                >
                  Reset search
                </Button>
              }
            />
          </Card>
        ) : (
          <>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="text-body-sm text-ink-3">
                <strong className="font-semibold text-ink">{sorted.length}</strong> ranked candidate
                {sorted.length === 1 ? "" : "s"}
              </span>
              <div className="flex gap-1.5">
                {(["score", "price", "capacity"] as const).map((s) => (
                  <Chip key={s} active={sort === s} onClick={() => setSort(s)}>
                    {s === "score" ? "Best match" : s === "price" ? "Cheapest" : "Most capacity"}
                  </Chip>
                ))}
              </div>
            </div>
            <div className="grid gap-3 lg:grid-cols-2">
              {sorted.map((c, i) => (
                <DecisionCard
                  key={c.id}
                  candidate={c}
                  rank={i + 1}
                  expanded={expanded === c.id}
                  onToggleExpand={() => setExpanded(expanded === c.id ? null : c.id)}
                />
              ))}
            </div>
          </>
        )}
      </div>

      <div className="mt-6">
        <PtlPanel candidates={candidates ?? []} />
      </div>
    </div>
  );
}

/* -------------------------------------------------------------------------- */

function PtlPanel({ candidates }: { candidates: Candidate[] }) {
  const [trips, setTrips] = useState<TripRow[]>([]);
  const [loads, setLoads] = useState<Shipment[]>([]);
  const [tripId, setTripId] = useState("");
  const [loadA, setLoadA] = useState("");
  const [loadB, setLoadB] = useState("");
  const [result, setResult] = useState<PtlResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      try {
        const [t, s] = await Promise.all([marketTrips(), truckerShipments()]);
        setTrips(t);
        setLoads(s);
      } catch {
        /* the selects simply stay empty — the panel explains what is needed */
      }
    })();
  }, []);

  async function run() {
    if (!tripId || !loadA || !loadB) {
      setError("Choose one vehicle and two loads.");
      return;
    }
    if (loadA === loadB) {
      setError("Choose two different loads.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setResult(await ptlCheck({ trip_id: tripId, load_ids: [loadA, loadB] }));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Feasibility check failed.");
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 text-h3 font-semibold text-ink">
            <Combine size={16} className="text-or-500" aria-hidden />
            Partial truckload feasibility
          </h2>
          <p className="mt-0.5 text-body-sm text-ink-3">
            Can two loads travel on the same vehicle? DISHA checks combined weight, corridor overlap
            and the 95% utilization margin — and states what it cannot check.
          </p>
        </div>
        <CapabilityBadge state="estimate" label="Demo corridor" />
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-3">
        <Field label="Vehicle" htmlFor="ptl-trip">
          <Select id="ptl-trip" value={tripId} onChange={(e) => setTripId(e.target.value)}>
            <option value="">Select a trip…</option>
            {trips.map((t) => (
              <option key={t.id} value={t.id}>
                {t.id} · {vehicleType(t.vehicle_type)} · {tonnes(t.capacity_tonnes)} · {t.origin_city}→{t.destination_city}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Load A" htmlFor="ptl-a">
          <Select id="ptl-a" value={loadA} onChange={(e) => setLoadA(e.target.value)}>
            <option value="">Select a load…</option>
            {loads.map((s) => (
              <option key={s.id} value={s.id}>
                {s.id} · {tonnes(s.weight_tonnes)} · {s.origin_city}→{s.destination_city}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Load B" htmlFor="ptl-b">
          <Select id="ptl-b" value={loadB} onChange={(e) => setLoadB(e.target.value)}>
            <option value="">Select a load…</option>
            {loads.map((s) => (
              <option key={s.id} value={s.id}>
                {s.id} · {tonnes(s.weight_tonnes)} · {s.origin_city}→{s.destination_city}
              </option>
            ))}
          </Select>
        </Field>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button onClick={run} loading={busy} variant="secondary" icon={<Combine size={15} />}>
          Evaluate combination
        </Button>
        {error && <span className="text-caption text-state-danger">{error}</span>}
        {candidates.length === 0 && (
          <span className="text-caption text-ink-4">
            Tip: run a vehicle search above first — the candidate trips are preloaded here anyway.
          </span>
        )}
      </div>

      {result && (
        <div className="mt-4">
          <CargoCompatibilityCard result={result} />
        </div>
      )}
    </Card>
  );
}
