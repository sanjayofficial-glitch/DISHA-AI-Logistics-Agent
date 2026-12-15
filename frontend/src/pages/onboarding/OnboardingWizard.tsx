import { useMemo, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowLeft,
  ArrowRight,
  BadgeCheck,
  Building2,
  Check,
  Container,
  Gauge,
  Languages,
  MapPin,
  Package,
  Plus,
  ShieldCheck,
  Sparkles,
  Timer,
  Truck,
  User,
  Wallet,
  X,
  Zap,
} from "lucide-react";
import {
  completeOnboarding,
  OnboardingProfile,
  OnboardingRole,
  ServicePreference,
} from "../../lib/api";
import {
  CITIES,
  LANGUAGES,
  PERMIT_ZONES,
  SERVICE_OPTIONS,
  SHIPPER_CARGO,
  TRUCK_TYPES,
  facilitiesForRole,
} from "../../lib/onboarding";
import { cn } from "../../lib/utils";

interface OnboardingWizardProps {
  role: OnboardingRole;
  userName?: string;
  initial?: OnboardingProfile | null;
  onComplete: (profile: OnboardingProfile) => void;
  onSkip: () => void;
}

const STEPS = [
  {
    title: "Identity & home base",
    subtitle: "Who you are, and where your freight operations start.",
  },
  {
    title: "Needs & specs",
    subtitle: "What you usually move, and how much you can carry.",
  },
  {
    title: "Facilities & AI mode",
    subtitle: "What you have on the ground, and how Disha should work for you.",
  },
];

const SERVICE_ICONS: Record<ServicePreference, typeof Zap> = {
  fastest_dispatch: Timer,
  best_rate: Wallet,
  verified_gps: ShieldCheck,
};

function emptyProfile(role: OnboardingRole, userName?: string): OnboardingProfile {
  return {
    role,
    display_name: userName ?? "",
    company_or_fleet_name: "",
    base_city: "",
    preferred_language: "English",
    cargo_or_truck_type: "",
    typical_capacity_tons: null,
    preferred_corridors: [],
    facilities: {},
    service_preference: null,
    onboarding_completed: false,
  };
}

function initialProfile(
  role: OnboardingRole,
  userName: string | undefined,
  initial: OnboardingProfile | null | undefined,
): OnboardingProfile {
  if (!initial) return emptyProfile(role, userName);
  return {
    ...emptyProfile(role, userName),
    ...initial,
    role: initial.role ?? role,
    facilities: { ...(initial.facilities ?? {}) },
    preferred_corridors: [...(initial.preferred_corridors ?? [])],
  };
}

const inputCls =
  "w-full bg-slate-950 border border-slate-700 rounded-xl px-3.5 py-2.5 text-sm text-slate-100 placeholder:text-slate-600 focus:outline-none focus:border-disha-600/70 focus-ring min-h-[44px]";

const labelCls = "block text-xs font-medium text-slate-400 mb-1.5";

export function OnboardingWizard({
  role,
  userName,
  initial,
  onComplete,
  onSkip,
}: OnboardingWizardProps) {
  const [step, setStep] = useState(0);
  const [form, setForm] = useState<OnboardingProfile>(() =>
    initialProfile(role, userName, initial),
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isShipper = form.role === "shipper";
  const facilities = facilitiesForRole(form.role);

  function patch(update: Partial<OnboardingProfile>) {
    setForm((f) => ({ ...f, ...update }));
  }

  function toggleFacility(key: string) {
    setForm((f) => ({
      ...f,
      facilities: { ...f.facilities, [key]: !f.facilities[key] },
    }));
  }

  function toggleCorridor(city: string) {
    setForm((f) => ({
      ...f,
      preferred_corridors: f.preferred_corridors.includes(city)
        ? f.preferred_corridors.filter((c) => c !== city)
        : [...f.preferred_corridors, city],
    }));
  }

  const canContinue = useMemo(() => {
    if (step === 0) return form.display_name.trim().length > 0 && form.base_city.trim().length > 0;
    if (step === 1) return form.cargo_or_truck_type.trim().length > 0;
    return form.service_preference !== null;
  }, [step, form]);

  async function finish() {
    setBusy(true);
    setError(null);
    try {
      const res = await completeOnboarding({
        role: form.role,
        display_name: form.display_name,
        company_or_fleet_name: form.company_or_fleet_name,
        base_city: form.base_city,
        preferred_language: form.preferred_language,
        cargo_or_truck_type: form.cargo_or_truck_type,
        typical_capacity_tons: form.typical_capacity_tons,
        preferred_corridors: form.preferred_corridors,
        facilities: Object.fromEntries(
          Object.entries(form.facilities).filter(([, on]) => on),
        ),
        service_preference: form.service_preference,
      });
      toast.success("Disha AI is now trained on your profile", {
        description: "Your defaults are saved to memory and will be used in every chat.",
      });
      onComplete(res.profile);
    } catch (e) {
      const message = e instanceof Error ? e.message : "Could not save your profile.";
      setError(message);
      toast.error("Could not save your profile", { description: message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-ink-950 text-slate-100 flex flex-col">
      <div className="w-full max-w-3xl mx-auto px-4 py-6 sm:py-10 flex-1 flex flex-col">
        <header className="flex items-center justify-between gap-3 mb-6">
          <div className="flex items-center gap-2.5">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-disha-500 to-disha-700 flex items-center justify-center text-white shadow-glow-amber">
              <Sparkles size={16} strokeWidth={1.8} />
            </div>
            <div className="leading-tight">
              <div className="font-bold text-sm tracking-tight font-display text-slate-50">DISHA</div>
              <div className="text-[11px] text-slate-400">Let&apos;s set up your coordinator</div>
            </div>
            <span className="chip ml-1 border-disha-600/40 bg-disha-600/15 text-disha-400">
              {isShipper ? <Package size={11} /> : <Truck size={11} />}
              {isShipper ? "Shipper" : "Trucker"}
            </span>
          </div>
          <button
            type="button"
            onClick={onSkip}
            className="press text-xs text-slate-500 hover:text-slate-300 px-2 py-2 min-h-[44px]"
          >
            Skip for now
          </button>
        </header>

        <Stepper step={step} />

        <div className="mt-6 flex-1">
          <AnimatePresence mode="wait">
            <motion.div
              key={step}
              initial={{ opacity: 0, x: 16 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -16 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
            >
              <h1 className="text-xl font-bold font-display text-slate-50">{STEPS[step].title}</h1>
              <p className="text-sm text-slate-400 mt-1 mb-5">{STEPS[step].subtitle}</p>

              {step === 0 && (
                <div className="space-y-4">
                  <div className="grid sm:grid-cols-2 gap-4">
                    <div>
                      <label className={labelCls} htmlFor="onb-name">
                        Your name
                      </label>
                      <div className="relative">
                        <User size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
                        <input
                          id="onb-name"
                          className={cn(inputCls, "pl-9")}
                          value={form.display_name}
                          onChange={(e) => patch({ display_name: e.target.value })}
                          placeholder="Ramesh Agarwal"
                          autoComplete="name"
                        />
                      </div>
                    </div>
                    <div>
                      <label className={labelCls} htmlFor="onb-company">
                        {isShipper ? "Company name" : "Fleet name"}
                      </label>
                      <div className="relative">
                        <Building2 size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
                        <input
                          id="onb-company"
                          className={cn(inputCls, "pl-9")}
                          value={form.company_or_fleet_name}
                          onChange={(e) => patch({ company_or_fleet_name: e.target.value })}
                          placeholder={isShipper ? "Agarwal Steel" : "Meena Logistics"}
                        />
                      </div>
                    </div>
                  </div>

                  <CityAutocomplete
                    id="onb-base"
                    label="Home base city"
                    value={form.base_city}
                    onChange={(value) => patch({ base_city: value })}
                    placeholder="Start typing, e.g. Rourkela"
                  />

                  <div>
                    <span className={labelCls}>
                      <Languages size={12} className="inline mr-1 -mt-0.5" />
                      Preferred language
                    </span>
                    <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Preferred language">
                      {LANGUAGES.map((lang) => (
                        <ChoiceChip
                          key={lang}
                          selected={form.preferred_language === lang}
                          onClick={() => patch({ preferred_language: lang })}
                          label={lang}
                          role="radio"
                        />
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {step === 1 && isShipper && (
                <div className="space-y-5">
                  <div>
                    <span className={labelCls}>Usual cargo material</span>
                    <div className="flex flex-wrap gap-2" role="radiogroup" aria-label="Usual cargo material">
                      {SHIPPER_CARGO.map((item) => (
                        <ChoiceChip
                          key={item}
                          selected={form.cargo_or_truck_type === item}
                          onClick={() =>
                            patch({ cargo_or_truck_type: form.cargo_or_truck_type === item ? "" : item })
                          }
                          label={item}
                          role="radio"
                        />
                      ))}
                    </div>
                  </div>

                  <TonnageField
                    value={form.typical_capacity_tons}
                    onChange={(v) => patch({ typical_capacity_tons: v })}
                    label="Typical shipment size"
                    hint="Disha uses this when you don't mention a weight."
                  />

                  <div>
                    <span className={labelCls}>
                      <MapPin size={12} className="inline mr-1 -mt-0.5" />
                      Frequent destination cities
                    </span>
                    <div className="flex flex-wrap gap-1.5 mb-2">
                      {form.preferred_corridors.map((city) => (
                        <button
                          key={city}
                          type="button"
                          onClick={() => toggleCorridor(city)}
                          className="chip border-disha-600/40 bg-disha-600/15 text-disha-300 hover:bg-disha-600/25 min-h-[28px]"
                          aria-label={`Remove ${city}`}
                        >
                          {city}
                          <X size={10} />
                        </button>
                      ))}
                      {form.preferred_corridors.length === 0 && (
                        <span className="text-[11px] text-slate-500">
                          None selected yet — pick from below.
                        </span>
                      )}
                    </div>
                    <div className="flex flex-wrap gap-1.5 max-h-32 overflow-y-auto scrollbar-hide">
                      {CITIES.filter(
                        (c) => c.name !== form.base_city && !form.preferred_corridors.includes(c.name),
                      ).map((c) => (
                        <button
                          key={c.name}
                          type="button"
                          onClick={() => toggleCorridor(c.name)}
                          className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-[11px] border border-slate-700 text-slate-300 hover:border-disha-600/50 hover:text-disha-300 min-h-[32px]"
                        >
                          <Plus size={10} />
                          {c.name}
                          <span className="text-slate-600">{c.state}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {step === 1 && !isShipper && (
                <div className="space-y-5">
                  <div>
                    <span className={labelCls}>Truck type</span>
                    <div
                      className="grid grid-cols-2 sm:grid-cols-3 gap-2"
                      role="radiogroup"
                      aria-label="Truck type"
                    >
                      {TRUCK_TYPES.map((t) => {
                        const selected = form.cargo_or_truck_type === t.value;
                        const Icon = t.value === "Container" ? Container : Truck;
                        return (
                          <button
                            key={t.value}
                            type="button"
                            role="radio"
                            aria-checked={selected}
                            onClick={() =>
                              patch({
                                cargo_or_truck_type: t.value,
                                typical_capacity_tons:
                                  form.typical_capacity_tons ?? t.defaultCapacity,
                              })
                            }
                            className={cn(
                              "relative text-left rounded-xl border p-3 transition-all min-h-[86px]",
                              selected
                                ? "border-disha-600/70 bg-disha-600/15 shadow-glow-amber"
                                : "border-slate-700 bg-slate-950/50 hover:border-slate-500",
                            )}
                          >
                            {selected && (
                              <span className="absolute top-2 right-2 w-4 h-4 rounded-full bg-disha-500 text-white flex items-center justify-center">
                                <Check size={10} strokeWidth={3} />
                              </span>
                            )}
                            <Icon
                              size={22}
                              className={selected ? "text-disha-400" : "text-slate-500"}
                              strokeWidth={1.6}
                            />
                            <div className="mt-2 text-sm font-semibold text-slate-100">{t.label}</div>
                            <div className="text-[10px] text-slate-500 mt-0.5">{t.hint}</div>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <TonnageField
                    value={form.typical_capacity_tons}
                    onChange={(v) => patch({ typical_capacity_tons: v })}
                    label="Max payload capacity"
                    hint="Only loads within this weight will be matched to you."
                  />

                  <div>
                    <span className={labelCls}>
                      <BadgeCheck size={12} className="inline mr-1 -mt-0.5" />
                      Active permit zones
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {PERMIT_ZONES.map((zone) => {
                        const key = `permit_${zone.toLowerCase().replace(/[^a-z]+/g, "_")}`;
                        return (
                          <ChoiceChip
                            key={zone}
                            selected={Boolean(form.facilities[key])}
                            onClick={() => toggleFacility(key)}
                            label={zone}
                          />
                        );
                      })}
                    </div>
                  </div>
                </div>
              )}

              {step === 2 && (
                <div className="space-y-6">
                  <div>
                    <span className={labelCls}>Facilities at your site / truck</span>
                    <div className="grid sm:grid-cols-2 gap-2">
                      {facilities.map((f) => {
                        const active = Boolean(form.facilities[f.key]);
                        return (
                          <button
                            key={f.key}
                            type="button"
                            aria-pressed={active}
                            onClick={() => toggleFacility(f.key)}
                            className={cn(
                              "flex items-start gap-2.5 text-left rounded-xl border p-3 transition-all min-h-[56px]",
                              active
                                ? "border-disha-600/60 bg-disha-600/12 text-slate-100"
                                : "border-slate-700 bg-slate-950/50 text-slate-300 hover:border-slate-500",
                            )}
                          >
                            <span
                              className={cn(
                                "mt-0.5 w-5 h-5 rounded-md border flex items-center justify-center shrink-0",
                                active
                                  ? "bg-disha-500 border-disha-500 text-white"
                                  : "border-slate-600 text-transparent",
                              )}
                            >
                              <Check size={12} strokeWidth={3} />
                            </span>
                            <span>
                              <span className="block text-sm font-medium">{f.label}</span>
                              <span className="block text-[10px] text-slate-500 mt-0.5">{f.hint}</span>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div>
                    <span className={labelCls}>How should Disha work for you?</span>
                    <div className="space-y-2" role="radiogroup" aria-label="Service priority">
                      {SERVICE_OPTIONS.map((s) => {
                        const Icon = SERVICE_ICONS[s.value];
                        const selected = form.service_preference === s.value;
                        return (
                          <button
                            key={s.value}
                            type="button"
                            role="radio"
                            aria-checked={selected}
                            onClick={() => patch({ service_preference: s.value })}
                            className={cn(
                              "w-full flex items-start gap-3 text-left rounded-xl border p-3.5 transition-all min-h-[62px]",
                              selected
                                ? "border-disha-600/70 bg-disha-600/15 shadow-glow-amber"
                                : "border-slate-700 bg-slate-950/50 hover:border-slate-500",
                            )}
                          >
                            <span
                              className={cn(
                                "w-9 h-9 rounded-lg flex items-center justify-center shrink-0",
                                selected ? "bg-disha-500/20 text-disha-400" : "bg-slate-800 text-slate-400",
                              )}
                            >
                              <Icon size={17} strokeWidth={1.7} />
                            </span>
                            <span className="flex-1">
                              <span className="flex items-center gap-2 text-sm font-semibold text-slate-100">
                                {s.label}
                                {selected && <Check size={13} className="text-disha-400" />}
                              </span>
                              <span className="block text-[11px] text-slate-500 mt-0.5">
                                {s.description}
                              </span>
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/10 px-3.5 py-3 text-[11px] text-emerald-200 flex items-start gap-2">
                    <Gauge size={14} className="mt-0.5 shrink-0" />
                    <span>
                      On finish, Disha writes these defaults into your AI memory. Next time you can
                      just say “find a truck to Ranchi” — base city, cargo and capacity are filled in
                      automatically and confirmed before any booking.
                    </span>
                  </div>
                </div>
              )}
            </motion.div>
          </AnimatePresence>
        </div>

        {error && (
          <div className="mt-4 text-xs text-red-400 bg-red-500/10 border border-red-500/30 rounded-lg px-3 py-2">
            {error}
          </div>
        )}

        <footer className="mt-6 flex items-center justify-between gap-3 border-t border-slate-800 pt-4">
          <button
            type="button"
            onClick={() => setStep((s) => Math.max(0, s - 1))}
            disabled={step === 0 || busy}
            className="press inline-flex items-center gap-1.5 text-sm text-slate-300 px-3 rounded-xl min-h-[44px] hover:bg-white/5 disabled:opacity-30 disabled:pointer-events-none"
          >
            <ArrowLeft size={15} />
            Back
          </button>
          <div className="text-[10px] text-slate-600 hidden sm:block">
            Step {step + 1} of {STEPS.length}
          </div>
          {step < STEPS.length - 1 ? (
            <button
              type="button"
              onClick={() => setStep((s) => Math.min(STEPS.length - 1, s + 1))}
              disabled={!canContinue}
              className="press inline-flex items-center gap-1.5 bg-disha-600 hover:bg-disha-500 text-white text-sm font-semibold px-4 rounded-xl min-h-[44px] shadow-glow-amber disabled:opacity-40 disabled:pointer-events-none"
            >
              Continue
              <ArrowRight size={15} />
            </button>
          ) : (
            <button
              type="button"
              onClick={finish}
              disabled={!canContinue || busy}
              className="press inline-flex items-center gap-1.5 bg-disha-600 hover:bg-disha-500 text-white text-sm font-semibold px-4 rounded-xl min-h-[44px] shadow-glow-amber disabled:opacity-40 disabled:pointer-events-none"
            >
              <Sparkles size={15} />
              {busy ? "Training Disha…" : "Finish & train Disha"}
            </button>
          )}
        </footer>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Small building blocks
// ---------------------------------------------------------------------------

function Stepper({ step }: { step: number }) {
  return (
    <ol className="flex items-center gap-2" aria-label="Onboarding progress">
      {STEPS.map((s, i) => {
        const done = i < step;
        const active = i === step;
        return (
          <li key={s.title} className="flex items-center gap-2 flex-1 last:flex-none">
            <span
              className={cn(
                "w-7 h-7 rounded-full border flex items-center justify-center text-[11px] font-bold shrink-0 transition-colors",
                done && "bg-emerald-500/20 border-emerald-500/50 text-emerald-400",
                active && "bg-disha-600 border-disha-500 text-white shadow-glow-amber",
                !done && !active && "border-slate-700 text-slate-500",
              )}
              aria-current={active ? "step" : undefined}
            >
              {done ? <Check size={12} strokeWidth={3} /> : i + 1}
            </span>
            <span
              className={cn(
                "text-[11px] hidden md:block truncate",
                active ? "text-slate-200 font-medium" : "text-slate-500",
              )}
            >
              {s.title}
            </span>
            {i < STEPS.length - 1 && <span className="flex-1 h-px bg-slate-800 ml-1" />}
          </li>
        );
      })}
    </ol>
  );
}

function ChoiceChip({
  selected,
  onClick,
  label,
  role,
}: {
  selected: boolean;
  onClick: () => void;
  label: string;
  role?: "radio";
}) {
  return (
    <button
      type="button"
      role={role}
      aria-checked={role ? selected : undefined}
      aria-pressed={role ? undefined : selected}
      onClick={onClick}
      className={cn(
        "inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs border transition-all min-h-[36px]",
        selected
          ? "border-disha-600/70 bg-disha-600/20 text-disha-300 shadow-glow-amber"
          : "border-slate-700 text-slate-300 hover:border-slate-500",
      )}
    >
      {selected && <Check size={11} strokeWidth={3} />}
      {label}
    </button>
  );
}

function TonnageField({
  value,
  onChange,
  label,
  hint,
}: {
  value: number | null;
  onChange: (v: number | null) => void;
  label: string;
  hint: string;
}) {
  const current = value ?? 20;
  return (
    <div>
      <div className="flex items-center justify-between gap-3 mb-1.5">
        <span className={cn(labelCls, "mb-0")}>{label}</span>
        <div className="flex items-center gap-1.5">
          <input
            type="number"
            min={1}
            max={100}
            value={value ?? ""}
            onChange={(e) => onChange(e.target.value ? Number(e.target.value) : null)}
            className="w-20 bg-slate-950 border border-slate-700 rounded-lg px-2 py-1.5 text-sm text-right text-slate-100 focus:outline-none focus:border-disha-600/70"
            aria-label={`${label} in tonnes`}
            placeholder="20"
          />
          <span className="text-xs text-slate-500">tonnes</span>
        </div>
      </div>
      <input
        type="range"
        min={1}
        max={60}
        step={1}
        value={current}
        onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-disha-500"
        aria-label={`${label} slider`}
      />
      <p className="text-[10px] text-slate-500 mt-1">{hint}</p>
    </div>
  );
}

function CityAutocomplete({
  id,
  label,
  value,
  onChange,
  placeholder,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
}) {
  const [focused, setFocused] = useState(false);
  const matches = useMemo(() => {
    const q = value.trim().toLowerCase();
    return CITIES.filter((c) => {
      if (c.name.toLowerCase() === q) return false;
      if (!q) return true;
      return c.name.toLowerCase().includes(q) || c.state.toLowerCase().includes(q);
    }).slice(0, 6);
  }, [value]);

  return (
    <div className="relative">
      <label className={labelCls} htmlFor={id}>
        {label}
      </label>
      <div className="relative">
        <MapPin size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
        <input
          id={id}
          className={cn(inputCls, "pl-9")}
          value={value}
          placeholder={placeholder}
          autoComplete="off"
          onChange={(e) => onChange(e.target.value)}
          onFocus={() => setFocused(true)}
          onBlur={() => window.setTimeout(() => setFocused(false), 150)}
        />
      </div>
      {focused && matches.length > 0 && (
        <ul
          role="listbox"
          aria-label="City suggestions"
          className="absolute z-30 mt-1 w-full rounded-xl border border-slate-700 bg-ink-900 shadow-xl overflow-hidden"
        >
          {matches.map((c) => (
            <li key={c.name}>
              <button
                type="button"
                role="option"
                aria-selected={false}
                onMouseDown={(e) => e.preventDefault()}
                onClick={() => {
                  onChange(c.name);
                  setFocused(false);
                }}
                className="w-full flex items-center justify-between gap-3 px-3.5 py-2.5 text-left text-sm hover:bg-disha-600/15 min-h-[44px]"
              >
                <span className="text-slate-200">{c.name}</span>
                <span className="text-[10px] uppercase tracking-wide text-slate-500">{c.state}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
