/**
 * Screen router — maps a hash route to a screen.
 *
 * Unknown routes render an explicit "screen not found" state with real
 * destinations, never a blank page.
 */
import { Link } from "../lib/router";
import { EmptyState } from "../ui/feedback";
import { Button } from "../ui/primitives";
import { AssistantPage } from "./Assistant";
import { ActivityPage } from "./ActivityPage";
import { ApprovalsPage } from "./ApprovalsPage";
import { MatchingPage } from "./MatchingPage";
import { OperationsPage } from "./OperationsPage";
import { ShipmentsPage } from "./ShipmentsPage";
import { VehiclesPage } from "./VehiclesPage";
import { QuotePage } from "./QuotePage";
import { AccountPage } from "./Account";
import { NotificationsPage } from "./NotificationsPage";
import { VisibilityPage } from "./VisibilityPage";

export function ScreenRouter({
  screen,
  params,
  query,
}: {
  screen: string;
  params: string[];
  query: Record<string, string>;
}) {
  switch (screen) {
    case "":
    case "assistant":
      return <AssistantPage />;
    case "activity":
      return <ActivityPage threadId={params[0] ?? query.thread} />;
    case "approvals":
      return <ApprovalsPage />;
    case "matching":
      return <MatchingPage />;
    case "shipments":
      return <ShipmentsPage />;
    case "vehicles":
      return <VehiclesPage />;
    case "quote":
    case "pricing":
      return <QuotePage />;
    case "operations":
      return <OperationsPage view={params[0]} />;
    case "notifications":
      return <NotificationsPage />;
    case "visibility":
    case "tracking":
      return <VisibilityPage />;
    case "account":
      return <AccountPage view={params[0]} />;
    default:
      return (
        <EmptyState
          title="That screen doesn't exist"
          hint={`No route matches "#/${screen}". DISHA only ships screens that are actually built.`}
          action={
            <Link to="assistant">
              <Button variant="primary">Back to DISHA</Button>
            </Link>
          }
        />
      );
  }
}
