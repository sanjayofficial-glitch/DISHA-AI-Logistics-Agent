/**
 * Vehicle availability (brief screen 26).
 *
 * Named "Vehicle availability" on purpose: the backend has trips (availability
 * rows), not a fleet entity. Calling it "Fleet management" would overstate it.
 */
import { useCallback, useEffect, useState } from "react";
import { approve, chat, marketTrips, PendingAction, reject, TripRow } from "../lib/api";
import { useAuthUser } from "../components/authContext";
import { ApprovalCard } from "../ui/assistant";
import { VehicleCard } from "../ui/logistics";
import {
  Button,
  Card,
  CapabilityBadge,
  Field,
  Input,
  PageHeader,
  Select,
} from "../ui/primitives";
import { EmptyState, ErrorState, LoadingState, SuccessState } from "../ui/feedback";
import { DishaMascot } from "../ui/mascot";
import { useToast } from "../ui/Toast";
import { Link } from "../lib/router";
import { Plus, Truck } from "lucide-react";

const VEHICLES = [
  { value: "open_body", label: "Open body" },
  { value: "covered_body", label: "Covered body" },
  { value: "trailer", label: "Trailer" },
  { value: "container", label: "Container" },
];

export function VehiclesPage() {
  const user = useAuthUser();
  const [trips, setTrips] = useState<TripRow[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [pending, setPending] = useState<{ action: PendingAction; threadId: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [published, setPublished] = useState(false);
  const toast = useToast();

  const load = useCallback(async () => {
    try {
      setTrips(await marketTrips());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load vehicles.");
      setTrips([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const mine = (trips ?? []).filter((t) => t.transporter_user_id === user.user_id);
  const others = (trips ?? []).filter((t) => t.transporter_user_id !== user.user_id);

  async function resolve(doApprove: boolean) {
    if (!pending) return;
    setBusy(true);
    try {
      const res = doApprove ? await approve(pending.threadId) : await reject(pending.threadId);
      toast.push(res.reply || (doApprove ? "Availability published." : "Rejected. Nothing was written."), doApprove ? "success" : "info");
      if (doApprove) setPublished(true);
      setPending(null);
      await load();
    } catch (e) {
      toast.push(`Action failed: ${e instanceof Error ? e.message : "unknown"}`, "error");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <PageHeader
        eyebrow="My work"
        title="Vehicle availability"
        subtitle="Publish the truck time you have available, so DISHA can match it to shipments on the corridor."
        actions={
          user.role === "transporter" ? (
            <Button onClick={() => setShowForm(true)} icon={<Plus size={16} />}>
              Publish availability
            </Button>
          ) : (
            <CapabilityBadge state="read_only" label="Transporter feature" />
          )
        }
      />

      <div className="mb-4 rounded-lg border border-bl-200 bg-bl-50 px-3 py-2.5">
        <p className="text-caption text-ink-2">
          <strong className="font-semibold">What this is:</strong> active availability rows on the
          marketplace. There is no fleet, driver or document entity in this build — so this screen
          does not pretend to manage a fleet.
        </p>
      </div>

      {published && (
        <div className="mb-4">
          <SuccessState
            title="Availability published"
            detail="Your trip row is now visible to matching. Approving was required — nothing is auto-published."
            next={
              <div className="flex gap-2">
                <Link to="matching">
                  <Button size="sm" variant="secondary">
                    See how it ranks
                  </Button>
                </Link>
                <Button size="sm" variant="ghost" onClick={() => setPublished(false)}>
                  Dismiss
                </Button>
              </div>
            }
          />
        </div>
      )}

      {pending && (
        <div className="mb-4">
          <ApprovalCard
            action={pending.action}
            threadId={pending.threadId}
            busy={busy}
            onApprove={() => resolve(true)}
            onReject={() => resolve(false)}
          />
        </div>
      )}

      {showForm && user.role === "transporter" && (
        <PublishForm
          onClose={() => setShowForm(false)}
          onPending={(p) => {
            setPending(p);
            setShowForm(false);
          }}
        />
      )}

      {error ? (
        <ErrorState title="Could not load vehicles" detail={error} onRetry={load} />
      ) : trips === null ? (
        <Card>
          <LoadingState label="Loading vehicle availability…" />
        </Card>
      ) : trips.length === 0 ? (
        <Card>
          <EmptyState
            mascot={<DishaMascot expression="welcoming" size="lg" />}
            title="No vehicles available yet"
            hint="Transporter availability rows show up here as soon as they are published."
          />
        </Card>
      ) : (
        <div className="space-y-6">
          {user.role === "transporter" && mine.length > 0 && (
            <section>
              <h2 className="mb-2 flex items-center gap-2 text-h3 font-semibold text-ink">
                <Truck size={16} className="text-or-600" aria-hidden /> Your vehicles
              </h2>
              <div className="grid gap-3 lg:grid-cols-2">
                {mine.map((t) => (
                  <VehicleCard key={t.id} trip={t} />
                ))}
              </div>
            </section>
          )}
          <section>
            <h2 className="mb-2 text-h3 font-semibold text-ink">
              {user.role === "transporter" ? "Other transporters" : "Available vehicles"}{" "}
              <span className="text-body-sm font-normal text-ink-3">({others.length})</span>
            </h2>
            <div className="grid gap-3 lg:grid-cols-2">
              {others.map((t) => (
                <VehicleCard key={t.id} trip={t} />
              ))}
              {others.length === 0 && (
                <Card className="lg:col-span-2">
                  <EmptyState title="No other vehicles active" hint="The demo seed may have been exhausted." />
                </Card>
              )}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}

function PublishForm({
  onClose,
  onPending,
}: {
  onClose: () => void;
  onPending: (p: { action: PendingAction; threadId: string }) => void;
}) {
  const [form, setForm] = useState({
    origin: "",
    destination: "",
    capacity: "",
    vehicle: "open_body",
    date: "",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  function validate() {
    const e: Record<string, string> = {};
    if (!form.origin.trim()) e.origin = "Origin is required.";
    if (!form.destination.trim()) e.destination = "Destination is required.";
    if (form.origin.trim().toLowerCase() === form.destination.trim().toLowerCase() && form.origin.trim())
      e.destination = "Origin and destination must differ.";
    const c = Number(form.capacity);
    if (!form.capacity) e.capacity = "Capacity is required.";
    else if (!Number.isFinite(c) || c <= 0) e.capacity = "Capacity must be a positive number.";
    setErrors(e);
    return Object.keys(e).length === 0;
  }

  async function submit() {
    if (!validate()) return;
    setBusy(true);
    setServerError(null);
    try {
      const message =
        `I have a ${Number(form.capacity)} tonne ${form.vehicle.replace(/_/g, " ")} available ` +
        `from ${form.origin.trim()} to ${form.destination.trim()}` +
        (form.date ? ` departing ${form.date}` : " tomorrow");
      const { done } = await chat(message);
      if (done.approval_required && done.pending_action) {
        onPending({ action: done.pending_action, threadId: done.thread_id });
      } else {
        setServerError(done.reply || "DISHA could not prepare an availability record from that.");
      }
    } catch (e) {
      setServerError(e instanceof Error ? e.message : "Could not reach DISHA.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="mb-4 p-4">
      <h2 className="mb-3 text-h3 font-semibold text-ink">Publish vehicle availability</h2>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <Field label="Origin" htmlFor="v-origin" required error={errors.origin}>
          <Input
            id="v-origin"
            value={form.origin}
            onChange={(e) => setForm((f) => ({ ...f, origin: e.target.value }))}
            placeholder="Rourkela"
            invalid={!!errors.origin}
          />
        </Field>
        <Field label="Destination" htmlFor="v-dest" required error={errors.destination}>
          <Input
            id="v-dest"
            value={form.destination}
            onChange={(e) => setForm((f) => ({ ...f, destination: e.target.value }))}
            placeholder="Ranchi"
            invalid={!!errors.destination}
          />
        </Field>
        <Field label="Capacity (tonnes)" htmlFor="v-cap" required error={errors.capacity}>
          <Input
            id="v-cap"
            type="number"
            min={0.1}
            step={0.5}
            value={form.capacity}
            onChange={(e) => setForm((f) => ({ ...f, capacity: e.target.value }))}
            placeholder="12"
            invalid={!!errors.capacity}
          />
        </Field>
        <Field label="Vehicle type" htmlFor="v-type">
          <Select id="v-type" value={form.vehicle} onChange={(e) => setForm((f) => ({ ...f, vehicle: e.target.value }))}>
            {VEHICLES.map((v) => (
              <option key={v.value} value={v.value}>
                {v.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="Departure date" htmlFor="v-date">
          <Input
            id="v-date"
            type="date"
            value={form.date}
            onChange={(e) => setForm((f) => ({ ...f, date: e.target.value }))}
          />
        </Field>
      </div>
      {serverError && (
        <p role="alert" className="mt-3 rounded-sm bg-state-danger-soft px-2.5 py-2 text-caption text-state-danger">
          {serverError}
        </p>
      )}
      <div className="mt-3 flex gap-2">
        <Button onClick={submit} loading={busy}>
          Prepare availability
        </Button>
        <Button variant="secondary" onClick={onClose} disabled={busy}>
          Cancel
        </Button>
      </div>
    </Card>
  );
}
