import { lazy, Suspense, useEffect, useState } from "react";
import { HashRouter, Routes, Route, NavLink, Navigate, useLocation, useNavigate } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { ClerkProvider, useAuth, useSession, SignIn } from "@clerk/react";
import { setClerkTokenGetter, clearSession, DemoUser, getOnboardingProfile, OnboardingProfile } from "./lib/api";
import { DemoBadge } from "./components/DemoBadge";
import { Toaster } from "sonner";
import { Command, Truck, PackageSearch, LogOut, Sparkles, Mic, MapPin, AlertTriangle } from "lucide-react";

// Route views load on demand (code-split — keeps the app shell light).
const ChatView = lazy(() => import("./components/ChatView").then((m) => ({ default: m.ChatView })));
const VoiceIntake = lazy(() => import("./components/VoiceIntake").then((m) => ({ default: m.VoiceIntake })));
const CommandCenter = lazy(() => import("./components/CommandCenter").then((m) => ({ default: m.CommandCenter })));
const ShipperPortal = lazy(() => import("./components/ShipperPortal").then((m) => ({ default: m.ShipperPortal })));
const TruckerPortal = lazy(() => import("./components/TruckerPortal").then((m) => ({ default: m.TruckerPortal })));
const OnboardingWizard = lazy(() =>
  import("./pages/onboarding/OnboardingWizard").then((m) => ({ default: m.OnboardingWizard })),
);
const TrackingPage = lazy(() => import("./pages/TrackingPage").then((m) => ({ default: m.TrackingPage })));
const SupportPage = lazy(() => import("./pages/SupportPage").then((m) => ({ default: m.SupportPage })));

function RouteFallback() {
  return (
    <div className="flex items-center justify-center py-24" role="status" aria-label="Loading view">
      <div className="flex items-center gap-2 text-xs text-slate-500">
        <span className="w-2 h-2 rounded-full bg-disha-500 animate-pulse shadow-glow-amber" />
        Loading…
      </div>
    </div>
  );
}

type NavItem = {
  path: string;
  label: string;
  icon: React.ReactNode;
  roles: ReadonlyArray<"shipper" | "trucker">;
};

const NAV_ITEMS: NavItem[] = [
  { path: "/", label: "Disha Chat", icon: <Sparkles size={15} strokeWidth={1.6} />, roles: ["shipper", "trucker"] },
  { path: "/voice", label: "Voice Mode", icon: <Mic size={15} />, roles: ["shipper", "trucker"] },
  { path: "/command", label: "Command Center", icon: <Command size={15} />, roles: ["shipper", "trucker"] },
  { path: "/tracking", label: "Tracking", icon: <MapPin size={15} />, roles: ["shipper", "trucker"] },
  { path: "/support", label: "Support", icon: <AlertTriangle size={15} strokeWidth={1.4} />, roles: ["shipper", "trucker"] },
  { path: "/shipper", label: "Shipper Portal", icon: <PackageSearch size={15} />, roles: ["shipper"] },
  { path: "/trucker", label: "Trucker Portal", icon: <Truck size={15} />, roles: ["trucker"] },
];

function roleOf(user: DemoUser): "shipper" | "trucker" {
  return user.role === "transporter" ? "trucker" : "shipper";
}

/** Full-screen splash while the saved onboarding profile is checked. */
function OnboardingSplash() {
  return (
    <div className="min-h-screen bg-ink-950 flex flex-col items-center justify-center gap-3 text-slate-400">
      <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-disha-500 to-disha-700 flex items-center justify-center text-white shadow-glow-amber animate-pulse">
        <Sparkles size={20} />
      </div>
      <p className="text-xs">Loading your Disha profile…</p>
    </div>
  );
}

function Shell() {
  const { isSignedIn, userId, signOut } = useAuth();
  const { session } = useSession();
  const [user, setUser] = useState<DemoUser | null>(null);
  const [ready, setReady] = useState(false);
  const [profile, setProfile] = useState<OnboardingProfile | null>(null);
  const [onboarding, setOnboarding] = useState<"checking" | "required" | "done">("checking");
  const [skipped, setSkipped] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    if (!isSignedIn) {
      clearSession();
      setUser(null);
      setReady(true);
      return;
    }
    if (session) {
      setClerkTokenGetter(() => session.getToken({ template: "supabase" }));
      session.getToken({ template: "supabase" }).then(() => {
        setUser({
          user_id: userId!,
          display_name: ((session as unknown as { claims?: Record<string, unknown> }).claims?.email as string) || userId!,
          role: "shipper" as const,
        });
        setReady(true);
      }).catch(() => setReady(true));
    } else {
      setReady(true);
    }
  }, [isSignedIn, session, userId]);

  // A new Shipper/Trucker registration lands here: if the saved profile is
  // not complete, the 3-step wizard takes over before the dashboard.
  useEffect(() => {
    if (!user) {
      setProfile(null);
      setOnboarding("checking");
      setSkipped(false);
      return;
    }
    let cancelled = false;
    setOnboarding("checking");
    getOnboardingProfile()
      .then((res) => {
        if (cancelled) return;
        setProfile(res.profile);
        setOnboarding(res.onboarding_completed ? "done" : "required");
      })
      .catch(() => {
        // Backend unreachable: never trap the user behind the wizard.
        if (!cancelled) setOnboarding("done");
      });
    return () => {
      cancelled = true;
    };
  }, [user]);

  if (!ready) return null;

  if (!user) {
    return <SignIn />;
  }

  if (onboarding === "checking") return <OnboardingSplash />;

  if (onboarding === "required" && !skipped) {
    return (
      <Suspense fallback={<OnboardingSplash />}>
        <OnboardingWizard
          role={roleOf(user)}
          userName={user.display_name}
          initial={profile}
          onComplete={(p) => {
            setProfile(p);
            setOnboarding("done");
            navigate(`/${p.role}/dashboard`);
          }}
          onSkip={() => {
            setSkipped(true);
            navigate(`/${roleOf(user)}/dashboard`);
          }}
        />
      </Suspense>
    );
  }

  return (
    <div className="min-h-screen flex flex-col bg-ink-950">
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur-md sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-4 h-14 flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-disha-500 to-disha-700 flex items-center justify-center text-white font-black shadow-glow-amber">
              <Sparkles size={13} strokeWidth={1.6} />
            </div>
            <div className="leading-tight">
              <div className="font-bold text-sm tracking-tight text-slate-50 font-display">DISHA</div>
              <div className="text-[11px] text-slate-400">LoadSaathi AI logistics agent</div>
            </div>
            <DemoBadge className="ml-2" />
          </div>
          <nav className="hidden md:flex items-center gap-1 text-xs" aria-label="Main navigation">
            {NAV_ITEMS.filter((item) => item.roles.includes(roleOf(user))).map((item) => (
              <NavLink
                key={item.path}
                to={item.path}
                end={item.path === "/"}
                className={({ isActive }) =>
                  `flex items-center gap-1.5 px-3 py-1.5 rounded-lg whitespace-nowrap transition-all duration-200 ${
                    isActive
                      ? "bg-disha-600/25 text-disha-400 border border-disha-600/50 shadow-glow-amber"
                      : "text-slate-400 hover:text-slate-200 hover:bg-slate-800/60 border border-transparent"
                  }`
                }
              >
                {item.icon}
                {item.label}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-400 hidden sm:inline">{user.display_name}</span>
            <button
              onClick={() => {
                signOut();
                clearSession();
                setUser(null);
              }}
              className="press p-1.5 rounded-lg text-slate-400 hover:text-red-400 hover:bg-slate-800"
              title="Log out"
            >
              <LogOut size={14} />
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 py-6 pb-24 md:pb-6">
        <AnimatePresence mode="wait">
          <motion.div
            key={location.pathname}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.18, ease: "easeOut" }}
          >
            <Suspense fallback={<RouteFallback />}>
              <Routes location={location}>
                <Route path="/" element={<ChatView />} />
                <Route path="/voice" element={<VoiceIntake />} />
                <Route path="/command" element={<CommandCenter />} />
                <Route path="/tracking" element={<TrackingPage />} />
                <Route path="/support" element={<SupportPage />} />
                <Route
                  path="/shipper"
                  element={
                    roleOf(user) === "shipper" ? (
                      <ShipperPortal profile={profile} />
                    ) : (
                      <Navigate to="/trucker" replace />
                    )
                  }
                />
                <Route
                  path="/shipper/dashboard"
                  element={
                    roleOf(user) === "shipper" ? (
                      <ShipperPortal profile={profile} />
                    ) : (
                      <Navigate to="/trucker/dashboard" replace />
                    )
                  }
                />
                <Route
                  path="/trucker"
                  element={
                    roleOf(user) === "trucker" ? (
                      <TruckerPortal profile={profile} />
                    ) : (
                      <Navigate to="/shipper" replace />
                    )
                  }
                />
                <Route
                  path="/trucker/dashboard"
                  element={
                    roleOf(user) === "trucker" ? (
                      <TruckerPortal profile={profile} />
                    ) : (
                      <Navigate to="/shipper/dashboard" replace />
                    )
                  }
                />
                <Route
                  path="/onboarding"
                  element={
                    <OnboardingWizard
                      role={roleOf(user)}
                      userName={user.display_name}
                      initial={profile}
                      onComplete={(p) => {
                        setProfile(p);
                        setOnboarding("done");
                        navigate(`/${p.role}/dashboard`);
                      }}
                      onSkip={() => navigate(-1)}
                    />
                  }
                />
                <Route path="*" element={<ChatView />} />
              </Routes>
            </Suspense>
          </motion.div>
        </AnimatePresence>
      </main>

      <footer className="mt-auto border-t border-slate-800 bg-slate-900/80 backdrop-blur px-4 py-3 hidden md:block">
        <div className="max-w-7xl mx-auto flex flex-col md:flex-row items-center justify-between gap-2 text-[10px] text-slate-500">
          <span className="flex items-center gap-1.5">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-500 animate-pulse" />
            <span className="font-semibold text-amber-300 uppercase tracking-wide">DEMO MODE — synthetic data</span>
          </span>
          <span className="text-slate-500">Nothing is faked — every number comes from the events store</span>
        </div>
      </footer>

      {/* Mobile bottom nav (role-filtered, safe-area aware) */}
      <nav
        className="md:hidden fixed bottom-0 inset-x-0 z-30 border-t border-slate-800 bg-slate-900/95 backdrop-blur-md pb-[env(safe-area-inset-bottom)]"
        aria-label="Mobile navigation"
      >
        <div className="grid grid-flow-col auto-cols-fr h-16">
          {NAV_ITEMS.filter((item) => item.roles.includes(roleOf(user))).map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.path === "/"}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center gap-1 text-[10px] font-medium transition-colors ${
                  isActive ? "text-disha-400" : "text-slate-500 hover:text-slate-300"
                }`
              }
            >
              {item.icon}
              {item.label}
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  );
}

export default function App() {
  const publishableKey = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY;
  return (
    <ClerkProvider publishableKey={publishableKey}>
      <HashRouter>
        <Shell />
        <Toaster position="top-right" richColors theme="dark" />
      </HashRouter>
    </ClerkProvider>
  );
}
