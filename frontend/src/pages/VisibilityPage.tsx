/**
 * Shipment visibility (brief screens 29–32).
 *
 * The brief asks for live tracking, route & ETA, pickup OTP and ePOD. None of
 * those exist in the backend: there is no GPS source, no routing engine, no OTP
 * service and no document storage. Rather than four fabricated screens, this is
 * ONE honest screen that separates what is estimated from what is verified and
 * names every missing integration with the field it would need.
 */
import { useCallback, useEffect, useState } from "react";
import { myRequests, MarketplaceRequest, truckerShipments, Shipment } from "../lib/api";
import { useAuthUser } from "../components/authContext";
import { TrackingPanel, RouteLine } from "../ui/logistics";
import { Badge, Card, CardHeader, CapabilityBadge, PageHeader } from "../ui/primitives";
import { EmptyState, ErrorState, LoadingState } from "../ui/feedback";
import { DishaMascot } from "../ui/mascot";
import { Link } from "../lib/router";
import { corridor, date, tonnes } from "../lib/format";
import { MapPin, Package, Satellite } from "lucide-react";

const NEEDED = [
  {
    feature: "Live vehicle position",
    needs: "GPS telemetry from a driver app or telematics API",
    field: "trip.lat / trip.lng with a timestamp stream",
    state: "not_built" as const,
  },
  {
    feature: "Route & ETA",
    needs: "A routing engine (e.g. OSRM) over real road geometry",
    field: "route.polyline + eta_minutes",
    state: "not_built" as const,
  },
  {
    feature: "Pickup OTP verification",
    needs: "An OTP provider plus a per-booking challenge",
    field: "booking.pickup_otp + verified_at",
    state: "not_built" as const,
  },
  {
    feature: "Electronic proof of delivery",
    needs: "Document storage and signature capture",
    field: "epod.document_url + signer_name + signed_at",
    state: "not_built" as const,
  },
  {
    feature: "Corridor distance",
    needs: "Already present as a documented demo table",
    field: "routing.CORRIDOR_KM (10 corridors)",
    state: "estimate" as const,
  },
];

export function VisibilityPage() {
  const user = useAuthUser();
  const [requests, setRequests] = useState<MarketplaceRequest[] | null>(null);
  const [shipments, setShipments] = useState<Shipment[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      if (user.role === "shipper") {
        setRequests(await myRequests());
      } else {
        setRequests([]);
        setShipments(await truckerShipments());
      }
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load shipments.");
      setRequests([]);
    }
  }, [user.role]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div>
      <PageHeader
        eyebrow="My work"
        title="Shipment visibility"
        subtitle="What DISHA can tell you about a shipment in transit — and what it cannot."
        actions={<CapabilityBadge state="not_built" label="No live tracking" />}
      />

      <div className="grid gap-4 lg:grid-cols-[minmax(0,340px)_minmax(0,1fr)]">
        <div className="space-y-3">
          <Card className="p-4">
            <CardHeader
              title={user.role === "shipper" ? "Your shipments" : "Loads in the marketplace"}
              subtitle="Pick one to see its visibility state"
              icon={<Package size={16} />}
            />
            {error ? (
              <ErrorState title="Could not load" detail={error} onRetry={load} />
            ) : requests === null ? (
              <LoadingState label="Loading shipments…" rows={2} />
            ) : user.role === "shipper" ? (
              requests.length === 0 ? (
                <EmptyState
                  title="No shipments yet"
                  hint="Post a shipment and it will appear here with its visibility state."
                  action={
                    <Link to="shipments" className="text-label font-semibold text-bl-700 hover:underline">
                      Post a shipment →
                    </Link>
                  }
                />
              ) : (
                <ul className="mt-3 divide-y divide-line">
                  {requests.map((r) => (
                    <li key={r.id} className="py-2.5">
                      <RouteLine origin={r.origin_city} destination={r.destination_city} />
                      <div className="mt-0.5 flex items-center gap-2">
                        <span className="font-mono text-caption text-ink-4">{r.id}</span>
                        <span className="text-caption text-ink-3">
                          {tonnes(r.weight_tonnes)} · {date(r.pickup_date)}
                        </span>
                        <Badge tone={r.status === "confirmed" ? "success" : "warning"} className="ml-auto">
                          {r.status}
                        </Badge>
                      </div>
                    </li>
                  ))}
                </ul>
              )
            ) : shipments.length === 0 ? (
              <EmptyState title="No loads available" hint="The marketplace has no pending loads right now." />
            ) : (
              <ul className="mt-3 divide-y divide-line">
                {shipments.map((s) => (
                  <li key={s.id} className="py-2.5">
                    <RouteLine origin={s.origin_city} destination={s.destination_city} />
                    <div className="mt-0.5 flex items-center gap-2">
                      <span className="font-mono text-caption text-ink-4">{s.id}</span>
                      <span className="text-caption text-ink-3">{tonnes(s.weight_tonnes)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Card>

          <Card className="border-bl-200 bg-bl-50 p-4">
            <div className="flex items-start gap-2.5">
              <Satellite size={16} className="mt-0.5 shrink-0 text-bl-700" aria-hidden />
              <p className="text-caption text-ink-2">
                On a real deployment this screen would show a map, a position trail and an ETA. In
                this build there is no data source behind it, so DISHA shows the capability gap
                instead of a decorative fake map.
              </p>
            </div>
          </Card>
        </div>

        <div className="space-y-4">
          <TrackingPanel />

          <Card className="overflow-hidden">
            <div className="border-b border-line px-4 py-3">
              <h2 className="flex items-center gap-2 text-h3 font-semibold text-ink">
                <MapPin size={16} className="text-brand-orange" aria-hidden />
                What would be required
              </h2>
              <p className="mt-0.5 text-caption text-ink-3">
                The exact contract each missing integration needs. Useful for scoping real work.
              </p>
            </div>
            <ul className="divide-y divide-line">
              {NEEDED.map((n) => (
                <li key={n.feature} className="px-4 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-body-sm font-medium text-ink">{n.feature}</span>
                    <CapabilityBadge state={n.state} />
                  </div>
                  <p className="mt-1 text-caption text-ink-3">{n.needs}</p>
                  <p className="mt-0.5 font-mono text-caption text-ink-4">{n.field}</p>
                </li>
              ))}
            </ul>
          </Card>

          <Card className="p-4">
            <div className="flex items-start gap-3">
              <DishaMascot expression="warning" size="md" />
              <div>
                <p className="text-body-sm font-semibold text-ink">Estimated vs verified</p>
                <p className="mt-1 text-caption text-ink-3">
                  DISHA never labels anything "verified" unless a source produced it. Today the only
                  transport data that exists is the shipper's stated pickup date and the synthetic
                  corridor distance table — both are labelled as estimates.
                </p>
              </div>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}

export { corridor };
