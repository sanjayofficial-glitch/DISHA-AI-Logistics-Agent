/**
 * AppShell — responsive navigation for DISHA.
 *
 * Purpose-built per breakpoint (not a stretched mobile design):
 *   mobile  < 768   top bar + 5-item bottom nav + sheet
 *   tablet  768–1023  icon rail (+labels) + wider content, 2-pane where useful
 *   desktop ≥ 1024   grouped sidebar 240/264px + top bar + optional inspector
 *
 * Navigation is role-aware and shows live counts (pending approvals) so the
 * human-in-the-loop gate is always visible.
 */
import { ReactNode, useEffect, useMemo, useState } from "react";
import {
  Activity,
  BadgeCheck,
  Bell,
  Bot,
  ChevronRight,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  MoreHorizontal,
  Package,
  Settings as SettingsIcon,
  ShieldCheck,
  Truck,
  User,
  X,
} from "lucide-react";
import { Avatar, Badge, DemoBadge } from "../primitives";
import { DishaLogo } from "../mascot";
import { Link, useRoute } from "../../lib/router";
import { approvals, DemoUser } from "../../lib/api";

export interface NavItem {
  to: string;
  label: string;
  icon: ReactNode;
  /** Roles allowed to see this item; undefined = everyone. */
  roles?: Array<"shipper" | "transporter">;
  badge?: number;
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

export function buildNav(role: DemoUser["role"], pendingApprovals: number): NavGroup[] {
  const has = (allowed?: Array<"shipper" | "transporter">) => !allowed || allowed.includes(role);
  const groups: NavGroup[] = [
    {
      title: "Ask DISHA",
      items: [
        { to: "assistant", label: "Assistant", icon: <Bot size={18} /> },
        { to: "activity", label: "Activity", icon: <Activity size={18} /> },
      ].filter(() => has(undefined)),
    },
    {
      title: "My work",
      items: [
        {
          to: "shipments",
          label: role === "shipper" ? "Shipments" : "Available loads",
          icon: <Package size={18} />,
        },
        { to: "vehicles", label: "Vehicles", icon: <Truck size={18} />, roles: ["transporter"] },
        { to: "matching", label: "Matching", icon: <BadgeCheck size={18} /> },
        { to: "visibility", label: "Visibility", icon: <MapPin size={18} /> },
        { to: "approvals", label: "Approvals", icon: <ShieldCheck size={18} />, badge: pendingApprovals },
      ],
    },
    {
      title: "Operations",
      items: [
        { to: "operations", label: "Command Center", icon: <LayoutDashboard size={18} /> },
        { to: "operations/agents", label: "Agents", icon: <Bot size={18} /> },
        { to: "operations/health", label: "System health", icon: <Activity size={18} /> },
        { to: "notifications", label: "Notifications", icon: <Bell size={18} /> },
      ],
    },
    {
      title: "Account",
      items: [
        { to: "account", label: "Profile & settings", icon: <User size={18} /> },
        { to: "account/help", label: "Help & capabilities", icon: <SettingsIcon size={18} /> },
      ],
    },
  ];
  return groups.filter((g) => g.items.length > 0);
}

/** The five items that live in the mobile bottom bar. */
const MOBILE_ITEMS: NavItem[] = [
  { to: "assistant", label: "Ask", icon: <Bot size={20} /> },
  { to: "shipments", label: "Work", icon: <Package size={20} /> },
  { to: "matching", label: "Match", icon: <BadgeCheck size={20} /> },
  { to: "approvals", label: "Approve", icon: <ShieldCheck size={20} /> },
  { to: "operations", label: "Ops", icon: <LayoutDashboard size={20} /> },
];

function isActive(current: string, to: string) {
  if (to === "assistant") return current === "" || current === "assistant";
  if (to.includes("/")) return `/${current}` === `/${to}`;
  // Parent routes like "shipments" stay active on their children.
  return current === to;
}

/* -------------------------------------------------------------------------- */

export function AppShell({
  user,
  onLogout,
  children,
}: {
  user: DemoUser;
  onLogout: () => void;
  children: ReactNode;
}) {
  const { screen, params } = useRoute();
  const [drawer, setDrawer] = useState(false);
  const [pending, setPending] = useState(0);

  const current = params[0] ? `${screen}/${params[0]}` : screen;

  useEffect(() => {
    let alive = true;
    const load = async () => {
      try {
        const rows = await approvals();
        if (alive) setPending(rows.length);
      } catch {
        if (alive) setPending(0);
      }
    };
    load();
    const t = setInterval(load, 15000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  const groups = useMemo(() => buildNav(user.role, pending), [user.role, pending]);

  // Close the drawer whenever the route changes.
  useEffect(() => {
    setDrawer(false);
  }, [screen, params]);

  return (
    <div className="min-h-dvh bg-brand-warm">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[100] focus:rounded-md focus:bg-ink focus:px-4 focus:py-2 focus:text-white"
      >
        Skip to content
      </a>

      {/* ---------------- Desktop sidebar ---------------- */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 flex-col border-r border-line bg-surface lg:flex xl:w-64">
        <div className="flex h-16 items-center px-4">
          <Link to="assistant" aria-label="DISHA home">
            <DishaLogo size={34} />
          </Link>
        </div>
        <SidebarNav groups={groups} current={current} />
        <SidebarFooter user={user} onLogout={onLogout} />
      </aside>

      {/* ---------------- Tablet rail ---------------- */}
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-[76px] flex-col items-center border-r border-line bg-surface md:flex lg:hidden">
        <div className="flex h-16 items-center">
          <Link to="assistant" aria-label="DISHA home">
            <DishaLogo size={32} showWordmark={false} />
          </Link>
        </div>
        <nav className="flex flex-1 flex-col items-center gap-1 overflow-y-auto px-2 py-2" aria-label="Main">
          {groups.flatMap((g) => g.items).map((item) => {
            const active = isActive(screen, item.to);
            return (
              <Link
                key={item.to}
                to={item.to}
                aria-current={active ? "page" : undefined}
                className={`relative flex w-full flex-col items-center gap-0.5 rounded-md px-1 py-2 text-[0.625rem] font-medium transition-colors ${
                  active ? "bg-or-50 text-or-700" : "text-ink-3 hover:bg-nv-50 hover:text-ink"
                }`}
                title={item.label}
              >
                {item.icon}
                <span className="max-w-full truncate">{item.label}</span>
                {!!item.badge && (
                  <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-or-500 px-1 text-[0.5625rem] font-bold text-white">
                    {item.badge}
                  </span>
                )}
              </Link>
            );
          })}
        </nav>
        <div className="pb-3">
          <button
            onClick={onLogout}
            aria-label="Log out"
            className="flex h-10 w-10 items-center justify-center rounded-md text-ink-3 hover:bg-nv-50 hover:text-ink"
          >
            <LogOut size={17} />
          </button>
        </div>
      </aside>

      {/* ---------------- Mobile drawer ---------------- */}
      {drawer && (
        <div className="fixed inset-0 z-50 md:hidden">
          <div className="absolute inset-0 animate-fade-in bg-nv-950/50" onClick={() => setDrawer(false)} aria-hidden />
          <div className="absolute inset-y-0 left-0 flex w-[82%] max-w-xs animate-slide-in-right flex-col bg-surface shadow-e3">
            <div className="flex h-16 items-center justify-between px-4">
              <DishaLogo size={32} />
              <button
                onClick={() => setDrawer(false)}
                aria-label="Close menu"
                className="flex h-9 w-9 items-center justify-center rounded-md text-ink-3 hover:bg-nv-50"
              >
                <X size={18} />
              </button>
            </div>
            <div className="flex-1 overflow-y-auto px-3 pb-4">
              <SidebarNav groups={groups} current={current} />
            </div>
            <SidebarFooter user={user} onLogout={onLogout} />
          </div>
        </div>
      )}

      {/* ---------------- Main column ---------------- */}
      <div className="md:pl-[76px] lg:pl-60 xl:pl-64">
        <header className="sticky top-0 z-30 flex h-14 items-center gap-2 border-b border-line bg-brand-warm/90 px-4 backdrop-blur md:h-16 md:px-6">
          <button
            onClick={() => setDrawer(true)}
            aria-label="Open menu"
            className="-ml-1 flex h-10 w-10 items-center justify-center rounded-md text-ink-2 hover:bg-nv-50 md:hidden"
          >
            <Menu size={20} />
          </button>
          <Link to="assistant" className="md:hidden" aria-label="DISHA home">
            <DishaLogo size={28} subtitle={null} />
          </Link>

          <div className="hidden items-center gap-2 text-caption text-ink-3 md:flex">
            <span className="font-medium text-ink-2">{user.display_name}</span>
            <span aria-hidden>·</span>
            <Badge tone="neutral">{user.role}</Badge>
          </div>

          <div className="flex-1" />

          <DemoBadge className="hidden sm:inline-flex" />

          <Link
            to="approvals"
            className="relative flex h-10 w-10 items-center justify-center rounded-md text-ink-3 hover:bg-nv-50 hover:text-ink"
            aria-label={pending > 0 ? `${pending} approvals waiting` : "Approvals"}
          >
            <ShieldCheck size={19} />
            {pending > 0 && (
              <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-or-500 px-1 text-[0.5625rem] font-bold text-white">
                {pending}
              </span>
            )}
          </Link>
          <Link
            to="account"
            className="hidden h-10 w-10 items-center justify-center rounded-md md:flex"
            aria-label="Account"
          >
            <Avatar name={user.display_name} size={28} />
          </Link>
        </header>

        <main id="main-content" className="mx-auto w-full max-w-content px-4 pb-nav pt-4 md:px-6 md:pb-8 md:pt-6">
          {children}
        </main>
      </div>

      {/* ---------------- Mobile bottom nav ---------------- */}
      <nav
        className="fixed inset-x-0 bottom-0 z-40 border-t border-line bg-surface/95 backdrop-blur md:hidden"
        style={{ paddingBottom: "var(--safe-bottom)" }}
        aria-label="Primary"
      >
        <ul className="flex items-stretch">
          {MOBILE_ITEMS.map((item) => {
            const active = isActive(screen, item.to);
            const badge = item.to === "approvals" ? pending : 0;
            return (
              <li key={item.to} className="flex-1">
                <Link
                  to={item.to}
                  aria-current={active ? "page" : undefined}
                  className={`relative flex h-[var(--bottom-nav-h)] flex-col items-center justify-center gap-0.5 text-[0.625rem] font-semibold transition-colors ${
                    active ? "text-or-600" : "text-ink-3"
                  }`}
                >
                  <span className="relative">
                    {item.icon}
                    {badge > 0 && (
                      <span className="absolute -right-2 -top-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-or-500 px-1 text-[0.5625rem] font-bold text-white">
                        {badge}
                      </span>
                    )}
                  </span>
                  {item.label}
                  {active && (
                    <span className="absolute inset-x-4 top-0 h-0.5 rounded-full bg-or-500" aria-hidden />
                  )}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
    </div>
  );
}

/* -------------------------------------------------------------------------- */

function SidebarNav({ groups, current }: { groups: NavGroup[]; current: string }) {
  return (
    <nav className="flex-1 space-y-4 overflow-y-auto px-3 py-3" aria-label="Main">
      {groups.map((group) => (
        <div key={group.title}>
          <div className="px-2 pb-1.5 text-overline font-bold uppercase tracking-[0.1em] text-ink-4">
            {group.title}
          </div>
          <ul className="space-y-0.5">
            {group.items.map((item) => {
              const active = isActive(current.split("/")[0], item.to) || current === item.to;
              return (
                <li key={item.to}>
                  <Link
                    to={item.to}
                    aria-current={active ? "page" : undefined}
                    className={`group flex items-center gap-2.5 rounded-md px-2.5 py-2 text-body-sm font-medium transition-colors ${
                      active
                        ? "bg-or-50 text-or-700"
                        : "text-ink-2 hover:bg-nv-50 hover:text-ink"
                    }`}
                  >
                    <span className={active ? "text-or-600" : "text-ink-4 group-hover:text-ink-3"}>
                      {item.icon}
                    </span>
                    <span className="flex-1 truncate">{item.label}</span>
                    {!!item.badge && (
                      <span className="flex h-5 min-w-5 items-center justify-center rounded-full bg-or-500 px-1.5 text-[0.625rem] font-bold text-white">
                        {item.badge}
                      </span>
                    )}
                    {active && <ChevronRight size={14} className="text-or-500" aria-hidden />}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function SidebarFooter({ user, onLogout }: { user: DemoUser; onLogout: () => void }) {
  return (
    <div className="border-t border-line p-3">
      <div className="flex items-center gap-2.5 rounded-md px-1.5 py-1.5">
        <Avatar name={user.display_name} size={32} />
        <div className="min-w-0 flex-1">
          <div className="truncate text-body-sm font-semibold text-ink">{user.display_name}</div>
          <div className="text-caption capitalize text-ink-3">{user.role}</div>
        </div>
        <button
          onClick={onLogout}
          aria-label="Log out"
          title="Log out"
          className="flex h-9 w-9 items-center justify-center rounded-md text-ink-3 hover:bg-nv-50 hover:text-ink"
        >
          <LogOut size={16} />
        </button>
      </div>
    </div>
  );
}

export function MoreMenuIcon() {
  return <MoreHorizontal size={18} />;
}
