/**
 * Shipments (brief screens 18, 19, 20, 25, 27, 28) — role-aware.
 *
 * Shipper:  post a shipment (real validated form → chat intent → approval) and
 *           track your requests.
 * Transporter: browse pending loads and send an offer (approval-gated).
 *
 * The create/offer flows reuse the same LangGraph path as chat, so every write
 * still passes through the human approval gate.
 */
import { useCallback, useEffect, useState } from "react";
import {
  approve,
  chat,
  MarketplaceRequest,
  myRequests,
  reject,
  Shipment,
  truckerShipments,
  Offer,
  myOffers,
} from "../lib/api";
import { useAuthUser } from "../components/authContext";
import { ApprovalCard } from "../ui/assistant";
import { PendingAction } from "../lib/api";
import { ShipmentCard, DecisionCard, RouteLine } from "../ui/logistics";
import {
  Badge,
  Button,
  Card,
  CapabilityBadge,
  Field,
  Input,
  PageHeader,
  Select,
} from "../ui/primitives";
import { EmptyState, ErrorState, LoadingState, Sheet, SuccessState, ConfirmationDialog } from "../ui/feedback";
import { DishaMascot } from "../ui/mascot";
import { useToast } from "../ui/Toast";
import { corridor, inr, statusTone, tonnes } from "../lib/format";
import { Link } from "../lib/router";
import { PackagePlus, Send } from "lucide-react";

interface PendingRef {
  action: PendingAction;
  threadId: string;
}

export function ShipmentsPage() {
  const user = useAuthUser();
  return user.role === "shipper" ? <ShipperView /> : <TransporterView />;
}

/* ========================================================================== */
/* SHIPPER                                                                    */
/* ========================================================================== */

function ShipperView() {
  const [requests, setRequests] = useState<MarketplaceRequest[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<PendingRef | null>(null);
  const [busy, setBusy] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [justCreated, setJustCreated] = useState<string | null>(null);
  const toast = useToast();

  const load = useCallback(async () => {
    try {
      setRequests(await myRequests());
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load your shipments.");
      setRequests([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function resolve(doApprove: boolean) {
    if (!pending) return;
    setBusy(true);
    try {
      const res = doApprove ? await approve(pending.threadId) : await reject(pending.threadId);
      toast.push(res.reply || (doApprove ? "Booking confirmed." : "Rejected. Nothing was written."), doApprove ? "success" : "info");
      if (doApprove) setJustCreated(pending.threadId);
      setPending(null);
      await load();
    } catch (e) {
      toast.push(`Action failed: ${e instanceof Error ? e.message : "unknown"}`, "error");
    } finally {
      setBusy(false);
    }
  }

  const active = (requests ?? []).filter((r) => r.status !== "confirmed");
  const confirmed = (requests ?? []).filter((r) => r.status === "confirmed");

  return (
    <div>
      <PageHeader
        eyebrow="My work"
        title="Shipments"
        subtitle="Every request you have created, and what DISHA is doing with each one."
        actions={
          <Button onClick={() => setShowForm(true)} icon={<PackagePlus size={16} />}>
            Post a shipment
          </Button>
        }
      />

      {justCreated && (
        <div className="mb-4">
          <SuccessState
            title="Request written to the marketplace"
            detail="The action was executed only after your approval."
            next={
              <div className="flex flex-wrap gap-2">
                <Link to="matching">
                  <Button size="sm" variant="secondary">
                    Find vehicles for it
                  </Button>
                </Link>
                <Button size="sm" variant="ghost" onClick={() => setJustCreated(null)}>
                  Dismiss
                </Button>
              </div>
            }
          />
        </div>
      )}

      {pending && (
        <div className="mb-4">
          <p className="mb-1.5 text-caption font-semibold text-ink-3">
            Review before anything is written:
          </p>
          <ApprovalCard
            action={pending.action}
            threadId={pending.threadId}
            busy={busy}
            onApprove={() => resolve(true)}
            onReject={() => resolve(false)}
          />
        </div>
      )}

      {error ? (
        <ErrorState title="Could not load shipments" detail={error} onRetry={load} />
      ) : requests === null ? (
        <Card>
          <LoadingState label="Loading your shipments…" />
        </Card>
      ) : requests.length === 0 ? (
        <Card>
          <EmptyState
            mascot={<DishaMascot expression="welcoming" size="lg" />}
            title="No shipments posted yet"
            hint="Post a shipment and DISHA will rank the vehicles on that corridor for you."
            action={
              <Button onClick={() => setShowForm(true)} icon={<PackagePlus size={15} />}>
                Post your first shipment
              </Button>
            }
          />
        </Card>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          <section>
            <h2 className="mb-2 flex items-center gap-2 text-h3 font-semibold text-ink">
              In progress
              <Badge tone="warning">{active.length}</Badge>
            </h2>
            <div className="space-y-2.5">
              {active.length === 0 && (
                <Card>
                  <EmptyState title="Nothing in progress" hint="All your requests are confirmed." />
                </Card>
              )}
              {active.map((r) => (
                <ShipmentCard key={r.id} request={r} />
              ))}
            </div>
          </section>
          <section>
            <h2 className="mb-2 flex items-center gap-2 text-h3 font-semibold text-ink">
              Confirmed
              <Badge tone="success">{confirmed.length}</Badge>
            </h2>
            <div className="space-y-2.5">
              {confirmed.length === 0 && (
                <Card>
                  <EmptyState title="No confirmed bookings yet" hint="Approve a request to confirm it." />
                </Card>
              )}
              {confirmed.map((r) => (
                <ShipmentCard key={r.id} request={r} />
              ))}
            </div>
          </section>
        </div>
      )}

      <PostShipmentSheet
        open={showForm}
        onClose={() => setShowForm(false)}
        onPending={(p) => {
          setPending(p);
          setShowForm(false);
        }}
      />
    </div>
  );
}

function PostShipmentSheet({
  open,
  onClose,
  onPending,
}: {
  open: boolean;
  onClose: () => void;
  onPending: (p: PendingRef) => void;
}) {
  const [form, setForm] = useState({
    origin: "",
    destination: "",
    goods: "",
    weight: "",
    vehicle: "open_body",
    date: "",
    budget: "",
  });
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [serverError, setServerError] = useState<string | null>(null);

  function validate() {
    const e: Record<string, string> = {};
    if (!form.origin.trim()) e.origin = "Origin city is required.";
    if (!form.destination.trim()) e.destination = "Destination city is required.";
    if (form.origin.trim().toLowerCase() === form.destination.trim().toLowerCase() && form.origin.trim())
      e.destination = "Origin and destination must differ.";
    const w = Number(form.weight);
    if (!form.weight) e.weight = "Weight is required.";
    else if (!Number.isFinite(w) || w <= 0) e.weight = "Weight must be a positive number.";
    else if (w > 1000) e.weight = "Weight looks too high for a road shipment (max 1000t).";
    if (form.budget && (Number(form.budget) <= 0 || Number.isNaN(Number(form.budget))))
      e.budget = "Budget must be a positive amount.";
    setErrors(e);
    return Object.keys(e).length === 0;
  }

  async function submit() {
    if (!validate()) return;
    setBusy(true);
    setServerError(null);
    try {
      const message =
        `Create a request: from ${form.origin.trim()} to ${form.destination.trim()}, ` +
        `${Number(form.weight)} tonnes, ${form.goods.trim() || "general cargo"}, ` +
        `${form.vehicle.replace(/_/g, " ")}, ${form.date || "tomorrow"}` +
        (form.budget ? `, budget ${Number(form.budget)}` : "");
      const { done } = await chat(message);
      if (done.approval_required && done.pending_action) {
        onPending({ action: done.pending_action, threadId: done.thread_id });
      } else {
        setServerError(
          done.status === "needs_input"
            ? done.reply || "DISHA needs more detail before it can prepare this request."
            : done.reply || "DISHA could not prepare a request from those details.",
        );
      }
    } catch (e) {
      setServerError(e instanceof Error ? e.message : "Could not reach DISHA.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <Sheet open={open} onClose={onClose} title="Post a shipment">
      <p className="mb-3 text-body-sm text-ink-3">
        DISHA will prepare the request and show you exactly what it is about to write. Nothing is
        created until you approve.
      </p>
      <div className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Origin city" htmlFor="ps-origin" required error={errors.origin}>
            <Input
              id="ps-origin"
              value={form.origin}
              onChange={(e) => setForm((f) => ({ ...f, origin: e.target.value }))}
              placeholder="Rourkela"
              invalid={!!errors.origin}
            />
          </Field>
          <Field label="Destination city" htmlFor="ps-dest" required error={errors.destination}>
            <Input
              id="ps-dest"
              value={form.destination}
              onChange={(e) => setForm((f) => ({ ...f, destination: e.target.value }))}
              placeholder="Ranchi"
              invalid={!!errors.destination}
            />
          </Field>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Weight (tonnes)" htmlFor="ps-weight" required error={errors.weight}>
            <Input
              id="ps-weight"
              type="number"
              min={0.1}
              step={0.5}
              value={form.weight}
              onChange={(e) => setForm((f) => ({ ...f, weight: e.target.value }))}
              placeholder="8"
              invalid={!!errors.weight}
            />
          </Field>
          <Field label="Vehicle type" htmlFor="ps-vehicle">
            <Select
              id="ps-vehicle"
              value={form.vehicle}
              onChange={(e) => setForm((f) => ({ ...f, vehicle: e.target.value }))}
            >
              <option value="open_body">Open body</option>
              <option value="covered_body">Covered body</option>
              <option value="trailer">Trailer</option>
              <option value="container">Container</option>
            </Select>
          </Field>
        </div>
        <Field label="Goods" htmlFor="ps-goods" hint="What is being moved — helps the transporter decide">
          <Input
            id="ps-goods"
            value={form.goods}
            onChange={(e) => setForm((f) => ({ ...f, goods: e.target.value }))}
            placeholder="Steel coils"
          />
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label="Pickup date" htmlFor="ps-date">
            <Input
              id="ps-date"
              type="date"
              value={form.date}
              onChange={(e) => setForm((f) => ({ ...f, date: e.target.value }))}
            />
          </Field>
          <Field label="Budget (₹)" htmlFor="ps-budget" error={errors.budget} hint="Optional">
            <Input
              id="ps-budget"
              type="number"
              min={0}
              value={form.budget}
              onChange={(e) => setForm((f) => ({ ...f, budget: e.target.value }))}
              placeholder="40000"
              invalid={!!errors.budget}
            />
          </Field>
        </div>
        {serverError && (
          <p role="alert" className="rounded-sm bg-state-danger-soft px-2.5 py-2 text-caption text-state-danger">
            {serverError}
          </p>
        )}
        <div className="flex justify-end gap-2 pt-1">
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={submit} loading={busy} icon={!busy ? <Send size={15} /> : undefined}>
            Prepare request
          </Button>
        </div>
      </div>
    </Sheet>
  );
}

/* ========================================================================== */
/* TRANSPORTER                                                                */
/* ========================================================================== */

function TransporterView() {
  const [shipments, setShipments] = useState<Shipment[] | null>(null);
  const [offers, setOffers] = useState<Offer[]>([]);
  const [pending, setPending] = useState<PendingRef | null>(null);
  const [prices, setPrices] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmOffer, setConfirmOffer] = useState<Shipment | null>(null);
  const toast = useToast();

  const load = useCallback(async () => {
    try {
      const [s, o] = await Promise.all([truckerShipments(), myOffers()]);
      setShipments(s);
      setOffers(o);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load available loads.");
      setShipments([]);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function sendOffer(s: Shipment, price: string) {
    const amount = Number(price);
    if (!price || !Number.isFinite(amount) || amount <= 0) {
      toast.push("Enter a positive offer amount first.", "error");
      return;
    }
    setBusy(true);
    try {
      const { done } = await chat(`Send an offer for request ${s.id} at ${amount}`);
      if (done.approval_required && done.pending_action) {
        setPending({ action: done.pending_action, threadId: done.thread_id });
      } else {
        toast.push(done.reply || done.status || "DISHA could not prepare that offer.", "error");
      }
    } catch (e) {
      toast.push(e instanceof Error ? e.message : "Offer failed.", "error");
    } finally {
      setBusy(false);
      setConfirmOffer(null);
    }
  }

  async function resolve(doApprove: boolean) {
    if (!pending) return;
    setBusy(true);
    try {
      const res = doApprove ? await approve(pending.threadId) : await reject(pending.threadId);
      toast.push(res.reply || (doApprove ? "Offer sent." : "Rejected. Nothing was written."), doApprove ? "success" : "info");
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
        title="Available loads"
        subtitle="Open shipments on the marketplace, ranked by how well they fit a neutral vehicle profile."
        actions={<CapabilityBadge state="live" label="Pending loads" />}
      />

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

      {offers.length > 0 && (
        <Card className="mb-4 p-4">
          <h2 className="mb-2 text-h3 font-semibold text-ink">Your offers</h2>
          <ul className="divide-y divide-line">
            {offers.map((o) => (
              <li key={o.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <div className="min-w-0">
                  <RouteLine origin={o.origin_city} destination={o.destination_city} />
                  <span className="font-mono text-caption text-ink-4">
                    {o.id} · request {o.request_id}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-body-sm font-semibold text-ink tnum">{inr(o.price_inr)}</span>
                  <Badge tone={statusTone(o.status)}>{o.status}</Badge>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {error ? (
        <ErrorState title="Could not load loads" detail={error} onRetry={load} />
      ) : shipments === null ? (
        <Card>
          <LoadingState label="Loading available loads…" />
        </Card>
      ) : shipments.length === 0 ? (
        <Card>
          <EmptyState
            mascot={<DishaMascot expression="searching" size="lg" />}
            title="No open loads right now"
            hint="When a shipper posts a shipment on a corridor, it appears here. Publish your availability so DISHA can match you."
            action={
              <Link to="vehicles">
                <Button variant="secondary" size="sm">
                  Publish vehicle availability
                </Button>
              </Link>
            }
          />
        </Card>
      ) : (
        <div className="grid gap-3 lg:grid-cols-2">
          {shipments.map((s) => (
            <DecisionCard
              key={s.id}
              candidate={{
                id: s.id,
                source_table: "shipments",
                origin_city: s.origin_city,
                destination_city: s.destination_city,
                total_score: s.score,
                factors: s.factors,
                explanation: s.explanation,
                extra: {
                  goods: s.goods,
                  weight_tonnes: s.weight_tonnes,
                  budget_inr: s.budget_inr,
                  pickup_date: s.pickup_date,
                },
                is_demo: s.is_demo,
                source: "synthetic_seed_data",
              }}
              actions={
                <Button
                  size="sm"
                  onClick={() => setConfirmOffer(s)}
                  disabled={busy}
                  icon={<Send size={13} />}
                >
                  Offer
                </Button>
              }
            />
          ))}
        </div>
      )}

      <ConfirmationDialog
        open={confirmOffer !== null}
        title="Send an offer"
        body={
          confirmOffer && (
            <div className="space-y-3">
              <p>
                You are about to send an offer on{" "}
                <strong className="text-ink">{corridor(confirmOffer.origin_city, confirmOffer.destination_city)}</strong>{" "}
                ({tonnes(confirmOffer.weight_tonnes)}, {confirmOffer.goods}). DISHA will prepare it, then
                ask you to approve before it is written.
              </p>
              <Field label="Your offer (₹)" htmlFor="offer-amount" required>
                <Input
                  id="offer-amount"
                  type="number"
                  min={1}
                  placeholder="35000"
                  value={prices[confirmOffer.id] ?? ""}
                  onChange={(e) => setPrices((p) => ({ ...p, [confirmOffer.id]: e.target.value }))}
                />
              </Field>
              {confirmOffer.budget_inr != null && (
                <p className="text-caption text-ink-3">
                  Shipper's stated budget: <strong className="text-ink">{inr(confirmOffer.budget_inr)}</strong>
                </p>
              )}
            </div>
          )
        }
        confirmLabel="Prepare offer"
        busy={busy}
        onConfirm={() => confirmOffer && sendOffer(confirmOffer, prices[confirmOffer.id] ?? "")}
        onCancel={() => setConfirmOffer(null)}
      />
    </div>
  );
}
