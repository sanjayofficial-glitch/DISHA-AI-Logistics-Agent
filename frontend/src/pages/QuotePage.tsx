/**
 * Freight estimate (brief screen 24).
 * Reads POST /market/quote and never presents the number as a market quotation.
 */
import { useState } from "react";
import { quotePrice, QuotePayload } from "../lib/api";
import { FreightQuoteCard } from "../ui/logistics";
import { Button, Card, CapabilityBadge, Field, Input, PageHeader, Select } from "../ui/primitives";
import { EmptyState, ErrorState } from "../ui/feedback";
import { DishaMascot } from "../ui/mascot";
import { Calculator } from "lucide-react";

export function QuotePage() {
  const [form, setForm] = useState({ origin: "Rourkela", destination: "Ranchi", weight: "8", vehicle: "open_body" });
  const [quote, setQuote] = useState<QuotePayload | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function estimate() {
    const w = Number(form.weight);
    if (!form.origin.trim() || !form.destination.trim()) {
      setError("Origin and destination are required.");
      return;
    }
    if (!Number.isFinite(w) || w <= 0) {
      setError("Weight must be a positive number of tonnes.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      setQuote(
        await quotePrice({
          origin: form.origin.trim(),
          destination: form.destination.trim(),
          weight_tonnes: w,
          vehicle_type: form.vehicle,
        }),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not compute an estimate.");
      setQuote(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="My work"
        title="Freight estimate"
        subtitle="A deterministic corridor estimate. Every assumption is shown, because this is not a quote from a carrier."
        actions={<CapabilityBadge state="estimate" label="Estimate, not a quote" />}
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,380px)_minmax(0,1fr)]">
        <Card className="p-4">
          <div className="space-y-3">
            <Field label="Origin" htmlFor="q-origin" required>
              <Input
                id="q-origin"
                value={form.origin}
                onChange={(e) => setForm((f) => ({ ...f, origin: e.target.value }))}
                placeholder="Rourkela"
              />
            </Field>
            <Field label="Destination" htmlFor="q-destination" required>
              <Input
                id="q-destination"
                value={form.destination}
                onChange={(e) => setForm((f) => ({ ...f, destination: e.target.value }))}
                placeholder="Ranchi"
              />
            </Field>
            <Field label="Weight (tonnes)" htmlFor="q-weight" required>
              <Input
                id="q-weight"
                type="number"
                min={0.1}
                step={0.5}
                value={form.weight}
                onChange={(e) => setForm((f) => ({ ...f, weight: e.target.value }))}
              />
            </Field>
            <Field label="Vehicle type" htmlFor="q-vehicle" hint="Currently informational in the estimate formula">
              <Select id="q-vehicle" value={form.vehicle} onChange={(e) => setForm((f) => ({ ...f, vehicle: e.target.value }))}>
                <option value="open_body">Open body</option>
                <option value="covered_body">Covered body</option>
                <option value="trailer">Trailer</option>
              </Select>
            </Field>
            <Button onClick={estimate} loading={busy} icon={!busy ? <Calculator size={15} /> : undefined} block>
              Estimate freight
            </Button>
            {error && <p className="text-caption text-state-danger">{error}</p>}
          </div>
        </Card>

        <div>
          {error && !quote ? (
            <ErrorState title="Estimate failed" detail={error} onRetry={estimate} />
          ) : quote ? (
            <FreightQuoteCard quote={quote} />
          ) : (
            <Card>
              <EmptyState
                mascot={<DishaMascot expression="evaluating" size="lg" />}
                title="Enter a corridor to estimate"
                hint="Known demo corridors: Rourkela ↔ Ranchi, Rourkela ↔ Kolkata, Ranchi ↔ Patna, Kolkata ↔ Siliguri and a few more. Unknown corridors return no estimate rather than a guess."
              />
            </Card>
          )}
        </div>
      </div>
    </div>
  );
}
