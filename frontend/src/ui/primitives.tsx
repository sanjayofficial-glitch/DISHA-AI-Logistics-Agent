/**
 * DISHA primitives — tokens only, no raw hex, no off-palette Tailwind hues.
 * Every button works or is disabled with a stated reason.
 */
import {
  ButtonHTMLAttributes,
  InputHTMLAttributes,
  ReactNode,
  SelectHTMLAttributes,
  TextareaHTMLAttributes,
  forwardRef,
  useId,
} from "react";
import { Loader2, Info, Check, AlertTriangle, MinusCircle, CircleSlash2 } from "lucide-react";
import type { CapabilityState } from "../lib/capabilities";
import { CAPABILITY_STATE_LABEL } from "../lib/capabilities";
import { Tone } from "../lib/format";

/* -------------------------------------------------------------------------- */
/* Card                                                                       */
/* -------------------------------------------------------------------------- */

export function Card({
  children,
  className = "",
  as: Tag = "div",
  tone = "default",
  ...rest
}: {
  children: ReactNode;
  className?: string;
  as?: "div" | "section" | "article" | "li";
  tone?: "default" | "warm" | "inset";
} & React.HTMLAttributes<HTMLElement>) {
  const tones = {
    default: "bg-surface border-line",
    warm: "bg-surface-warm border-or-200",
    inset: "bg-surface-inset border-line",
  } as const;
  return (
    <Tag
      className={`rounded-lg border shadow-e0 ${tones[tone]} ${className}`}
      {...rest}
    >
      {children}
    </Tag>
  );
}

export function CardHeader({
  title,
  subtitle,
  icon,
  actions,
  className = "",
}: {
  title: ReactNode;
  subtitle?: ReactNode;
  icon?: ReactNode;
  actions?: ReactNode;
  className?: string;
}) {
  return (
    <div className={`flex items-start justify-between gap-3 ${className}`}>
      <div className="flex items-start gap-2.5 min-w-0">
        {icon && <span className="text-brand-blue mt-0.5 shrink-0">{icon}</span>}
        <div className="min-w-0">
          <h3 className="text-h3 font-semibold text-ink">{title}</h3>
          {subtitle && <p className="text-body-sm text-ink-3 mt-0.5">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="shrink-0 flex items-center gap-2">{actions}</div>}
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Button                                                                     */
/* -------------------------------------------------------------------------- */

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger" | "intel";
type ButtonSize = "sm" | "md" | "lg";

const BTN_VARIANT: Record<ButtonVariant, string> = {
  primary:
    "bg-or text-white hover:bg-or-600 active:bg-or-700 disabled:bg-or-200 disabled:text-white/70",
  secondary:
    "bg-surface text-ink border border-line-strong hover:bg-nv-50 hover:border-nv-300 disabled:text-ink-4",
  ghost: "bg-transparent text-ink-2 hover:bg-nv-50 disabled:text-ink-4",
  danger: "bg-state-danger text-white hover:brightness-95 active:brightness-90 disabled:opacity-50",
  intel: "bg-bl-500 text-white hover:bg-bl-600 disabled:bg-bl-200",
};

// min 44px touch target for md/lg on mobile
const BTN_SIZE: Record<ButtonSize, string> = {
  sm: "h-9 px-3 text-label gap-1.5 rounded-md",
  md: "h-11 px-4 text-body-sm gap-2 rounded-md",
  lg: "h-12 px-5 text-body gap-2 rounded-md",
};

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  loading?: boolean;
  /** Explain WHY a disabled button is disabled — rendered as a title tooltip. */
  disabledReason?: string;
  icon?: ReactNode;
  iconRight?: ReactNode;
  block?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  {
    variant = "primary",
    size = "md",
    loading = false,
    disabled,
    disabledReason,
    icon,
    iconRight,
    block,
    className = "",
    children,
    ...rest
  },
  ref,
) {
  const isDisabled = disabled || loading;
  return (
    <button
      ref={ref}
      disabled={isDisabled}
      title={isDisabled ? disabledReason : rest.title}
      aria-busy={loading || undefined}
      className={`inline-flex items-center justify-center font-semibold transition-colors duration-150
        focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bl-500 focus-visible:ring-offset-2
        disabled:cursor-not-allowed ${BTN_VARIANT[variant]} ${BTN_SIZE[size]}
        ${block ? "w-full" : ""} ${className}`}
      {...rest}
    >
      {loading ? <Loader2 size={16} className="animate-spin" aria-hidden /> : icon}
      {children}
      {!loading && iconRight}
    </button>
  );
});

export function IconButton({
  label,
  children,
  className = "",
  variant = "ghost",
  ...rest
}: {
  label: string;
  children: ReactNode;
  variant?: "ghost" | "secondary" | "danger";
} & ButtonHTMLAttributes<HTMLButtonElement>) {
  const variants = {
    ghost: "text-ink-3 hover:bg-nv-50 hover:text-ink",
    secondary: "text-ink-2 bg-surface border border-line-strong hover:bg-nv-50",
    danger: "text-state-danger hover:bg-state-danger-soft",
  } as const;
  return (
    <button
      aria-label={label}
      title={label}
      className={`inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-md transition-colors
        focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bl-500 focus-visible:ring-offset-2
        disabled:cursor-not-allowed disabled:opacity-40 ${variants[variant]} ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

/* -------------------------------------------------------------------------- */
/* Form fields                                                                */
/* -------------------------------------------------------------------------- */

export function Field({
  label,
  hint,
  error,
  required,
  children,
  htmlFor,
  className = "",
}: {
  label: string;
  hint?: string;
  error?: string | null;
  required?: boolean;
  children: ReactNode;
  htmlFor?: string;
  className?: string;
}) {
  return (
    <div className={`space-y-1.5 ${className}`}>
      <label htmlFor={htmlFor} className="block text-label font-semibold text-ink-2">
        {label}
        {required && (
          <span className="text-or-600 ml-0.5" aria-hidden>
            *
          </span>
        )}
      </label>
      {children}
      {error ? (
        <p role="alert" className="text-caption text-state-danger flex items-center gap-1">
          <AlertTriangle size={12} aria-hidden /> {error}
        </p>
      ) : (
        hint && <p className="text-caption text-ink-3">{hint}</p>
      )}
    </div>
  );
}

const CONTROL =
  "w-full rounded-md border bg-surface px-3 text-body-sm text-ink placeholder:text-ink-4 " +
  "transition-colors focus:outline-none focus:ring-2 focus:ring-bl-500 focus:ring-offset-0 " +
  "disabled:bg-nv-50 disabled:text-ink-4";

export const Input = forwardRef<
  HTMLInputElement,
  InputHTMLAttributes<HTMLInputElement> & { invalid?: boolean }
>(function Input({ className = "", invalid, ...rest }, ref) {
  return (
    <input
      ref={ref}
      aria-invalid={invalid || undefined}
      className={`${CONTROL} h-11 ${invalid ? "border-state-danger" : "border-line-strong"} ${className}`}
      {...rest}
    />
  );
});

export const Textarea = forwardRef<
  HTMLTextAreaElement,
  TextareaHTMLAttributes<HTMLTextAreaElement> & { invalid?: boolean }
>(function Textarea({ className = "", invalid, ...rest }, ref) {
  return (
    <textarea
      ref={ref}
      aria-invalid={invalid || undefined}
      className={`${CONTROL} py-2.5 resize-none ${invalid ? "border-state-danger" : "border-line-strong"} ${className}`}
      {...rest}
    />
  );
});

export function Select({
  className = "",
  invalid,
  children,
  ...rest
}: SelectHTMLAttributes<HTMLSelectElement> & { invalid?: boolean }) {
  return (
    <select
      aria-invalid={invalid || undefined}
      className={`${CONTROL} h-11 ${invalid ? "border-state-danger" : "border-line-strong"} ${className}`}
      {...rest}
    >
      {children}
    </select>
  );
}

/** Hook that wires a generated id to Field + control accessibility attrs. */
export function useFieldId() {
  return useId();
}

/* -------------------------------------------------------------------------- */
/* Badge / Chip                                                               */
/* -------------------------------------------------------------------------- */

const TONE_CLASS: Record<Tone, string> = {
  neutral: "bg-nv-50 text-ink-3 border-line",
  success: "bg-state-success-soft text-state-success border-state-success/25",
  warning: "bg-state-warning-soft text-state-warning border-state-warning/25",
  danger: "bg-state-danger-soft text-state-danger border-state-danger/25",
  intel: "bg-bl-50 text-bl-700 border-bl-200",
  brand: "bg-or-50 text-or-700 border-or-200",
};

export function Badge({
  tone = "neutral",
  children,
  className = "",
  dot = false,
}: {
  tone?: Tone;
  children: ReactNode;
  className?: string;
  dot?: boolean;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm border px-2 py-0.5 text-overline font-bold uppercase ${TONE_CLASS[tone]} ${className}`}
    >
      {dot && <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />}
      {children}
    </span>
  );
}

export function Chip({
  active = false,
  onClick,
  children,
  className = "",
  ...rest
}: {
  active?: boolean;
  onClick?: () => void;
  children: ReactNode;
  className?: string;
} & Omit<ButtonHTMLAttributes<HTMLButtonElement>, "onClick">) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`inline-flex h-9 items-center gap-1.5 rounded-full border px-3.5 text-label font-medium transition-colors
        focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-bl-500 focus-visible:ring-offset-2
        ${
          active
            ? "border-or-500 bg-or-500 text-white"
            : "border-line-strong bg-surface text-ink-2 hover:border-nv-300 hover:bg-nv-50"
        } ${className}`}
      {...rest}
    >
      {children}
    </button>
  );
}

/* -------------------------------------------------------------------------- */
/* CapabilityBadge — the honesty primitive                                    */
/* -------------------------------------------------------------------------- */

const CAP_STYLE: Record<CapabilityState, { cls: string; Icon: typeof Info }> = {
  live: { cls: "bg-state-success-soft text-state-success border-state-success/25", Icon: Check },
  estimate: { cls: "bg-state-warning-soft text-state-warning border-state-warning/25", Icon: Info },
  not_assessed: { cls: "bg-nv-50 text-ink-3 border-line-strong", Icon: CircleSlash2 },
  read_only: { cls: "bg-bl-50 text-bl-700 border-bl-200", Icon: MinusCircle },
  not_built: { cls: "bg-nv-50 text-ink-4 border-line", Icon: CircleSlash2 },
};

export function CapabilityBadge({
  state,
  label,
  className = "",
  iconOnly = false,
}: {
  state: CapabilityState;
  label?: string;
  className?: string;
  iconOnly?: boolean;
}) {
  const { cls, Icon } = CAP_STYLE[state];
  const text = label ?? CAPABILITY_STATE_LABEL[state];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-sm border px-2 py-0.5 text-overline font-bold uppercase ${cls} ${className}`}
      title={text}
    >
      <Icon size={11} aria-hidden />
      {!iconOnly && text}
    </span>
  );
}

/** The demo/synthetic-data marker. Replaces the old orange-on-white DemoBadge. */
export function DemoBadge({ className = "" }: { className?: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-sm border border-state-warning/30 bg-state-warning-soft px-2 py-0.5 text-overline font-bold uppercase text-state-warning ${className}`}
      title="All marketplace rows are synthetic seed data — no real carriers or bookings."
    >
      Demo data
    </span>
  );
}

/* -------------------------------------------------------------------------- */
/* Metrics                                                                    */
/* -------------------------------------------------------------------------- */

export function MetricCard({
  label,
  value,
  hint,
  tone = "neutral",
  icon,
  unavailableHint = "Not computable from recorded events yet",
}: {
  label: string;
  value: ReactNode | null;
  hint?: string;
  tone?: Tone;
  icon?: ReactNode;
  unavailableHint?: string;
}) {
  const valueTone: Record<Tone, string> = {
    neutral: "text-ink",
    success: "text-state-success",
    warning: "text-state-warning",
    danger: "text-state-danger",
    intel: "text-bl-700",
    brand: "text-or-700",
  };
  const isUnavailable = value === null || value === undefined || value === "";
  return (
    <Card className="p-4">
      <div className="flex items-start justify-between gap-2">
        <span className="text-overline font-bold uppercase text-ink-3">{label}</span>
        {icon && <span className="text-ink-4">{icon}</span>}
      </div>
      {isUnavailable ? (
        <div className="mt-1.5 text-body-sm text-ink-4" title={unavailableHint}>
          unavailable
        </div>
      ) : (
        <div className={`mt-1 font-display text-metric font-extrabold tnum ${valueTone[tone]}`}>{value}</div>
      )}
      {hint && <div className="mt-1 text-caption text-ink-3">{hint}</div>}
    </Card>
  );
}

export function ProgressBar({
  value,
  tone = "brand",
  label,
  className = "",
}: {
  /** 0..1 */
  value: number;
  tone?: "brand" | "intel" | "success" | "warning" | "danger";
  label?: string;
  className?: string;
}) {
  const pct = Math.max(0, Math.min(1, value)) * 100;
  const tones = {
    brand: "bg-or-500",
    intel: "bg-bl-500",
    success: "bg-state-success",
    warning: "bg-state-warning",
    danger: "bg-state-danger",
  } as const;
  return (
    <div className={className}>
      {label && (
        <div className="flex items-center justify-between text-caption text-ink-3 mb-1">
          <span>{label}</span>
          <span className="tnum font-medium">{Math.round(pct)}%</span>
        </div>
      )}
      <div
        className="h-1.5 w-full overflow-hidden rounded-full bg-nv-100"
        role="progressbar"
        aria-valuenow={Math.round(pct)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label={label ?? "progress"}
      >
        <div className={`h-full rounded-full transition-[width] duration-300 ${tones[tone]}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

export function ScoreBar({ label, score }: { label: string; score: number }) {
  return (
    <div>
      <div className="flex items-center justify-between text-caption">
        <span className="capitalize text-ink-3">{label}</span>
        <span className="font-mono font-medium text-ink-2 tnum">{score.toFixed(2)}</span>
      </div>
      <ProgressBar value={score} tone={score >= 0.8 ? "success" : score >= 0.5 ? "brand" : "warning"} className="mt-1" />
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Misc                                                                       */
/* -------------------------------------------------------------------------- */

export function Avatar({
  name,
  size = 36,
  className = "",
}: {
  name: string;
  size?: number;
  className?: string;
}) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
  // Deterministic tint from the brand palette only.
  const tints = ["bg-nv-950", "bg-bl-500", "bg-or-500", "bg-nv-700"];
  const tint = tints[(name.charCodeAt(0) || 0) % tints.length];
  return (
    <span
      aria-hidden
      style={{ width: size, height: size, fontSize: size * 0.36 }}
      className={`inline-flex shrink-0 items-center justify-center rounded-full font-bold text-white ${tint} ${className}`}
    >
      {initials || "?"}
    </span>
  );
}

export function Divider({ className = "" }: { className?: string }) {
  return <hr className={`border-line ${className}`} />;
}

export function Skeleton({ className = "" }: { className?: string }) {
  return (
    <div className={`relative overflow-hidden rounded-sm bg-nv-100 ${className}`} aria-hidden>
      <div className="absolute inset-0 -translate-x-full animate-shimmer bg-gradient-to-r from-transparent via-white/60 to-transparent" />
    </div>
  );
}

/** Small key/value row used across detail panels. */
export function KeyValue({
  label,
  value,
  mono = false,
  className = "",
}: {
  label: string;
  value: ReactNode;
  mono?: boolean;
  className?: string;
}) {
  return (
    <div className={`flex items-baseline justify-between gap-3 py-1.5 ${className}`}>
      <dt className="text-caption text-ink-3 shrink-0">{label}</dt>
      <dd className={`text-body-sm text-ink text-right ${mono ? "font-mono tnum" : ""}`}>{value}</dd>
    </div>
  );
}

/* -------------------------------------------------------------------------- */
/* Page header                                                                */
/* -------------------------------------------------------------------------- */

export function PageHeader({
  title,
  subtitle,
  actions,
  eyebrow,
  icon,
  className = "",
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
  eyebrow?: string;
  icon?: ReactNode;
  className?: string;
}) {
  return (
    <header className={`mb-5 flex flex-wrap items-start justify-between gap-3 ${className}`}>
      <div className="min-w-0">
        {eyebrow && (
          <div className="mb-1 text-overline font-bold uppercase tracking-[0.1em] text-ink-3">
            {eyebrow}
          </div>
        )}
        <div className="flex items-center gap-2.5">
          {icon && <span className="text-brand-blue">{icon}</span>}
          <h1 className="font-display text-h1 font-extrabold text-ink">{title}</h1>
        </div>
        {subtitle && <p className="mt-1 max-w-2xl text-body-sm text-ink-3">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}
