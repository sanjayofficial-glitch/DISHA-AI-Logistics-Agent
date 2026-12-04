/**
 * Authentication & onboarding (brief screens 1–7).
 *
 * Only demo sign-in exists in this build. Screens 5–7 (registration, OTP,
 * business onboarding) are rendered as one honest "not available" state that
 * names the missing backend contract, instead of dead forms.
 */
import { useState } from "react";
import { apiJson } from "../lib/api";
import { Button, Card, CapabilityBadge } from "../ui/primitives";
import { DishaLogo, DishaMascot } from "../ui/mascot";
import { ArrowLeft, ArrowRight, ShieldCheck, Truck, Warehouse } from "lucide-react";
import { Link } from "../lib/router";
import { CAPABILITIES, CAPABILITY_GROUPS } from "../lib/capabilities";

type Role = "shipper" | "transporter";
type Step = "welcome" | "role" | "login" | "unavailable";

const DEMO_ACCOUNTS: { user_id: string; display_name: string; role: Role }[] = [
  { user_id: "demo-shipper-01", display_name: "Demo Shipper 01", role: "shipper" },
  { user_id: "demo-shipper-02", display_name: "Demo Shipper 02", role: "shipper" },
  { user_id: "demo-transporter-01", display_name: "Demo Transporter 01", role: "transporter" },
  { user_id: "demo-transporter-02", display_name: "Demo Transporter 02", role: "transporter" },
];

const SLIDES = [
  {
    title: "Describe the job. DISHA does the legwork.",
    body: "Say it in plain language — “8 tonnes Rourkela to Ranchi tomorrow”. DISHA turns it into a structured freight task.",
    expression: "welcoming" as const,
  },
  {
    title: "Real ranking, not a black box.",
    body: "Candidates are scored on route, capacity, price, date and reliability. Every score shows its arithmetic.",
    expression: "discovering" as const,
  },
  {
    title: "Nothing is written without you.",
    body: "Requests, offers and confirmations wait at an approval gate. Reject and nothing changes.",
    expression: "waiting" as const,
  },
];

export function LoginPage({
  onLogin,
}: {
  onLogin: (token: string, user: { user_id: string; display_name: string; role: Role }) => void;
}) {
  const [step, setStep] = useState<Step>("welcome");
  const [slide, setSlide] = useState(0);
  const [role, setRole] = useState<Role | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function login(account: { user_id: string; display_name: string; role: Role }) {
    setBusyId(account.user_id);
    setError(null);
    try {
      const data = await apiJson<{ token: string }>("/auth/demo-login", {
        method: "POST",
        body: JSON.stringify({ user_id: account.user_id, display_name: account.display_name }),
      });
      onLogin(data.token, account);
    } catch (e) {
      setError(
        e instanceof Error
          ? `Could not sign in: ${e.message}. Is the DISHA API service reachable?`
          : "Could not sign in. Is the DISHA API running?",
      );
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col bg-brand-warm">
      <header className="flex h-16 items-center justify-between px-5">
        <DishaLogo size={32} />
        <CapabilityBadge state="not_built" label="Demo build" />
      </header>

      <main className="flex flex-1 items-center justify-center px-5 pb-10">
        <div className="w-full max-w-md">
          {/* ---------------- Welcome slides ---------------- */}
          {step === "welcome" && (
            <div className="animate-fade-up text-center">
              <DishaMascot expression={SLIDES[slide].expression} size="hero" live className="mb-5" />
              <h1 className="font-display text-h1 font-extrabold text-ink">{SLIDES[slide].title}</h1>
              <p className="mx-auto mt-2 max-w-sm text-body text-ink-3">{SLIDES[slide].body}</p>

              <div className="mt-6 flex items-center justify-center gap-1.5" aria-hidden>
                {SLIDES.map((_, i) => (
                  <span
                    key={i}
                    className={`h-1.5 rounded-full transition-all ${i === slide ? "w-6 bg-or-500" : "w-1.5 bg-nv-200"}`}
                  />
                ))}
              </div>

              <div className="mt-6 flex flex-col gap-2">
                <Button
                  size="lg"
                  block
                  onClick={() => (slide < SLIDES.length - 1 ? setSlide(slide + 1) : setStep("role"))}
                  iconRight={<ArrowRight size={16} />}
                >
                  {slide < SLIDES.length - 1 ? "Next" : "Continue"}
                </Button>
                <Button variant="ghost" block onClick={() => setStep("role")}>
                  Skip introduction
                </Button>
              </div>

              <p className="mt-4 text-caption text-ink-4">
                DISHA runs in demo mode in this build — synthetic marketplace data, no real carriers.
              </p>
            </div>
          )}

          {/* ---------------- Role selection ---------------- */}
          {step === "role" && (
            <div className="animate-fade-up">
              <button
                onClick={() => setStep("welcome")}
                className="mb-3 inline-flex items-center gap-1.5 text-caption font-semibold text-ink-3 hover:text-ink"
              >
                <ArrowLeft size={14} /> Back
              </button>
              <h1 className="font-display text-h1 font-extrabold text-ink">Who are you shipping for?</h1>
              <p className="mt-1.5 text-body text-ink-3">
                This selects the demo account you will sign in with. Real role provisioning does not
                exist yet in this build.
              </p>

              <div className="mt-5 space-y-2.5">
                <RoleCard
                  icon={<Warehouse size={20} />}
                  title="I'm a shipper"
                  body="I have goods to move and need a vehicle."
                  selected={role === "shipper"}
                  onClick={() => setRole("shipper")}
                />
                <RoleCard
                  icon={<Truck size={20} />}
                  title="I'm a transporter"
                  body="I have truck capacity and need loads."
                  selected={role === "transporter"}
                  onClick={() => setRole("transporter")}
                />
              </div>

              <Button
                className="mt-5"
                size="lg"
                block
                disabled={!role}
                disabledReason="Choose a role first"
                onClick={() => setStep("login")}
                iconRight={<ArrowRight size={16} />}
              >
                Continue
              </Button>
            </div>
          )}

          {/* ---------------- Login ---------------- */}
          {step === "login" && (
            <div className="animate-fade-up">
              <button
                onClick={() => setStep("role")}
                className="mb-3 inline-flex items-center gap-1.5 text-caption font-semibold text-ink-3 hover:text-ink"
              >
                <ArrowLeft size={14} /> Change role
              </button>
              <h1 className="font-display text-h1 font-extrabold text-ink">Sign in</h1>
              <p className="mt-1.5 text-body text-ink-3">
                {role === "shipper" ? "Shipper" : "Transporter"} demo accounts. Each account has its own
                isolated threads, memory and approvals.
              </p>

              <div className="mt-4 space-y-2">
                {DEMO_ACCOUNTS.filter((a) => a.role === role).map((a) => (
                  <button
                    key={a.user_id}
                    onClick={() => login(a)}
                    disabled={busyId !== null}
                    className="flex w-full items-center justify-between gap-3 rounded-md border border-line-strong bg-surface px-3.5 py-3 text-left transition-colors hover:border-or-400 hover:bg-or-50/40 disabled:opacity-50"
                  >
                    <span className="min-w-0">
                      <span className="block text-body-sm font-semibold text-ink">{a.display_name}</span>
                      <span className="block font-mono text-caption text-ink-4">{a.user_id}</span>
                    </span>
                    <span className="shrink-0 text-caption font-semibold text-bl-700">
                      {busyId === a.user_id ? "Signing in…" : "Sign in"}
                    </span>
                  </button>
                ))}
              </div>

              {error && (
                <p role="alert" className="mt-3 rounded-sm bg-state-danger-soft px-2.5 py-2 text-caption text-state-danger">
                  {error}
                </p>
              )}

              <div className="mt-5 rounded-md border border-line bg-surface p-3">
                <div className="flex items-center gap-2">
                  <ShieldCheck size={14} className="text-state-success" aria-hidden />
                  <span className="text-caption font-semibold text-ink">How sign-in works here</span>
                </div>
                <p className="mt-1 text-caption text-ink-3">
                  This calls <span className="font-mono">POST /auth/demo-login</span>, which mints a
                  short-lived HS256 development JWT. It is disabled in production and whenever a real
                  Supabase project is configured.
                </p>
              </div>

              <button
                onClick={() => setStep("unavailable")}
                className="mt-4 w-full text-center text-caption font-medium text-ink-3 underline-offset-2 hover:text-ink hover:underline"
              >
                Need an account? See what is not available yet
              </button>
            </div>
          )}

          {/* ---------------- Not available ---------------- */}
          {step === "unavailable" && (
            <div className="animate-fade-up">
              <button
                onClick={() => setStep("login")}
                className="mb-3 inline-flex items-center gap-1.5 text-caption font-semibold text-ink-3 hover:text-ink"
              >
                <ArrowLeft size={14} /> Back to sign in
              </button>
              <h1 className="font-display text-h1 font-extrabold text-ink">
                Registration and OTP are not built
              </h1>
              <p className="mt-1.5 text-body text-ink-3">
                There is no <span className="font-mono">POST /auth/register</span>, no OTP provider and
                no company-profile model in the backend. DISHA will not show you a form that cannot
                succeed.
              </p>

              <Card className="mt-4 p-4">
                <h2 className="text-h3 font-semibold text-ink">What would need to exist</h2>
                <ul className="mt-2 space-y-2">
                  {[
                    ["Registration", "A register endpoint, e-mail verification and password policy."],
                    ["OTP verification", "An SMS/OTP provider plus an OTP challenge table."],
                    ["Business onboarding", "Company, GST and address entities with role provisioning."],
                  ].map(([title, body]) => (
                    <li key={title} className="flex gap-2.5">
                      <span className="mt-1 h-1.5 w-1.5 shrink-0 rounded-full bg-nv-300" aria-hidden />
                      <span>
                        <span className="block text-body-sm font-medium text-ink">{title}</span>
                        <span className="block text-caption text-ink-3">{body}</span>
                      </span>
                    </li>
                  ))}
                </ul>
              </Card>

              <Button className="mt-4" block onClick={() => setStep("login")}>
                Back to demo sign-in
              </Button>
            </div>
          )}
        </div>
      </main>

      <footer className="px-5 pb-5 text-center text-caption text-ink-4">
        <Link to="account/help" className="hover:text-ink hover:underline">
          What DISHA can and cannot do
        </Link>
        <span className="mx-2" aria-hidden>
          ·
        </span>
        {CAPABILITIES.filter((c) => c.state === "live").length} live capabilities ·{" "}
        {CAPABILITY_GROUPS.reduce((n, g) => n + g.ids.length, 0)} documented
      </footer>
    </div>
  );
}

function RoleCard({
  icon,
  title,
  body,
  selected,
  onClick,
}: {
  icon: React.ReactNode;
  title: string;
  body: string;
  selected: boolean;
  onClick: () => void;
}) {
  return (
    <button
      onClick={onClick}
      aria-pressed={selected}
      className={`flex w-full items-start gap-3 rounded-lg border-2 p-4 text-left transition-colors ${
        selected ? "border-or-500 bg-or-50/60" : "border-line bg-surface hover:border-nv-300"
      }`}
    >
      <span
        className={`mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-md ${
          selected ? "bg-or-500 text-white" : "bg-nv-50 text-ink-3"
        }`}
      >
        {icon}
      </span>
      <span className="min-w-0">
        <span className="block text-h3 font-semibold text-ink">{title}</span>
        <span className="mt-0.5 block text-body-sm text-ink-3">{body}</span>
      </span>
    </button>
  );
}
